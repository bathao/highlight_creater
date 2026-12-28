"""Bounded-memory ball detection worker. All video timestamps are source seconds."""
import argparse
from collections import deque
from functools import lru_cache
from itertools import chain, groupby, islice
import json
from pathlib import Path
import time

import av
import cv2
import numpy as np
import torch

from net import BallTrack
from table import locate
from trajectory import link


def progress(percent, message):
    print(json.dumps([round(percent, 2), message]), flush=True)


def decode(video, start, end, reference, detector='balltrack'):
    if detector != 'balltrack':
        from PIL import Image
    with av.open(video) as src:
        stream = src.streams.video[0]
        stream.codec_context.thread_type = 'AUTO'
        stream.codec_context.thread_count = 5
        origin = (stream.start_time or 0) * float(stream.time_base)
        if start > .25:
            src.seek(int((origin+start-.25) / stream.time_base), stream=stream)
        last = -1
        for frame in src.decode(stream):
            if frame.pts is None:
                continue
            stamp = float(frame.time)-origin
            if stamp >= end - 1e-7:
                break
            if stamp < start - .25 or stamp <= last:
                continue
            last = stamp
            # Preserve the resize convention used by BallTrack's BGR training data.
            img = frame.to_ndarray(format='bgr24')
            if stamp >= start and ('frame' not in reference or stamp >= reference['target']):
                if not reference.get('ready'):
                    reference['frame'] = cv2.resize(img, (896, 504))
                    reference['ready'] = stamp >= reference['target']
            if detector == 'blurball':
                small = Image.fromarray(img).resize((512,288), Image.Resampling.BILINEAR)
            elif detector == 'tracknetv3':
                small = Image.fromarray(img[:,:,::-1]).resize((512,288))
            else:
                small = cv2.resize(img, (512,288))
            yield stamp, np.asarray(small)


def peaks(heat):
    result = []
    for _ in range(5):
        _, maximum, _, (x, y) = cv2.minMaxLoc(heat)
        if maximum < .15:
            break
        x0, y0 = max(0, x-4), max(0, y-4)
        patch = heat[y0:y+5, x0:x+5]
        m = cv2.moments(np.maximum(patch-.12, 0))
        result.append((x0+.5+m['m10']/m['m00'], y0+.5+m['m01']/m['m00'], maximum))
        heat[max(0,y-14):y+15, max(0,x-14):x+15] = 0
    return result


def scenes(frames, cuts, start):
    previous = None
    scene = 0
    for stamp, frame in frames:
        small = cv2.resize(frame, (64,36), interpolation=cv2.INTER_AREA)
        if previous is not None:
            delta = cv2.cvtColor(cv2.absdiff(small, previous), cv2.COLOR_BGR2GRAY)
            if delta.mean() > 25 and np.mean(delta > 18) > .5:
                scene += 1
                if stamp > start:
                    cuts.append(round(stamp, 6))
        previous = small
        yield scene, stamp, frame


def balltrack(model, frames, bg, start):
    window = deque(maxlen=4)
    batch, times = [], []

    def flush():
        array = torch.from_numpy(np.stack(batch)).permute(0,3,1,2).cuda().half().div_(255)
        output = model(array).float().cpu().numpy()
        yield from zip(times, output)
        times.clear()
        batch.clear()

    for stamp, frame in frames:
        if not window:
            window.extend([frame]*3)
        window.append(frame)
        if stamp >= start-1e-7:
            times.append(stamp)
            batch.append(np.concatenate([bg, *window], axis=2))
            if len(batch) == 8:
                yield from flush()
    if batch:
        yield from flush()


@lru_cache(maxsize=1)
def balltrack_model():
    return BallTrack().eval().to(device='cuda', dtype=torch.float16, memory_format=torch.channels_last)


@torch.inference_mode()
def analyze(video, start, end, mode, region=None, detector='balltrack', report=progress, corners=None):
    torch.set_num_threads(2)
    cv2.setNumThreads(1)
    if not torch.cuda.is_available():
        raise RuntimeError('Ball tracking needs CUDA. Check the NVIDIA driver and PyTorch installation.')
    before = time.monotonic()
    report(2, 'Reading source frames')
    reference = {'target': min(start+1.5, (start+end)/2), 'ready': mode != 'auto'}
    source = decode(video, start, end, reference, detector)
    initial = list(islice(source, 150))
    if not initial:
        raise ValueError('No video frames in this range')
    table, note = None, ''
    if corners:
        # link() uses the table bounds as a soft prior. The playing area
        # remains the hard boundary so airborne shots are still visible.
        xs, ys = zip(*corners)
        table = [min(xs), min(ys), max(xs), max(ys)]
    elif mode == 'auto':
        report(5, 'Finding the main table with Qwen3-VL')
        try:
            table = locate(reference['frame'])
        except (KeyError, TypeError, ValueError, OSError, RuntimeError):
            note = 'Table not confirmed. Used full frame. Draw an area if the trail switches tables.'
    title = {'balltrack':'BallTrack', 'blurball':'BlurBall', 'tracknetv3':'TrackNetV3'}[detector]
    report(9, f'Preparing {title} on GPU')
    if detector != 'blurball':
        bg = np.median([frame for _, frame in initial[::3]], axis=0).astype('uint8')
    if detector == 'blurball':
        import blur
        model = blur.network()
    elif detector == 'tracknetv3':
        import compare_v3
        model = compare_v3.network()
    else:
        model = balltrack_model()
    samples, cuts = [], []
    stream = scenes(chain(initial, source), cuts, start)
    for _, scene in groupby(stream, key=lambda item:item[0]):
        frames = ((t, img) for _,t,img in scene)
        if detector == 'blurball':
            predictions = blur.infer(model, ((t,f) for t,f in frames if t >= start-1e-7), step=3)
        elif detector == 'tracknetv3':
            predictions = compare_v3.infer(model, frames, bg)
        else:
            predictions = balltrack(model, frames, bg, start)
        for stamp, heat in predictions:
            if stamp < start-1e-7:
                continue
            hits = blur.candidates(heat,.5) if detector == 'blurball' else peaks(heat)
            samples.append((stamp, hits))
            if len(samples)%8 == 0:
                report(10 + 86*(stamp-start)/(end-start), f'{title} · {len(samples)} frames')
    report(97, 'Checking trajectory')
    if region:
        x, y, r, b = region
        samples = [(t, [p for p in candidates if x <= p[0]/512 <= r and y <= p[1]/288 <= b])
                   for t, candidates in samples]
    points = link(samples, table, cuts)
    with av.open(video) as container:
        stream = container.streams.video[0]
        size = [stream.codec_context.width, stream.codec_context.height]
    return dict(points=points, frames=len(samples), table=table, note=note, size=size, cuts=cuts,
                measured=sum(p[3] > 0 for p in points),
                seconds=round(time.monotonic()-before, 3),
                gpu_mb=round(torch.cuda.max_memory_allocated()/2**20))


def analyze_ranges(video, folder, region):
    """One GPU model per batch, independent background and trajectory per rally."""
    batch = json.loads((folder/'ranges.json').read_text(encoding='utf8'))
    ranges = batch['ranges']
    total = sum(end-start for start, end in ranges)
    elapsed = 0
    for index, (start, end) in enumerate(ranges):
        def report(percent, message):
            progress((100*elapsed + percent*(end-start))/total,
                     f'Rally {index+1}/{len(ranges)} · {message}')
        data = analyze(video, start, end, 'manual' if region else 'full', region, detector='balltrack',
                       report=report, corners=batch['corners'])
        (folder/f'{index}.json').write_text(json.dumps(data, allow_nan=False), encoding='utf8')
        print(json.dumps({'completed_range': index}), flush=True)
        elapsed += end-start


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('video')
    parser.add_argument('start', type=float)
    parser.add_argument('end', type=float)
    parser.add_argument('mode', choices=['full','auto','manual','batch'])
    parser.add_argument('--region', type=json.loads)
    parser.add_argument('--detector', choices=['balltrack','blurball','tracknetv3'], default='balltrack')
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.mode == 'batch':
        analyze_ranges(args.video, args.output, args.region)
    else:
        data = analyze(args.video, args.start, args.end, args.mode, args.region, args.detector)
        args.output.write_text(json.dumps(data, allow_nan=False), encoding='utf8')

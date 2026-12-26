"""Offline comparison of the official badminton TrackNetV3 weights on short events.

Run with .venv-ball/Scripts/python tracking/compare_v3.py input.mp4 [more.mp4 ...]
The prediction JSON stays under workspace/ball/benchmark, outside the app cache.
"""
import argparse
import hashlib
import json
import time
from collections import deque
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from torch.nn import functional as F

from net import MODELS, TrackNet

OUT = MODELS.parent / 'benchmark'
CHECKPOINTS = {
    'TrackNet': 'df867641a02712b021f04548ff4b1208ddfdb47f629ab2094ceb978667e83b1a',
    'InpaintNet': '5749b66b8002f3ad9e0af841604004706fc796df30599e6bf01952696009688c',
}


def checkpoint(name):
    path = MODELS / (name + '_best.pt')
    if not path.is_file():
        raise ValueError('Missing TrackNetV3 weights. Run setup-detectors.bat.')
    with path.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != CHECKPOINTS[name]:
            raise ValueError(f'Unexpected checkpoint {path}')
    return torch.load(path, map_location='cpu', weights_only=True)['model']


def windows(length):
    # At each frame combine overlapping windows. Upstream averages the edges.
    return np.minimum(np.arange(1, length+1), np.arange(length, 0, -1))


def complete(coords, params):
    """Use the upstream mask convention, including its unrestricted gap length."""
    coords = np.asarray(coords, np.float32)
    visible = np.any(coords, axis=1)
    mask = np.zeros(len(visible), dtype=bool)
    i = 0
    while i < len(visible):
        if visible[i]:
            i += 1
            continue
        end = i + 1
        while end < len(visible) and not visible[end]:
            end += 1
        if (end < len(visible) and coords[end, 1] > .05
                and (i == 0 or (i > 1 and coords[i-1, 1] > .05))):
            mask[i:end] = True
        i = end

    if len(coords) < 16:
        return coords.copy()
    inputs = np.column_stack((coords, mask))
    x = torch.from_numpy(inputs).cuda().unfold(0, 16, 1).contiguous()

    def conv(t, key):
        return F.conv1d(t, params[key+'.weight'], params[key+'.bias'], padding=1)

    history = []
    for n in (1, 2, 3):
        x = F.leaky_relu(conv(x, f'down_{n}.conv'))
        history.append(x)
    for n in (1, 2):
        x = F.leaky_relu(conv(x, f'buttleneck.conv_{n}.conv'))
    for n in (1, 2, 3):
        x = F.leaky_relu(conv(torch.cat((x, history.pop()), 1), f'up_{n}.conv'))
    estimates = conv(x, 'predictor').sigmoid().transpose(1, 2).cpu().numpy()
    threshold = 50 / np.hypot(512, 288)
    estimates[estimates.max(2) < threshold] = 0
    summed = np.zeros_like(coords)
    norm = np.zeros((len(coords), 1), np.float32)
    for i, w in enumerate(windows(16)):
        ix = np.arange(i, i + len(estimates))
        weight = np.where((ix < 15) | (ix >= len(coords)-15), 1, w)[:,None]
        summed[ix] += weight * estimates[:,i]
        norm[ix] += weight
    result = np.where(mask[:, None], summed/norm, coords)
    result[result.max(1) < threshold] = 0
    return result


def resize(rgb):
    return np.asarray(Image.fromarray(rgb).resize((512, 288)))


def prepare(path):
    cap = cv2.VideoCapture(str(path))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    frames, samples = [], []
    # Sample at most 61 native frames to bound median scratch space.
    indices = set(np.linspace(0, n-1, min(n,61), dtype=int))
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        if len(frames) in indices:
            samples.append(rgb)
        frames.append(resize(rgb))
    cap.release()
    if len(frames) < 8:
        raise ValueError('Need at least 8 frames')
    bg = np.empty_like(samples[0])
    for y in range(0, len(bg), 64):
        bg[y:y+64] = np.median([img[y:y+64] for img in samples], axis=0)
    return frames, resize(bg)


def center(heat):
    contours, _ = cv2.findContours((heat>.5).astype('uint8'), cv2.RETR_EXTERNAL,
                                   cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return [0.,0.]
    x,y,w,h = max(map(cv2.boundingRect, contours), key=lambda b: b[2]*b[3])
    return [(x+w//2)/512, (y+h//2)/288]


def network():
    model = TrackNet(8)
    model.load_state_dict(checkpoint('TrackNet'))
    return model.eval().to('cuda', memory_format=torch.channels_last)


@torch.inference_mode()
def infer(model, frames, bg):
    """Triangular ensemble for full windows, uniform average at both ends."""
    window = deque(maxlen=8)
    batch, stamps, pending = [], [], {}
    weight = windows(8)

    def flush():
        x = torch.from_numpy(np.stack(batch)).permute(0,3,1,2).cuda().float().div_(255)
        outputs = model(x).sigmoid().cpu().numpy()
        for times, seq in zip(stamps, outputs):
            for t, heat in zip(times, seq):
                pending.setdefault(t, []).append(heat)
            maps = pending.pop(times[0])
            if len(maps)==8:
                # Upstream weights are symmetric.
                result = sum(h*int(w) for h,w in zip(maps,weight))/float(weight.sum())
            else:
                result = np.mean(maps, axis=0)
            yield times[0], result
        batch.clear()
        stamps.clear()

    for item in frames:
        window.append(item)
        if len(window) == 8:
            times, imgs = zip(*window)
            stamps.append(times)
            batch.append(np.concatenate([bg, *imgs], axis=2))
            if len(batch)==8:
                yield from flush()
    if batch:
        yield from flush()
    if len(window)<8:
        for t,_ in window:
            yield t, np.zeros((288,512), dtype=np.float32)
    for t, maps in pending.items():
        yield t, np.mean(maps, axis=0)


@torch.inference_mode()
def evaluate(model, params, path):
    start = time.monotonic()
    frames, bg = prepare(path)
    n = len(frames)
    ready = time.monotonic()
    raw, scores = [], []
    for i, heat in infer(model, enumerate(frames), bg):
        assert len(raw)==i
        scores.append(float(heat.max()))
        raw.append(center(heat))
    assert len(raw)==n
    filled = complete(raw, params)
    return dict(raw=raw, filled=filled.tolist(), scores=scores, frames=n,
                measured=int(np.any(raw,axis=1).sum()),
                predicted=int(np.any(filled,axis=1).sum()),
                prepare_s=round(ready-start,2), elapsed_s=round(time.monotonic()-start,2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('videos', nargs='+', type=Path)
    args = parser.parse_args()
    torch.set_num_threads(2)
    model = network()
    params = {k:v.cuda() for k,v in checkpoint('InpaintNet').items()}
    OUT.mkdir(exist_ok=True)
    for path in args.videos:
        result = evaluate(model, params, path)
        target = OUT / (path.stem + '.v3.json')
        target.write_text(json.dumps(result, allow_nan=False))
        print(path.name, {k:v for k,v in result.items() if not isinstance(v,list)}, flush=True)


if __name__ == '__main__':
    main()

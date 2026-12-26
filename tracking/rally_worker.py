"""Local Auto Rally feature extraction. Input times always refer to the raw file."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

STORE = Path(__file__).resolve().parents[1] / 'workspace' / 'ball'
MODEL = STORE / 'models' / 'yolo26s-pose.pt'
SHA = 'a083adb42303728ae14c4bd6bd56d80da46f82fb2564dbd6f31dcc92ea321646'
RATE = 10
BLOCK = 60
FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def progress(percent, message):
    print(json.dumps([round(percent, 2), message]), flush=True)


def save(path, value):
    partial = path.with_suffix('.tmp')
    partial.write_text(json.dumps(value, separators=(',', ':'), allow_nan=False), encoding='utf8')
    partial.replace(path)


def source_args(cfg, start, seconds, gpu=False):
    return ['ffmpeg', '-nostdin', '-v', 'error',
            *(['-hwaccel', 'cuda', '-hwaccel_output_format', 'cuda'] if gpu else []),
            '-ss', f'{start:.6f}', '-i', cfg['video'], '-t', f'{seconds:.6f}']


def frames(cfg, start, seconds, width, height, fps, gpu=True):
    rate = f'fps={fps},' if fps else ''
    vf = (rate+f'scale_cuda={width}:{height}:format=nv12,hwdownload,format=nv12'
          if gpu else rate+f'scale={width}:{height}')
    cmd = source_args(cfg, start, seconds, gpu) + [
        '-map', '0:v:0', '-an', '-vf', vf, '-pix_fmt', 'bgr24', '-f', 'rawvideo', 'pipe:1']
    count = 0
    # Inherit stderr instead of letting a full error pipe stall decoding.
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, creationflags=FLAGS) as proc:
        try:
            length = width*height*3
            while True:
                raw = proc.stdout.read(length)
                if not raw:
                    break
                if len(raw) != length:
                    raise ValueError('Incomplete video frame')
                count += 1
                yield np.frombuffer(raw, np.uint8).reshape(height,width,3)
            rc = proc.wait()
        finally:
            if proc.poll() is None:
                proc.kill()
    if not count and gpu:
        yield from frames(cfg, start, seconds, width, height, fps, False)
    elif rc or (not count and seconds >= .25):
        raise ValueError('Video decoding failed at %.2f s' % start)


def load_pose():
    sys.path.insert(0, str(STORE / 'rally-deps'))
    os.environ['YOLO_CONFIG_DIR'] = str(STORE / 'yoloconfig')
    os.environ['YOLO_OFFLINE'] = 'true'
    if not MODEL.exists() or hashlib.sha256(MODEL.read_bytes()).hexdigest() != SHA:
        raise ValueError('Missing or invalid YOLO Pose weights. Run setup-rally.bat.')
    from ultralytics import YOLO
    return YOLO(str(MODEL))


def poses(cfg, start, seconds, model):
    w, h = 960, 540
    l,t,r,b = (round(q*n) for q,n in zip(cfg['area'], (w,h,w,h)))
    results, batch = [], []

    def flush():
        predictions = model.predict(batch, imgsz=640, device=0, half=True, verbose=False,
                                    conf=.24, max_det=10, rect=True)
        for prediction in predictions:
            boxes = prediction.boxes.data.cpu().numpy()
            joints = prediction.keypoints.data.cpu().numpy()
            people = []
            for box, points in zip(boxes, joints):
                row = [round(float(x),4) for x in ((box[0]+l)/w,(box[1]+t)/h,
                       (box[2]+l)/w,(box[3]+t)/h,box[4])]
                # Head, shoulders, elbows, wrists, hips, knees and ankles.
                for x,y,c in points[[0,*range(5,17)]]:
                    row.extend([round(float((x+l)/w),4), round(float((y+t)/h),4), round(float(c),2)])
                people.append(row)
            results.append(people)
        batch.clear()

    for image in frames(cfg,start,seconds,w,h,RATE):
        batch.append(np.ascontiguousarray(image[t:b,l:r]))
        if len(batch)==16:
            flush()
    if batch:
        flush()
    return results


def blocks(cfg):
    for i in range(int(np.ceil((cfg['end']-cfg['start'])/BLOCK))):
        start = cfg['start']+i*BLOCK
        yield i, start, min(BLOCK, cfg['end']-start)


def extract_pose(cfg, cache):
    model = None
    for i,start,seconds in blocks(cfg):
        file = cache / f'pose-{i:04d}.json'
        if not file.exists():
            if model is None:
                model = load_pose()
            save(file,poses(cfg,start,seconds,model))
        progress(40*(start+seconds-cfg['start'])/(cfg['end']-cfg['start']),
                 'Player poses · %.1f min scanned' % ((start+seconds-cfg['start'])/60))


def ball_samples(cfg, start, seconds, model):
    """Sample 10 heatmaps/s, always including the three preceding video frames."""
    from collections import deque
    import torch
    from worker import peaks
    from itertools import islice, chain
    fps = RATE * max(1,round(min(60,cfg['fps'])/RATE))
    stride = fps//RATE
    stream = frames(cfg,start,seconds,512,288,fps)
    first = list(islice(stream, min(fps*2,100)))
    if not first:
        return []
    bg = np.median(first[::4],axis=0).astype('uint8')
    window = deque([first[0]]*4,maxlen=4)
    out,batch = [],[]
    l,t,r,b = cfg['area']

    @torch.inference_mode()
    def flush():
        array = torch.from_numpy(np.stack(batch)).permute(0,3,1,2).cuda().half().div_(255)
        for heat in model(array).float().cpu().numpy():
            out.append([[round(x/512,4),round(y/288,4),round(score,3)]
                        for x,y,score in peaks(heat) if l<=x/512<=r and t<=y/288<=b])
        batch.clear()

    for i,im in enumerate(chain(first,stream)):
        window.append(im)
        if i % stride == stride//2:
            batch.append(np.concatenate([bg,*window],axis=2))
        if len(batch)==12:
            flush()
    if batch:
        flush()
    return out


def audio(cfg,start,seconds):
    """10 ms high-frequency onsets. Ambient audio alone must never trigger a cut."""
    if not cfg.get('has_audio'):
        return []
    proc = subprocess.run(source_args(cfg,start,seconds)+[
        '-vn','-map','0:a:0','-ac','1','-ar','16000','-f','f32le','pipe:1'],
        stdout=subprocess.PIPE,creationflags=FLAGS)
    samples = np.frombuffer(proc.stdout,'<f4')
    if proc.returncode or samples.size < 1600:
        return []
    d = np.diff(samples)
    chunks = d[:len(d)//160*160].reshape(-1,160)
    energy = np.log(1e-6+np.mean(chunks**2,axis=1))
    base = np.convolve(np.pad(energy,(15,0),mode='edge'), np.ones(15)/15, 'valid')[:-1]
    level = np.maximum(0,energy-base)*np.clip((energy-np.median(energy))*.5,0,1)
    return np.round(level,2).tolist()


def extract_signals(cfg, cache):
    import torch
    from net import BallTrack
    torch.set_num_threads(2)
    model = None
    cached = None
    if cfg.get('track_key'):
        from bisect import bisect_left
        source = STORE/'tracks'/(cfg['track_key']+'.json')
        if source.is_file():
            cached = json.loads(source.read_text(encoding='utf8'))['points']
            timestamps = [p[0] for p in cached]
    for i,start,seconds in blocks(cfg):
        file = cache / f'signal-{i:04d}.json'
        if not file.exists():
            if cached is not None:
                l,t,r,b = cfg['area']
                samples = [[] for _ in range(round(seconds*RATE))]
                # Choose a real observation nearest the middle of each bin.
                for j in range(len(samples)):
                    a = start+j/RATE
                    bucket = cached[bisect_left(timestamps,a):bisect_left(timestamps,a+1/RATE)]
                    point = min((p for p in bucket if p[3] and l<=p[1]<=r and t<=p[2]<=b),
                                key=lambda p:abs(p[0]-a-.5/RATE),default=None)
                    if point:
                        samples[j].append(point[1:4])
            else:
                if model is None:
                    model = BallTrack().eval().to(device='cuda',dtype=torch.float16,
                                                 memory_format=torch.channels_last)
                samples = ball_samples(cfg,start,seconds,model)
            save(file,dict(ball=samples,audio=audio(cfg,start,seconds)))
        progress(40+55*(start+seconds-cfg['start'])/(cfg['end']-cfg['start']),
                 'Ball and audio · %.1f min scanned' % ((start+seconds-cfg['start'])/60))


if __name__ == '__main__':
    cache = Path(sys.argv[1])
    cfg = json.loads((cache/'input.json').read_text(encoding='utf8'))
    extract_pose(cfg, cache)
    extract_signals(cfg, cache)
    progress(96, 'Finding serves and rally endings')
    from rally import segment, evidence
    events = segment(cfg,evidence(cfg,cache))
    save(cache/'events.json',events)
    progress(100, f'{len(events)} rallies found')

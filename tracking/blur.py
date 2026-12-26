"""Optional three-frame BlurBall network with a pinned upstream architecture."""
from collections import deque
import hashlib
import importlib.util

import cv2
import numpy as np
import torch

from net import MODELS

DIGEST = '3545206c7155194ea654899d33579c88c9fd8e82c632cbdbae3b0c0ec3f2985f'
SOURCE_DIGEST = '6d147b2f372cf24a080bdcb00aadcc26beec37d2279cf5d3ace42d6702eb8c8a'


class Config(dict):
    __getattr__ = dict.__getitem__


def config():
    # src/configs/model/blurball.yaml, commit 2f0f5496
    extra = Config(FINAL_CONV_KERNEL=1, PRETRAINED_LAYERS=['*'],
                   STEM=Config(INPLANES=64, STRIDES=[1,1]),
                   DECONV=Config(NUM_DECONVS=0, KERNEL_SIZE=[], NUM_BASIC_BLOCKS=2))
    for n in range(1, 5):
        extra[f'STAGE{n}'] = Config(
            NUM_MODULES=1, NUM_BRANCHES=n, BLOCK='BOTTLENECK' if n==1 else 'BASIC',
            NUM_BLOCKS=[1] if n==1 else [2]*n, FUSE_METHOD='SUM',
            NUM_CHANNELS=[32] if n==1 else [16,32,64,128][:n])
    return Config(frames_in=3, frames_out=3, out_scales=[0], MODEL=Config(EXTRA=extra))


def network():
    source = MODELS / 'blurball_impl.py'
    checkpoint = MODELS / 'blurball_best.pth'
    for file, expected in ((source,SOURCE_DIGEST), (checkpoint,DIGEST)):
        if not file.exists() or hashlib.sha256(file.read_bytes()).hexdigest() != expected:
            raise ValueError(f'Missing or different {file.name}. Run setup-detectors.bat.')
    spec = importlib.util.spec_from_file_location('blurball_impl', source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    model = module.BlurBall(config())
    weights = torch.load(checkpoint, map_location='cpu', weights_only=True)
    model.load_state_dict(weights['model_state_dict'], strict=True)
    return model.eval().to(device='cuda', dtype=torch.float16, memory_format=torch.channels_last)


def candidates(heat, threshold):
    """Return heat-weighted centroids and peak confidences for each component."""
    if heat.max() <= threshold:
        return []
    count, labels, stats, _ = cv2.connectedComponentsWithStats((heat>threshold).astype('uint8'))
    detections = []
    for i in range(1, count):
        x,y,w,h,_ = stats[i]
        tile = heat[y:y+h, x:x+w] * (labels[y:y+h, x:x+w]==i)
        total = float(tile.sum())
        cx = float(x + tile.sum(axis=0) @ np.arange(w) / total)
        cy = float(y + tile.sum(axis=1) @ np.arange(h) / total)
        detections.append((total, (cx, cy, float(tile.max()))))
    return [p for _,p in sorted(detections, reverse=True)[:5]]


@torch.inference_mode()
def infer(model, frames, step=1):
    """Yield one time and mean probability map per frame, including both ends."""
    if step not in (1,3):
        raise ValueError('Step must be 1 or 3')
    mean = torch.tensor([.485,.456,.406]*3, device='cuda')
    std = torch.tensor([.229,.224,.225]*3, device='cuda')
    batch, stamps, window = [], [], deque()
    maps = {}

    def flush():
        x = torch.from_numpy(np.stack(batch)).cuda().float()
        x = ((x/255-mean)/std).permute(0,3,1,2).half()
        pred = model(x)[0].float().sigmoid().cpu().numpy()
        for times, output in zip(stamps, pred):
            for t, heat in zip(times, output):
                maps.setdefault(t, []).append(heat)
            for t in times[:step]:
                yield t, np.mean(maps.pop(t), axis=0)
        batch.clear()
        stamps.clear()

    def push():
        times, imgs = zip(*window)
        batch.append(np.concatenate([*imgs, *([imgs[-1]]*(3-len(imgs)))], axis=2))
        stamps.append(times)

    for item in frames:
        window.append(item)
        if len(window) == 3:
            push()
            for _ in range(step):
                window.popleft()
            if len(batch) == 4:
                yield from flush()
    if window and (step==3 or (not stamps and not maps)):
        push()
    if batch:
        yield from flush()
    for t, values in maps.items():
        yield t, np.mean(values,axis=0)

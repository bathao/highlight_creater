"""Short-video BlurBall comparison. Store diagnostic detections outside the project."""
import argparse
import json
import time
from pathlib import Path

import cv2
import torch
from PIL import Image
import numpy as np

from blur import network, infer, candidates, MODELS


def frames(path):
    video = cv2.VideoCapture(str(path))
    try:
        i = 0
        while True:
            ok, img = video.read()
            if not ok:
                break
            # Upstream inference.py applies ToPILImage directly to BGR.
            yield i, np.asarray(Image.fromarray(img).resize((512,288), Image.Resampling.BILINEAR))
            i += 1
    finally:
        video.release()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('videos', type=Path, nargs='+')
    p.add_argument('--step', type=int, choices=(1,3), default=1)
    args = p.parse_args()
    torch.set_num_threads(2)
    cv2.setNumThreads(1)
    model = network()
    root = MODELS.parent / 'benchmark'
    root.mkdir(exist_ok=True)
    threshold = .7 if args.step==1 else .5
    for path in args.videos:
        start = time.monotonic()
        results = []
        for i, heat in infer(model, frames(path), args.step):
            assert i == len(results)
            results.append(candidates(heat, threshold))
        elapsed = round(time.monotonic()-start, 2)
        measured = sum(bool(p) for p in results)
        print(path.name, len(results), measured, elapsed, torch.cuda.max_memory_allocated()//2**20, flush=True)
        (root/(path.stem + f'.blur{args.step}.json')).write_text(json.dumps(
            dict(detections=results, elapsed_s=elapsed, measured=measured)))


if __name__ == '__main__':
    main()

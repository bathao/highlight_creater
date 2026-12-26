"""Offline diagnostic for Hruno's two third-phase TTNet global detectors.

The local and event stages depend on a working global detector. Check the
first stage before investing in a full integration. Scores are not accuracy.
"""
import sys
from collections import deque
import cv2
from net import MODELS, weights
import torch
import torch.nn.functional as F
import numpy as np


def detect(w, batch):
    def conv(x, layer, norm, pad):
        x = F.conv2d(x, w[layer+'.weight'], w[layer+'.bias'], padding=pad)
        return F.batch_norm(x, *(w[norm+'.'+s] for s in
                                ('running_mean', 'running_var', 'weight', 'bias'))).relu()

    x = conv(batch, 'conv1', 'batchnorm', 0)
    for i in range(1, 7):
        name = f'convblock{i}.'
        x = F.max_pool2d(conv(x, name+'conv', name+'batchnorm', 1), 2)
    x = x.flatten(1)
    for i in range(1, 4):
        x = F.linear(x, w[f'fc{i}.weight'], w[f'fc{i}.bias'])
        x = x.relu() if i < 3 else x.sigmoid()
    return torch.minimum(x[:, :320].amax(1), x[:, 320:].amax(1))


@torch.inference_mode()
def check(model, paths):
    prefix = 'model.ball_global_stage.'
    params = {k[len(prefix):]: v.cuda() for k, v in weights(MODELS / model).items()
              if k.startswith(prefix)}
    for path in paths:
        cap = cv2.VideoCapture(path)
        window = deque(maxlen=9)
        results, batch = [], []
        for _ in range(200):
            ok, frame = cap.read()
            if not ok:
                break
            rgb = cv2.resize(frame, (320, 128))[:, :, ::-1]
            window.append((rgb/255 - [.485,.456,.406]) / [.229,.224,.225])
            if len(window) == 9:
                batch.append(np.concatenate(window, axis=-1))
            if len(batch) == 8:
                x = torch.as_tensor(np.array(batch), dtype=torch.float32, device='cuda')
                results.extend(detect(params, x.permute(0,3,1,2)).cpu().numpy())
                batch.clear()
        cap.release()
        print(model, path, 'frames', len(results), 'above .05:', sum(float(v) >= .05 for v in results),
              'score percentiles:', np.percentile(results, [10, 50, 90]), flush=True)


if __name__ == '__main__':
    for filename in ('ttnet.pth', 'ttnet30.pth'):
        check(filename, sys.argv[1:])

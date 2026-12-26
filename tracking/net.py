"""Inference only. Compatible with RacketVision BallTrack's four-frame checkpoint."""
from collections import OrderedDict
from pathlib import Path

import torch
from torch import nn
import torch.nn.functional as F

MODELS = Path(__file__).resolve().parents[1] / "workspace" / "ball" / "models"


class _Unused:
    """Inert placeholder for training statistics discarded at load time."""
    def __init__(self, *args):
        pass

    def __setstate__(self, state):
        pass


def _discard(*args):
    return _Unused()


def weights(path):
    # Never import a trainer or enable unrestricted pickle for downloaded models.
    names = [(OrderedDict, 'easydict.EasyDict')]
    for name in ('numpy.ndarray', 'numpy.dtype', 'mmengine.logging.history_buffer.HistoryBuffer'):
        names.append((_Unused, name))
    for name in ('numpy.core.multiarray.scalar', 'numpy.core.multiarray._reconstruct', 'builtins.getattr'):
        names.append((_discard, name))
    with torch.serialization.safe_globals(names):
        checkpoint = torch.load(path, map_location='cpu', weights_only=True)
    return checkpoint['state_dict']


def block(inputs, outputs, depth):
    layers = OrderedDict()
    for i in range(depth):
        layers[f'conv_{i+1}'] = nn.Sequential(OrderedDict(
            conv=nn.Conv2d(inputs, outputs, 3, padding=1, bias=False),
            bn=nn.BatchNorm2d(outputs), relu=nn.ReLU(inplace=True)))
        inputs = outputs
    return nn.Sequential(layers)


class TrackNet(nn.Module):
    """Shared convolutional backbone. A median image precedes the frame window."""
    def __init__(self, frames):
        super().__init__()
        self.down_block_1 = block(3*(frames+1), 64, 2)
        self.down_block_2 = block(64, 128, 2)
        self.down_block_3 = block(128, 256, 3)
        self.bottleneck = block(256, 512, 3)
        self.up_block_1 = block(768, 256, 3)
        self.up_block_2 = block(384, 128, 2)
        self.up_block_3 = block(192, 64, 2)
        self.predictor = nn.Conv2d(64, frames, 1)

    def forward(self, batch):
        skips = []
        for layer in (self.down_block_1, self.down_block_2, self.down_block_3):
            skips.append(layer(batch))
            batch = F.max_pool2d(skips[-1], 2)
        batch = self.bottleneck(batch)
        for layer in (self.up_block_1, self.up_block_2, self.up_block_3):
            batch = layer(torch.cat((F.interpolate(batch, scale_factor=2), skips.pop()), 1))
        return self.predictor(batch)


class BallTrack(TrackNet):
    def __init__(self):
        super().__init__(4)
        self.load_state_dict(weights(MODELS / "balltrack_best.pth"))

    def forward(self, batch):
        return super().forward(batch)[:, -1].sigmoid()

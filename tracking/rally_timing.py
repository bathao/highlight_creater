"""Shared timing for Auto Rally cache writers and readers."""
from math import ceil

HZ = 10
BLOCK_SECONDS = 60


def blocks(cfg):
    """Yield block index, absolute source start and duration, including a partial tail."""
    duration = cfg['end'] - cfg['start']
    for index in range(ceil(duration / BLOCK_SECONDS)):
        offset = index * BLOCK_SECONDS
        yield index, cfg['start'] + offset, min(BLOCK_SECONDS, duration - offset)

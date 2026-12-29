"""Player cues for Experimental Auto Rally, sampled at 10 Hz."""
import json
from pathlib import Path

import numpy as np

if __package__:
    from .rally_timing import HZ, blocks
else:
    from rally_timing import HZ, blocks


def enabled(cfg):
    return cfg.get('segmentation') == 'experimental' and len(cfg.get('players') or []) == 2


def height_references(people, play, hz):
    """Estimate visible box height per table end between sustained changes of sides.

    Work in image coordinates. Occlusion by the table and perspective affect
    the two ends differently, even for the same person. Shirt colours may
    change during a break, so use paired poses around ball movement here.
    """
    paired = (people[:, :, 4] > .4).all(axis=1)
    active = np.flatnonzero(paired & play)
    heights = people[:, :, 3] - people[:, :, 1]
    # Take the nearest 30 seconds of evidence within two minutes of a pause.
    # Looking farther can mix in the next switch during short games.
    boundaries = [0]
    for i in np.flatnonzero(np.diff(active) > 15*hz):
        left, right = active[i:i+2]
        before = active[active.searchsorted(left - 120*hz):i+1][-30*hz:]
        after = active[i+1:active.searchsorted(right + 120*hz)][:30*hz]
        # A crouch or a passer-by is too brief to establish a new reference.
        if any(len(group) < 6*hz or group[-1]-group[0] < 20*hz for group in (before, after)):
            continue
        previous, following = (np.percentile(heights[group], 80, axis=0)
                               for group in (before, after))
        # A swap makes one end taller and the other shorter. Ignore common
        # changes in zoom and small differences caused by playing position.
        smaller, larger = sorted(following / previous)
        if smaller < .95 and larger > 1.05 and larger / smaller >= 1.5:
            boundaries.append((left + right) // 2)

    if len(boundaries) == 1:
        return None
    boundaries.append(len(people))
    refs = np.zeros_like(heights, dtype=float)
    for start, stop in zip(boundaries, boundaries[1:]):
        samples = active[active.searchsorted(start):active.searchsorted(stop)]
        if len(samples) < 6*hz:
            continue
        # Include upright poses between points. Exclude the long break
        # itself, where people standing near the table may be spectators.
        span = slice(samples[0], samples[-1]+1)
        refs[start:stop] = np.percentile(heights[span][paired[span]], 80, axis=0)
    return refs


def shirt_path(cache, index):
    return Path(cache) / f'shirt-v1-{index:04d}.json'


def read_shirts(cfg, cache):
    """Read colors independently of the zones, which can change between runs."""
    colors = []
    for i, _, seconds in blocks(cfg):
        count = round(seconds * HZ)
        path = shirt_path(cache, i)
        block = json.loads(path.read_text(encoding='utf8')) if path.exists() else []
        colors.extend((block + [[]]*count)[:count])
    return colors


def seated_people(detections):
    """A repeated seated posture at one location distinguishes a scorer from a crouch."""
    masks = []
    for start in range(0, len(detections), 100):
        block = detections[start:start+100]
        rows = np.asarray([row for people in block for row in people])
        if not len(rows):
            masks.extend([[] for _ in block])
            continue
        joints = rows[:, 5:].reshape(-1, 13, 3)
        hips = joints[:, 7:9, :2].mean(axis=1)
        thigh = joints[:, 9:11, 1].mean(axis=1) - hips[:, 1]
        height = rows[:, 3] - rows[:, 1]
        seated = (thigh < .14*height) & (joints[:, 7:11, 2].mean(axis=1) > .6)
        # Count neighbors in a small area, including across cell boundaries.
        x, y = (hips*50).astype(int).clip(0, 49).T + 1
        counts = np.zeros((52, 52), dtype=int)
        np.add.at(counts, (x[seated], y[seated]), 1)
        nearby = sum(counts[x+dx, y+dy] for dx in (-1, 0, 1) for dy in (-1, 0, 1))
        stationary = (nearby >= 25) & (thigh < .18*height)
        masks.extend(np.split(stationary, np.cumsum([len(p) for p in block[:-1]])))
    return masks


def color_distance(a, b):
    """Compare chroma and retain a smaller contribution from brightness."""
    delta = a - b
    return np.linalg.norm(delta - .65*delta.mean())


class Shirts:
    """One model per table end. Only trusted player motion can teach a new color."""

    def __init__(self, initial):
        self.samples = list(initial)
        self.pending = [[], []]
        self.swaps = 0

    def preference(self, side, color):
        own, other = self.samples[side], self.samples[1-side]
        if color is None or own is None:
            return 0.
        distinct = 1. if other is None else min(1., color_distance(own, other)/60)
        # A mismatch never disqualifies a player. Reduce reliance on the old
        # shirt while several trusted observations suggest a replacement.
        weight = distinct * (1 - len(self.pending[side])/10)
        return .32 * weight * max(0., 1 - color_distance(color, own)/75)

    def update(self, trusted):
        if all(c is not None for c in [*trusted, *self.samples]):
            same = sum(color_distance(c, self.samples[k]) for k,c in enumerate(trusted))
            swapped = sum(color_distance(c, self.samples[1-k]) for k,c in enumerate(trusted))
            if swapped < 80 and swapped + 60 < same:
                self.swaps += 1
                if self.swaps >= 3:
                    self.samples.reverse()
                    self.pending = [[], []]
                    self.swaps = 0
                return
            self.swaps = 0
        for k, color in enumerate(trusted):
            if color is None:
                continue
            ref = self.samples[k]
            pending = self.pending[k]
            if ref is not None and color_distance(color, ref) < 45:
                self.samples[k] = .96*ref + .04*color
                pending.clear()
                continue
            if pending and color_distance(color, pending[0]) > 40:
                pending.clear()
            pending.append(color)
            if len(pending) >= 10:
                self.samples[k] = np.median(pending, axis=0)
                pending.clear()


def initial_shirts(cfg, detections, colors, seated):
    """Pick torso samples near the actual drawing frame, not the start of game 1."""
    index = round(HZ * (cfg.get('setup_frame', cfg['start']) - cfg['start']))
    samples = []
    for l,t,r,b in cfg['players']:
        observations = []
        for i in sorted(range(max(0, index-8), min(len(detections), index+9)),
                        key=lambda i: abs(i-index)):
            if len(colors[i]) != len(detections[i]):
                continue
            candidates = []
            for j, (row, color) in enumerate(zip(detections[i], colors[i])):
                x,y,u,v,conf = row[:5]
                if color is None or conf < .5 or seated[i][j]:
                    continue
                if not (l <= (x+u)/2 <= r and t <= (y+v)/2 <= b):
                    continue
                overlap = (min(u,r)-max(x,l)) * (min(v,b)-max(y,t))
                score = overlap / ((u-x)*(v-y)+(r-l)*(b-t)-overlap)
                if score > .25:
                    candidates.append((score, color))
            if candidates:
                observations.append(max(candidates, key=lambda pair: pair[0])[1])
            if len(observations) >= 5:
                break
        samples.append(np.median(observations, axis=0) if observations else None)
    return samples


def moving_player(row, previous, zone):
    """Independent evidence for learning shirts, even after a change of ends."""
    if row[4] < .65 or previous[4] < .55:
        return False
    height = zone[3] - zone[1]
    if not .50*height < row[3]-row[1] < 1.4*height or abs(row[3]-zone[3]) > .35*height:
        return False
    joints = row[5:].reshape(13, 3)
    old = previous[5:].reshape(13, 3)
    # Large jumps can be a switch between candidates, not a stroke.
    if np.linalg.norm(joints[7:9,:2].mean(axis=0)-old[7:9,:2].mean(axis=0)) > .23*height:
        return False
    for j in (5, 6, 11, 12):  # Wrists and ankles
        if min(joints[j,2],old[j,2]) > .45:
            motion = np.linalg.norm(joints[j,:2]-old[j,:2]) / height
            if .045 < motion < .55:
                return True
    return False

"""Approximate image-plane speed in km/h. Times are always source seconds."""
from bisect import bisect_right
from collections import deque
from math import hypot, sqrt, isfinite


def pixels_per_metre(corners, size):
    """Weak perspective near table centre. First edge is the long side.

    The largest singular value of the projected table axes estimates the
    unforeshortened scale. Inverting the table homography on airborne points
    would turn vertical motion into spurious motion across the table.
    """
    w, h = size
    if len(corners) != 4 or not all(0 <= n <= 1 for p in corners for n in p):
        raise ValueError("Select four table corners inside the frame.")
    points = [(x*w, y*h) for x, y in corners]
    edges = [(b[0]-a[0], b[1]-a[1]) for a, b in zip(points, points[1:]+points[:1])]
    turns = [x*v-y*u for (x,y), (u,v) in zip(edges, edges[1:]+edges[:1])]
    if not (min(turns) > w*h*.001 or max(turns) < -w*h*.001):
        raise ValueError("Follow the table perimeter, starting with the long edge.")
    def axis(i, metres):
        return tuple((a-b)/(2*metres) for a,b in zip(edges[i], edges[i+2]))
    x, y = axis(0, 2.74)
    u, v = axis(1, 1.525)
    a, b, c = x*x+y*y, u*u+v*v, x*u+y*v
    return sqrt((a+b+hypot(a-b, 2*c))/2)


def estimate(samples, scale):
    """Fit velocity over consecutive detections and reject jumps or reversals."""
    if len(samples) < 4 or samples[-1][0]-samples[0][0] < .045:
        return None
    n = len(samples)
    mt, mx, my = (sum(col)/n for col in zip(*samples))
    denom = sum((t-mt)**2 for t, _, _ in samples)
    vx = sum((t-mt)*(x-mx) for t,x,y in samples)/denom
    vy = sum((t-mt)*(y-my) for t,x,y in samples)/denom
    speed = hypot(vx, vy)*3.6/scale
    if not isfinite(speed) or speed > 160:
        return None
    # No single bad detection should set a permanent record.
    tolerance = .055 + speed/3.6*.006
    if any(hypot(x-mx-vx*(t-mt), y-my-vy*(t-mt)) > tolerance*scale
           for t,x,y in samples):
        return None
    return round(speed)


def timeline(data, style):
    """Changes [time, current or None, running maximum or None] for random seeks."""
    starts = [data['start'], *data.get('cuts', [])]
    scales = {c['start']: pixels_per_metre(c['corners'], data['size'])
              for c in style.get('calibrations', [])}
    hidden = sorted(style.get('hidden', []))
    w,h = data['size']
    rows = [[data['start'], None, None]]
    samples = deque()
    previous_group = None
    expires = None
    peak = None
    # Stop carrying a reading as soon as the next expected frame is missing.
    gap = min(.09, 1.55*(data['end']-data['start'])/max(1, data['frames']))
    # A hidden interval can start between two consecutive detections.
    boundaries = sorted([data['end'], *starts[1:], *(a for a, _ in hidden)])

    def clear(t):
        samples.clear()
        if rows[-1][1] is not None:
            rows.append([t, None, peak])

    for t, x, y, confidence, group in data['points']:
        if t < data['start'] or t >= data['end']:
            continue
        scene = starts[bisect_right(starts, t)-1]
        scale = scales.get(scene)
        if expires is not None and (t >= expires or group != previous_group):
            clear(min(t, expires))
        previous_group = group
        expires = min(t+gap, boundaries[bisect_right(boundaries, t)])
        if not scale or confidence < .1 or any(a <= t <= b for a,b in hidden):
            clear(t)
            continue
        samples.append((t, x*w, y*h))
        while samples[0][0] < t-.105:
            samples.popleft()
        speed = estimate(samples, scale)
        if speed is None:
            if rows[-1][1] is not None:
                clear(t)
                samples.append((t, x*w, y*h))
            continue
        if rows[-1][1] != speed:
            peak = max(peak or 0, speed)
            rows.append([t, speed, peak])
    if expires is not None:
        clear(expires)
    return rows

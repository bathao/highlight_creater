"""Link heatmap peaks at 512x288. Never extrapolate when the ball disappears."""
from math import hypot


def link(samples, table=None, cuts=()):
    """Restart motion estimates and interpolation at each detected cut."""
    result = []
    start = 0
    for cut in [*cuts, float('inf')]:
        end = start
        while end < len(samples) and samples[end][0] < cut - .0000005:
            end += 1
        if end > start:
            offset = result[-1][4] if result else 0
            result.extend(_link_scene(samples[start:end], table, offset))
        start = end
    return result


def _link_scene(samples, table, segment):
    # Keep the best path ending at each candidate, including a missing state.
    states = [(0, None, None, None)]
    for i, (time, peaks) in enumerate(samples):
        new = []
        for point in peaks + [None]:
            best = None
            for value, prev, velocity, back in states:
                motion = None
                score = value
                if point is None:
                    score -= .43 if prev else 0
                else:
                    x, y, confidence = point
                    score += confidence - .27
                    if table:
                        l, t, r, b = table
                        dx = abs(x/512 - (l+r)/2) / (r-l)
                        # The box often includes legs. Play is concentrated near its top.
                        dy = abs(y/288 - (t + min(.04,(b-t)*.17)))
                        score -= min(1., .72*max(0, dx-.70) + 4.6*max(0, dy-.065))
                    if prev is None:
                        score -= .5
                    else:
                        dt = time - samples[i-1][0]
                        if dt <= 0 or dt > .085:
                            continue
                        scale = 1 / (dt * 60)
                        motion = ((x-prev[0])*scale, (y-prev[1])*scale)
                        if hypot(*motion) > 43:
                            continue
                        if velocity:
                            change = hypot(motion[0]-velocity[0], motion[1]-velocity[1])
                            score -= min(.62, .033 * max(0, change-2))
                if best is None or score > best[0]:
                    best = (score, point, motion, (point, back))
            if best:
                new.append(best)
        states = new

    path = []
    node = max(states, key=lambda s: s[0])[3]
    while node:
        point, node = node
        path.append(point)
    path.reverse()

    # Only bridge a short gap between converging, mutually consistent velocities.
    for i in range(2, len(path)-2):
        if path[i] or not path[i-1] or not path[i-2]:
            continue
        j = i+1 if path[i+1] else i+2
        if j+1 >= len(path) or not path[j] or not path[j+1]:
            continue
        a, b = path[i-1], path[j]
        v = [(b[k]-a[k])/(j-i+1) for k in (0,1)]
        if samples[j][0]-samples[i-1][0] > .075 or hypot(*v) > 34:
            continue
        if any(hypot(*(q[k]-p[k]-v[k] for k in (0,1))) > 4
               for p,q in ((path[i-2], a), (b, path[j+1]))):
            continue
        for k in range(i, j):
            path[k] = (a[0]+(k-i+1)*v[0], a[1]+(k-i+1)*v[1], 0.)

    points = []
    start = 0
    for i, point in enumerate(path + [None]):
        if point is not None:
            continue
        if i-start >= 4:
            run = path[start:i]
            if max(max(p[k] for p in run)-min(p[k] for p in run) for k in (0,1)) > 3:
                segment += 1
                for n, (x,y,c) in enumerate(run, start):
                    points.append([round(samples[n][0],6), round(x/512,6), round(y/288,6),
                                   round(c,3), segment])
        start = i+1
    return points

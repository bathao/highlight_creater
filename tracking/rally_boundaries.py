"""Refine accepted points using nearby ball flights and player movement.

These checks never seed a new point. Run them before classifying service turns.
"""
import numpy as np

if __package__:
    from .rally_signals import HZ, intervals, near_table, table_geometry
else:
    from rally_signals import HZ, intervals, near_table, table_geometry


def recover_return(cfg, inputs, obscured, finish, limit):
    """Recheck a trimmed ending without opening a point or moving the next cut."""
    A, B, xy, flying, cross, hit = inputs
    stop = min(finish + 9, limit)
    if stop <= finish + 3 or not flying[max(0, finish-2):finish+1].any():
        return finish

    # The receiving player's wrist can be clear while mutual readiness is zero.
    # Require a nearby impact and substantial ball travel around that swing.
    # Allow one missing ball sample, but reject slow rolls and distant tables.
    for k in range(finish + 3, stop):
        if (max(A[2,k], B[2,k]) < .60 or not obscured[finish:k+1].any()
                or not hit[k-1:min(k+2, limit)].any()):
            continue
        window = xy[max(finish+1, k-2):min(stop, k+3)]
        centre, span, depth = table_geometry(cfg)
        seen = np.flatnonzero(near_table(window, centre, span, depth))
        travel = np.linalg.norm(np.diff(window[seen], axis=0), axis=1) / span
        if not ((np.diff(seen) <= 2) & (travel > .15) & (travel < .88)).any():
            continue

        # Retain the stroke and follow-through. Multiple crossings in quick
        # succession can sustain more returns even with one player obscured.
        end = min(k + 4, limit)
        for j in range(k+1, limit):
            if j > end + 2:
                break
            if cross[j] and cross[max(k, j-2):min(limit, j+3)].sum() >= 2:
                end = max(end, min(j + 3, limit))
        return end
    return finish


def preserve_serve_prep(events, baseline, start):
    """Keep a slightly earlier lead-in only when the measured points overlap."""
    lower = start
    j = 0
    for event in events:
        while j < len(baseline) and baseline[j]['finish'] <= event['serve']:
            j += 1
        if j < len(baseline) and baseline[j]['serve'] < event['finish']:
            earlier = baseline[j]['start']
            if 0 < event['start'] - earlier <= 1.2:
                event['start'] = max(lower, earlier)
        lower = event['end']


def short_opening(first, finish, lower, near, moving, stance, xy, span):
    # Revisit a late seed only when a continuous run of ball motion leads
    # into it. A quiet gap separates the previous point or a ball hand-off.
    start = max(first - 5*HZ, lower)
    indices = np.flatnonzero(moving[start:finish]) + start
    gaps = np.flatnonzero(np.diff(indices) > 8)
    if gaps.size:
        indices = indices[gaps[-1]+1:]
    if len(indices) < 5:
        return first
    before = indices[indices < first]
    if (len(before) < 3 or before[0] > first-7 or before[-1] < first-5
            or near[before[0]:finish].sum() < 6):
        return first
    if stance[max(lower,before[0]-12):before[0]].sum() < 3:
        return first
    # Include steep serves that barely travel horizontally in this view.
    travel = np.ptp(xy[indices], axis=0)
    if np.linalg.norm(travel) < .22*span:
        return first
    return max(lower, int(before[0])-2)


def wide_return(first, finish, lateral, flying, hits):
    """Confirm a fast trip outside the table and a return from the same side."""
    # Three consecutive moving samples back at the table. A gap at the
    # turnaround itself is normal when the receiver runs out of view.
    if hits[2] - hits[0] != 2:
        return False
    incoming = lateral[hits[:3]]
    side = np.sign(incoming[0])
    back = -side * np.diff(incoming)
    if not (np.all(back > .02) and back.sum() >= .12):
        return False
    for k in range(max(first+2, finish-2, hits[0]-5), hits[0]):
        if not (flying[k-1] and flying[k]):
            continue
        out = side * lateral[k-2:k+1]
        if (abs(out[0]) < .49 and out[-1] > .55
                and np.all(np.diff(out) > .08) and out[-1]-out[0] > .30):
            return True
    return False


def rally_tail(first, finish, limit, inputs, moving, lateral, span):
    # Follow a last smash or lob when a player leaves the pose detector's
    # view. A rolling ball and isolated detections cannot sustain the cut.
    A, B, xy, flying, cross, _ = inputs
    stop = min(limit, finish+2*HZ)
    recent = slice(max(first,finish-4),finish)
    if stop-finish < 6:
        return finish
    window = slice(finish,min(stop,finish+10))
    swing = slice(finish+3,min(stop,finish+12))
    wrist = np.maximum(A[2,swing], B[2,swing])
    if (np.count_nonzero(A[0,window]*B[0,window] == 0) < 6
            or wrist.max() < .6 or (wrist > .5).sum() < 2):
        return finish
    hits = np.flatnonzero(moving[finish:stop]) + finish
    if len(hits) < 3 or hits[0] > finish+5:
        return finish
    # Stop after the first sustained rest, even if the ball rolls again.
    stationary = np.isfinite(xy[finish:stop,0]) & ~flying[finish:stop]
    for a, b in intervals(stationary):
        if b-a >= 4:
            hits = hits[hits < finish+a]
            break
    gaps = np.flatnonzero(np.diff(hits) > 7)
    if gaps.size:
        hits = hits[:gaps[0]+1]
    if len(hits) < 3 or hits[-1] < finish+5:
        return finish
    # A steep exchange may produce very few horizontal samples. Require
    # an actual reversal in that case, not just a player chasing the ball.
    if cross[first:finish].sum() < 5 or flying[recent].sum() < 2:
        if not wide_return(first, finish, lateral, flying, hits):
            return finish
    if np.count_nonzero(np.diff(hits) == 1) < 2:
        return finish
    if np.linalg.norm(np.ptp(xy[hits], axis=0)) < .22*span:
        return finish
    return min(limit, int(hits[-1])+3)


def refine_points(cfg, inputs, events):
    """Check accepted points against ball positions before reviewing serve turns."""
    A, B, xy, flying, cross, hit = inputs
    stance = np.maximum(A[1], B[1]) > .5
    centre, span, depth = table_geometry(cfg)
    near = near_table(xy, centre, span, depth)
    moving = near & flying
    lateral = (xy[:,0] - centre[0]) / span
    origin = cfg['start']

    def index(t):
        return max(0, min(len(xy), round((t-origin)*HZ)))

    result = []
    for i, original in enumerate(events):
        event = original.copy()
        a, b = index(event['serve']), index(event['finish'])
        clip = slice(index(event['start']),index(event['end']))
        lower = result[-1]['end'] if result else origin
        limit = index(events[i+1]['start'])-4 if i+1 < len(events) else len(xy)
        first = a
        if b-a <= 2*HZ and event['serve']-event['start'] < .8:
            first = short_opening(a, b, index(lower), near, moving, stance, xy, span)
            if first < a:
                event['start'] = max(lower, round(origin+first/HZ-1.3,3))
        elif round(event['finish']-event['serve'],3) < 2:
            # An intact lead-in may already contain the serve, with the
            # first return mistaken for contact. Recheck inside this clip.
            candidate = short_opening(a, b, clip.start, near, moving, stance, xy, span)
            # Skip isolated peaks in preparation. Anchor the measured serve
            # to motion confirmed by another sample within 0.3 s.
            early = np.flatnonzero(moving[candidate:a]) + candidate
            pairs = np.flatnonzero(np.diff(early) <= 3)
            if pairs.size:
                first = max(clip.start, int(early[pairs[0]])-2)
        if first < a:
            event['serve'] = max(event['start'], round(origin+first/HZ,3))
        # Reject a short gesture only with positive evidence of movement
        # away from the table. Missing ball data alone is inconclusive.
        elif (b-a <= 25 and near[clip].sum() < 2 and (flying[clip] & ~near[clip]).sum() >= 3
              and not moving[b:min(b+4,limit)].any()):
            continue
        last = rally_tail(first, b, limit, inputs, moving, lateral, span)
        if last > b:
            event['finish'] = round(min(cfg['end'],origin+last/HZ),3)
            event['end'] = min(cfg['end'],round(event['finish']+.30,3))
        if first != a or last != b:
            event['crossings'] = int(cross[first:last].sum())
            event['onsets'] = int(hit[first:last].sum())
        if round(event['finish']-event['serve'],3) < 2:
            event['confidence'] = 'review'
        result.append(event)
    return result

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
    if (len(before) < 3 or before[0] > first-7 or before[-1] < first-8
            or near[before[0]:finish].sum() < 6):
        return first
    if before[-1] < first-5:
        # A late crouch can seed just the aftermath of an exchange. Only
        # bridge the extra gap for repeated drives in both directions and
        # no new play in the seed itself.
        if len(before) < HZ or len(indices) != len(before):
            return first
        dx = np.diff(xy[before,0])/span
        steps = np.diff(before) == 1
        if min(np.sum(steps & (dx > .035)), np.sum(steps & (dx < -.035))) < 3:
            return first
    if stance[max(lower,before[0]-12):before[0]].sum() < 3:
        return first
    # Include steep serves that barely travel horizontally in this view.
    travel = np.ptp(xy[indices], axis=0)
    if np.linalg.norm(travel) < .22*span:
        return first
    return max(lower, int(before[0])-2)


def wide_exit(k, side, lateral, flying):
    """Three samples moving rapidly past one end of the table."""
    if not (flying[k-1] and flying[k]):
        return False
    out = side * lateral[k-2:k+1]
    return (abs(out[0]) < .49 and out[-1] > .55
            and np.all(np.diff(out) > .08) and out[-1]-out[0] > .30)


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
    return any(wide_exit(k, side, lateral, flying)
               for k in range(max(first+2, finish-2, hits[0]-5), hits[0]))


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


def lob_tail(first, finish, limit, inputs, moving, high, span):
    """Follow a lob across a tentative cut while both players keep exchanging."""
    A, B, xy, _, cross, _ = inputs
    # Both the rise and the descent must belong to the same flight over
    # this table. A high toss, a ball leaving the frame or a stray peak fails.
    if cross[first:finish].sum() < 5 or not high[finish-1:finish+1].any():
        return finish
    left = finish
    while left > first and high[left-1]:
        left -= 1
    right = finish
    while right < limit and high[right]:
        right += 1
    if (right-left < 3 or left <= first or right >= limit
            or not moving[left-1] or not moving[right]):
        return finish
    arc = xy[left-1:right+1]
    if min(arc[0,1], arc[-1,1]) - arc[:,1].min() < .15*span:
        return finish

    # Allow brief detection gaps near the apex. Each further stroke needs
    # recent ball movement and a visible opponent. Don't follow a roll or
    # extend the point just because one player is waving the racket.
    last_ball = stroke_start = right
    last_stroke = finish
    previous = None
    strokes = 0
    for i in range(right, limit):
        if i-last_ball > 5 or i-stroke_start > 15:
            break
        if moving[i] or high[i]:
            last_ball = i
        if i-last_ball > 2 or not (A[0,i] and B[0,i]):
            continue
        if max(A[2,i], B[2,i]) < .6:
            continue
        # Group peaks from the same swing. A single player's follow-through
        # cannot indefinitely reset the time allowed for the other return.
        side = B[2,i] > A[2,i]
        if side == previous:
            if i-stroke_start <= 3:
                last_stroke = i
        elif previous is None or i-stroke_start >= 3:
            previous = side
            strokes += 1
            stroke_start = i
            last_stroke = i
    return min(limit, last_stroke+4) if strokes >= 2 else finish


def players_at_ends(zones, span, inputs):
    """Return the left and right poses if the boxes separate the table ends."""
    if len(zones) != 2:
        return None
    x0, x1 = [(l+r)/2 for l, _, r, _ in zones]
    if abs(x0-x1) < .25*span:
        return None
    return inputs[:2] if x0 < x1 else inputs[1::-1]


def lost_lob_tail(first, finish, limit, inputs, moving, lateral, span, ends):
    """Confirm a lob whose apex and defending player went out of view."""
    _, _, xy, flying, cross, _ = inputs
    if ends is None or cross[first:finish].sum() < 5 or limit-finish < 8:
        return finish
    # Find the last outgoing drive. A lob can disappear completely above
    # the tracking area, then drop almost vertically at the opposite end.
    seen = np.flatnonzero(flying[finish-3:finish+1])
    if not seen.size:
        return finish
    k = finish-3 + int(seen[-1])
    side = -np.sign(lateral[k])
    if k < first+2 or not wide_exit(k, -side, lateral, flying):
        return finish
    waiting, defender = ends if side < 0 else ends[::-1]
    # Readiness buys time to look for evidence, never extra footage by itself.
    for bounce in range(k+6, min(k+2*HZ+1, limit-3)):
        if not moving[bounce] or side*lateral[bounce] < .1:
            continue
        arc = slice(bounce-2, bounce+3)
        y = xy[arc,1]
        if not (np.ptp(lateral[arc]) < .18 and y[2]-y[0] > .30*span
                and y[2]-y[4] > .15*span and y[0] < y[1] < y[2] > y[3] > y[4]):
            continue
        gap = slice(k+1, bounce-2)
        if (moving[gap].any() or defender[0,gap].mean() > .5
                or waiting[0,gap].mean() < .8 or (waiting[1,gap] > .35).mean() < .75):
            continue
        # Require a swing with a continuous drive back towards the net.
        # Stop at the reversal even if the ball keeps bouncing on this side.
        for j in range(bounce+2, min(bounce+HZ+1, limit-2)):
            if not waiting[0,bounce:j+1].all() or not np.all(side*lateral[bounce:j] > 0):
                break
            if not (moving[j:j+3].all() and waiting[2,j-1:j+2].max() >= .6):
                continue
            back = side * lateral[j:j+3]
            if back[0] < .1 or not np.all(np.diff(back) < -.035) or back[0]-back[2] < .15:
                continue
            last = j+2
            while (last+1 < limit and moving[last+1]
                   and side*(lateral[last+1]-lateral[last]) < -.02):
                last += 1
            return min(limit, last+3)
    return finish


def fast_drive_tail(first, finish, limit, inputs, balls, centre, span, moving, ends):
    """Follow a fast drive to an obscured player using competing ball peaks."""
    _, _, xy, _, cross, _ = inputs
    if balls is None or ends is None or cross[first:finish].sum() < 5:
        return finish
    # A near-centre distractor can win the per-frame score just as the
    # true ball leaves the table. Require two further steps in the same
    # direction, then a sharp upward deflection at the missing player's end.
    for j in range(finish+1, min(finish+6, limit-3)):
        if not moving[j] or not np.isfinite(xy[j-1,0]):
            continue
        x0, x1 = (xy[j-1:j+1,0]-centre[0])/span
        side = np.sign(x1)
        if not (x0*x1 < 0 and .2 < abs(x1-x0) < .55):
            continue
        window = slice(j-1, j+3)
        defender, striker = ends if side < 0 else ends[::-1]
        if defender[0,window].any() or striker[2,window].max() < .6:
            continue
        x, y = x1, xy[j,1]
        for frame in balls[j+1:j+3]:
            choices = [(score, (u-centre[0])/span, v) for u,v,score in frame
                       if score >= .4 and .18 < side*((u-centre[0])/span-x) < .7
                       and abs(v-y) < .28*span]
            if not choices:
                break
            _, x, y = max(choices)
        else:
            if side*x > .65 and any(score >= .4 and abs((u-centre[0])/span-x) < .2
                                    and .15*span < y-v < .65*span for u,v,score in balls[j+3]):
                return min(limit, j+3+HZ//2)
    return finish


def refine_points(cfg, inputs, events, balls=None):
    """Check accepted points against ball positions before reviewing serve turns."""
    A, B, xy, flying, cross, hit = inputs
    stance = np.maximum(A[1], B[1]) > .5
    centre, span, depth = table_geometry(cfg)
    near = near_table(xy, centre, span, depth)
    moving = near & flying
    lateral = (xy[:,0] - centre[0]) / span
    high = flying & ~near & (np.abs(lateral) < .49) & (xy[:,1] < centre[1])
    ends = players_at_ends(cfg.get('players') or [], span, inputs)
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
        if last == b and b > first:
            last = lob_tail(first, b, limit, inputs, moving, high, span)
        if last == b:
            last = lost_lob_tail(first, b, limit, inputs, moving, lateral, span, ends)
        if last == b:
            last = fast_drive_tail(first, b, limit, inputs, balls, centre, span, moving, ends)
        if first < a and last == b and not moving[a-5:b].any():
            # Isolated detections outside the table after a late seed
            # should not inflate the recovered point's playing time.
            last = a
        if last != b:
            event['finish'] = round(min(cfg['end'],origin+last/HZ),3)
            event['end'] = min(cfg['end'],round(event['finish']+.30,3))
        if first != a or last != b:
            event['crossings'] = int(cross[first:last].sum())
            event['onsets'] = int(hit[first:last].sum())
        if round(event['finish']-event['serve'],3) < 2:
            event['confidence'] = 'review'
        result.append(event)
    return result

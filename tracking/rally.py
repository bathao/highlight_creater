"""Segment a fixed-camera singles match from player poses, ball samples and audio.

All feature arrays use 100 ms bins relative to match_start. Output times refer
to the original source, including when a match starts partway through a file.
"""
import json
from pathlib import Path

import numpy as np

if __package__:
    from . import rally_players
else:  # rally_worker.py is run as a standalone script
    import rally_players

HZ = 10


def smooth(x, radius):
    padded = np.pad(x.astype(float), (radius,radius), mode='edge')
    return np.convolve(padded, np.ones(2*radius+1)/(2*radius+1), mode='valid')


def intervals(mask, bridge=0):
    """Return half-open spans. A chunk boundary is never a forced cut."""
    where = np.flatnonzero(mask)
    if not len(where):
        return []
    return [(int(g[0]),int(g[-1]+1)) for g in np.split(where,np.flatnonzero(np.diff(where)>bridge+1)+1)]


def read_data(cfg, cache):
    poses, balls, sound = [], [], []
    for i in range(int(np.ceil((cfg['end']-cfg['start'])/60))):
        n = round(min(60, cfg['end']-cfg['start']-60*i)*HZ)
        def load(name):
            return json.loads((Path(cache)/f'{name}-{i:04d}.json').read_text(encoding='utf8'))
        people, signals = load('pose'), load('signal')
        poses.extend((people + [[]]*n)[:n])
        balls.extend((signals['ball'] + [[]]*n)[:n])
        audio = np.asarray(signals['audio'] + [0.]*(10*n))[:10*n].reshape(n,10)
        sound.extend(audio.max(axis=1))
    return poses, balls, np.array(sound)


def players(cfg, detections, colors=None, play=None):
    # The first two corners describe one long edge. Associate by table end,
    # not by identity, so swapping ends between games requires no reset.
    a,b,c,d = np.array(cfg['corners'])
    mid = np.array([(a+d)/2, (b+c)/2])
    width = max(np.ptp([a[0],b[0],c[0],d[0]]), .08)
    zones = cfg.get('players') or []
    adaptive = rally_players.enabled(cfg)
    if adaptive:
        seated = rally_players.seated_people(detections)
        if colors is None:
            colors = [[] for _ in detections]
        initial = rally_players.initial_shirts(cfg, detections, colors, seated)
        shirts = rally_players.Shirts(initial)
    anchor = mid.copy()
    anchor[:,0] += (mid[:,0]-mid[:,0].mean())*.68
    for k,(l,t,r,v) in enumerate(zones):
        anchor[k] = [(l+r)/2, t+.55*(v-t)]
    last = anchor.copy()
    selected = np.zeros((len(detections),2,44))
    for i,people in enumerate(detections):
        choices = []
        if adaptive:
            samples = [None if c is None else np.asarray(c, dtype=float) for c in colors[i]]
            if len(samples) != len(people):
                samples = [None] * len(people)
            trusted = [None, None]
        for j,row in enumerate(people):
            l,t,r,v,conf = row[:5]
            if v-t < .08 or conf < .3 or (adaptive and seated[i][j]):
                continue
            pos = np.array([(l+r)/2,t+.55*(v-t)])
            for k in (0,1):
                delta = (pos-anchor[k]) / [width, max(width,.2)]
                cost = np.linalg.norm(delta)+.4*np.linalg.norm((pos-last[k])/width)
                if abs(delta[0])>1.24 or abs(delta[1])>1.15:
                    continue
                if zones:
                    x,y,u,w = zones[k]
                    if not (x <= pos[0] <= u and y <= pos[1] <= w):
                        cost += .5
                cost -= .22*conf
                if cost > 1.22:
                    continue
                # Color breaks ties between plausible candidates. It cannot
                # select someone outside the spatial gate or veto a shirt change.
                rank = cost
                if adaptive:
                    height = w-y
                    rank += .35*abs(v-w)/height + .20*abs(v-t-height)/height
                    rank -= shirts.preference(k, samples[j])
                choices.append((rank,j,k,pos))
        used = set()
        for _,j,k,pos in sorted(choices,key=lambda z:z[0]):
            if j in used or selected[i,k,4]:
                continue
            used.add(j)
            selected[i,k]=people[j]
            if (adaptive and i and samples[j] is not None
                    and sum(side == k for _,_,side,_ in choices) == 1
                    and rally_players.moving_player(selected[i,k], selected[i-1,k], zones[k])):
                trusted[k] = samples[j]
            last[k]=pos
        # Do not learn bystanders during breaks or while the other end is empty.
        if adaptive and (play is None or play[i]) and min(selected[i,:,4]) > .4:
            shirts.update(trusted)
        for k in (0,1):
            if not selected[i,k,4]:
                last[k] = .75*last[k]+.25*anchor[k]
    return selected


def body(row, height_ref=None):
    l,t,r,b,conf = row[:,:5].T
    h = b-t
    valid = conf>.4
    if not valid.any():
        return np.zeros((4,len(row)))
    normal = np.percentile(h[valid],80)
    height = np.maximum(h,.05)
    # Infer a standing reference for each end separately. Position relative
    # to the table differs considerably between near and far players.
    standing = valid & (h > normal*.80)
    base = np.percentile(t[standing],25)
    # Adapt only the lower visibility gate. Re-scaling wrist motion and
    # stance at every switch can turn a real serve into a quiet interval.
    reference = normal if height_ref is None else np.where(height_ref > 0, height_ref, normal)
    visible = valid & (h>reference*.49) & (h<normal*1.45)
    joints = row[:,5:].reshape(len(row),13,3)
    shoulders = joints[:,1:3,:2].mean(axis=1)
    hips = joints[:,7:9,:2].mean(axis=1)
    lean = np.abs(shoulders[:,0]-hips[:,0])/height
    aspect = (r-l)/height
    wide = np.clip((aspect-np.median(aspect[standing]))/.15,0,1)
    low = np.clip(((t-base)/normal-.035)/.16,0,1)
    bent = np.clip((lean-.035)/.10,0,1)
    ready = visible*(.60*low+.24*wide+.16*bent)
    wrists = joints[:,5:7,:]
    offset = wrists[:,:,:2]-shoulders[:,None,:]
    changes = np.linalg.norm(np.diff(offset,axis=0),axis=-1)
    moved = np.where(np.minimum(wrists[:-1,:,2], wrists[1:,:,2])>.4,changes,0)
    swing = np.r_[0,np.clip(moved.max(axis=1)/normal*6,0,1)]
    return np.array([visible,ready,swing*visible,wide*visible])


def table_geometry(cfg):
    a,b,c,d = np.array(cfg['corners'])
    centre = (a+b+c+d)/4
    span = max(.08,np.ptp([a[0],b[0],c[0],d[0]]))
    depth = max(.02,np.ptp([a[1],b[1],c[1],d[1]]))
    return centre, span, depth


def near_table(xy, centre, span, depth):
    return (np.abs(xy[:,0]-centre[0])<span*.49)&(np.abs(xy[:,1]-centre[1])<.58*depth+.055)


def recover_serve(first, exchanges, exchange, obscured_ready, lower):
    """A hidden server can make a later crouch look like the start of the point."""
    for start, stop in exchanges:
        if start >= first:
            break
        # Only rewind inside the same exchange, never over a previous cut.
        if start < lower + 8 or stop + 2 < first or first - start < 9:
            continue
        lead = exchange[start:first]
        if lead.sum() >= 5 and lead.mean() > .4 and obscured_ready[max(lower, start-15):start].sum() >= 3:
            return start - 8
    return first


def serve_flights(left, right, lateral, flying, cross):
    """Yield runs of at least four ball positions, preferring continuous tracks."""
    dx = np.diff(lateral[left:right])
    flights = []
    for step in (dx, -dx):
        moving = (step > .035) & (step < .45) & flying[left+1:right]
        for a, b in intervals(moving):
            # Each step belongs to its destination sample.
            if b - a >= 3:
                flights.append((a + left + 1, b + left + 1))
    yield from sorted(flights)

    # A single lost sample is tolerable only between two real steps at
    # the table. Check direction and per-bin travel across the gap too.
    for gap in range(left + 2, right - 2):
        if not np.isnan(lateral[gap]) or not (cross[gap-1] and cross[gap+2]):
            continue
        x = lateral[[gap-2, gap-1, gap+1, gap+2]]
        speed = np.diff(x) / [1, 2, 1] * np.sign(x[-1] - x[0])
        if ((speed > .035) & (speed < .45)).all():
            yield gap - 1, gap + 3


def serve_lead_in(first, finish, lower, lateral, flying, cross, waiting):
    """Find an earlier editing handle for a confirmed point, in 100 ms bins.

    A crouching server can disappear until the first return. Look for a
    directional flight near the table after a stationary receiver. Lateral
    positions are relative to the table centre, in units of its image width.
    """
    left = max(lower, first - 45)
    right = min(finish, first + 12)
    for a, b in serve_flights(left, right, lateral, flying, cross):
        if a < first - 26 or a > first + 4:
            continue
        if cross[a:b].sum() < 2 or abs(lateral[b-1] - lateral[a-1]) < .22:
            continue
        if not (np.abs(lateral[a:b]) < .23).any():
            continue
        # Discard a pass followed by a break before the actual point.
        if any(y - x > 6 for x, y in intervals(~cross[b:first+1])):
            continue
        start = max(left, a - 23)
        for u, v in reversed(intervals(waiting[start:a], bridge=2)):
            u, v = start + u, start + v
            if v < a - 13:
                break
            if waiting[u:v].sum() < 4:
                continue
            # A stance still held at the estimated serve is already covered.
            if v >= first:
                break
            # Keep the toss and at least part of the preceding stance when
            # available, without including the whole pre-serve routine.
            return max(u, min(a - 13, v - 6))
    return first


def evidence(cfg, cache):
    return observations(cfg, cache)[0]


def observations(cfg, cache):
    """Build segmentation features and retain all ball peaks and selected poses for serve review."""
    poses, balls, sound = read_data(cfg,cache)
    centre, span, depth = table_geometry(cfg)
    xy = np.full((len(balls),2),np.nan)
    for i,hits in enumerate(balls):
        possible = [(x,y,c) for x,y,c in hits if c>=.25 and
                    abs(x-centre[0])<span*1.18 and
                    centre[1]-max(.20,span*.9)<y<centre[1]+.5*depth+.05]
        if possible:
            xy[i] = max(possible,key=lambda p:p[2]-.45*abs(p[0]-centre[0]))[:2]
    delta = np.diff(xy,axis=0,prepend=np.nan)
    dist = np.linalg.norm(delta,axis=1)/span
    flying = (dist>.047)&(dist<.88)
    near = near_table(xy, centre, span, depth)
    cross = flying & near & (np.abs(delta[:,0])>span*.035)
    hit = (sound>1.8).astype(float)
    colors, play = None, None
    if rally_players.enabled(cfg):
        colors = rally_players.read_shirts(cfg, cache)
        play = smooth(cross, 5) > .15
    picked = players(cfg, poses, colors, play)
    refs = rally_players.height_references(picked, play, HZ) if play is not None else None
    body_a, body_b = [body(picked[:,k], None if refs is None else refs[:,k]) for k in (0,1)]
    return (body_a,body_b,xy,flying,cross,hit), balls, picked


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


def segment(cfg, inputs, people=None):
    events = _segment(cfg, inputs)
    if events and people is not None and rally_players.enabled(cfg):
        # Restoring a crouch can move the detected release to a later stroke.
        # Reuse the same poses and ball data to protect the original toss.
        baseline = (body(people[:,0]), body(people[:,1]), *inputs[2:])
        if any(not np.array_equal(inputs[k][0], baseline[k][0]) for k in (0,1)):
            preserve_serve_prep(events, _segment(cfg, baseline), cfg['start'])
        events = refine_points(cfg, inputs, events)
    return events


def _segment(cfg, inputs):
    """Confirm a serve with later evidence. Never count editing handles as play."""
    A,B,xy,flying,cross,hit = inputs
    va,ra,sa,wa = A
    vb,rb,sb,wb = B
    n = len(va)
    if n<5:
        return []
    mutual = np.sqrt(ra*rb)
    ready = smooth(mutual,2)
    motion = smooth((sa+sb)*.5,2)
    both = smooth(va*vb,2)
    exchange = cross & (smooth(flying,2)>=.38) & (both>.38)
    # Suppress rolling balls and passes between points. Neither sound nor
    # player movement by itself can start a new rally.
    active = (ready>.135) | (motion>.26)
    activity = ((smooth(exchange,3)>.22) & active) | (
        (motion>.26) & (ready>.17) & ((smooth(hit,4)>.10) | (smooth(flying,4)>.20)))
    pause_evidence = ~exchange
    experimental = cfg.get('segmentation') == 'experimental'
    adaptive = rally_players.enabled(cfg)
    if experimental:
        # Missing poses alone cannot establish a pause before a new serve.
        # Only bridge an existing rally if the ball keeps moving and normal
        # activity resumes within 1.5 s. Never use a bridge to start a rally.
        obscured = (va * vb == 0)
        if adaptive:
            obscured_ready = obscured & (np.maximum(ra, rb) > .5)
            exchanges = intervals(exchange, 4)
            centre, span, _ = table_geometry(cfg)
            lateral = (xy[:,0] - centre[0]) / span
            waiting = (np.maximum(ra, rb) > .4) & (motion < .23) & (smooth(cross, 2) < .25)
        pause_evidence = pause_evidence & ~obscured
        resumes = np.zeros(n, dtype=bool)
        for left, _ in intervals(activity):
            resumes[max(0, left - 15):left] = True
        activity = activity | (obscured & flying & (smooth(flying, 3) > .5) & resumes)
    seeds = []
    for a,b in intervals(ready>.41,2):
        if b-a<4 or ready[a:b].max()<.49:
            continue
        # Use the release of the initial crouch rather than the end of a
        # long exchange where both players stay low for several seconds.
        peak = a+int(np.argmax(ready[a:min(b,a+12)]))
        release = next((j for j in range(peak,b) if ready[j] < ready[peak]*.72),b)
        check = slice(max(a,release-3),min(n,release+15))
        moving = int(flying[check].sum())
        strikes = int(hit[check].sum())
        if not (moving>=4 or (motion[check].max()>.25 and strikes>=2)):
            continue
        if not (exchange[check].sum()>=2 or (ready[peak]>.58 and motion[check].max()>.22)):
            continue
        if motion[check].max()<.17 and exchange[check].sum()<4:
            continue
        seeds.append((max(a,release-2),release,'serve'))
    # Catch servers obscured by the near player. Don't promote a pass
    # immediately preceding a detected serve or a toss to a new rally.
    for a,b in intervals(exchange,5):
        if (exchange[a:b].sum()>=4 and ready[max(0,a-14):a+2].max()>.29
                and motion[max(0,a-8):b].max()>.2
                and not any(a-15<=s<=b+14 for _,s,_ in seeds)):
            seeds.append((max(0,a-8),a,'flight'))
    spans = []
    for first,onset,reason in sorted(seeds,key=lambda p:p[1]):
        if spans and onset<=spans[-1][1]+14:
            # A clearly new ready stance after both players relaxed is a
            # separate serve, even if a return pass looks like a stroke.
            prev = spans[-1]
            gap = ready[prev[0]+8:first-3]
            if (reason!='serve' or first-prev[0]<28 or len(gap)<6 or min(smooth(gap,2))>.10
                    or not any(y-x>=5 for x,y in intervals((gap<.15) &
                        pause_evidence[prev[0]+8:first-3]))):
                # If the previous active run ended too early, retain the
                # follow-up stroke as part of that rally.
                if onset>prev[1] and exchange[prev[1]-2:onset+4].any():
                    first = prev[0]
                else:
                    continue
            quiet = np.flatnonzero(gap<.10)
            if first!=prev[0]:
                if len(quiet)<4:
                    continue
                prev[1]=min(prev[1],prev[0]+8+int(quiet[-1])+1)
        end = min(n,onset+11)
        for k in range(onset,n):
            if k-end>10:
                break
            if activity[k] or (k<=onset+25 and (exchange[k] or (motion[k]>.19 and ready[k]>.15))):
                end=k+1
        if spans and first<spans[-1][1]:
            spans[-1][1]=max(end,spans[-1][1])
        else:
            spans.append([first,end,reason])

    output=[]
    for i,(a,b,reason) in enumerate(spans):
        if adaptive and reason == 'serve':
            lower_bin = (int(np.ceil((output[-1]['end'] + .45 - cfg['start'])*HZ))
                         if output else 0)
            earlier = recover_serve(a, exchanges, exchange, obscured_ready, lower_bin)
            if earlier < a:
                a, reason = earlier, 'flight'
        # Look back from the quiet interval for the final flight. Include
        # a brief follow-through, not the full look-ahead used to confirm it.
        detected = np.flatnonzero(flying[a:b])
        if len(detected):
            b = min(b,a+int(detected[-1])+3)
        if experimental:
            # Reserve the next serve's lead-in (.45 s) and this point's tail (.30 s).
            limit = spans[i+1][0] - 8 if i+1 < len(spans) else n
            b = recover_return(cfg, inputs, obscured, b, limit)
        serve = round(cfg['start']+a/HZ,3)
        finish = round(min(cfg['end'],cfg['start']+b/HZ),3)
        lower = output[-1]['end'] if output else cfg['start']
        start = max(lower,round(serve-.45,3))
        end = min(cfg['end'],round(finish+.30,3))
        if end-start<.5 or serve<lower:
            continue
        if adaptive:
            # Apply only to accepted clips. Preparation time must not affect
            # point detection, the measured duration or highlight selection.
            earliest = int(np.ceil((lower - cfg['start']) * HZ))
            lead = serve_lead_in(a, b, earliest, lateral, flying, cross, waiting)
            start = max(lower, min(start, round(cfg['start'] + lead/HZ, 3)))
        output.append(dict(start=start,end=end,serve=serve,finish=finish,reason=reason,
                           confidence='high' if reason=='serve' and cross[a:b].sum()>=3 else 'review',
                           crossings=int(cross[a:b].sum()), onsets=int(hit[a:b].sum())))
    return output

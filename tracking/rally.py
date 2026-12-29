"""Segment a fixed-camera singles match from player poses, ball samples and audio.

All feature arrays use 100 ms bins relative to match_start. Output times refer
to the original source, including when a match starts partway through a file.
"""
import json
from pathlib import Path

import numpy as np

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


def players(cfg, detections):
    # The first two corners describe one long edge. Associate by table end,
    # not by identity, so swapping ends between games requires no reset.
    a,b,c,d = np.array(cfg['corners'])
    mid = np.array([(a+d)/2, (b+c)/2])
    width = max(np.ptp([a[0],b[0],c[0],d[0]]), .08)
    zones = cfg.get('players') or []
    anchor = mid.copy()
    anchor[:,0] += (mid[:,0]-mid[:,0].mean())*.68
    for k,(l,t,r,v) in enumerate(zones):
        anchor[k] = [(l+r)/2, t+.55*(v-t)]
    last = anchor.copy()
    selected = np.zeros((len(detections),2,44))
    for i,people in enumerate(detections):
        choices = []
        for j,row in enumerate(people):
            l,t,r,v,conf = row[:5]
            if v-t < .08 or conf < .3:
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
                choices.append((cost-.22*conf,j,k,pos))
        used = set()
        for cost,j,k,pos in sorted(choices,key=lambda z:z[0]):
            if cost>1.22 or j in used or selected[i,k,4]:
                continue
            used.add(j)
            selected[i,k]=people[j]
            last[k]=pos
        for k in (0,1):
            if not selected[i,k,4]:
                last[k] = .75*last[k]+.25*anchor[k]
    return selected


def body(row):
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
    visible = valid & (h>normal*.49) & (h<normal*1.45)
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


def evidence(cfg, cache):
    poses, balls, sound = read_data(cfg,cache)
    picked = players(cfg,poses)
    body_a, body_b = [body(picked[:,k]) for k in (0,1)]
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
    return body_a,body_b,xy,flying,cross,hit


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


def segment(cfg, inputs):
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
    if experimental:
        # Missing poses alone cannot establish a pause before a new serve.
        # Only bridge an existing rally if the ball keeps moving and normal
        # activity resumes within 1.5 s. Never use a bridge to start a rally.
        obscured = (va * vb == 0)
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
        output.append(dict(start=start,end=end,serve=serve,finish=finish,reason=reason,
                           confidence='high' if reason=='serve' and cross[a:b].sum()>=3 else 'review',
                           crossings=int(cross[a:b].sum()), onsets=int(hit[a:b].sum())))
    return output

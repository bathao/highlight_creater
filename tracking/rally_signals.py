"""Load cached 10 Hz samples, associate the two players and derive motion signals."""
import json
from pathlib import Path

import numpy as np

if __package__:
    from . import rally_players
    from .rally_timing import HZ, blocks
else:  # rally_worker.py is run as a standalone script
    import rally_players
    from rally_timing import HZ, blocks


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
    for i, _, seconds in blocks(cfg):
        n = round(seconds * HZ)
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

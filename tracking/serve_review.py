"""Serve classification for Experimental Auto Rally and offline diagnostics.

Run python -m tracking.serve_review <saved rally report.json> from the repo.
The input can also be a worker cache directory containing input.json and
events.json. All positions and sides are image-relative, not player identities.
"""
import argparse
import csv
from dataclasses import dataclass
import json
from pathlib import Path
import time
from typing import NamedTuple

import numpy as np

if __package__:
    from . import rally
else:  # Loaded by the standalone rally worker.
    import rally

HZ = rally.HZ


class Sample(NamedTuple):
    frame: int
    x: float
    y: float


@dataclass
class Flight:
    side: str
    points: list[Sample]

    @property
    def first(self):
        return self.points[0].frame

    @property
    def last(self):
        return self.points[-1].frame


def samples_by_frame(cfg, balls):
    """Keep competing peaks. The strongest peak may be from another table."""
    center, width, depth = rally.table_geometry(cfg)
    return [[Sample(i, (x-center[0])/width, (y-center[1])/depth)
             for x, y, score in peaks if score >= .23 and abs(x-center[0]) <= .75*width]
            for i, peaks in enumerate(balls)]


def directional_paths(nodes, sign, max_vertical, min_speed=.032):
    """Extend a consistent path to each detection, tolerating a lost bin."""
    paths = []
    for i, point in enumerate(nodes):
        best = [point]
        for m in range(i-1, -1, -1):
            prev = nodes[m]
            dt = point.frame - prev.frame
            if dt > 2:
                break
            if not dt or abs(point.y-prev.y) > max_vertical*dt:
                continue
            speed = (point.x-prev.x)/dt
            if not min_speed < sign*speed < .335:
                continue
            chain = paths[m]
            if len(chain) > 1:
                before = chain[-2]
                prior = (prev.x-before.x)/(prev.frame-before.frame)
                if not .34 < speed/prior < 2.9:
                    continue
            if len(chain)+1 > len(best):
                best = chain + [point]
        paths.append(best)
    return paths


def flights(samples, lo, hi, allow_lob=False):
    # A high lob back to the server is plausible only after a serve. Including
    # high tosses in the first search can reverse the estimated server.
    ceiling = -1.9 if allow_lob else -.95
    nodes = [p for frame in samples[lo:hi] for p in frame if ceiling <= p.y <= .5]
    candidates = []
    for sign, side in ((1, 'left'), (-1, 'right')):
        for path in directional_paths(nodes, sign, .65 if allow_lob else .56):
            a, b = path[0], path[-1]
            if len(path) < 3 or b.frame-a.frame > len(path)+1:
                continue
            if sign*a.x > .06 or sign*b.x < -.14 or abs(b.x-a.x) < .14:
                continue
            if any(abs(p.x) < .23 and -.84 <= p.y <= .34 for p in path):
                candidates.append(Flight(side, path))
    result = []
    for leg in sorted(candidates, key=lambda f: (f.first, -len(f.points), f.last)):
        if not result or leg.first >= result[-1].last:
            result.append(leg)
    return result


def opening(samples, lo, hi):
    # Use the clip boundary including preparation, never the old serve estimate.
    runs = flights(samples, lo, min(hi, lo+36))
    if not runs or runs[0].first > lo+23:
        return []
    first = runs[0]
    return [first] + flights(samples, first.last, hi, allow_lob=True)


def slow_serve_hint(samples, lo, hi):
    """Foreshortened flight after a high ball. Never vote on a replay with it."""
    nodes = [p for frame in samples[lo:min(hi, lo+30)] for p in frame if -.95 <= p.y <= .5]
    hints = set()
    for sign, side in ((1, 'left'), (-1, 'right')):
        for path in directional_paths(nodes, sign, .56, min_speed=.012):
            a, b = path[0], path[-1]
            if len(path) < 4 or b.frame-a.frame != len(path)-1 or a.frame > lo+23:
                continue
            if abs(b.x-a.x) < .075 or abs(b.x) > .12 or b.y-a.y < .18:
                continue
            before = samples[max(lo, a.frame-5):a.frame]
            if any(p.y < -.95 and 0 < sign*(a.x-p.x) < .3 and sign*p.x < -.1
                   for frame in before for p in frame):
                hints.add(side)
    return hints.pop() if len(hints) == 1 else ''


def wrist_distance(leg, people, side, geometry):
    """Only the end of the flight counts. A ball can pass a wrist on its way out."""
    center, width, depth = geometry
    t, x, y = leg.points[-1]
    wrists = people[t:t+4, side, 5:].reshape(-1, 13, 3)[:, 5:7]
    good = wrists[wrists[:,:,2] > .4, :2]
    if not len(good):
        return None
    ball = center + [x*width, y*depth]
    # Normalize vertical separation for a widescreen camera view.
    return np.linalg.norm((good-ball)/[width, width*16/9], axis=1).min()


def raised_hand(people, lo, hi):
    """Require a sustained gesture above the shoulder line after the action."""
    if hi <= lo:
        return False
    joints = people[lo:hi,5:].reshape(-1, 13, 3)
    shoulders, wrists = joints[:,1:3], joints[:,5:7]
    height = people[lo:hi,3] - people[lo:hi,1]
    above = wrists[:,:,1] < (shoulders[:,:,1].mean(axis=1) - .04*height)[:,None]
    visible = (shoulders[:,:,2].min(axis=1) > .35) & (people[lo:hi,4] > .4)
    signal = visible & (above & (wrists[:,:,2] > .35)).any(axis=1)
    return any(signal[a:b].sum() >= 3 for a, b in rally.intervals(signal, 1))


def continues(samples, leg, limit):
    # Even a short third shot can be too high to pass the regular flight filter.
    # A lone peak from an adjacent court must not veto an otherwise clear stop.
    last = leg.points[-1]
    after = samples[last.frame+1:min(limit, last.frame+7)]
    # The ball may also travel past the server before being collected.
    return sum(any(abs(p.x-last.x) > .18 and -1.3 < p.y < .48 for p in frame)
               for frame in after) >= 2


class Turn(NamedTuple):
    position: int
    count: int
    change_after: bool


def adjacent(cuts, i):
    return (0 <= i < len(cuts)-1 and
            0 <= cuts[i+1]['start'] - cuts[i]['end'] <= 18)


def service_turns(cuts, sides):
    """Count observed attempts in both directions without bridging unknowns or breaks."""
    start = 0
    while start < len(sides):
        side = sides[start]
        if not side:
            yield Turn(0, 0, False)
            start += 1
            continue
        stop = start + 1
        while adjacent(cuts, stop-1) and sides[stop] == side:
            stop += 1
        changed = adjacent(cuts, stop-1) and sides[stop] is not None
        for i in range(start, stop):
            yield Turn(i-start+1, stop-start, changed)
        start = stop


def short_ball(samples, leg, limit, triple):
    """Separate a short bounce near the centre from a stall or a failed return."""
    end = leg.points[-1]
    tail = samples[leg.last+1:min(limit, leg.last+7)]
    central = [[p for p in frame if abs(p.x) < .24 and -.8 < p.y < .4]
               for frame in tail]
    if sum(bool(frame) for frame in central) < 3:
        return 'none'
    # A short serve can tip over and bounce without a return to the server.
    # Require a rise and fall near the end of the serve, not just a third attempt.
    if triple and abs(end.x) < .12:
        low = end.y
        peak = None
        for frame in central:
            nearby = [p for p in frame if abs(p.x-end.x) < .1]
            if nearby:
                y = min(nearby, key=lambda p: abs(p.x-end.x)).y
                # Image y increases downwards. Horizontal tracking can stop
                # one sample before the bottom of the bounce.
                low = max(low, y)
                if low-y > .10:
                    peak = y if peak is None else min(peak, y)
                if peak is not None and y-peak > .10:
                    return 'possible_let'
    return 'short_near_net'


def order_players(people):
    """The two Players boxes can be drawn in either order."""
    both = people[(people[:,:,4] > .4).all(axis=1)]
    if len(both) < HZ:
        # A single unassigned wrist is insufficient evidence of a catch.
        return np.zeros_like(people), ('unknown', 'unknown')
    centers = np.median((both[:,:,0]+both[:,:,2])*.5, axis=0)
    order = np.argsort(centers)
    feet = np.median(both[:,:,3], axis=0)[order]
    heights = np.median(both[:,:,3]-both[:,:,1], axis=0)[order]
    ends = ('unknown', 'unknown')
    if feet[0]-feet[1] > .05 and heights[0] > 1.15*heights[1]:
        ends = ('near', 'far')
    elif feet[1]-feet[0] > .05 and heights[1] > 1.15*heights[0]:
        ends = ('far', 'near')
    return people[:, order], ends


def is_handoff(cut, legs, following, samples, people, bodies, geometry):
    """A player passes the ball, then settles into receive for the other player's serve."""
    if len(legs) != 1 or len(following) < 2 or cut['end'] - cut['start'] > 4:
        return False
    leg, serve = legs[0], following[0]
    a, b = leg.first, leg.last
    delay = serve.first-b
    if (serve.side == leg.side or following[1].side == serve.side
            or not HZ <= delay <= 10*HZ):
        return False
    # Require one sustained flight from well outside the centre to the
    # opposite half. Reject a visible toss on the sender's side.
    sender = int(leg.side == 'right')
    sign = 1 if sender == 0 else -1
    if (len(leg.points) < 6 or b-a < 6 or sign*leg.points[0].x > -.25
            or sign*leg.points[-1].x < 0):
        return False
    if any(p.y < -.95 and sign*p.x < -.1
           for frame in samples[max(0,a-HZ):a] for p in frame):
        return False

    passer, receiver = bodies[sender], bodies[1-sender]
    # Observe both players. Missing pose data must not count as standing
    # upright or as a lack of receiver movement.
    if not passer[0,a:a+6].all() or receiver[2,a:b-2].max() > .5:
        return False
    ready = passer[1,max(b, serve.first-6*HZ):serve.first-4] > .55
    if not any(end-start >= 6 for start, end in rally.intervals(ready)):
        return False

    # Confirm a collection at the far end, or the passer walking back
    # towards the table. These cues are normalized to the camera view.
    distance = wrist_distance(leg, people[:serve.first], 1-sender, geometry)
    if delay > 6*HZ:
        # After a long pause, require a slow pass caught by a player
        # walking away from the table. Check the actual boxes as a bent
        # player can briefly fall below body()'s standing-height gate.
        if (cut.get('reason') != 'flight' or b-a < 8 or distance is None
                or distance >= .10 or passer[1,a:a+6].mean() > .5):
            return False
        boxes = people[a:b+4,1-sender]
        if not (boxes[:,4] > .4).all():
            return False
        x = boxes[:,[0,2]].mean(axis=1)
        return sign*(x[-3:].mean()-x[:3].mean()) > .13*geometry[1]
    if passer[1,a:a+6].mean() > .3 or not receiver[0,a:b-2].all():
        return False
    if distance is not None and distance < .12:
        return True
    positions = people[:,sender]
    after = positions[b:b+6]
    if len(after) < 6 or not (after[:,4] > .4).all():
        return False
    x0 = positions[a:a+3, [0,2]].mean()
    x1 = after[:, [0,2]].mean()
    return sign*(x1-x0) > .15*geometry[1]


def review(cfg, cuts, balls, people):
    """Offline review always returns one record per original clip."""
    return review_sequence(cfg, cuts, balls, people, filter_handoffs=False)[1]


def review_sequence(cfg, cuts, balls, people, *, filter_handoffs):
    """Exclude confirmed handoffs before assigning service turns and IDs."""
    samples = samples_by_frame(cfg, balls)
    geometry = rally.table_geometry(cfg)

    def index(time):
        return min(len(samples), max(0, round((time-cfg['start'])*HZ)))

    people, ends = order_players(people)
    bounds = [(index(c['start']), index(c['end'])) for c in cuts]
    runs = [opening(samples, a, b) for a, b in bounds]
    if filter_handoffs and len(cuts) > 1:
        bodies = [rally.body(people[:,side]) for side in (0, 1)]
        keep = [i for i in range(len(cuts)-1)
                if not is_handoff(cuts[i], runs[i], runs[i+1], samples, people, bodies, geometry)]
        keep.append(len(cuts)-1)
        cuts = [cuts[i] for i in keep]
        bounds = [bounds[i] for i in keep]
        runs = [runs[i] for i in keep]
    sides = [legs[0].side if legs else None for legs in runs]

    result = []
    for i, turn in enumerate(service_turns(cuts, sides)):
        legs = runs[i]
        lo, hi = bounds[i]
        limit = bounds[i+1][0] if i+1 < len(bounds) else len(samples)
        side = sides[i]
        following = turn.position < turn.count
        triple = turn.count >= 3
        pair = turn.count == 2 and turn.change_after
        server = 0 if side == 'left' else 1
        if legs:
            gesture = raised_hand(people[:,1-server], legs[0].last, min(hi+14, limit))
        else:
            gesture = any(raised_hand(people[:,s], lo, min(hi+14, limit)) for s in (0,1))
        record = dict(rally_id=i+1, clip_in_s=cuts[i]['start'], serving_side=side or 'unknown',
                      serving_end=ends[server] if side else 'unknown',
                      side_hint='',
                      first_flight_s='', flights=len(legs), same_side_next=following,
                      serve_number=turn.position, serves_in_turn=turn.count,
                      change_after_turn=turn.change_after, two_then_change=pair,
                      three_in_sequence=triple, raised_hand=gesture, wrist_distance='',
                      reset_s='', review_reason='', review='none' if side else 'unknown')
        result.append(record)
        if not legs:
            if (gesture and adjacent(cuts, i-1) and adjacent(cuts, i)
                    and sides[i-1] and sides[i-1] == sides[i+1]):
                record['review'] = 'interruption'
            elif not gesture:
                record['side_hint'] = slow_serve_hint(samples, lo, hi)
                if record['side_hint']:
                    record['review'] = 'weak_flight'
            continue
        record['first_flight_s'] = round(cfg['start'] + (legs[0].first+.5)/HZ, 3)
        if not following or len(legs) > 2:
            continue
        # The first turn may have started before Game 1 start. Only an observed
        # return to the hand plus a signal can override a truncated opening pair.
        truncated = i == 0 and cfg['start'] > 0
        if pair and not (truncated and gesture and len(legs) == 2):
            record['review_reason'] = 'two_then_change'
            continue
        last = legs[-1]
        delay = (runs[i+1][0].first - last.last)/HZ
        record['reset_s'] = delay
        if not 0 < delay <= 4.5:
            record['review_reason'] = 'no_prompt_reset'
            continue
        if len(legs) == 1:
            record['review'] = short_ball(samples, last, limit, triple)
            if record['review'] == 'possible_let':
                record['review_reason'] = 'extra_serve_and_short_bounce'
            continue
        if last.side == side or last.first-legs[0].last > 5:
            continue
        distance = wrist_distance(last, people[:limit], server, geometry)
        if distance is not None:
            record['wrist_distance'] = round(float(distance), 3)
        reaches_server = (1 if side == 'right' else -1)*last.points[-1].x > .12
        if continues(samples, last, limit):
            record['review_reason'] = 'ball_kept_moving'
        elif reaches_server and distance is not None and distance < .16 and (gesture or triple):
            record['review'] = 'possible_let'
            record['review_reason'] = 'extra_serve_and_hand_return' if triple else 'partial_turn_and_signal'
    return cuts, result


def analyze(cfg, cuts, cache):
    _, balls, people = rally.observations(cfg, cache)
    return review(cfg, cuts, balls, people)


def read_json(path):
    return json.loads(path.read_text(encoding='utf8'))


def review_clips(cfg, cuts, rows):
    """Show each candidate through the start of the next serve in the editor."""
    for i, row in enumerate(rows):
        if row['review'] != 'possible_let':
            continue
        cut = cuts[i]
        stop = min(cuts[i+1]['end'], rows[i+1]['first_flight_s'] + 1.2)
        yield dict(video=cfg['video'], start=max(cfg['start'], cut['start']-.5),
                   end=round(stop, 3), slowmo=False, brightness=cut.get('brightness', 0),
                   color=cut.get('color'))


def save_test_project(folder, clips, stats, modes):
    """Save a separate edit. Never overwrite a review the user has modified."""
    folder.mkdir(parents=True, exist_ok=True)
    base = f'Test_Serve_{len(clips)}_events'
    sources = {c['video'] for c in clips}
    for number in range(1, 10000):
        name = base if number == 1 else f'{base}_{number}'
        data = dict(name=name, video=clips[0]['video'], clips=clips,
                    intro_seconds=0, slow_percent=50, saved_at=time.time(),
                    source_stats={v: stats[v] for v in sources if v in stats},
                    source_modes={v: modes[v] for v in sources if v in modes})
        try:
            with (folder / (name+'.json')).open('x', encoding='utf8') as stream:
                json.dump(data, stream, ensure_ascii=False, indent=2)
            return name
        except FileExistsError:
            continue
    raise FileExistsError('Too many test projects with the same name.')


def choose_report(folder):
    reports = sorted(folder.glob('Rally_*.json'), key=lambda p: p.stat().st_mtime, reverse=True)
    if not reports:
        raise ValueError('Chưa có báo cáo. Chạy Auto Rally > Analyze & Export trước.')
    for i, report in enumerate(reports, 1):
        print(f'{i:3}   {report.stem}')
    choice = input('\nChọn số báo cáo (Enter = mới nhất): ').strip() or '1'
    if not choice.isdecimal() or not 1 <= int(choice) <= len(reports):
        raise ValueError('Số báo cáo không hợp lệ.')
    return reports[int(choice)-1]


def main():
    from backend import auto_rally
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reports', nargs='*', type=Path)
    parser.add_argument('--test-project', action='store_true',
                        help='Save possible lets as a separate project in Saved projects.')
    args = parser.parse_args()
    if not args.reports:
        if not args.test_project:
            parser.error('Specify an Auto Rally report or cache directory.')
        try:
            args.reports = [choose_report(auto_rally.ROOT)]
        except ValueError as exc:
            parser.error(str(exc))
    folder = auto_rally.ROOT / 'temp'
    folder.mkdir(parents=True, exist_ok=True)
    clips, stats, modes = [], {}, {}
    for source in args.reports:
        if source.is_dir():
            cache = source
            cfg, cuts = read_json(cache/'input.json'), read_json(cache/'events.json')
        else:
            project = read_json(source)
            cfg, cuts = project['auto_rally'], project['clips']
            cache = auto_rally.cache_dir(cfg)
            stats.update(project.get('source_stats') or {})
            modes.update(project.get('source_modes') or {})
        if not cuts or any(a['end'] > b['start'] for a, b in zip(cuts, cuts[1:])):
            parser.error('Use the original chronological report with non-overlapping clips.')
        if not (cache/'signal-0000.json').exists() or not (cache/'pose-0000.json').exists():
            parser.error('Thiếu dữ liệu phân tích. Chạy lại Auto Rally cho video này.')
        rows = analyze(cfg, cuts, cache)
        output = folder / (source.stem + '_serve_review.csv')
        with output.open('w', newline='', encoding='utf-8-sig') as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
        print(output, len(rows), [(row['rally_id'], row['review']) for row in rows
                                  if row['review'] != 'none'])
        if args.test_project:
            clips.extend(review_clips(cfg, cuts, rows))
    if args.test_project:
        if not clips:
            print('Không có pha nghi giao lại. Xem các pha khác trong CSV ở trên.')
            return
        name = save_test_project(auto_rally.ROOT.parents[1]/'projects', clips, stats, modes)
        print(f'\nMở Highlight Creator > Saved projects > {name} > Load.')
        print('Bấm Preview event để xem từng pha đến lượt giao kế tiếp.')


if __name__ == '__main__':
    main()

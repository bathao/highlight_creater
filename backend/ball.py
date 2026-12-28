"""Local ball tracking and cached trajectories. No torch import in the web app."""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import deque
import hashlib
import json
import math
import os
from pathlib import Path
from . import ball_speed
import re
import subprocess
import tempfile
import threading

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / 'workspace' / 'ball'
CACHE = STORE / 'tracks'
WORKER = ROOT / 'tracking' / 'worker.py'
PYTHON = ROOT / '.venv-ball' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
LOCK = threading.Lock()
VERSION = 'balltrack-00d707b9-v3'


def key_for(source, start, end, mode, region=None, detector='balltrack', corners=None):
    stat = source.stat()
    identity = [VERSION, str(source.resolve()), stat.st_size, stat.st_mtime_ns,
                round(float(start), 6), round(float(end), 6), mode, region]
    if mode == 'auto':
        identity.append('qwen3-vl:8b-2')
    if mode == 'rally':
        identity.append(corners)
    if detector == 'blurball':
        identity.append('blurball-3545206c-step3-v1')
    elif detector == 'tracknetv3':
        identity.append('tracknetv3-df867641-v1')
    elif detector != 'balltrack':
        raise ValueError('Unknown detector')
    return hashlib.sha256(json.dumps(identity).encode()).hexdigest()


def file_for(key):
    if not re.fullmatch('[0-9a-f]{64}', key):
        raise ValueError('Invalid track reference')
    return CACHE / (key + '.json')


def load(key, source=None, start=None, end=None):
    path = file_for(key)
    if not path.is_file():
        raise ValueError('Ball trail missing. Run Track ball again or turn the trail off.')
    data = json.loads(path.read_text(encoding='utf8'))
    if source and key_for(source, start, end, data['mode'], data.get('region'),
                          data.get('detector','balltrack'), data.get('corners')) != key:
        raise ValueError('Video or event changed. Run Track ball again or turn the trail off.')
    return data


def _worker(job, args, update, on_range=None):
    process = subprocess.Popen(
        [str(PYTHON), '-X', 'utf8', str(WORKER), str(job.video_path), *args],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding='utf8', errors='replace',
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    errors = deque(maxlen=4)

    def report():
        with process.stdout as stream:
            for line in stream:
                try:
                    event = json.loads(line)
                    if on_range and isinstance(event, dict) and 'completed_range' in event:
                        on_range(event['completed_range'])
                        continue
                    percent, message = event
                    update(float(percent), str(message))
                except (ValueError, TypeError):
                    errors.append(line.strip())

    reader = threading.Thread(target=report, daemon=True)
    reader.start()
    while process.poll() is None:
        if job.cancel.wait(.1):
            # Only this worker and the private Ollama instance it may have started.
            if os.name == 'nt':
                subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
                               capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
            if process.poll() is None:
                process.kill()
            process.wait()
            break
    reader.join()
    if job.cancel.is_set():
        raise RuntimeError('Tracking cancelled')
    if process.returncode:
        raise RuntimeError(' '.join(errors)[-450:] or 'Ball tracking worker failed')


def track_ranges(job, ranges, region, corners, update):
    """Return one cache key per source range, or None for an undetected rally."""
    def rally_key(a, b):
        return key_for(job.video_path, a, b, 'rally', region, 'balltrack', corners)

    keys = [rally_key(a, b) for a,b in ranges]
    missing = {key:span for key,span in zip(keys,ranges) if not file_for(key).is_file()}
    if not missing:
        return keys
    if not PYTHON.is_file() or not (STORE/'models'/'balltrack_best.pth').is_file():
        raise ValueError('Ball tracking is not installed. Run setup-ball.bat first.')
    CACHE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=CACHE) as batch:
        folder = Path(batch)
        batch_data = dict(ranges=list(missing.values()), corners=corners)
        (folder/'ranges.json').write_text(json.dumps(batch_data), encoding='utf8')
        pending = dict(enumerate(missing.items()))
        failures = []

        def save(index):
            try:
                save_range(index)
                del pending[index]
            except Exception as exc:
                failures.append(exc)

        def save_range(index):
            key, (start, end) = pending[index]
            if rally_key(start, end) != key:
                raise ValueError('Source changed while tracking')
            tmp = folder/f'{index}.json'
            data = json.loads(tmp.read_text(encoding='utf8'))
            if data['points']:
                data.update(mode='rally', start=start, end=end, region=region,
                            corners=corners, detector='balltrack')
                tmp.write_text(json.dumps(data, separators=(',', ':')), encoding='utf8')
                tmp.replace(file_for(key))

        # Publish each completed rally immediately so a later cancellation or
        # server restart does not discard minutes of work.
        _worker(job, ['0', '0', 'batch', batch, '--region', json.dumps(region)], update, save)
        if failures:
            raise failures[0]
        if pending:
            raise RuntimeError('Ball tracking stopped before reporting all rallies.')
    return [key if file_for(key).is_file() else None for key in keys]


def has_trail(data, start, end, hidden):
    """Is there a drawable link inside the cut, including source visibility edits?"""
    points = data['points']
    first = bisect_left(points, start, key=lambda p: p[0])
    for i in range(first+1, len(points)):
        t, x, y, _, group = points[i]
        if t >= end:
            break
        previous, px, py, _, last_group = points[i-1]
        if group == last_group and (x, y) != (px, py) and not any(
                a <= t and b >= previous for a,b in hidden):
            return True
    return False


def run(job, start, end, mode, force, region=None, detector='balltrack'):
    """Read progress in a separate thread so cancellation also works during model load."""
    tmp = CACHE / (job.job_id + '.tmp')
    try:
        job.stage = 'tracking'
        job.status = 'running'
        job.message = 'Starting ball tracker'
        CACHE.mkdir(parents=True, exist_ok=True)
        key = key_for(job.video_path, start, end, mode, region, detector)
        target = file_for(key)
        if force or not target.exists():
            if not PYTHON.is_file() or not (STORE/'models'/'balltrack_best.pth').is_file():
                raise ValueError('Ball tracking is not installed. Run setup-ball.bat first.')
            extras = {'blurball': ('blurball_impl.py', 'blurball_best.pth'),
                      'tracknetv3': ('TrackNet_best.pt',)}
            if any(not (STORE/'models'/name).is_file() for name in extras.get(detector, ())):
                raise ValueError('Run setup-detectors.bat to install this detector or choose BallTrack.')
            def update(percent, message):
                job.percent, job.message = percent, message
            _worker(job, [str(start), str(end), mode, str(tmp), '--region', json.dumps(region),
                          '--detector', detector], update)
            data = json.loads(tmp.read_text(encoding='utf8'))
            if key_for(job.video_path, start, end, mode, region, detector) != key:
                raise ValueError('Source changed while tracking')
            if not data['points']:
                raise ValueError('No reliable ball track found. Try another range or table mode.')
            data.update(mode=mode, start=start, end=end, region=region, detector=detector)
            tmp.write_text(json.dumps(data, separators=(',', ':')), encoding='utf8')
            tmp.replace(target)
        job.track_id = key
        job.percent = 100
        job.message = 'Ball tracking complete'
        job.status = 'done'
    except Exception as exc:
        job.error = '' if job.cancel.is_set() else str(exc)
        job.message = str(exc)
        job.status = 'cancelled' if job.cancel.is_set() else 'error'
    finally:
        LOCK.release()
        tmp.unlink(missing_ok=True)


def _clock(seconds):
    cs = max(0, round(seconds * 100))
    return f'{cs//360000}:{cs//6000%60:02}:{cs//100%60:02}.{cs%100:02}'


def _write_speed(out, rows, clip, width, height, display_time, factor):
    """Keep the panel fixed in output coordinates, independent of crop and trail."""
    scale = min(height/1080, width/1080)
    right = width-round(32*scale)
    x, y = right-round(464*scale), round(32*scale)
    end = (clip.end-clip.start)*factor+.05

    def event(layer, tags, value, start=0, stop=end):
        if _clock(start) != _clock(stop):
            out.write(f'Dialogue: {layer},{_clock(start)},{_clock(stop)},Trail,,0,0,0,,'
                      f'{{{tags}}}{value}\n')

    def box(dx, dy, w, h, colour):
        event(1, rf'\an7\pos({x+round(dx*scale)},{y+round(dy*scale)})\p1{colour}',
              f'm 0 0 l {round(w*scale)} 0 {round(w*scale)} {round(h*scale)} 0 0 {round(h*scale)}')

    def label(col, offset, size, colour, value, start=0, stop=end):
        cx = x+round((116+232*col)*scale)
        cy = y+round(offset*scale)
        tags = (rf'\an5\pos({cx},{cy})\alpha&H00&\1c&H{colour}&\b1'
                rf'\fs{round(size*scale)}')
        event(2, tags, value, start, stop)

    box(0, 0, 464, 112, r'\1c&H100D08&\alpha&H73&')
    box(231, 18, 2, 76, r'\1c&HFFFFFF&\alpha&H99&')
    for col, title in enumerate(('CURRENT SPEED', 'FASTEST SPEED')):
        label(col, 26, 24, 'FFFFFF', title)

    peak = getattr(clip, 'speed_peak', None)
    for i, (stamp, current, record) in enumerate(rows):
        if stamp >= clip.end:
            break
        if record is not None:
            peak = max(peak or 0, record)
        stop = display_time(rows[i+1][0]) if i+1 < len(rows) and rows[i+1][0] < clip.end else end
        start = max(0, display_time(stamp))
        if stop <= start:
            continue
        for col, value in enumerate((current, peak)):
            text = '—' if value is None else rf'≈{value} {{\fs{round(26*scale)}}}km/h'
            label(col, 71, 54, '4DFFD6' if col else 'FFFFFF', text, start, stop)
    return peak


def write_overlay(path, source, clip, width, height, crop, factor, fps, show_trail=True):
    """One vector per link. libass fades it in output time, scaled for replay."""
    style = clip.trail
    span = clip.trail_span or (clip.start, clip.end)
    data = load(style['key'], source, *span)
    sw, sh = data['size']
    cw, ch, cx, cy = crop or (sw, sh, 0, 0)
    scale = min(width/cw, height/ch)
    ox, oy = (width-cw*scale)/2, (height-ch*scale)/2
    color = style['color'][1:]
    bgr = color[4:6]+color[2:4]+color[:2]
    alpha = round(255*(1-style['opacity']/100))
    radius = style['width'] * height / 2160
    duration = style['ms'] / 1000
    boundaries = sorted([*data.get('cuts', []), *(a for a, _ in style.get('hidden', []))])

    def display_time(stamp):
        # FFmpeg rounds PTS to the nearest output frame. Floor ASS centiseconds
        # after alignment to avoid painting half the links a frame late at 59.94.
        frame = math.floor((stamp - clip.start) * factor * fps + .5)
        return math.floor(frame * 100 / fps + 1e-7) / 100

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Trail,Arial,12,&H{alpha:02X}{bgr},&H00000000,&HFF000000,&HFF000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    with path.open('w', encoding='utf8') as out:
        out.write(header)
        peak = getattr(clip, 'speed_peak', None)
        if style.get('speed'):
            peak = _write_speed(out, ball_speed.timeline(data, style), clip,
                                width, height, display_time, factor)
        if not show_trail:
            return peak
        previous = None
        for stamp, nx, ny, _, group in data['points']:
            # Start the trail afresh at From. Earlier links would otherwise all
            # land on the first exported frame when the ASS clock clamps to zero.
            if stamp < clip.start:
                continue
            if stamp >= clip.end:
                break
            if any(a <= stamp <= b for a,b in style.get('hidden', [])):
                previous = None
                continue
            t = display_time(stamp)
            x, y = (nx*sw-cx)*scale+ox, (ny*sh-cy)*scale+oy
            if previous and group == previous[2] and not any(
                    a <= stamp and b >= previous[3] for a, b in style.get('hidden', [])):
                px, py = previous[:2]
                dx, dy = x-px, y-py
                distance = math.hypot(dx,dy)
                if distance > .3:
                    # A small overlap avoids gaps without adding a visible stroke.
                    overlap = .35 * height / 1080
                    px -= dx * overlap / distance
                    py -= dy * overlap / distance
                    u, v = radius*dx/distance, radius*dy/distance
                    poly = [(px-v,py+u), (x-v,y+u), (x+v,y-u), (px+v,py-u)]
                    coordinates = 'm ' + ' l '.join(f'{round(a*4)} {round(b*4)}' for a,b in poly)
                    end = t+duration*factor
                    next_boundary = bisect_right(boundaries, stamp)
                    if next_boundary < len(boundaries):
                        end = min(end, display_time(boundaries[next_boundary]))
                    fade_ms = round(min(end-t, duration*factor)*1000)
                    tags = (rf'{{\an7\pos(0,0)\clip({round(ox)},{round(oy)},{round(width-ox)},{round(height-oy)})'
                            rf'\fad(0,{fade_ms})\p3}}')
                    timing = f'{_clock(t)},{_clock(end)}'
                    out.write(f'Dialogue: 0,{timing},Trail,,0,0,0,,{tags}{coordinates}\n')
            previous = (x,y,group,stamp)
        return peak

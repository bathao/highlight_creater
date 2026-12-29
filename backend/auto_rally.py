"""Orchestrate local rally detection and export without replacing the open edit."""
from collections import deque
import csv
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import re
import subprocess
import threading
import time

from . import ball, render

ROOT = ball.STORE / 'rallies'
WORKER = ball.ROOT / 'tracking' / 'rally_worker.py'
FEATURE_VERSION = 'pose26s-10-balltrack10-audio-v1'
DEFAULT_HIGHLIGHT_SECONDS = 8.0


def cache_dir(cfg):
    src = Path(cfg['video'])
    stat = src.stat()
    # Both segmentation modes can reuse the same raw pose, ball and audio samples.
    params = [FEATURE_VERSION, str(src.resolve()), stat.st_mtime_ns, stat.st_size,
              cfg['start'], cfg['end'], cfg['fps'], cfg['area'], cfg.get('track_key')]
    return ROOT / hashlib.sha256(json.dumps(params).encode()).hexdigest()


def detect(job, cfg, cache):
    cache.mkdir(parents=True, exist_ok=True)
    settings = cache/'input.json'
    settings.write_text(json.dumps(cfg), encoding='utf8')
    proc = subprocess.Popen(
        [str(ball.PYTHON), '-u', str(WORKER), str(cache)], cwd=ball.ROOT,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        encoding='utf8', errors='replace', creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    errors = deque(maxlen=4)

    def read():
        with proc.stdout as stream:
            for line in stream:
                try:
                    pct,msg = json.loads(line)
                    job.percent = round(.78*float(pct),2)
                    job.message = msg
                except (ValueError,TypeError):
                    errors.append(line.strip())
    thread = threading.Thread(target=read,daemon=True)
    thread.start()
    while proc.poll() is None:
        if job.cancel.wait(.2):
            proc.kill()
            proc.wait()
            break
    thread.join()
    if job.cancel.is_set():
        raise RuntimeError('Cancelled')
    if proc.returncode:
        raise RuntimeError(' '.join(errors)[-640:] or 'Rally detection failed')
    if cache != cache_dir(cfg):
        raise RuntimeError('Source changed during analysis. Choose the video again.')
    return json.loads((cache/'events.json').read_text(encoding='utf8'))


def project_data(cfg, events, name, look=None):
    video = cfg['video']
    look = look or {}
    frame_stats, mode = look.get('frame_stats'), look.get('source_mode')
    clips = []
    for i,e in enumerate(events,1):
        if not (cfg['start'] <= e['start'] <= e['serve'] < e['finish'] <= e['end'] <= cfg['end']):
            raise ValueError('Invalid rally boundaries')
        if clips and e['start'] < clips[-1]['end']:
            raise ValueError('Overlapping rally cuts')
        stats = dict(id=i, serve=e['serve'], finish=e['finish'],
                     duration=round(e['finish']-e['serve'],3), confidence=e['confidence'],
                     reason=e['reason'], ball_samples=e['crossings'], audio_onsets=e['onsets'])
        if e.get('serve_review'):
            stats['serve_review'] = e['serve_review']
        clips.append(dict(video=video,start=e['start'],end=e['end'],slowmo=False,rally=stats,
                          brightness=look.get('brightness',0),color=look.get('color')))
    if not clips:
        raise ValueError('No rallies verified. Check the start time and playing area.')
    return dict(name=name,video=video,clips=clips,tournament='',player1='',player2='',
                slow_percent=50,intro_seconds=0,auto_rally=cfg,saved_at=time.time(),
                brightness_all=look.get('brightness_all'),brightness_auto=look.get('brightness_auto',False),
                source_modes={video:mode} if mode else {},
                source_stats={video:frame_stats} if frame_stats else {})


def highlight_indices(project):
    """Strictly longer than the selected play time, excluding edit handles."""
    threshold = project['auto_rally'].get('highlight_seconds', DEFAULT_HIGHLIGHT_SECONDS)
    return [i for i,clip in enumerate(project['clips']) if clip['rally']['duration'] > threshold]


def skipped_lets(project):
    cfg = project['auto_rally']
    if cfg.get('segmentation') != 'experimental' or not cfg.get('skip_lets', True):
        return set()
    return {c['rally']['id'] for c in project['clips']
            if (c['rally'].get('serve_review') or {}).get('review') == 'possible_let'}


def write_csv(project, path, skipped=()):
    """Export numeric observations on the source clock, independent of later trims."""
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        rows = csv.writer(f)
        threshold = project['auto_rally'].get('highlight_seconds', DEFAULT_HIGHLIGHT_SECONDS)
        selected = set(highlight_indices(project))
        extra = ['serving_side','serving_end','serve_number','serves_in_turn','review','review_reason']
        experimental = project['auto_rally'].get('segmentation') == 'experimental'
        rows.writerow(['rally_id','serve_s','finish_s','rally_duration_s','clip_in_s',
                       'clip_out_s','clip_duration_s','confidence','reason','highlight_over_s','in_highlight']
                      + (extra + ['skipped_let'] if experimental else []))
        for i,clip in enumerate(project['clips']):
            rally = clip['rally']
            review = rally.get('serve_review') or {}
            skip = rally['id'] in skipped
            rows.writerow([rally['id'],rally['serve'],rally['finish'],rally['duration'],
                           clip['start'],clip['end'],round(clip['end']-clip['start'],3),
                           rally['confidence'],rally['reason'],threshold,int(i in selected and not skip)]
                          + ([review.get(key,'') for key in extra] + [int(skip)] if experimental else []))


def save_project(projects, project):
    with (projects/(project['name']+'.json')).open('x', encoding='utf8') as file:
        json.dump(project, file, ensure_ascii=False, indent=2)


def run(job, cfg, projects, look=None):
    """Release detector lock before rendering. The project survives render failure."""
    job.status='running'
    job.stage='analysis'
    job.message='Preparing local rally analysis'
    try:
        try:
            cache = cache_dir(cfg)
            events = detect(job,cfg,cache)
            suffix = time.strftime('%Y%m%d_%H%M%S')+'_'+job.job_id[:6]
            stem = re.sub('[^a-zA-Z0-9_-]', '_',job.video_path.stem)[:32]
            experimental = cfg.get('segmentation') == 'experimental'
            if experimental:
                stem = 'Experimental_' + stem
            name = f'Rally_{stem}_{suffix}'
            project = project_data(cfg,events,name,look)
            if job.cancel.is_set():
                raise RuntimeError('Cancelled')
            skipped = skipped_lets(project)
            recovery = None
            if skipped:
                recovery = dict(project=f'Rally_All_{stem}_{suffix}', count=len(skipped))
                project['auto_rally'] = dict(cfg, let_recovery=recovery)
            # Keep original observations independent of user edits to clip handles.
            report = ROOT / (name+'.json')
            report.write_text(json.dumps(project,indent=2,ensure_ascii=False),encoding='utf8')
            # Renderer scratch space is cleared on every server restart.
            csv_dir = ROOT / 'temp'
            csv_dir.mkdir(exist_ok=True)
            write_csv(project, csv_dir / (name+'.csv'), skipped)
            if recovery:
                save_project(projects, dict(project, name=recovery['project'],
                                            auto_rally=dict(cfg, skip_lets=False)))
                # Keep source IDs stable. Editor and renderer indices use the filtered list.
                project['clips'] = [c for c in project['clips'] if c['rally']['id'] not in skipped]
            save_project(projects, project)
            job.rally_project = name
            job.rally_count = len(project['clips'])
            job.let_recovery = recovery
        finally:
            ball.LOCK.release()
        seconds = cfg.get('highlight_seconds', DEFAULT_HIGHLIGHT_SECONDS)
        job.highlight_indices = highlight_indices(project)
        full = cfg.get('output_mode', 'full') == 'full'
        mode = 'Experimental · ' if experimental else ''
        if skipped:
            mode += f'{len(skipped)} possible let{"s" if len(skipped) != 1 else ""} skipped · '
        if not full and not job.highlight_indices:
            job.message = f'{mode}No rallies over {seconds:g}s. Project saved. No video exported.'
            job.percent = 100
            job.stage = job.status = 'done'
            return
        cuts = project['clips'] if full else [project['clips'][i] for i in job.highlight_indices]
        clips = [render.Clip(c['start'],c['end'],False,job.video_path,
                             brightness=c['brightness'],color=c['color']) for c in cuts]
        label = str(float(seconds)).removesuffix('.0').replace('.', 'p')
        base = 'Full_Rallies' if full else f'Highlight_over_{label}s'
        child = render.RenderJob(job.job_id,job.video_path,clips,.5,0,'','','',
                                 output_basename=f'{base}_{stem}_{suffix}',
                                 out_height=job.out_height,cancel=job.cancel)
        summary = f'Full Rallies · {len(clips)}' if full else f'Highlight · {len(clips)} over {seconds:g}s'
        export_videos(job, child, clips, cfg, mode + summary, 78)
    except Exception as exc:
        _failed(job, exc)


def _failed(job, exc):
    cancelled = job.cancel.is_set()
    message = 'Cancelled.' if cancelled else str(exc)
    if job.highlight_file:
        message = f'Clean Highlight saved. Ball Track · {message}'
    job.error = '' if cancelled else message
    job.message = message
    job.stage = job.status = 'cancelled' if cancelled else 'error'


def _render(job, child, label, start, end):
    thread = threading.Thread(target=render.run_job, args=(child,), daemon=True)
    thread.start()
    while thread.is_alive():
        job.percent = round(start + (end-start)*child.percent/100, 2)
        job.message = f'{label} · {child.message}'
        thread.join(.3)


def _tracked_clips(job, selected, cfg, start, end):
    job.stage = 'tracking'
    job.message = 'Ball Track · Checking cached trajectories'
    job.percent = start

    def update(percent, message):
        job.percent = round(start + (end-start)*percent/100, 2)
        job.message = f'Ball Track · {message}'

    # Auto Rally owns its geometry. A manual source trail may belong to a
    # different table or detector, so only reuse matching BallTrack cuts.
    calibrated = Path(cfg['video']) if cfg.get('area') else None
    clips = list(selected)
    groups = {}
    for i, clip in enumerate(selected):
        source = clip.video_path or job.video_path
        if clip.trail and source != calibrated:
            # Preserve hand-edited event tracks outside the Auto Rally source.
            clips[i] = replace(clip, trail=dict(clip.trail, enabled=True,
                                               replay=clip.slowmo and clip.trail.get('replay', False)))
        else:
            groups.setdefault(source, []).append(i)

    total = sum(map(len, groups.values()))
    completed = 0
    for source, indices in groups.items():
        ranges = [(selected[i].start, selected[i].end) for i in indices]
        region = cfg['area'] if source == calibrated else None
        corners = cfg['corners'] if source == calibrated else None

        def report(percent, message):
            update((100*completed + percent*len(indices))/total, message)

        job.message = 'Ball Track · Waiting for tracker'
        while not ball.LOCK.acquire(timeout=.25):
            if job.cancel.is_set():
                raise RuntimeError('Cancelled')
        try:
            if job.cancel.is_set():
                raise RuntimeError('Cancelled')
            keys = ball.track_ranges(replace(job, video_path=source), ranges, region, corners, report)
        finally:
            ball.LOCK.release()
        completed += len(indices)
        for i, key in zip(indices, keys, strict=True):
            clip = selected[i]
            style = dict(clip.trail or cfg['ball_track'], enabled=True, replay=False, key=key)
            visible = key and ball.has_trail(ball.load(key), clip.start, clip.end, style.get('hidden', []))
            clips[i] = replace(clip, trail=style if visible else None, trail_span=None)
    if not any(c.trail for c in clips):
        raise ValueError('No reliable ball track found in the selected rallies.')
    return clips


def export_videos(job, clean, selected, cfg, summary, start=0):
    """Publish clean files first. Render trails from the same original cuts and look."""
    try:
        job.status = 'running'
        mode = cfg.get('output_mode', 'full')
        full = mode == 'full'
        clean_end = start
        if mode != 'tracked':
            clean_end = start + (100-start)*.4 if not full else 100
            job.stage = 'export'
            _render(job, clean, 'Full Rallies' if full else 'Highlight', start, clean_end)
            job.output_file = clean.output_file
            job.highlight_file = '' if full else clean.output_file
            if clean.status != 'done':
                raise RuntimeError(clean.error or 'Export interrupted')
        if not full:
            if job.cancel.is_set():
                raise RuntimeError('Cancelled')
            track_end = start + (100-start)*.8
            clips = _tracked_clips(job, selected, cfg, clean_end, track_end)
            if job.cancel.is_set():
                raise RuntimeError('Cancelled')
            base = clean.output_basename or clean.tournament
            child = replace(clean, clips=clips, highlight_indices=[], highlight_basename='',
                            output_basename='Highlight_BallTrack_' + base.removeprefix('Highlight_'),
                            output_file='', highlight_file='', status='pending', percent=0,
                            stage='', message='', error='')
            job.stage = 'tracked_export'
            _render(job, child, 'Highlight + Ball Track', track_end, 100)
            if child.status != 'done':
                raise RuntimeError(child.error or 'Export interrupted')
            job.tracked_highlight_file = child.output_file
            if mode == 'tracked':
                job.output_file = child.output_file
            summary += f' · Ball Track {sum(bool(c.trail) for c in clips)}/{len(clips)}'
        job.percent = 100
        job.message = summary
        job.stage = job.status = 'done'
    except Exception as exc:
        _failed(job, exc)

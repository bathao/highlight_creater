"""Orchestrate local rally detection and export without replacing the open edit."""
from collections import deque
import csv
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
    # Table and player labels affect segmentation, not the raw observations.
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


def write_csv(project, path):
    """Export numeric observations on the source clock, independent of later trims."""
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        rows = csv.writer(f)
        threshold = project['auto_rally'].get('highlight_seconds', DEFAULT_HIGHLIGHT_SECONDS)
        selected = set(highlight_indices(project))
        rows.writerow(['rally_id','serve_s','finish_s','rally_duration_s','clip_in_s',
                       'clip_out_s','clip_duration_s','confidence','reason','highlight_over_s','in_highlight'])
        for i,clip in enumerate(project['clips']):
            rally = clip['rally']
            rows.writerow([rally['id'],rally['serve'],rally['finish'],rally['duration'],
                           clip['start'],clip['end'],round(clip['end']-clip['start'],3),
                           rally['confidence'],rally['reason'],threshold,int(i in selected)])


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
            name = f'Rally_{stem}_{suffix}'
            project = project_data(cfg,events,name,look)
            if job.cancel.is_set():
                raise RuntimeError('Cancelled')
            # Keep original observations independent of user edits to clip handles.
            report = ROOT / (name+'.json')
            report.write_text(json.dumps(project,indent=2,ensure_ascii=False),encoding='utf8')
            write_csv(project,render.OUT_DIR/(name+'.csv'))
            with (projects/(name+'.json')).open('x',encoding='utf8') as file:
                json.dump(project,file,ensure_ascii=False,indent=2)
            job.rally_project = name
            job.rally_count = len(events)
        finally:
            ball.LOCK.release()
        seconds = cfg.get('highlight_seconds', DEFAULT_HIGHLIGHT_SECONDS)
        job.highlight_indices = highlight_indices(project)
        clips = [render.Clip(c['start'],c['end'],False,job.video_path,
                             brightness=c['brightness'],color=c['color']) for c in project['clips']]
        label = str(float(seconds)).removesuffix('.0').replace('.', 'p')
        child = render.RenderJob(job.job_id,job.video_path,clips,.5,0,'','','',
                                 output_basename=f'Full_Rallies_{stem}_{suffix}',
                                 highlight_basename=f'Highlight_over_{label}s_{stem}_{suffix}',
                                 highlight_indices=job.highlight_indices,
                                 out_height=job.out_height,cancel=job.cancel)
        job.stage = 'export'
        thread = threading.Thread(target=render.run_job,args=(child,),daemon=True)
        thread.start()
        while thread.is_alive():
            job.percent = round(78+.22*child.percent,2)
            job.message = f'Full Rallies · {len(clips)} · {child.message}'
            thread.join(.3)
        job.output_file = child.output_file
        job.highlight_file = child.highlight_file
        if child.status != 'done':
            raise RuntimeError(child.error or 'Export interrupted')
        job.percent = 100
        count = len(job.highlight_indices)
        summary = f'Highlight · {count} over {seconds:g}s' if count else f'No rallies over {seconds:g}s'
        job.message = f'Full Rallies · {len(clips)} · {summary}'
        job.stage = job.status = 'done'
    except Exception as exc:
        job.error = '' if job.cancel.is_set() else str(exc)
        job.message = job.error or 'Cancelled. Start again to reuse completed scans.'
        job.stage = job.status = 'cancelled' if job.cancel.is_set() else 'error'

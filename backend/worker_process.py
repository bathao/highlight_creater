"""Cancellation and progress for FFmpeg, Ball Track and Auto Rally subprocesses."""
from collections import deque
import json
import os
import subprocess
import threading


def _stop_worker(process, include_children):
    # FFmpeg may still hold the output pipe open after the Python worker exits.
    if process.poll() is not None:
        return
    if include_children and os.name == 'nt':
        try:
            subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
                           capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW,
                           timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            pass
    if process.poll() is None:
        process.kill()
    process.wait()


def run_lines(command, cancel, consume, *, cwd=None, include_children=False):
    """Drain output independently so a quiet process can still be cancelled."""
    if cancel.is_set():
        raise RuntimeError('Cancelled')
    process = subprocess.Popen(
        command, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding='utf8', errors='replace',
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    errors = []

    def read_progress():
        try:
            with process.stdout as stream:
                for line in stream:
                    consume(line.strip())
        except Exception as exc:
            errors.append(exc)

    reader = threading.Thread(target=read_progress, daemon=True)
    reader.start()
    while process.poll() is None:
        if cancel.is_set() or errors:
            _stop_worker(process, include_children)
            break
        try:
            process.wait(timeout=.1)
        except subprocess.TimeoutExpired:
            continue
    reader.join()
    if cancel.is_set():
        raise RuntimeError('Cancelled')
    if errors:
        raise errors[0]
    return process.returncode


def run_worker(command, cwd, cancel, update, *, failure, on_range=None):
    """Decode the tracker protocol while retaining diagnostics from model libraries."""
    logs = deque(maxlen=4)

    def consume(line):
        try:
            event = json.loads(line)
            if isinstance(event, list) and len(event) == 2:
                percent = float(event[0])
            elif not (on_range and isinstance(event, dict) and 'completed_range' in event):
                logs.append(line)
                return
        except (ValueError, TypeError):
            logs.append(line)
            return
        if isinstance(event, list):
            update(percent, str(event[1]))
        else:
            on_range(event['completed_range'])

    code = run_lines(command, cancel, consume, cwd=cwd, include_children=True)
    if code:
        raise RuntimeError(' '.join(logs)[-640:] or failure)

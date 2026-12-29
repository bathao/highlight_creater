"""FastAPI server for Highlight Creator."""

from __future__ import annotations

import asyncio
from dataclasses import replace
import json
import mimetypes
import os
import re
import subprocess
import sys
import textwrap
import threading
import time
import uuid
from pathlib import Path
from typing import List, Literal, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    Response,
    StreamingResponse,
)
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import auto_rally, ball, ball_speed, render

ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT / "frontend"
RAW_DIR = render.RAW_DIR
OUT_DIR = render.OUT_DIR
MUSIC_DIR = render.MUSIC_DIR
PROJ_DIR = ROOT / "workspace" / "projects"
PROJ_DIR.mkdir(parents=True, exist_ok=True)

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".m4v", ".avi", ".webm"}
AUDIO_EXTS = {".mp3", ".m4a", ".aac", ".wav", ".ogg", ".flac", ".opus"}
CHUNK_SIZE = 1024 * 1024  # 1 MB chunks for byte-range streaming
PROJECT_NAME_RE = re.compile(r"^[A-Za-z0-9 _\-\.]{1,80}$")

app = FastAPI(title="Highlight Creator")

# The app serves the local operator only (uvicorn binds 127.0.0.1). Rejecting
# unknown Host headers additionally blocks DNS-rebinding tricks, where a
# malicious website resolves its own domain to 127.0.0.1 to read the API
# cross-origin from the victim's browser. Implemented as pure ASGI middleware
# (not BaseHTTPMiddleware) so the SSE progress stream is never buffered.
_ALLOWED_HOSTNAMES = {"127.0.0.1", "localhost", "[::1]", ""}


class _LocalHostsOnly:
    def __init__(self, asgi_app):
        self.asgi_app = asgi_app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            host = ""
            for name, value in scope.get("headers") or []:
                if name == b"host":
                    host = value.decode("latin-1").lower()
                    break
            hostname = "[::1]" if host.startswith("[::1]") else host.split(":")[0]
            if hostname not in _ALLOWED_HOSTNAMES:
                await send({"type": "http.response.start", "status": 403,
                            "headers": [(b"content-type", b"text/plain")]})
                await send({"type": "http.response.body",
                            "body": b"Forbidden: unexpected Host header"})
                return
        await self.asgi_app(scope, receive, send)


app.add_middleware(_LocalHostsOnly)


# --------------------------------------------------------------------------
# Static frontend
# --------------------------------------------------------------------------
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")
# Background-music library, served for in-browser audition during Preview.
app.mount("/music-files", StaticFiles(directory=str(MUSIC_DIR)), name="music")


@app.get("/", response_class=HTMLResponse)
async def index() -> HTMLResponse:
    html = (FRONTEND_DIR / "index.html").read_text(encoding="utf-8")
    # Cache-bust: append mtime as query string to JS/CSS so browsers
    # always fetch the latest version when files change.
    for asset in ("app.js", "ball.js", "rally.js", "style.css"):
        path = FRONTEND_DIR / asset
        if path.is_file():
            v = path.stat().st_mtime_ns  # ns: two edits within 1s still bust
            html = html.replace(f"/static/{asset}", f"/static/{asset}?v={v}")
    return HTMLResponse(
        html,
        headers={"Cache-Control": "no-store, must-revalidate"},
    )


# --------------------------------------------------------------------------
# Video listing
# --------------------------------------------------------------------------
@app.get("/api/videos")
async def list_videos() -> JSONResponse:
    items = []
    if RAW_DIR.exists():
        for p in sorted(RAW_DIR.iterdir()):
            if p.is_file() and p.suffix.lower() in VIDEO_EXTS:
                items.append({
                    "name": p.name,
                    "size_mb": round(p.stat().st_size / (1024 * 1024), 1),
                })
    return JSONResponse({"videos": items, "raw_dir": str(RAW_DIR)})


@app.get("/api/music")
async def list_music() -> JSONResponse:
    """List background-music tracks available in the library folder."""
    items = []
    if MUSIC_DIR.exists():
        for p in sorted(MUSIC_DIR.iterdir(), key=lambda x: x.name.lower()):
            if p.is_file() and p.suffix.lower() in AUDIO_EXTS:
                items.append({
                    "file": p.name,
                    "name": _prettify_music_name(p.name),
                    "url": f"/music-files/{p.name}",
                    "duration": _audio_duration(p),
                    "size_mb": round(p.stat().st_size / (1024 * 1024), 1),
                })
    return JSONResponse({"tracks": items, "music_dir": str(MUSIC_DIR)})


@app.get("/api/probe/{filename}")
async def probe(filename: str) -> JSONResponse:
    path = _safe_raw_path(filename)
    info = render.probe_video(path)
    return JSONResponse(info)


# --------------------------------------------------------------------------
# Byte-range video streaming (smooth scrubbing on 2K)
# --------------------------------------------------------------------------
RANGE_RE = re.compile(r"bytes=(\d*)-(\d*)")


def _safe_raw_path(filename: str) -> Path:
    p = (RAW_DIR / filename).resolve()
    if RAW_DIR.resolve() not in p.parents and p != RAW_DIR.resolve():
        raise HTTPException(400, "Invalid path")
    if not p.is_file():
        raise HTTPException(404, "Not found")
    return p


def _safe_source_path(raw: str) -> Path:
    """Resolve a source video by absolute path anywhere on the local machine.

    The app is local-only (bound to 127.0.0.1, single operator), so sources are
    no longer confined to workspace/raw — the user browses their own disks and
    we process files in place. A bare filename (no separator) is treated as a
    legacy workspace/raw entry for backward compatibility with old projects.
    Only existing files with a known video extension are accepted.
    """
    raw = (raw or "").strip().strip('"')
    if not raw:
        raise HTTPException(400, "Missing source video path")
    p = Path(raw)
    if not p.is_absolute() and len(p.parts) == 1:
        p = RAW_DIR / raw  # legacy: bare name under workspace/raw
    try:
        p = p.resolve()
    except Exception:
        raise HTTPException(400, "Invalid path")
    if not p.is_file():
        raise HTTPException(404, "File not found")
    if p.suffix.lower() not in VIDEO_EXTS:
        raise HTTPException(400, "Not a video file")
    return p


def _safe_output_path(filename: str) -> Path:
    p = (OUT_DIR / filename).resolve()
    if OUT_DIR.resolve() not in p.parents and p != OUT_DIR.resolve():
        raise HTTPException(400, "Invalid path")
    if not p.is_file():
        raise HTTPException(404, "Not found")
    return p


def _safe_music_path(filename: str) -> Path:
    """Resolve a background-music file to its sandboxed path inside MUSIC_DIR.
    Only a bare filename is accepted (no directories / traversal)."""
    filename = (filename or "").strip()
    if not filename or "/" in filename or "\\" in filename or filename.startswith("."):
        raise HTTPException(400, "Invalid music file")
    p = (MUSIC_DIR / filename).resolve()
    if p.parent != MUSIC_DIR.resolve():
        raise HTTPException(400, "Invalid music file")
    if not p.is_file() or p.suffix.lower() not in AUDIO_EXTS:
        raise HTTPException(404, "Music file not found")
    return p


def _prettify_music_name(filename: str) -> str:
    """Turn a library filename into a friendly display title.
    e.g. 'the_mountain-instrumental-electronic-522467.mp3' -> 'The Mountain · Electronic'."""
    stem = Path(filename).stem
    tokens = [t for t in re.split(r"[-_\s]+", stem) if t]
    keep = []
    for t in tokens:
        if t.isdigit() and len(t) >= 4:  # drop long numeric ids (e.g. Pixabay 548629)
            continue
        if t.lower() == "instrumental":  # drop generic filler
            continue
        keep.append(t)
    if not keep:
        keep = [stem]
    # Title-case but keep all-caps/short tokens (e.g. "8", "EDM") intact.
    return " ".join(w if (w.isupper() or w.isdigit()) else w.capitalize() for w in keep)


def _audio_duration(path: Path) -> float:
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", str(path)],
            stderr=subprocess.STDOUT, timeout=15,
        )
        return round(float(out.strip()), 2)
    except Exception:
        return 0.0


def _stream_file(path: Path, request: Request) -> Response:
    """HTTP byte-range streaming so the <video> tag can scrub smoothly."""
    file_size = path.stat().st_size
    mime = mimetypes.guess_type(path.name)[0] or "video/mp4"
    range_header = request.headers.get("range") or request.headers.get("Range")

    if not range_header:
        # Whole-file response (rare for media tag, but supported)
        def whole():
            with path.open("rb") as f:
                while chunk := f.read(CHUNK_SIZE):
                    yield chunk
        return StreamingResponse(
            whole(),
            media_type=mime,
            headers={
                "Content-Length": str(file_size),
                "Accept-Ranges": "bytes",
                "Cache-Control": "no-cache",
            },
        )

    m = RANGE_RE.match(range_header)
    if not m:
        raise HTTPException(416, "Invalid range")
    start_s, end_s = m.group(1), m.group(2)
    start = int(start_s) if start_s else 0
    end = int(end_s) if end_s else file_size - 1
    end = min(end, file_size - 1)
    if start >= file_size or start > end:
        return Response(status_code=416, headers={
            "Content-Range": f"bytes */{file_size}",
        })

    length = end - start + 1

    def iterator():
        with path.open("rb") as f:
            f.seek(start)
            remaining = length
            while remaining > 0:
                chunk = f.read(min(CHUNK_SIZE, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                yield chunk

    headers = {
        "Content-Range": f"bytes {start}-{end}/{file_size}",
        "Accept-Ranges": "bytes",
        "Content-Length": str(length),
        "Cache-Control": "no-cache",
    }
    return StreamingResponse(iterator(), status_code=206, media_type=mime, headers=headers)


@app.get("/api/stream/{filename}")
async def stream(filename: str, request: Request):
    path = _safe_raw_path(filename)
    return _stream_file(path, request)


@app.get("/api/source-stream")
async def source_stream(path: str, request: Request):
    """Byte-range stream any source video by absolute path (local-only)."""
    return _stream_file(_safe_source_path(path), request)


@app.get("/api/source-probe")
async def source_probe(path: str) -> JSONResponse:
    """Probe any source video by absolute path."""
    return JSONResponse(render.probe_video(_safe_source_path(path)))


# --------------------------------------------------------------------------
# Native OS "Open file" dialog — the real Windows Explorer picker. Runs in a
# short-lived subprocess (tkinter) so it can't block the event loop or fight
# uvicorn's threading; the dialog appears on the user's desktop (local app).
# --------------------------------------------------------------------------
class PickRequest(BaseModel):
    initial_dir: str = ""


def _native_pick(initial_dir: str) -> Optional[str]:
    """Open the native file dialog and return the chosen absolute path.
    Returns "" if the user cancels, or None if no GUI/tkinter is available."""
    exts = " ".join(sorted(f"*{e}" for e in VIDEO_EXTS))
    helper = textwrap.dedent(f"""
        import os
        # Make the dialog DPI-aware so it renders crisp on high-DPI displays
        # (default tkinter is DPI-unaware -> Windows bitmap-stretches it = blurry).
        if os.name == "nt":
            import ctypes
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor v2
            except Exception:
                try:
                    ctypes.windll.user32.SetProcessDPIAware()
                except Exception:
                    pass
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk(); root.withdraw(); root.attributes("-topmost", True)
        p = filedialog.askopenfilename(
            title="Choose source video",
            initialdir=(os.environ.get("HC_PICK_INITDIR") or None),
            filetypes=[("Video", {exts!r}), ("All files", "*.*")],
        )
        root.destroy()
        print(p or "")
    """)
    env = dict(os.environ, HC_PICK_INITDIR=initial_dir or "")
    try:
        # -X utf8 + encoding="utf-8": the child prints the chosen path on a
        # piped stdout, which otherwise uses the ANSI codepage — non-ASCII
        # filenames (e.g. Vietnamese diacritics) would crash the helper with
        # UnicodeEncodeError and the picker would fall back to the modal.
        proc = subprocess.run(
            [sys.executable, "-X", "utf8", "-c", helper],
            capture_output=True, text=True, encoding="utf-8", timeout=600, env=env,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    except Exception:
        return None
    if proc.returncode != 0:
        return None
    return (proc.stdout or "").strip()


@app.post("/api/pick-file")
def pick_file(req: PickRequest) -> JSONResponse:
    # Sync def -> Starlette runs it in a threadpool, so the blocking dialog
    # wait doesn't stall the async event loop.
    path = _native_pick(req.initial_dir)
    if path is None:
        raise HTTPException(501, "Native file dialog is unavailable")
    if path and (not Path(path).is_file() or Path(path).suffix.lower() not in VIDEO_EXTS):
        raise HTTPException(400, "Selected file is not a valid video")
    return JSONResponse({"path": path})  # "" => user cancelled


# --------------------------------------------------------------------------
# Filesystem browser — in-app fallback picker (used if the native dialog is
# unavailable). Lets the user pick a source video from any drive/folder.
# --------------------------------------------------------------------------
def _browse_shortcuts() -> List[dict]:
    sc: List[dict] = [{"name": "📁 workspace/raw", "path": str(RAW_DIR.resolve())}]
    home = Path.home()
    sc.append({"name": "🏠 Home", "path": str(home)})
    for sub in ("Videos", "Downloads", "Desktop"):
        d = home / sub
        if d.is_dir():
            sc.append({"name": f"📂 {sub}", "path": str(d)})
    return sc


def _browse_root() -> dict:
    """List drive roots (Windows) or '/' (POSIX)."""
    entries: List[dict] = []
    if os.name == "nt":
        import string
        for letter in string.ascii_uppercase:
            drive = f"{letter}:\\"
            if Path(drive).exists():
                entries.append({"name": drive, "path": drive, "is_dir": True})
    else:
        entries.append({"name": "/", "path": "/", "is_dir": True})
    return {"path": "", "parent": None, "is_root": True,
            "entries": entries, "shortcuts": _browse_shortcuts()}


@app.get("/api/browse")
async def browse(path: str = "") -> JSONResponse:
    path = (path or "").strip().strip('"')
    if not path:
        return JSONResponse(_browse_root())

    p = Path(path)
    try:
        p = p.resolve()
    except Exception:
        raise HTTPException(400, "Invalid path")
    if p.is_file():
        p = p.parent  # given a file -> browse its folder
    if not p.is_dir():
        raise HTTPException(404, "Folder not found")

    dirs: List[dict] = []
    files: List[dict] = []
    try:
        children = sorted(p.iterdir(), key=lambda x: x.name.lower())
    except PermissionError:
        raise HTTPException(403, "No permission to access this folder")
    for child in children:
        try:
            if child.is_dir():
                dirs.append({"name": child.name, "path": str(child), "is_dir": True})
            elif child.is_file() and child.suffix.lower() in VIDEO_EXTS:
                files.append({
                    "name": child.name, "path": str(child), "is_dir": False,
                    "size_mb": round(child.stat().st_size / (1024 * 1024), 1),
                })
        except (PermissionError, OSError):
            continue

    # "" means jump back to the drive/root list; reached at a drive root.
    parent = "" if p.parent == p else str(p.parent)
    return JSONResponse({
        "path": str(p), "parent": parent, "is_root": False,
        "entries": dirs + files, "shortcuts": _browse_shortcuts(),
    })


@app.get("/api/output/{filename}")
async def output_stream(filename: str, request: Request):
    path = _safe_output_path(filename)
    return _stream_file(path, request)


@app.get("/api/download/{filename}")
async def download(filename: str):
    path = _safe_output_path(filename)
    return FileResponse(path, filename=filename,
                        media_type="text/csv" if path.suffix.lower()=='.csv' else "video/mp4")


@app.post("/api/open-folder/{which}")
async def open_folder(which: str) -> JSONResponse:
    """Open the requested folder in the OS file manager.
    Local-only convenience: server runs on the user's machine."""
    folder_map = {
        "output": OUT_DIR,
        "raw": RAW_DIR,
        "projects": PROJ_DIR,
    }
    folder = folder_map.get(which)
    if folder is None:
        raise HTTPException(400, "Unknown folder")
    folder.mkdir(parents=True, exist_ok=True)
    try:
        if os.name == "nt":
            os.startfile(str(folder))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(folder)])
        else:
            subprocess.Popen(["xdg-open", str(folder)])
    except Exception as e:
        raise HTTPException(500, f"Cannot open folder: {e}")
    return JSONResponse({"ok": True, "folder": str(folder)})


@app.get("/api/outputs")
async def list_outputs() -> JSONResponse:
    items = []
    if OUT_DIR.exists():
        for p in sorted(OUT_DIR.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
            if p.is_file() and p.suffix.lower() in VIDEO_EXTS:
                items.append({
                    "name": p.name,
                    "size_mb": round(p.stat().st_size / (1024 * 1024), 1),
                    "mtime": p.stat().st_mtime,
                })
    return JSONResponse({"outputs": items})


# --------------------------------------------------------------------------
# Event ball tracking
# --------------------------------------------------------------------------
class TableCalibration(BaseModel):
    start: float = Field(ge=0, allow_inf_nan=False)
    corners: list[tuple[float, float]] = Field(min_length=4, max_length=4)


class TrailStyle(BaseModel):
    color: str = Field(default="#d6ff4d", pattern=r"^#[0-9a-fA-F]{6}$")
    width: int = Field(default=7, ge=1, le=12)
    opacity: int = Field(default=90, ge=10, le=100)
    ms: int = Field(default=180, ge=50, le=500)
    hidden: list[tuple[float, float]] = Field(default_factory=list, max_length=128)


class Trail(TrailStyle):
    key: str = Field(pattern=r"^[0-9a-f]{64}$")
    enabled: bool = True
    replay: bool = False
    speed: bool = False
    calibrations: list[TableCalibration] = Field(default_factory=list, max_length=1024)


@app.post("/api/ball/speed")
def get_ball_speed(style: Trail):
    try:
        return ball_speed.timeline(ball.load(style.key), style.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


class TrackRequest(BaseModel):
    video: str
    start: float = Field(ge=0, allow_inf_nan=False)
    end: float = Field(gt=0, allow_inf_nan=False)
    mode: str = Field(default="auto", pattern="^(auto|full|manual)$")
    detector: str = Field(default="balltrack", pattern="^(balltrack|blurball|tracknetv3)$")
    region: Optional[tuple[float, float, float, float]] = None
    force: bool = False


@app.post("/api/ball/track")
def start_tracking(req: TrackRequest):
    source = _safe_source_path(req.video)
    duration = render.probe_video(source)["duration"]
    if req.start >= req.end or req.start >= duration or req.end > duration + .1:
        raise HTTPException(400, "Select an event within the source video.")
    if req.mode == "manual":
        if not req.region:
            raise HTTPException(400, "Select the playing area first.")
        x, y, r, b = req.region
        if not (0 <= x < r <= 1 and 0 <= y < b <= 1 and r-x >= .05 and b-y >= .05):
            raise HTTPException(400, "Draw a larger playing area within the frame.")
    else:
        req.region = None
    if not ball.LOCK.acquire(blocking=False):
        raise HTTPException(409, "Another event is already being tracked.")
    job = render.RenderJob(uuid.uuid4().hex[:12], source, [], 1, 0, "", "", "")
    try:
        render.register_job(job)
        threading.Thread(target=ball.run, args=(job, req.start, req.end, req.mode, req.force, req.region, req.detector),
                         daemon=True).start()
    except Exception:
        ball.LOCK.release()
        raise
    return {"job_id": job.job_id}


@app.get("/api/ball/track/{key}")
def get_track(key: str):
    try:
        return ball.load(key)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


class ColorModel(BaseModel):
    """Smart-brightness look the frontend derived from the brightness level
    (+ its frame analysis). Bounds are generous safety rails, not the UI's
    range; see render.derive_color for the real mapping."""
    gain: float = Field(ge=0.5, le=1.6, default=1.0)
    gamma: float = Field(ge=0.5, le=2.0, default=1.0)
    contrast: float = Field(ge=0.7, le=1.4, default=1.0)
    saturation: float = Field(ge=0.0, le=2.0, default=1.0)


class RallyLook(BaseModel):
    """Effective export settings and the single source's editor state."""
    brightness: float = Field(ge=-50, le=50, default=0)
    color: Optional[ColorModel] = None
    brightness_all: Optional[int] = Field(default=None, ge=-50, le=50)
    brightness_auto: bool = False
    source_mode: Optional[Literal["auto", "manual"]] = None
    frame_stats: Optional[dict] = None


class RallyTracking(BaseModel):
    video: str = ""
    area: Optional[tuple[float, float, float, float]] = None
    corners: Optional[list[tuple[float, float]]] = Field(default=None, min_length=4, max_length=4)
    ball_track: TrailStyle
    tracked_only: bool = False


def _source_track(key, source, duration, area):
    if key:
        try:
            track = ball.load(key, source, 0., duration)
            if not track.get('region') or tuple(track['region']) == area:
                return key
        except ValueError:
            pass
    return None


class RallySetup(TableCalibration):
    segmentation: Literal["classic", "experimental"] = "classic"
    skip_lets: bool = True
    output_mode: Optional[Literal["full", "tracked", "both"]] = None
    tracked_only: bool = False
    ball_track: Optional[TrailStyle] = None
    video: str
    look: RallyLook = Field(default_factory=RallyLook)
    highlight_seconds: float = Field(default=auto_rally.DEFAULT_HIGHLIGHT_SECONDS, ge=0, allow_inf_nan=False)
    setup_frame: float = Field(ge=0, allow_inf_nan=False)
    area: tuple[float, float, float, float]
    players: list[tuple[float, float, float, float]] = Field(default_factory=list, max_length=2)
    out_height: int = Field(default=0, ge=0, le=2160)
    track_key: Optional[str] = Field(default=None, pattern=r"^[0-9a-f]{64}$")


def _validate_rally_geometry(req, info, players=()):
    for l,t,r,b in [req.area,*players]:
        if not (0<=l<r<=1 and 0<=t<b<=1 and r-l>=.04 and b-t>=.04):
            raise HTTPException(400, "Draw larger rectangles inside the video.")
    l,t,r,b = req.area
    if not all(l<=x<=r and t<=y<=b for x,y in req.corners):
        raise HTTPException(400, "Include the whole tabletop in the playing area.")
    try:
        ball_speed.pixels_per_metre(req.corners,(info['width'],info['height']))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/auto-rally")
def start_rally(req: RallySetup):
    source = _safe_source_path(req.video)
    info = render.probe_video(source)
    if req.start+.5 > info["duration"] or not req.start <= req.setup_frame < info["duration"]:
        raise HTTPException(400, "Set game 1 start and choose a frame within the match.")
    if req.out_height not in (0,720,1080,1440,2160) or len(req.players) not in (0,2):
        raise HTTPException(400, "Check the output size and optional player zones.")
    _validate_rally_geometry(req, info, req.players)
    # Older tabs express the choice through tracked_only and the trail style.
    mode = req.output_mode
    if mode is None:
        mode = "tracked" if req.tracked_only else ("both" if req.ball_track else "full")
    cfg = req.model_dump(exclude={"look", "tracked_only"})
    cfg['output_mode'] = mode
    cfg['skip_lets'] = req.segmentation == 'experimental' and req.skip_lets
    cfg['ball_track'] = None if mode == 'full' else (req.ball_track or TrailStyle()).model_dump()
    cfg.update(video=source.as_posix(),end=info['duration'],fps=info['fps'],has_audio=info['has_audio'])
    cfg['track_key'] = (None if mode != 'full' else
                        _source_track(req.track_key, source, info['duration'], req.area))
    if not ball.PYTHON.exists() or not (ball.STORE/'models'/'yolo26s-pose.pt').exists():
        raise HTTPException(400, "Run setup-rally.bat first.")
    if not ball.LOCK.acquire(blocking=False):
        raise HTTPException(409, "Ball tracking or rally analysis is already running.")
    try:
        job = render.RenderJob(uuid.uuid4().hex[:12],source,[],.5,0,'','','',out_height=req.out_height)
        render.register_job(job)
        threading.Thread(target=auto_rally.run,args=(job,cfg,PROJ_DIR,req.look.model_dump()),daemon=True).start()
    except Exception:
        ball.LOCK.release()
        raise
    return {"job_id":job.job_id}


class RallyMeasurement(BaseModel):
    serve_review: Optional[dict] = None
    id: int
    serve: float
    finish: float
    duration: float
    confidence: str
    reason: str
    ball_samples: int
    audio_onsets: int


# Projects: save / load / list / delete
class ProjectClip(BaseModel):
    rally: Optional[RallyMeasurement] = None
    trail: Optional[Trail] = None
    start: float
    end: float
    slowmo: bool = True
    video: str = ""  # source video for this clip (multi-source projects)
    brightness: float = 0.0  # per-source brightness percent (-50..+50)
    # Round-trip container like texts/music — no bounds; render requests
    # validate through CropModel instead.
    crop: Optional[dict] = None  # per-source crop {x,y,w,h} fractions
    color: Optional[dict] = None  # derived smart-brightness look (round-trip only)


class ProjectPayload(BaseModel):
    auto_rally: Optional[dict] = None
    name: str
    tournament: str = ""
    player1: str = ""
    player2: str = ""
    intro_seconds: float = 4.0
    slow_percent: int = 50
    video: str = ""
    clips: List[ProjectClip] = []
    source_trails: dict[str, Trail] = Field(default_factory=dict)
    # Stored as-is in the frontend's own shape (camelCase keys) — the project
    # file is a round-trip container, not a render request, so no validation.
    texts: List[dict] = []
    music: Optional[dict] = None
    # "Apply to all sources" brightness (percent); None = per-source mode.
    # Clips already carry the effective per-clip brightness for rendering;
    # this only lets the UI restore the mode on load.
    brightness_all: Optional[int] = None
    # Per-source frame measurements the smart-brightness derivation uses
    # ({path: {p99, sat, mean}}), so a reloaded project previews and renders
    # the same look. Round-trip only.
    source_stats: Optional[dict] = None
    # "Auto for all sources" mode + per-source "auto"/"manual" markers (round-trip only).
    brightness_auto: Optional[bool] = None
    source_modes: Optional[dict] = None


def _safe_project_path(name: str) -> Path:
    if not PROJECT_NAME_RE.match(name):
        raise HTTPException(400, "Project name: letters/numbers/space/_-. only (max 80 chars)")
    p = (PROJ_DIR / f"{name}.json").resolve()
    if PROJ_DIR.resolve() not in p.parents:
        raise HTTPException(400, "Invalid path")
    return p


@app.get("/api/projects")
async def list_projects() -> JSONResponse:
    items = []
    if PROJ_DIR.exists():
        for p in sorted(PROJ_DIR.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
            if p.is_file() and p.suffix.lower() == ".json":
                items.append({
                    "name": p.stem,
                    "size": p.stat().st_size,
                    "mtime": p.stat().st_mtime,
                })
    return JSONResponse({"projects": items})


@app.post("/api/projects")
async def save_project(payload: ProjectPayload) -> JSONResponse:
    name = payload.name.strip()
    if not name:
        raise HTTPException(400, "Project name must not be empty")
    path = _safe_project_path(name)
    data = payload.model_dump()
    data["name"] = name  # normalised
    data["saved_at"] = time.time()
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return JSONResponse({"ok": True, "name": name})


@app.get("/api/projects/{name}")
async def load_project(name: str) -> JSONResponse:
    path = _safe_project_path(name)
    if not path.is_file():
        raise HTTPException(404, "Project not found")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        raise HTTPException(500, f"Failed to read project: {e}")
    return JSONResponse(data)


@app.delete("/api/projects/{name}")
async def delete_project(name: str) -> JSONResponse:
    path = _safe_project_path(name)
    if not path.is_file():
        raise HTTPException(404, "Project not found")
    path.unlink()
    return JSONResponse({"ok": True})


# --------------------------------------------------------------------------
# Render job API
# --------------------------------------------------------------------------
class CropModel(BaseModel):
    """Per-source crop region as fractions of the source frame. Bounds are
    kept loose here — the hard clamp (min size, even pixels, x+w<=1) lives in
    render._crop_pixels so float drift from JSON round-trips never 422s."""
    x: float = Field(ge=0, le=1, default=0.0)
    y: float = Field(ge=0, le=1, default=0.0)
    w: float = Field(ge=0.1, le=1, default=1.0)
    h: float = Field(ge=0.1, le=1, default=1.0)


class ClipModel(BaseModel):
    trail: Optional[Trail] = None
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    slowmo: bool = True
    video: str = ""  # source video for this clip; falls back to RenderRequest.video
    brightness: float = Field(ge=-50, le=50, default=0)  # per-source brightness (%)
    color: Optional[ColorModel] = None  # derived look; None = derive from brightness
    crop: Optional[CropModel] = None  # per-source crop region; None = full frame


class TextOverlayModel(BaseModel):
    text: str = ""
    font: str = "arial"
    bold: bool = False
    italic: bool = False
    size_pct: float = Field(ge=1, le=30, default=6.0)
    color: str = "#ffffff"
    x: float = Field(ge=0, le=1, default=0.5)
    y: float = Field(ge=0, le=1, default=0.85)
    start: Optional[float] = Field(ge=0, default=None)
    end: Optional[float] = Field(ge=0, default=None)
    shadow: bool = True
    box: bool = False
    box_color: str = "#000000"
    box_opacity: float = Field(ge=0, le=1, default=0.45)
    fade: float = Field(ge=0, le=10, default=0.0)


class MusicModel(BaseModel):
    track: str = ""                                          # filename in MUSIC_DIR ("" = no music)
    volume: float = Field(ge=0, le=2, default=0.35)          # music gain (linear)
    original_volume: float = Field(ge=0, le=2, default=1.0)  # original-audio gain
    fade_in: float = Field(ge=0, le=15, default=0.0)
    fade_out: float = Field(ge=0, le=15, default=0.0)
    loop: bool = True
    duck: bool = False


class RenderRequest(BaseModel):
    rally_tracking: Optional[RallyTracking] = None
    video: str = ""  # fallback source for clips that don't specify their own
    clips: List[ClipModel]
    slow_percent: int = Field(ge=10, le=100, default=50)  # 50 = play at 50% speed
    intro_seconds: float = Field(ge=0, le=15, default=4.0)
    tournament: str = ""
    player1: str = ""
    player2: str = ""
    out_height: int = Field(ge=0, le=2160, default=0)  # 0 = native source height
    texts: List[TextOverlayModel] = Field(default_factory=list, max_length=20)
    music: Optional[MusicModel] = None


class ExportClipRequest(BaseModel):
    trail: Optional[Trail] = None
    video: str
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    include_slowmo: bool = False
    slow_percent: int = Field(ge=10, le=100, default=50)
    label: str = ""
    out_height: int = Field(ge=0, le=2160, default=0)  # 0 = native source height
    brightness: float = Field(ge=-50, le=50, default=0)  # per-source brightness (%)
    color: Optional[ColorModel] = None  # derived look; None = derive from brightness
    crop: Optional[CropModel] = None  # per-source crop region; None = full frame


@app.post("/api/export-clip")
async def export_clip(req: ExportClipRequest) -> JSONResponse:
    """Export a single highlight as its own file.
    - include_slowmo=False -> just the real-speed cut
    - include_slowmo=True  -> real-speed + slow-mo (with SLOW MOTION badge)
    """
    if req.end <= req.start:
        raise HTTPException(400, "Invalid clip range")
    video_path = _safe_source_path(req.video)

    clip = render.Clip(start=req.start, end=req.end, slowmo=req.include_slowmo,
                       trail=req.trail.model_dump() if req.trail else None,
                       video_path=video_path, brightness=req.brightness,
                       color=req.color.model_dump() if req.color else None,
                       crop=req.crop.model_dump() if req.crop else None)

    stem = Path(req.video).stem
    raw_label = req.label.strip() or f"t{req.start:.1f}-t{req.end:.1f}"
    label = re.sub(r"[^A-Za-z0-9_\-\.]+", "_", raw_label).strip("_") or "clip"
    mode = "real_slow" if req.include_slowmo else "real"
    output_basename = f"{stem}_{label}_{mode}"

    job = render.RenderJob(
        job_id=uuid.uuid4().hex[:12],
        video_path=video_path,
        clips=[clip],
        slow_ratio=req.slow_percent / 100.0,
        intro_seconds=0.0,           # no intro for single-clip export
        tournament="",
        player1="",
        player2="",
        output_basename=output_basename,
        out_height=req.out_height,
    )
    render.register_job(job)

    t = threading.Thread(target=render.run_job, args=(job,), daemon=True)
    t.start()
    return JSONResponse({"job_id": job.job_id})


class ExportSourceRequest(BaseModel):
    """Export the source video — whole, or only the part From -> To — with its
    per-source look burned in."""
    video: str
    trail: Optional[Trail] = None
    out_height: int = Field(ge=0, le=2160, default=0)  # 0 = native source height
    brightness: float = Field(ge=-50, le=50, default=0)  # per-source brightness (%)
    color: Optional[ColorModel] = None  # derived look; None = derive from brightness
    crop: Optional[CropModel] = None  # per-source crop region; None = full frame
    start: Optional[float] = Field(ge=0, default=None)  # keep from (s); None = from the start
    end: Optional[float] = Field(gt=0, default=None)    # keep up to (s); None = to the end


MIN_PART_SECONDS = 0.5  # shortest part "Export source" accepts


def _time_label(sec: float) -> str:
    """Compact, filename-safe clock for output names: 150 -> '2m30s',
    3725 -> '1h02m05s'. Rounded half-up to whole seconds, like the UI's
    fmtClock (Python's round() would send 12.5 to 12)."""
    total = int(max(0.0, sec) + 0.5)
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h}h{m:02d}m{s:02d}s" if h else f"{m}m{s:02d}s"


@app.post("/api/export-source")
async def export_source(req: ExportSourceRequest) -> JSONResponse:
    """Export the source video as one file — the whole of it, or only the part
    From -> To (`start`/`end`, seconds) — with the same brightness/colour and
    crop the player shows, burned in, at the chosen output resolution.
    No intro, slow-mo or events: this reuses the single-clip pipeline with one
    real-speed clip spanning the kept range, so the look is bit-identical to
    the per-event exports and the main render. The segment is re-encoded, so
    the cut is frame-accurate (not snapped to keyframes).
    """
    video_path = _safe_source_path(req.video)
    info = render.probe_video(video_path)
    duration = float(info.get("duration") or 0.0)
    if duration <= 0.05:
        raise HTTPException(400, "Could not read the source video's duration")

    # Kept range, clamped to the probed duration. A range that covers the whole
    # video is exported exactly like before (`<stem>_full`).
    start = min(float(req.start or 0.0), duration)
    end = duration if req.end is None else min(float(req.end), duration)
    if end - start < MIN_PART_SECONDS:
        raise HTTPException(
            400, f"The part to export is too short or outside the video — keep at "
                 f"least {MIN_PART_SECONDS:g} s between From and To")
    is_part = start > 0.0005 or end < duration - 0.0005
    stem = Path(req.video).stem
    output_basename = (f"{stem}_part_{_time_label(start)}-{_time_label(end)}"
                       if is_part else f"{stem}_full")

    clip = render.Clip(start=start, end=end, slowmo=False,
                       trail=req.trail.model_dump() if req.trail else None,
                       trail_span=(0.0, duration),
                       video_path=video_path, brightness=req.brightness,
                       color=req.color.model_dump() if req.color else None,
                       crop=req.crop.model_dump() if req.crop else None)

    job = render.RenderJob(
        job_id=uuid.uuid4().hex[:12],
        video_path=video_path,
        clips=[clip],
        slow_ratio=0.5,              # unused: no slow-mo segment
        intro_seconds=0.0,           # no intro card
        tournament="",
        player1="",
        player2="",
        output_basename=output_basename,
        out_height=req.out_height,
    )
    render.register_job(job)

    t = threading.Thread(target=render.run_job, args=(job,), daemon=True)
    t.start()
    return JSONResponse({"job_id": job.job_id, "duration": duration,
                         "start": start, "end": end})


@app.post("/api/render")
async def start_render(req: RenderRequest) -> JSONResponse:
    if not req.clips:
        raise HTTPException(400, "No clips selected")

    # Resolve each clip's source video (multi-source). A clip uses its own
    # `video`, falling back to the request-level `video`. Validate + sandbox
    # every distinct path via _safe_raw_path. Cache resolved paths per name.
    resolved: dict = {}

    def resolve(name: str) -> Path:
        name = (name or "").strip()
        if not name:
            raise HTTPException(400, "Clip is missing a source video")
        if name not in resolved:
            resolved[name] = _safe_source_path(name)
        return resolved[name]

    # Validate clip ranges + sources
    clips = []
    for c in req.clips:
        if c.end <= c.start:
            raise HTTPException(400, f"Invalid clip {c.start}-{c.end}")
        src = resolve(c.video or req.video)
        clips.append(render.Clip(start=c.start, end=c.end, slowmo=c.slowmo,
                                 trail=c.trail.model_dump() if c.trail else None,
                                 video_path=src, brightness=c.brightness,
                                 color=c.color.model_dump() if c.color else None,
                                 crop=c.crop.model_dump() if c.crop else None))

    # Text overlays: keep only those with actual content (cap defensively).
    texts = [
        render.TextOverlay(
            text=t.text, font=t.font, bold=t.bold, italic=t.italic,
            size_pct=t.size_pct, color=t.color,
            x=t.x, y=t.y, start=t.start, end=t.end, shadow=t.shadow,
            box=t.box, box_color=t.box_color, box_opacity=t.box_opacity,
            fade=t.fade,
        )
        for t in req.texts if (t.text or "").strip()
    ][:20]

    # Background music (optional): resolve + sandbox the chosen track.
    music = None
    if req.music and (req.music.track or "").strip():
        music_path = _safe_music_path(req.music.track)
        music = render.MusicTrack(
            path=music_path,
            volume=req.music.volume,
            original_volume=req.music.original_volume,
            fade_in=req.music.fade_in,
            fade_out=req.music.fade_out,
            loop=req.music.loop,
            duck=req.music.duck,
        )

    # video_path on the job is just a fallback; use the first clip's source.
    job = render.RenderJob(
        job_id=uuid.uuid4().hex[:12],
        video_path=clips[0].video_path,
        clips=clips,
        slow_ratio=req.slow_percent / 100.0,
        intro_seconds=req.intro_seconds,
        tournament=req.tournament,
        player1=req.player1,
        player2=req.player2,
        out_height=req.out_height,
        texts=texts,
        music=music,
    )
    if req.rally_tracking:
        settings = req.rally_tracking
        cfg = settings.model_dump()
        cfg['output_mode'] = 'tracked' if settings.tracked_only else 'both'
        if bool(settings.area) != bool(settings.corners):
            raise HTTPException(400, "Select both the playing area and the table in Auto Rally.")
        sources = {c.video_path: None for c in clips}
        for source in sources:
            sources[source] = render.probe_video(source)
        if settings.area:
            source = resolve(settings.video) if settings.video else job.video_path
            if source not in sources:
                raise HTTPException(400, "The Auto Rally source is missing from this edit.")
            _validate_rally_geometry(settings, sources[source])
            cfg['video'] = source.as_posix()
        if any(not 0 <= c.start < c.end <= sources[c.video_path]['duration']+.1 for c in clips):
            raise HTTPException(400, "Choose events within their source videos.")
        # A clean copy may keep a speed display, but never a ball trail.
        plain = [replace(c, trail=dict(c.trail, enabled=False) if c.trail and c.trail.get('speed') else None)
                 for c in clips]
        t = threading.Thread(target=auto_rally.export_videos,
                             args=(job, replace(job, clips=plain), clips, cfg, 'Highlight exported'), daemon=True)
    else:
        t = threading.Thread(target=render.run_job, args=(job,), daemon=True)
    render.register_job(job)
    t.start()

    return JSONResponse({"job_id": job.job_id})


@app.get("/api/job/{job_id}")
async def job_status(job_id: str) -> JSONResponse:
    job = render.get_job(job_id)
    if not job:
        raise HTTPException(404, "Unknown job")
    return JSONResponse(_job_payload(job))


@app.post("/api/job/{job_id}/cancel")
async def job_cancel(job_id: str) -> JSONResponse:
    job = render.get_job(job_id)
    if not job:
        raise HTTPException(404, "Unknown job")
    job.cancel.set()
    return JSONResponse({"ok": True})


def _job_payload(job: render.RenderJob) -> dict:
    return {
        "job_id": job.job_id,
        "status": job.status,
        "percent": job.percent,
        "stage": job.stage,
        "message": job.message,
        "output_file": job.output_file,
        "track_id": job.track_id,
        "rally_project": job.rally_project,
        "rally_count": job.rally_count,
        "let_recovery": job.let_recovery,
        "highlight_count": len(job.highlight_indices),
        "highlight_file": job.highlight_file,
        "tracked_highlight_file": job.tracked_highlight_file,
        "error": job.error,
    }


@app.get("/api/progress/{job_id}")
async def progress_stream(job_id: str, request: Request):
    """Server-Sent Events: pushes job state until done/error."""
    job = render.get_job(job_id)
    if not job:
        raise HTTPException(404, "Unknown job")

    async def gen():
        last_payload = None
        while True:
            if await request.is_disconnected():
                return
            current = render.get_job(job_id)
            if current is None:
                yield "event: error\ndata: {}\n\n"
                return
            payload = _job_payload(current)
            if payload != last_payload:
                yield f"data: {json.dumps(payload)}\n\n"
                last_payload = payload
            if current.status in ("done", "error", "cancelled"):
                return
            await asyncio.sleep(0.4)

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


# --------------------------------------------------------------------------
# Lifecycle
# --------------------------------------------------------------------------
@app.on_event("startup")
async def _startup():
    # Wipe temp from any previous crashed run.
    render.cleanup_temp()


@app.on_event("shutdown")
async def _shutdown():
    render.cleanup_temp()

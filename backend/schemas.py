"""Request and saved-project models. Editor metadata is kept separate from render validation."""
from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, Field

from .auto_rally import DEFAULT_HIGHLIGHT_SECONDS


class PickRequest(BaseModel):
    initial_dir: str = ""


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


class TrackRequest(BaseModel):
    video: str
    start: float = Field(ge=0, allow_inf_nan=False)
    end: float = Field(gt=0, allow_inf_nan=False)
    mode: str = Field(default="auto", pattern="^(auto|full|manual)$")
    detector: str = Field(default="balltrack", pattern="^(balltrack|blurball|tracknetv3)$")
    region: Optional[tuple[float, float, float, float]] = None
    force: bool = False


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


class RallySetup(TableCalibration):
    segmentation: Literal["classic", "experimental"] = "classic"
    skip_lets: bool = True
    output_mode: Optional[Literal["full", "tracked", "both"]] = None
    tracked_only: bool = False
    ball_track: Optional[TrailStyle] = None
    video: str
    look: RallyLook = Field(default_factory=RallyLook)
    highlight_seconds: float = Field(default=DEFAULT_HIGHLIGHT_SECONDS, ge=0, allow_inf_nan=False)
    setup_frame: float = Field(ge=0, allow_inf_nan=False)
    area: tuple[float, float, float, float]
    players: list[tuple[float, float, float, float]] = Field(default_factory=list, max_length=2)
    out_height: int = Field(default=0, ge=0, le=2160)
    track_key: Optional[str] = Field(default=None, pattern=r"^[0-9a-f]{64}$")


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

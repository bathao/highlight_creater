"""Publish completed files without exposing a partial project or video."""
from itertools import count
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


def _publish_new(staged: Path, target: Path) -> None:
    """Atomically claim a new name on the same volume. Never replace a user file."""
    if os.name == "nt":
        staged.rename(target)  # Windows raises FileExistsError on collision.
    else:
        os.link(staged, target)
        staged.unlink()


def write_project(path: Path, data: dict, *, overwrite: bool = False) -> None:
    """An explicit editor save can replace a project. Generated projects cannot."""
    with NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as file:
        staged = Path(file.name)
    try:
        staged.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False),
                          encoding="utf8")
        if overwrite:
            staged.replace(path)
        else:
            _publish_new(staged, path)
    finally:
        staged.unlink(missing_ok=True)


def publish_video(staged: Path, target: Path) -> Path:
    """Keep both exports when two jobs finish with the same timestamp."""
    for index in count(1):
        name = target if index == 1 else target.with_name(f"{target.stem}_{index}{target.suffix}")
        try:
            _publish_new(staged, name)
            return name
        except FileExistsError:
            continue

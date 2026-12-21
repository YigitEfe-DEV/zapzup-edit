"""Shared subprocess and media helpers for zapzup-edit scripts."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any, List, Sequence


def require_tools() -> None:
    """Fail with an actionable message when FFmpeg tools are unavailable."""
    missing = [name for name in ("ffmpeg", "ffprobe") if shutil.which(name) is None]
    if missing:
        raise RuntimeError("Required executable(s) not found: " + ", ".join(missing))


def run(command: Sequence[str], dry_run: bool = False) -> None:
    """Print or execute an argument-vector command without a shell."""
    print(subprocess.list2cmdline(list(command)))
    if not dry_run:
        subprocess.run(list(command), check=True)


def probe(path: str) -> dict[str, Any]:
    """Return ffprobe JSON for a media path."""
    require_tools()
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", path],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout)


def has_audio(path: str) -> bool:
    """Whether the media has an audio stream."""
    return any(s.get("codec_type") == "audio" for s in probe(path).get("streams", []))


def safe_output(source: str, output: str) -> None:
    """Reject paths that would overwrite an input."""
    target = Path(output).resolve()
    if target == Path(source).resolve():
        raise ValueError("Output path must differ from input path")


def filter_path(path: str) -> str:
    """Escape a filesystem path for FFmpeg filter arguments."""
    return (
        path.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace(",", "\\,")
        .replace("[", "\\[")
        .replace("]", "\\]")
    )


def atempo_chain(speed: float) -> str:
    """Create legal atempo stages for any positive speed."""
    if speed <= 0:
        raise ValueError("speed must be greater than zero")
    factors: List[float] = []
    while speed > 2:
        factors.append(2.0)
        speed /= 2
    while speed < 0.5:
        factors.append(0.5)
        speed /= 0.5
    factors.append(speed)
    return ",".join("atempo={:.8g}".format(x) for x in factors)

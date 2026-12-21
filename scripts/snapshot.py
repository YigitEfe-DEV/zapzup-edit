#!/usr/bin/env python3
"""Build a labeled contact sheet PNG from a video, for visual verification.

Frames are taken at evenly spaced times (--count) or at given times (--times).
Each tile gets its timestamp drawn in the corner; the tiles are joined into one
grid image that an agent or a person can inspect at a glance.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import probe, require_tools, safe_output  # noqa: E402

EPILOG = """examples:
  snapshot.py final.mp4 sheet.png --count 12
  snapshot.py final.mp4 cuts.png --times 3.2,3.4,9.8 --cols 3 --width 480
  snapshot.py final.mp4 sheet.png --count 6 --frames-dir frames/
"""


def pick_times(duration: float, count: Optional[int], times: Optional[str]) -> List[float]:
    """Return the timestamps to capture, validated against the media duration."""
    if times:
        try:
            chosen = [float(x) for x in times.split(",") if x.strip()]
        except ValueError as exc:
            raise ValueError("--times must be comma-separated seconds, e.g. 1.5,3,10") from exc
    else:
        n = 9 if count is None else count
        if n < 1:
            raise ValueError("--count must be at least 1")
        # Sample the middle of n equal slices: never the exact first or last frame.
        chosen = [duration * (i + 0.5) / n for i in range(n)]
    if not chosen:
        raise ValueError("no timestamps to capture")
    bad = [t for t in chosen if t < 0 or t >= duration]
    if bad:
        raise ValueError("times outside 0..{:.2f}s: {}".format(duration, ", ".join(map(str, bad))))
    return chosen


def grab_frame(src: str, timestamp: float, width: int, dest: Path) -> None:
    """Write one scaled, labeled frame; fall back to no label if drawtext is missing."""
    label = "{:.2f}s".format(timestamp).replace(":", r"\:")
    scale = "scale={}:-2".format(width)
    labeled = (
        scale + ",drawtext=text='{}':x=8:y=8:fontsize={}:fontcolor=white"
        ":box=1:boxcolor=black@0.6:boxborderw=4".format(label, max(12, width // 14))
    )
    base = [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-ss",
        "{:.3f}".format(timestamp),
        "-i",
        src,
        "-frames:v",
        "1",
        "-update",
        "1",
    ]
    result = subprocess.run(base + ["-vf", labeled, str(dest)], capture_output=True, text=True)
    if result.returncode != 0 or not dest.exists():
        result = subprocess.run(base + ["-vf", scale, str(dest)], capture_output=True, text=True)
    if result.returncode != 0 or not dest.exists():
        raise RuntimeError(
            "could not extract frame at {:.2f}s: {}".format(
                timestamp, result.stderr.strip().splitlines()[-1:] or "unknown error"
            )
        )


def build_sheet(frames: List[Path], cols: int, output: str) -> None:
    """Join same-sized frames into a grid with xstack (pads the last row with black)."""
    n = len(frames)
    cols = min(cols, n)
    cmd = ["ffmpeg", "-v", "error", "-y"]
    for frame in frames:
        cmd += ["-i", str(frame)]
    if n == 1:
        cmd += ["-frames:v", "1", "-update", "1", output]
    else:
        # Layout positions use the first tile's size: all tiles share width, and
        # frames of one video share height.
        layout = "|".join(
            "{}_{}".format(
                "+".join(["w0"] * (i % cols)) or "0",
                "+".join(["h0"] * (i // cols)) or "0",
            )
            for i in range(n)
        )
        graph = "{}xstack=inputs={}:layout={}:fill=black".format(
            "".join("[{}:v]".format(i) for i in range(n)), n, layout
        )
        cmd += ["-filter_complex", graph, "-frames:v", "1", "-update", "1", output]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError("contact sheet failed: " + result.stderr.strip()[-400:])


def main(argv: Optional[List[str]] = None) -> int:
    """Parse arguments, extract frames and write the contact sheet."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("input", help="video file")
    parser.add_argument("output", help="contact sheet PNG to write")
    parser.add_argument("--count", type=int, help="number of evenly spaced frames (default 9)")
    parser.add_argument("--times", help="comma-separated seconds; overrides --count")
    parser.add_argument("--cols", type=int, default=3, help="tiles per row (default 3)")
    parser.add_argument("--width", type=int, default=320, help="tile width in px (default 320)")
    parser.add_argument("--frames-dir", help="also keep the individual frames here")
    args = parser.parse_args(argv)

    try:
        require_tools()
        safe_output(args.input, args.output)
        if args.cols < 1 or args.width < 16:
            raise ValueError("--cols must be >= 1 and --width >= 16")
        info = probe(args.input)
        duration = float(info.get("format", {}).get("duration") or 0)
        if duration <= 0:
            raise ValueError("could not read a duration from " + args.input)
        times = pick_times(duration, args.count, args.times)
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)

        with tempfile.TemporaryDirectory() as temp:
            frames: List[Path] = []
            for i, timestamp in enumerate(times):
                dest = Path(temp) / "f{:03d}.png".format(i)
                grab_frame(args.input, timestamp, args.width - args.width % 2, dest)
                frames.append(dest)
            build_sheet(frames, args.cols, args.output)
            if args.frames_dir:
                keep = Path(args.frames_dir)
                keep.mkdir(parents=True, exist_ok=True)
                for i, frame in enumerate(frames):
                    shutil.copy(frame, keep / "frame_{:03d}_{:.2f}s.png".format(i, times[i]))
        print("wrote {} ({} frames)".format(args.output, len(times)))
        return 0
    except (ValueError, RuntimeError, OSError, subprocess.CalledProcessError) as exc:
        print("snapshot: error: {}".format(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

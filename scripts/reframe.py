#!/usr/bin/env python3
"""Reframe a video to a target aspect ratio."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import run, safe_output


def main() -> int:
    """Build and run a validated FFmpeg reframe command."""
    p = argparse.ArgumentParser(
        description=__doc__,
        epilog="Example: reframe.py in.mp4 reel.mp4 --aspect 9:16 --mode blur-pad",
    )
    p.add_argument("input")
    p.add_argument("output")
    p.add_argument("--aspect", default="9:16", help="9:16, 1:1, 4:5, 16:9, or W:H")
    p.add_argument("--width", type=int, help="output width; default 1080 (1920 for 16:9)")
    p.add_argument("--mode", choices=("crop", "blur-pad", "pad"), default="blur-pad")
    p.add_argument("--x-center", type=float, default=0.5)
    p.add_argument("--y-center", type=float, default=0.5)
    p.add_argument("--pad-color", default="black")
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args()
    try:
        safe_output(a.input, a.output)
        rw, rh = map(float, a.aspect.split(":"))
        if min(rw, rh) <= 0 or a.width is not None and a.width < 2:
            raise ValueError("aspect and width must be positive")
        if not 0 <= a.x_center <= 1 or not 0 <= a.y_center <= 1:
            raise ValueError("centers must be between 0 and 1")
        width = a.width or (1920 if rw / rh > 1.5 else 1080)
        width -= width % 2
        height = int(round(width * rh / rw))
        height -= height % 2
        if a.mode == "crop":
            vf = "crop='min(iw,ih*{:.8g})':'min(ih,iw/{:.8g})':(iw-ow)*{:.8g}:(ih-oh)*{:.8g},scale={}:{}".format(
                rw / rh, rw / rh, a.x_center, a.y_center, width, height
            )
        elif a.mode == "pad":
            vf = "scale={}:{}:force_original_aspect_ratio=decrease,pad={}:{}:(ow-iw)/2:(oh-ih)/2:color={}".format(
                width, height, width, height, a.pad_color
            )
        else:
            vf = "split[bg][fg];[bg]scale={}:{}:force_original_aspect_ratio=increase,crop={}:{},boxblur=20:10[blur];[fg]scale={}:{}:force_original_aspect_ratio=decrease[fit];[blur][fit]overlay=(W-w)/2:(H-h)/2".format(
                width, height, width, height, width, height
            )
        run(
            [
                "ffmpeg",
                "-y",
                "-i",
                a.input,
                "-vf",
                vf,
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "copy",
                a.output,
            ],
            a.dry_run,
        )
        return 0
    except Exception as exc:
        print("reframe: {}".format(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

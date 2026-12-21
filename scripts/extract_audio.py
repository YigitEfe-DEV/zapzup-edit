#!/usr/bin/env python3
"""Extract and optionally process audio from a media file."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import run, safe_output


def main() -> int:
    """Validate audio options and invoke FFmpeg."""
    p = argparse.ArgumentParser(
        description=__doc__,
        epilog="Example: extract_audio.py clip.mp4 voice.wav --start 2 --end 12 --mono",
    )
    p.add_argument("input")
    p.add_argument("output")
    p.add_argument("--start", type=float)
    p.add_argument("--end", type=float)
    p.add_argument("--mono", action="store_true")
    p.add_argument("--rate", type=int)
    p.add_argument("--normalize", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args()
    try:
        safe_output(a.input, a.output)
        ext = Path(a.output).suffix.lower()
        codecs = {
            ".wav": ["-c:a", "pcm_s16le"],
            ".mp3": ["-c:a", "libmp3lame"],
            ".m4a": ["-c:a", "aac"],
            ".flac": ["-c:a", "flac"],
        }
        if ext not in codecs:
            raise ValueError("output extension must be wav, mp3, m4a, or flac")
        if a.start is not None and a.start < 0 or a.end is not None and a.end <= 0:
            raise ValueError("start/end must be positive")
        if a.start is not None and a.end is not None and a.end <= a.start:
            raise ValueError("end must be later than start")
        cmd = ["ffmpeg", "-y"]
        if a.start is not None:
            cmd += ["-ss", str(a.start)]
        cmd += ["-i", a.input]
        if a.end is not None:
            cmd += ["-t", str(a.end - (a.start or 0))]
        filters = []
        if a.mono:
            filters.append("pan=mono|c0=0.5*c0+0.5*c1")
        if a.rate:
            filters.append("aresample={}".format(a.rate))
        if a.normalize:
            filters.append("loudnorm=I=-16:TP=-1.5:LRA=11")
        if filters:
            cmd += ["-af", ",".join(filters)]
        cmd += codecs[ext] + [a.output]
        run(cmd, a.dry_run)
        return 0
    except Exception as exc:
        print("extract_audio: {}".format(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

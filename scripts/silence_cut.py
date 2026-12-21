#!/usr/bin/env python3
"""Detect silent regions and export edit segments or render a silence-cut video."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common  # noqa: E402


def media_duration(path: str) -> float:
    """Return the media duration reported by ffprobe."""
    data = _common.probe(path)
    return float(data.get("format", {}).get("duration", 0.0))


def detect_silences(path: str, threshold: float, minimum: float) -> List[Tuple[float, float]]:
    """Run silencedetect and return intervals meeting the requested duration."""
    command = [
        "ffmpeg",
        "-hide_banner",
        "-i",
        path,
        "-af",
        "silencedetect=noise={}dB:d={}".format(threshold, minimum),
        "-f",
        "null",
        "-",
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    log = result.stderr
    starts = [float(value) for value in re.findall(r"silence_start:\s*(-?[\d.]+)", log)]
    ends = [float(value) for value in re.findall(r"silence_end:\s*(-?[\d.]+)", log)]
    intervals: List[Tuple[float, float]] = []
    for index, start in enumerate(starts):
        end = ends[index] if index < len(ends) else float("inf")
        intervals.append((start, end))
    if result.returncode:
        raise RuntimeError("FFmpeg could not analyze the input audio")
    return intervals


def keep_segments(
    duration: float, silences: Sequence[Tuple[float, float]], padding: float, min_keep: float
) -> List[Tuple[float, float]]:
    """Invert padded silence intervals and return usable source intervals."""
    clipped = []
    for start, end in silences:
        start = max(0.0, min(duration, start + padding))
        end = max(0.0, min(duration, end - padding))
        if end > start:
            clipped.append((start, end))
    clipped.sort()
    merged: List[List[float]] = []
    for start, end in clipped:
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    result: List[Tuple[float, float]] = []
    cursor = 0.0
    for start, end in merged:
        if start - cursor >= min_keep:
            result.append((cursor, start))
        cursor = max(cursor, end)
    if duration - cursor >= min_keep:
        result.append((cursor, duration))
    return result


def render_command(source: str, output: str, segments: Sequence[Tuple[float, float]]) -> List[str]:
    """Build an accurate trim-and-concat FFmpeg command."""
    filters = []
    labels = []
    for index, (start, end) in enumerate(segments):
        filters.append(
            "[0:v]trim=start={:.6f}:end={:.6f},setpts=PTS-STARTPTS[v{}]".format(start, end, index)
        )
        filters.append(
            "[0:a]atrim=start={:.6f}:end={:.6f},asetpts=PTS-STARTPTS[a{}]".format(start, end, index)
        )
        labels.append("[v{}][a{}]".format(index, index))
    filters.append("{}concat=n={}:v=1:a=1[outv][outa]".format("".join(labels), len(segments)))
    return [
        "ffmpeg",
        "-hide_banner",
        "-v",
        "error",
        "-y",
        "-i",
        source,
        "-filter_complex",
        ";".join(filters),
        "-map",
        "[outv]",
        "-map",
        "[outa]",
        "-c:v",
        "libx264",
        "-crf",
        "20",
        "-c:a",
        "aac",
        output,
    ]


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line parser."""
    parser = argparse.ArgumentParser(
        description="Remove silent intervals from a video or export kept segments.",
        epilog="Examples: silence_cut.py input.mp4 --segments-json cuts.json; "
        "silence_cut.py input.mp4 edited.mp4 --threshold -32",
    )
    parser.add_argument("input", help="video or audio/video input")
    parser.add_argument("output", nargs="?", help="rendered video output path")
    parser.add_argument("--threshold", type=float, default=-35.0, metavar="DB")
    parser.add_argument("--min-silence", type=float, default=0.5, metavar="SECONDS")
    parser.add_argument("--padding", type=float, default=0.12, metavar="SECONDS")
    parser.add_argument("--min-keep", type=float, default=0.2, metavar="SECONDS")
    parser.add_argument("--segments-json", metavar="PATH", help="write kept intervals as JSON")
    parser.add_argument("--emit-edl", metavar="PATH", help="write the kept intervals as an EDL")
    parser.add_argument(
        "--dry-run", action="store_true", help="print render command without running it"
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run silence detection and perform the selected output action."""
    args = build_parser().parse_args(argv)
    try:
        _common.require_tools()
        if not _common.has_audio(args.input):
            raise ValueError("Input has no audio stream; silence detection requires audio")
        if args.min_silence < 0 or args.padding < 0 or args.min_keep < 0:
            raise ValueError("Duration options must be zero or greater")
        if sum(bool(x) for x in (args.output, args.segments_json, args.emit_edl)) != 1:
            raise ValueError("Choose exactly one of OUTPUT, --segments-json, or --emit-edl")
        duration = media_duration(args.input)
        silences = detect_silences(args.input, args.threshold, args.min_silence)
        segments = keep_segments(duration, silences, args.padding, args.min_keep)
        rows = [{"source": "source", "start": start, "end": end} for start, end in segments]
        if args.segments_json:
            _common.safe_output(args.input, args.segments_json)
            Path(args.segments_json).write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
        elif args.emit_edl:
            _common.safe_output(args.input, args.emit_edl)
            edl: Dict[str, Any] = {
                "inputs": [{"id": "source", "path": str(Path(args.input).resolve())}],
                "segments": rows,
            }
            Path(args.emit_edl).write_text(json.dumps(edl, indent=2) + "\n", encoding="utf-8")
        else:
            _common.safe_output(args.input, args.output)
            if not segments:
                raise ValueError("Input contains no keepable audio; no video was rendered")
            command = render_command(args.input, args.output, segments)
            print(
                "Original duration: {:.2f}s; new duration: {:.2f}s; cuts: {}".format(
                    duration, sum(end - start for start, end in segments), max(0, len(segments) - 1)
                )
            )
            _common.run(command, dry_run=args.dry_run)
        if args.output is None:
            print(
                "Original duration: {:.2f}s; kept duration: {:.2f}s; cuts: {}".format(
                    duration, sum(end - start for start, end in segments), max(0, len(segments) - 1)
                )
            )
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        print("silence_cut.py: {}".format(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Report compact media metadata as JSON or a readable summary."""

import argparse
import json
import sys
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import probe


def main() -> int:
    """Parse arguments, probe the input, and print the selected report."""
    parser = argparse.ArgumentParser(
        description=__doc__, epilog="Example: probe.py clip.mp4 --human"
    )
    parser.add_argument("input", help="media file to inspect")
    parser.add_argument("--human", action="store_true", help="print a readable summary")
    args = parser.parse_args()
    try:
        raw = probe(args.input)
        streams = raw.get("streams", [])
        video = next((s for s in streams if s.get("codec_type") == "video"), None)
        audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
        rotation = int((video or {}).get("tags", {}).get("rotate", 0))
        for item in (video or {}).get("side_data_list", []):
            if "rotation" in item:
                rotation = int(item["rotation"])
        w, h = (video or {}).get("width"), (video or {}).get("height")
        dw, dh = (h, w) if abs(rotation) % 180 == 90 and w and h else (w, h)
        try:
            fps = round(float(Fraction((video or {}).get("avg_frame_rate", "0/1"))), 3)
        except (ValueError, ZeroDivisionError):
            fps = 0.0
        duration = float(raw.get("format", {}).get("duration", 0) or 0)
        result = {
            "path": str(Path(args.input).resolve()),
            "duration": duration,
            "size_bytes": int(raw.get("format", {}).get("size", 0) or 0),
            "bitrate": int(raw.get("format", {}).get("bit_rate", 0) or 0),
            "container": raw.get("format", {}).get("format_name"),
            "video": (
                None
                if not video
                else {
                    "codec": video.get("codec_name"),
                    "width": w,
                    "height": h,
                    "display_width": dw,
                    "display_height": dh,
                    "fps": fps,
                    "pix_fmt": video.get("pix_fmt"),
                    "frames": int(video.get("nb_frames", 0) or 0),
                }
            ),
            "audio": (
                None
                if not audio_stream
                else {
                    "codec": audio_stream.get("codec_name"),
                    "channels": audio_stream.get("channels"),
                    "sample_rate": int(audio_stream.get("sample_rate", 0) or 0),
                    "bitrate": int(audio_stream.get("bit_rate", 0) or 0),
                }
            ),
            "rotation": rotation,
            "has_audio": audio_stream is not None,
        }
        if args.human:
            print("{path}\n{duration:.2f}s | {size_bytes} bytes | {container}\n".format(**result))
            print(
                "Video: {}".format(
                    "none"
                    if not video
                    else "{} {}x{} (display {}x{}) @ {} fps".format(
                        video.get("codec_name"), w, h, dw, dh, fps
                    )
                )
            )
            print(
                "Audio: {}".format(
                    "none"
                    if not audio_stream
                    else "{} {}ch {}Hz".format(
                        audio_stream.get("codec_name"),
                        audio_stream.get("channels"),
                        audio_stream.get("sample_rate"),
                    )
                )
            )
        else:
            print(json.dumps(result, separators=(",", ":")))
        return 0
    except Exception as exc:
        print("probe: {}".format(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

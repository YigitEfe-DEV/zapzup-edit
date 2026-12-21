#!/usr/bin/env python3
"""Print compact technical metadata for a media file."""
import argparse
import json
from fractions import Fraction
import sys
from _common import probe


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, epilog="Example: probe.py clip.mp4 --human")
    parser.add_argument("input", help="video or audio file")
    parser.add_argument("--human", action="store_true", help="print a readable summary")
    args = parser.parse_args()
    try:
        data = probe(args.input)
        video = next((s for s in data["streams"] if s.get("codec_type") == "video"), {})
        audio = next((s for s in data["streams"] if s.get("codec_type") == "audio"), {})
        fps = video.get("avg_frame_rate", "0/1")
        try:
            fps = round(float(Fraction(fps)), 3)
        except (ValueError, ZeroDivisionError):
            fps = 0
        rotation = int(video.get("tags", {}).get("rotate", 0))
        result = {"duration": float(data.get("format", {}).get("duration", 0)),
                  "size_bytes": int(data.get("format", {}).get("size", 0)), "fps": fps,
                  "video_codec": video.get("codec_name"), "width": video.get("width"),
                  "height": video.get("height"), "bitrate": int(data.get("format", {}).get("bit_rate", 0)),
                  "audio_codec": audio.get("codec_name"), "audio_channels": audio.get("channels"),
                  "audio_sample_rate": int(audio.get("sample_rate", 0) or 0), "rotation": rotation}
        print(("Duration {duration:.2f}s | {width}x{height} @ {fps} fps | video {video_codec} | audio {audio_codec} {audio_channels}ch".format(**{k: result.get(k) or "-" for k in ("duration", "width", "height", "fps", "video_codec", "audio_codec", "audio_channels")})) if args.human else json.dumps(result, indent=2))
        return 0
    except Exception as exc:
        print("probe: {}".format(exc), file=sys.stderr); return 1

if __name__ == "__main__":
    raise SystemExit(main())

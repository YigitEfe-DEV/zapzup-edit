#!/usr/bin/env python3
"""Normalize and concatenate video clips, optionally with crossfades."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import probe, run


def main() -> int:
    """Normalize input streams and join them with the concat filter."""
    p = argparse.ArgumentParser(
        description=__doc__,
        epilog="Example: concat.py a.mp4 b.mov c.mp4 joined.mp4 --width 1280 --height 720 --xfade 0.5",
    )
    p.add_argument("inputs", nargs="+", help="input clips followed by output path")
    p.add_argument("--width", type=int)
    p.add_argument("--height", type=int)
    p.add_argument("--mode", choices=("pad", "blur-pad", "crop"), default="pad")
    p.add_argument("--fps", type=float, default=30)
    p.add_argument("--xfade", type=float, default=0)
    p.add_argument("--transition", default="fade")
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args()
    try:
        if len(a.inputs) < 3:
            raise ValueError("provide at least two input clips and an output")
        sources, output = a.inputs[:-1], a.inputs[-1]
        if Path(output).resolve() in [Path(x).resolve() for x in sources]:
            raise ValueError("output path must differ from every input")
        first = probe(sources[0])
        v = next(s for s in first["streams"] if s.get("codec_type") == "video")
        width, height = a.width or v["width"], a.height or v["height"]
        width -= width % 2
        height -= height % 2
        if a.fps <= 0 or a.xfade < 0:
            raise ValueError("fps must be positive and xfade cannot be negative")
        cmd = ["ffmpeg", "-y"]
        for src in sources:
            cmd += ["-i", src]
        filters = []
        has = []
        durations = []
        for i, src in enumerate(sources):
            data = probe(src)
            durations.append(float(data["format"].get("duration", 0)))
            aud = any(s.get("codec_type") == "audio" for s in data["streams"])
            has.append(aud)
            if a.mode == "crop":
                vf = "scale={}:{}:force_original_aspect_ratio=increase,crop={}:{},setsar=1".format(
                    width, height, width, height
                )
            elif a.mode == "blur-pad":
                vf = None
            else:
                vf = "scale={}:{}:force_original_aspect_ratio=decrease,pad={}:{}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1".format(
                    width, height, width, height
                )
            if vf is None:
                # Blurred, cropped copy fills the frame; the fitted clip sits on top.
                filters.append(
                    "[{i}:v]split=2[bg{i}][fg{i}];[bg{i}]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},boxblur=20:2[bgb{i}];[fg{i}]scale={w}:{h}:force_original_aspect_ratio=decrease[fgs{i}];[bgb{i}][fgs{i}]overlay=(W-w)/2:(H-h)/2,setsar=1,fps={fps},format=yuv420p,setpts=PTS-STARTPTS[v{i}]".format(
                        i=i, w=width, h=height, fps=a.fps
                    )
                )
            else:
                filters.append(
                    "[{}:v]{},fps={},format=yuv420p,setpts=PTS-STARTPTS[v{}]".format(
                        i, vf, a.fps, i
                    )
                )
            if aud:
                filters.append(
                    "[{}:a]aresample=48000,aformat=channel_layouts=stereo,asetpts=PTS-STARTPTS[a{}]".format(
                        i, i
                    )
                )
            else:
                filters.append(
                    "anullsrc=r=48000:cl=stereo,atrim=duration={},asetpts=PTS-STARTPTS[a{}]".format(
                        durations[-1], i
                    )
                )
        if a.xfade:
            # Sequential xfade offsets subtract all prior transition durations.
            current_v, current_a = "v0", "a0"
            elapsed = durations[0]
            for i in range(1, len(sources)):
                next_v, next_a = "vx{}".format(i), "ax{}".format(i)
                filters.append(
                    "[{}][v{}]xfade=transition={}:duration={}:offset={}[{}]".format(
                        current_v, i, a.transition, a.xfade, elapsed - a.xfade, next_v
                    )
                )
                filters.append("[{}][a{}]acrossfade=d={}[{}]".format(current_a, i, a.xfade, next_a))
                elapsed += durations[i] - a.xfade
                current_v, current_a = next_v, next_a
            outputs = "[{}][{}]".format(current_v, current_a)
        else:
            inputs = "".join("[v{}][a{}]".format(i, i) for i in range(len(sources)))
            filters.append("{}concat=n={}:v=1:a=1[outv][outa]".format(inputs, len(sources)))
            outputs = "[outv][outa]"
        cmd += [
            "-filter_complex",
            ";".join(filters),
            "-map",
            outputs[0 : outputs.index("][") + 1],
            "-map",
            outputs[outputs.index("][") + 1 :],
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            output,
        ]
        run(cmd, a.dry_run)
        return 0
    except Exception as exc:
        print("concat: {}".format(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

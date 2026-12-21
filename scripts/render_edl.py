#!/usr/bin/env python3
"""Render a multi-source edit decision list with FFmpeg."""

from __future__ import annotations

import argparse
import json
import math
import re
import shlex
import sys
import tempfile
from pathlib import Path
from typing import Any

SCRIPT_DIR = str(Path(__file__).resolve().parent)
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from _common import atempo_chain, filter_path, probe, require_tools, run, safe_output


def _number(value: Any, name: str) -> float:
    """Convert a value to a finite float with an actionable validation error."""
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("{} must be numeric".format(name)) from exc
    if not math.isfinite(result):
        raise ValueError("{} must be finite".format(name))
    return result


def validate(edl: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, str], dict[str, Any]]:
    """Validate EDL structure and source bounds, returning indexed media metadata."""
    inputs = edl.get("inputs")
    if not isinstance(inputs, list) or not inputs:
        raise ValueError("EDL requires a non-empty 'inputs' list")
    indexed: dict[str, str] = {}
    for item in inputs:
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("id"), str)
            or not isinstance(item.get("path"), str)
        ):
            raise ValueError("Each input needs string 'id' and 'path'")
        if not item["id"]:
            raise ValueError("Input id must not be empty")
        if item["id"] in indexed:
            raise ValueError("Duplicate input id: {}".format(item["id"]))
        if not Path(item["path"]).is_file():
            raise ValueError("Input file does not exist: {}".format(item["path"]))
        indexed[item["id"]] = item["path"]
    segments = edl.get("segments")
    if not isinstance(segments, list) or not segments:
        raise ValueError("EDL 'segments' must be a non-empty list")
    metadata: dict[str, Any] = {}
    for key, path in indexed.items():
        try:
            info = probe(path)
        except Exception as exc:
            raise ValueError("Could not probe input {!r}: {}".format(key, exc)) from exc
        metadata[key] = info
    for i, seg in enumerate(segments):
        if not isinstance(seg, dict):
            raise ValueError("segments[{}] must be an object".format(i))
        sid = seg.get("source")
        if sid not in indexed:
            raise ValueError("segments[{}].source references unknown input {!r}".format(i, sid))
        start = _number(seg.get("start"), "segments[{}].start".format(i))
        end = _number(seg.get("end"), "segments[{}].end".format(i))
        speed = _number(seg.get("speed", 1), "segments[{}].speed".format(i))
        if start < 0 or end <= start or speed <= 0:
            raise ValueError("segments[{}] requires 0 <= start < end and speed > 0".format(i))
        duration = float(metadata[sid].get("format", {}).get("duration", 0))
        if end > duration + 0.05:
            raise ValueError(
                "segments[{}].end {:.3f}s exceeds source {!r} duration {:.3f}s".format(
                    i, end, sid, duration
                )
            )
        seg["source"] = sid
    canvas = edl.get("output")
    if not isinstance(canvas, dict):
        raise ValueError("EDL requires an 'output' object")
    try:
        width, height = int(canvas["width"]), int(canvas["height"])
        fps = _number(canvas["fps"], "output.fps")
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("output requires positive width, height, and fps") from exc
    if width <= 0 or height <= 0 or fps <= 0:
        raise ValueError("output width, height, and fps must be positive")
    if canvas.get("fit", "crop") not in ("crop", "pad", "blur-pad"):
        raise ValueError("output.fit must be crop, pad, or blur-pad")
    transitions = _get_transitions(edl, segments)
    durations = [
        (float(seg["end"]) - float(seg["start"])) / float(seg.get("speed", 1)) for seg in segments
    ]
    for i, trans in enumerate(transitions):
        if trans is None:
            continue
        duration = _number(trans.get("duration"), "transition {} duration".format(i))
        if duration <= 0:
            raise ValueError("transition {} duration must be greater than zero".format(i))
        if duration >= min(durations[i], durations[i + 1]):
            raise ValueError(
                "transition {} duration overlaps longer than an adjacent segment".format(i)
            )
        if not isinstance(trans.get("type"), str) or not re.fullmatch(
            r"[A-Za-z0-9_]+", trans["type"]
        ):
            raise ValueError("transition {} requires a type".format(i))
    for i, zoom in enumerate(edl.get("zooms", [])):
        if not isinstance(zoom, dict):
            raise ValueError("zooms[{}] must be an object".format(i))
        start = _number(zoom.get("start"), "zooms[{}].start".format(i))
        end = _number(zoom.get("end"), "zooms[{}].end".format(i))
        factor = _number(zoom.get("factor"), "zooms[{}].factor".format(i))
        if start < 0 or end <= start or factor < 1:
            raise ValueError("zooms[{}] requires 0 <= start < end and factor >= 1".format(i))
        for axis in ("x", "y"):
            if axis in zoom and not 0 <= _number(zoom[axis], "zooms[{}].{}".format(i, axis)) <= 1:
                raise ValueError("zooms[{}].{} must be between 0 and 1".format(i, axis))
    for i, item in enumerate(edl.get("texts", [])):
        if not isinstance(item, dict) or "text" not in item:
            raise ValueError("texts[{}] requires a text value".format(i))
        start = _number(item.get("start"), "texts[{}].start".format(i))
        end = _number(item.get("end"), "texts[{}].end".format(i))
        if start < 0 or end <= start:
            raise ValueError("texts[{}] requires 0 <= start < end".format(i))
    for i, item in enumerate(edl.get("overlays", [])):
        if not isinstance(item, dict) or not item.get("path"):
            raise ValueError("overlays[{}] requires a path".format(i))
        if not Path(item["path"]).is_file():
            raise ValueError("overlays[{}].path does not exist: {}".format(i, item["path"]))
        opacity = _number(item.get("opacity", 1), "overlays[{}].opacity".format(i))
        start = _number(item.get("start", 0), "overlays[{}].start".format(i))
        end = _number(item.get("end", 0), "overlays[{}].end".format(i))
        if not 0 <= opacity <= 1 or start < 0 or end < start:
            raise ValueError("overlays[{}] has invalid opacity or time range".format(i))
    return segments, indexed, metadata


def _get_transitions(edl: dict[str, Any], segments: list[dict[str, Any]]) -> list[Any]:
    """Normalize top-level transition list or per-segment transition fields."""
    count = len(segments) - 1
    if "transitions" in edl:
        values = edl["transitions"]
        if not isinstance(values, list) or len(values) != count:
            raise ValueError("transitions must contain one entry per segment boundary")
        return values
    return [segment.get("transition") for segment in segments[:-1]]


def _fit_filter(width: int, height: int, fit: str, label: str) -> str:
    """Return filters that fit one input frame to the output canvas."""
    if fit == "crop":
        return "scale={}:{}:force_original_aspect_ratio=increase,crop={}:{}".format(
            width, height, width, height
        )
    foreground = "scale={}:{}:force_original_aspect_ratio=decrease".format(width, height)
    if fit == "pad":
        return "{} ,pad={}:{}:(ow-iw)/2:(oh-ih)/2:black".format(foreground, width, height)
    return "blur-pad"


def build(edl: dict[str, Any], output: str, text_dir: str | None = None) -> tuple[list[str], str]:
    """Build the FFmpeg argument vector and filter graph for an EDL."""
    segments, inputs, metadata = validate(edl)
    settings = edl["output"]
    width, height = int(settings["width"]), int(settings["height"])
    fps = float(settings["fps"])
    fit = settings.get("fit", "crop")
    filters: list[str] = []
    command = ["ffmpeg", "-y"]
    input_index = {key: i for i, key in enumerate(inputs)}
    for path in inputs.values():
        command += ["-i", path]
    extra_indices: dict[str, int] = {}

    def add_media(kind: str, path: str, loop: bool = False) -> int:
        """Add one auxiliary media input once and return its input index."""
        if kind not in extra_indices:
            extra_indices[kind] = len(inputs) + len(extra_indices)
            if loop:
                command.extend(["-stream_loop", "-1"])
            command.extend(["-i", path])
        return extra_indices[kind]

    segment_durations: list[float] = []
    for i, segment in enumerate(segments):
        sid = segment["source"]
        source_i = input_index[sid]
        start, end = float(segment["start"]), float(segment["end"])
        speed = float(segment.get("speed", 1))
        segment_durations.append((end - start) / speed)
        if fit == "blur-pad":
            filters.append(
                "[{}:v]trim=start={:.8g}:end={:.8g},setpts=(PTS-STARTPTS)/{:.8g},split"
                "[bg{}][fg{}]".format(source_i, start, end, speed, i, i)
            )
            filters.append(
                "[bg{}]scale={}:{}:force_original_aspect_ratio=increase,crop={}:{},"
                "boxblur=24:8[blur{}]".format(i, width, height, width, height, i)
            )
            filters.append(
                "[fg{}]scale={}:{}:force_original_aspect_ratio=decrease[front{}]".format(
                    i, width, height, i
                )
            )
            filters.append(
                "[blur{}][front{}]overlay=(W-w)/2:(H-h)/2,fps={:.8g},format=yuv420p[v{}]".format(
                    i, i, fps, i
                )
            )
        else:
            filters.append(
                "[{}:v]trim=start={:.8g}:end={:.8g},setpts=(PTS-STARTPTS)/{:.8g},{}"
                ",fps={:.8g},format=yuv420p[v{}]".format(
                    source_i,
                    start,
                    end,
                    speed,
                    _fit_filter(width, height, fit, "s{}".format(i)),
                    fps,
                    i,
                )
            )
        streams = metadata[sid].get("streams", [])
        if any(stream.get("codec_type") == "audio" for stream in streams):
            filters.append(
                "[{}:a]atrim=start={:.8g}:end={:.8g},asetpts=PTS-STARTPTS,{},"
                "aresample=48000,aformat=sample_rates=48000:channel_layouts=stereo[a{}]".format(
                    source_i, start, end, atempo_chain(speed), i
                )
            )
        else:
            filters.append(
                "anullsrc=r=48000:cl=stereo,atrim=duration={:.8g}[a{}]".format(
                    segment_durations[-1], i
                )
            )

    transitions = _get_transitions(edl, segments)
    current_v, current_a = "[v0]", "[a0]"
    accumulated = segment_durations[0]
    for i, transition in enumerate(transitions):
        next_v, next_a = "[v{}]".format(i + 1), "[a{}]".format(i + 1)
        if transition:
            duration = float(transition["duration"])
            offset = accumulated - duration
            out_v, out_a = "[xv{}]".format(i), "[xa{}]".format(i)
            filters.append(
                "{}{}xfade=transition={}:duration={:.8g}:offset={:.8g}{}".format(
                    current_v, next_v, transition["type"], duration, offset, out_v
                )
            )
            filters.append(
                "{}{}acrossfade=d={:.8g}:c1=tri:c2=tri{}".format(current_a, next_a, duration, out_a)
            )
            current_v, current_a = out_v, out_a
            accumulated += segment_durations[i + 1] - duration
        else:
            out_v, out_a = "[cv{}]".format(i), "[ca{}]".format(i)
            filters.append("{}{}concat=n=2:v=1:a=0{}".format(current_v, next_v, out_v))
            filters.append("{}{}concat=n=2:v=0:a=1{}".format(current_a, next_a, out_a))
            current_v, current_a = out_v, out_a
            accumulated += segment_durations[i + 1]

    video_label = current_v
    for i, zoom in enumerate(edl.get("zooms", [])):
        start, end = float(zoom["start"]), float(zoom["end"])
        factor = float(zoom["factor"])
        x, y = zoom.get("x", 0.5), zoom.get("y", 0.5)
        out = "[z{}]".format(i)
        filters.append(
            "{}crop=w=iw/if(between(t\\,{:.8g}\\,{:.8g})\\,{:.8g}\\,1):"
            "h=ih/if(between(t\\,{:.8g}\\,{:.8g})\\,{:.8g}\\,1):"
            "x=(iw-ow)*({})/iw:y=(ih-oh)*({})/ih,scale={}:{}{}".format(
                video_label,
                start,
                end,
                factor,
                start,
                end,
                factor,
                "({})*iw".format(_expression(x)),
                "({})*ih".format(_expression(y)),
                width,
                height,
                out,
            )
        )
        video_label = out

    text_dir_path = (
        Path(text_dir) if text_dir else Path(tempfile.mkdtemp(prefix="render-edl-text-"))
    )
    for i, item in enumerate(edl.get("texts", [])):
        text_path = text_dir_path / "text-{}.txt".format(i)
        text_path.write_text(str(item["text"]), encoding="utf-8")
        x, y = _text_position(item, width, height)
        draw = "drawtext=textfile='{}':expansion=none:x={}:y={}:fontsize={}:fontcolor={}".format(
            filter_path(str(text_path)), x, y, int(item.get("size", 52)), item.get("color", "white")
        )
        if item.get("font_file"):
            draw += ":fontfile='{}'".format(filter_path(item["font_file"]))
        if item.get("box", False):
            draw += ":box=1:boxcolor={}:boxborderw=12".format(item.get("box_color", "black@0.55"))
        draw += ":enable='between(t,{:.8g},{:.8g})'".format(
            float(item["start"]), float(item["end"])
        )
        out = "[t{}]".format(i)
        filters.append("{}{}{}".format(video_label, draw, out))
        video_label = out

    subtitles = edl.get("subtitles")
    if subtitles:
        path = subtitles.get("path") if isinstance(subtitles, dict) else None
        if not path or not Path(path).is_file():
            raise ValueError("subtitles.path must reference an existing file")
        out = "[subbed]"
        filters.append("{}subtitles='{}'{}".format(video_label, filter_path(path), out))
        video_label = out

    for i, overlay in enumerate(edl.get("overlays", [])):
        path = overlay.get("path")
        if not path or not Path(path).is_file():
            raise ValueError("overlays[{}].path must reference an existing file".format(i))
        ov_i = add_media("overlay{}".format(i), path)
        width_expr = int(overlay["width"]) if overlay.get("width") else -1
        pos = _overlay_position(overlay, width, height)
        out = "[o{}]".format(i)
        opacity = float(overlay.get("opacity", 1))
        filters.append(
            "[{}:v]scale={}: -1,format=rgba,colorchannelmixer=aa={:.8g}[ov{}];"
            "{}[ov{}]overlay={}:{}:enable='between(t,{:.8g},{:.8g})'{}".format(
                ov_i,
                width_expr,
                opacity,
                i,
                video_label,
                i,
                pos[0],
                pos[1],
                float(overlay.get("start", 0)),
                float(overlay.get("end", accumulated)),
                out,
            ).replace(":scale=", ":scale=")
        )
        video_label = out
    voiceovers = edl.get("voiceovers", [])
    if not isinstance(voiceovers, list):
        raise ValueError("voiceovers must be an array")
    for i, item in enumerate(voiceovers):
        if not isinstance(item, dict) or not item.get("path") or not Path(item["path"]).is_file():
            raise ValueError("voiceovers[{}].path must reference an existing file".format(i))
        start = _number(item.get("start", 0), "voiceovers[{}].start".format(i))
        volume = _number(item.get("volume", 1), "voiceovers[{}].volume".format(i))
        fade_in = _number(item.get("fade_in", 0), "voiceovers[{}].fade_in".format(i))
        fade_out = _number(item.get("fade_out", 0), "voiceovers[{}].fade_out".format(i))
        if start < 0 or volume < 0 or fade_in < 0 or fade_out < 0:
            raise ValueError("voiceovers[{}] timing and volume must be non-negative".format(i))
    filters.append("{}fps={:.8g},format=yuv420p[vout]".format(video_label, fps))

    audio_label = current_a
    program_volume = _number(edl.get("audio", {}).get("program_volume", 1), "audio.program_volume")
    if program_volume < 0:
        raise ValueError("audio.program_volume must be >= 0 (0 mutes the original audio)")
    if program_volume != 1:
        filters.append("{}volume={:.8g}[progvol]".format(audio_label, program_volume))
        audio_label = "[progvol]"
    voice_labels = []
    for i, item in enumerate(voiceovers):
        voice_i = add_media("voiceover{}".format(i), item["path"])
        start = float(item.get("start", 0))
        fade_in, fade_out = float(item.get("fade_in", 0)), float(item.get("fade_out", 0))
        duration = float(probe(item["path"]).get("format", {}).get("duration", 0))
        chain = "aresample=48000,aformat=sample_rates=48000:channel_layouts=stereo,volume={:.8g}".format(
            float(item.get("volume", 1))
        )
        if fade_in:
            chain += ",afade=t=in:st=0:d={:.8g}".format(fade_in)
        if fade_out:
            chain += ",afade=t=out:st={:.8g}:d={:.8g}".format(max(0, duration - fade_out), fade_out)
        filters.append(
            "[{}:a]{},adelay={}:all=1[vo{}]".format(voice_i, chain, int(start * 1000), i)
        )
        voice_labels.append("[vo{}]".format(i))
    if voice_labels:
        filters.append(
            "{}{}amix=inputs={}:duration=first:dropout_transition=0:normalize=0[program]".format(
                audio_label, "".join(voice_labels), len(voice_labels) + 1
            )
        )
        audio_label = "[program]"
    music = edl.get("music")
    if music:
        path = music.get("path")
        if not path or not Path(path).is_file():
            raise ValueError("music.path must reference an existing file")
        music_i = add_media("music", path, loop=bool(music.get("loop", True)))
        filters.append(
            "[{}:a]atrim=duration={:.8g},asetpts=PTS-STARTPTS,volume={:.8g},"
            "afade=t=in:st=0:d={:.8g},afade=t=out:st={:.8g}:d={:.8g}[music]".format(
                music_i,
                accumulated,
                float(music.get("volume", 0.15)),
                float(music.get("fade_in", 0)),
                max(0.0, accumulated - float(music.get("fade_out", 0))),
                float(music.get("fade_out", 0)),
            )
        )
        music_label = "[music]"
        if music.get("duck", False):
            filters.append("{}asplit=2[voicekey][voice]".format(audio_label))
            filters.append(
                "[music][voicekey]sidechaincompress=threshold={:.8g}:ratio={:.8g}:"
                "attack=20:release=500[ducked]".format(
                    float(music.get("duck_threshold", 0.03)), float(music.get("duck_ratio", 8))
                )
            )
            music_label = "[ducked]"
            audio_label = "[voice]"
        filters.append(
            "{}{}amix=inputs=2:duration=first:dropout_transition=0:normalize=0[mixed]".format(
                audio_label, music_label
            )
        )
        audio_label = "[mixed]"
    audio_settings = edl.get("audio", {})
    if audio_settings.get("loudnorm", False):
        target = float(audio_settings.get("target_lufs", -14))
        filters.append("{}loudnorm=I={:.8g}:TP=-1.5:LRA=11[afinal]".format(audio_label, target))
        audio_label = "[afinal]"
    else:
        filters.append("{}anull[afinal]".format(audio_label))

    command += ["-filter_complex", ";".join(filters), "-map", "[vout]", "-map", "[afinal]"]
    command += ["-c:v", "libx264", "-crf", str(settings.get("crf", 20))]
    command += ["-preset", str(settings.get("preset", "medium")), "-pix_fmt", "yuv420p"]
    command += ["-c:a", "aac", "-b:a", "192k", output]
    return command, ";".join(filters)


def _expression(value: Any) -> str:
    """Return a safe numeric or FFmpeg crop expression."""
    if isinstance(value, (int, float)):
        return "{:.8g}".format(value)
    return str(value).replace(",", "\\,")


def _text_position(item: dict[str, Any], width: int, height: int) -> tuple[str, str]:
    """Resolve explicit text coordinates or top/center/bottom placement."""
    if "x" in item or "y" in item:
        return str(item.get("x", "(w-text_w)/2")), str(item.get("y", "(h-text_h)/2"))
    position = item.get("position", "bottom")
    y_values = {"top": "h*0.08", "center": "(h-text_h)/2", "bottom": "h*0.82"}
    if position not in y_values:
        raise ValueError("text position must be top, center, or bottom")
    return "(w-text_w)/2", y_values[position]


def _overlay_position(item: dict[str, Any], width: int, height: int) -> tuple[str, str]:
    """Resolve explicit overlay coordinates or corner placement."""
    if "x" in item or "y" in item:
        return str(item.get("x", "W-w-24")), str(item.get("y", "H-h-24"))
    positions = {
        "top-left": ("24", "24"),
        "top-right": ("W-w-24", "24"),
        "bottom-left": ("24", "H-h-24"),
        "bottom-right": ("W-w-24", "H-h-24"),
    }
    position = item.get("position", "bottom-right")
    if position not in positions:
        raise ValueError("overlay position must be a corner preset")
    return positions[position]


def main() -> int:
    """Parse arguments, validate the EDL, then render or print its graph."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog=(
            "Examples:\n  render_edl.py edit.json final.mp4 --dry-run\n"
            "  render_edl.py edit.json final.mp4 --print-graph"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("edl", help="path to the EDL JSON file")
    parser.add_argument("output", help="new output video path")
    parser.add_argument("--dry-run", action="store_true", help="print command without rendering")
    parser.add_argument("--print-graph", action="store_true", help="print filter_complex only")
    args = parser.parse_args()
    try:
        require_tools()
        data = json.loads(Path(args.edl).read_text(encoding="utf-8"))
        segments, inputs, _ = validate(data)
        del segments
        for path in inputs.values():
            safe_output(path, args.output)
        with tempfile.TemporaryDirectory(prefix="render-edl-") as temp_dir:
            command, graph = build(data, args.output, temp_dir)
            if args.print_graph:
                print(graph)
                return 0
            if args.dry_run:
                print(shlex.join(command))
                return 0
            run(command)
        return 0
    except (ValueError, OSError, json.JSONDecodeError, RuntimeError) as exc:
        print("render_edl: {}".format(exc), file=sys.stderr)
        return 1
    except Exception as exc:
        print("render_edl: FFmpeg render failed: {}".format(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

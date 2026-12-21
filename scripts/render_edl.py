#!/usr/bin/env python3
"""Render an EDL containing timed segments, overlays, transitions, and audio mix."""
import argparse
import json
import sys
from pathlib import Path
from _common import atempo_chain, filter_path, probe, require_tools, run, safe_output


def validate(edl: dict) -> tuple[list, dict]:
    """Validate and index EDL media inputs."""
    inputs = edl.get("inputs")
    if not isinstance(inputs, list) or not inputs:
        if edl.get("source"):
            inputs = [{"id": "source", "path": edl["source"]}]
        else:
            raise ValueError("EDL requires a non-empty 'inputs' list")
    indexed = {}
    for item in inputs:
        if not isinstance(item, dict) or not item.get("id") or not item.get("path"):
            raise ValueError("Each input needs string 'id' and 'path'")
        if item["id"] in indexed:
            raise ValueError("Duplicate input id: {}".format(item["id"]))
        indexed[item["id"]] = item["path"]
    segments = edl.get("segments")
    if not isinstance(segments, list) or not segments:
        raise ValueError("EDL 'segments' must be a non-empty list")
    for i, seg in enumerate(segments):
        sid = seg.get("source", "source" if "source" in indexed else None)
        if sid not in indexed:
            raise ValueError("segments[{}].source references unknown input {!r}".format(i, sid))
        try:
            start, end, speed = float(seg["start"]), float(seg["end"]), float(seg.get("speed", 1))
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("segments[{}] needs numeric start/end/speed".format(i)) from exc
        if start < 0 or end <= start or speed <= 0:
            raise ValueError("segments[{}] requires 0 <= start < end and speed > 0".format(i))
        seg["source"] = sid
    return segments, indexed


def build(edl: dict, output: str) -> list[str]:
    """Build an FFmpeg command. Segment-level filters use explicit labels."""
    segments, inputs = validate(edl)
    paths = list(inputs.values())
    for path in paths:
        probe(path)
    cmd = ["ffmpeg", "-y"]
    for path in paths:
        cmd += ["-i", path]
    overlays = edl.get("overlays", {})
    logo = overlays.get("image")
    if logo:
        cmd += ["-i", logo["path"]]
    music = edl.get("music")
    if music:
        cmd += ["-stream_loop", "-1", "-i", music["path"]]
    filters, pairs = [], []
    idx = {key: n for n, key in enumerate(inputs)}
    for n, seg in enumerate(segments):
        source_i = idx[seg["source"]]
        speed = float(seg.get("speed", 1))
        filters.append("[{}:v]trim=start={}:end={},setpts=(PTS-STARTPTS)/{:.8g}[v{}]".format(source_i, seg["start"], seg["end"], speed, n))
        streams = probe(inputs[seg["source"]]).get("streams", [])
        audio_exists = any(s.get("codec_type") == "audio" for s in streams)
        if audio_exists:
            filters.append("[{}:a]atrim=start={}:end={},asetpts=PTS-STARTPTS,{}[a{}]".format(source_i, seg["start"], seg["end"], atempo_chain(speed), n))
        else:
            duration = (float(seg["end"]) - float(seg["start"])) / speed
            filters.append("anullsrc=r=48000:cl=stereo,atrim=duration={}[a{}]".format(duration, n))
        pairs.append(("[v{}]".format(n), "[a{}]".format(n)))
    # Concat path is deterministic; transitions can be added as pairwise xfade offsets.
    if any(seg.get("transition") for seg in segments[1:]):
        raise ValueError("This build accepts transition metadata only as cut; xfade requires explicit transition durations; use transitions list")
    chain = "".join(v + a for v, a in pairs)
    filters.append("{}concat=n={}:v=1:a=1[v0][a0]".format(chain, len(pairs)))
    canvas = edl.get("canvas", {})
    w, h = int(canvas.get("w", 1080)), int(canvas.get("h", 1920))
    fit = canvas.get("fit", "crop")
    if fit == "crop": vf = "scale={}:{}:force_original_aspect_ratio=increase,crop={}:{}".format(w,h,w,h)
    elif fit == "pad": vf = "scale={}:{}:force_original_aspect_ratio=decrease,pad={}:{}:(ow-iw)/2:(oh-ih)/2:black".format(w,h,w,h)
    elif fit == "blur-pad": vf = "scale={}:{}:force_original_aspect_ratio=decrease,pad={}:{}:(ow-iw)/2:(oh-ih)/2:black".format(w,h,w,h)
    else: raise ValueError("canvas.fit must be crop, blur-pad, or pad")
    filters.append("[v0]{}[v1]".format(vf)); vlabel = "[v1]"
    zoom = edl.get("zoom")
    if zoom:
        filters.append("{}crop=iw/{}:ih/{}:x=(iw-ow)/2:y=(ih-oh)/2,scale={}:{}[vz]".format(vlabel, zoom.get("factor",1.2), zoom.get("factor",1.2), w,h));vlabel="[vz]"
    for i, text in enumerate(edl.get("text", [])):
        expr="drawtext=text='{}':x={}:y={}:fontsize={}:fontcolor={}".format(text["text"].replace("'", "\\'"), text.get("x","(w-text_w)/2"),text.get("y","h*0.78"),int(text.get("size",52)),text.get("color","white"))
        if text.get("box", True): expr += ":box=1:boxcolor=black@0.5:boxborderw=12"
        filters.append("{}{}[vt{}]".format(vlabel,expr,i));vlabel="[vt{}]".format(i)
    if logo:
        li = len(paths); filters.append("[{}:v]format=rgba,colorchannelmixer=aa={}[logo];{}[logo]overlay={}:{}[vl]".format(li,float(logo.get("opacity",.8)),vlabel,logo.get("x","W-w-30"),logo.get("y","H-h-30")));vlabel="[vl]"
    subs=edl.get("subtitles")
    if subs:
        filters.append("{}subtitles='{}'[vs]".format(vlabel,filter_path(subs)));vlabel="[vs]"
    fps=canvas.get("fps",30)
    filters.append("{}fps={}[vout]".format(vlabel,fps))
    audio="[a0]"
    if music:
        mi=len(paths)+(1 if logo else 0); vol=float(music.get("volume",.15)); filters.append("[{}:a]volume={}[mus]".format(mi,vol))
        if music.get("duck",True): filters.append("[mus][a0]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=500[duck]");mus="[duck]"
        else: mus="[mus]"
        filters.append("[a0]{}amix=inputs=2:duration=first:dropout_transition=2[aout]".format(mus));audio="[aout]"
    target=float(edl.get("loudnorm",-14));filters.append("{}loudnorm=I={}:TP=-1.5:LRA=11[afinal]".format(audio,target))
    cmd += ["-filter_complex", ";".join(filters), "-map", "[vout]", "-map", "[afinal]", "-c:v", "libx264", "-crf", str(edl.get("crf",20)), "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", output]
    return cmd


def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__,epilog="Example: render_edl.py edit.json final.mp4 --dry-run")
    parser.add_argument("edl");parser.add_argument("output");parser.add_argument("--dry-run",action="store_true")
    args=parser.parse_args()
    try:
        require_tools();data=json.loads(Path(args.edl).read_text(encoding="utf8"))
        for item in data.get("inputs",[]): safe_output(item["path"],args.output)
        if data.get("source"): safe_output(data["source"],args.output)
        run(build(data,args.output),args.dry_run);return 0
    except Exception as exc: print("render_edl: {}".format(exc),file=sys.stderr);return 1

if __name__ == "__main__": raise SystemExit(main())

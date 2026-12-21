#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'python3 -c "import shutil,sys; shutil.rmtree(sys.argv[1],ignore_errors=True)" "$TMP"' EXIT
ffmpeg -v error -y -f lavfi -i testsrc2=size=640x360:rate=24:duration=8 -f lavfi -i sine=frequency=440:sample_rate=48000:duration=8 -c:v libx264 -pix_fmt yuv420p -c:a aac "$TMP/source.mp4"
python3 "$ROOT/scripts/probe.py" "$TMP/source.mp4" > "$TMP/probe.json"
python3 - "$TMP/probe.json" <<'PY'
import json,sys
x=json.load(open(sys.argv[1])); assert x['duration'] > 7 and x['width']==640 and x['audio_channels']
PY
python3 - "$TMP" <<'PY'
import json,sys,os
p=sys.argv[1];json.dump({'inputs':[{'id':'main','path':p+'/source.mp4'}],'segments':[{'source':'main','start':0,'end':3}], 'canvas':{'w':360,'h':640,'fps':24,'fit':'pad'}},open(p+'/edit.json','w'))
PY
python3 "$ROOT/scripts/render_edl.py" "$TMP/edit.json" "$TMP/out.mp4" >/dev/null
ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0 "$TMP/out.mp4" | grep -q '360,640'
ffprobe -v error -show_entries format=duration -of csv=p=0 "$TMP/out.mp4" | awk '{if ($1<2.8 || $1>3.2) exit 1}'
echo 'PASS: probe, EDL render, dimensions, and duration'

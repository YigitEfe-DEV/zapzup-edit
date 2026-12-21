#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
pass() { printf 'PASS %s\n' "$1"; }
fail() { printf 'FAIL %s\n' "$1" >&2; exit 1; }
ffmpeg -v error -f lavfi -i testsrc2=size=320x240:rate=24 -f lavfi -i sine=frequency=440:sample_rate=48000 -t 2 -c:v libx264 -pix_fmt yuv420p -c:a aac "$TMP/a.mp4"
ffmpeg -v error -f lavfi -i testsrc2=size=640x360:rate=30 -f lavfi -i sine=frequency=330:sample_rate=44100 -t 1.5 -c:v mpeg4 -c:a aac "$TMP/b.mp4"
ffmpeg -v error -f lavfi -i testsrc2=size=256x256:rate=25 -t 1 -c:v libx264 -pix_fmt yuv420p "$TMP/c.mp4"
python3 "$ROOT/scripts/probe.py" "$TMP/a.mp4" > "$TMP/probe.json"
python3 -c 'import json,sys; x=json.load(open(sys.argv[1])); assert x["video"]["width"]==320 and x["has_audio"] and "path" in x and "frames" in x["video"]' "$TMP/probe.json" && pass 'probe compact JSON' || fail 'probe JSON'
for spec in '9:16 1080 1920' '1:1 1080 1080' '4:5 1080 1350' '16:9 1920 1080'; do read -r ar w h <<< "$spec"; for mode in crop pad blur-pad; do python3 "$ROOT/scripts/reframe.py" "$TMP/a.mp4" "$TMP/r.mp4" --aspect "$ar" --mode "$mode" --width "$w"; got=$(ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=s=x:p=0 "$TMP/r.mp4"); [[ "$got" == "$w"x"$h" ]] && pass "reframe $ar $mode" || fail "reframe $ar $mode: $got"; done; done
python3 "$ROOT/scripts/snapshot.py" "$TMP/a.mp4" "$TMP/sheet.png" --count 4 --cols 2 --width 160
[[ -s "$TMP/sheet.png" ]] && pass 'snapshot count contact sheet' || fail 'snapshot'
for ext in wav mp3; do python3 "$ROOT/scripts/extract_audio.py" "$TMP/a.mp4" "$TMP/audio.$ext" --start .25 --end 1.25; dur=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$TMP/audio.$ext"); awk -v d="$dur" 'BEGIN{exit !(d>.85 && d<1.15)}' && pass "extract audio $ext duration" || fail "extract $ext $dur"; done
python3 "$ROOT/scripts/concat.py" "$TMP/a.mp4" "$TMP/b.mp4" "$TMP/c.mp4" "$TMP/join.mp4" --width 320 --height 240 --fps 24
python3 "$ROOT/scripts/concat.py" "$TMP/a.mp4" "$TMP/b.mp4" "$TMP/c.mp4" "$TMP/fade.mp4" --width 320 --height 240 --fps 24 --xfade .25
for f in join fade; do dur=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$TMP/$f.mp4"); awk -v d="$dur" -v f="$f" 'BEGIN{t=(f=="fade"?4:4.5); exit !(d>t-.8 && d<t+.8)}' && pass "concat $f duration" || fail "concat $f $dur"; done

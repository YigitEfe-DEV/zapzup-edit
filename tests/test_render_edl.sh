#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
RENDER="$ROOT/scripts/render_edl.py"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
FAILURES=0

check() {
    local name="$1"
    shift
    if "$@"; then
        printf 'PASS: %s\n' "$name"
    else
        printf 'FAIL: %s\n' "$name"
        FAILURES=$((FAILURES + 1))
    fi
}

ffmpeg -v error -f lavfi -i 'testsrc2=size=640x360:rate=24:duration=8' \
    -f lavfi -i 'sine=frequency=440:sample_rate=44100:duration=8' \
    -shortest -c:v libx264 -pix_fmt yuv420p -c:a aac "$TMP/with-audio.mp4"
ffmpeg -v error -f lavfi -i 'testsrc2=size=360x640:rate=15:duration=8' \
    -c:v libx264 -pix_fmt yuv420p "$TMP/no-audio.mp4"
ffmpeg -v error -f lavfi -i 'sine=frequency=110:sample_rate=48000:duration=1' \
    -c:a pcm_s16le "$TMP/music.wav"
ffmpeg -v error -f lavfi -i 'color=c=red@0.8:s=80x40:d=1,format=rgba' \
    -frames:v 1 "$TMP/logo.png"
cat > "$TMP/captions.srt" <<'EOF'
1
00:00:00,300 --> 00:00:02,200
Test altyazısı
EOF

cat > "$TMP/edit.json" <<EOF
{
  "inputs": [
    {"id": "voice", "path": "$TMP/with-audio.mp4"},
    {"id": "silent", "path": "$TMP/no-audio.mp4"}
  ],
  "output": {"width": 1080, "height": 1920, "fps": 24, "fit": "blur-pad", "crf": 28, "preset": "ultrafast"},
  "segments": [
    {"source": "voice", "start": 0, "end": 4, "speed": 1.5,
     "transition": {"type": "fade", "duration": 0.5}},
    {"source": "silent", "start": 1, "end": 4, "speed": 0.5}
  ],
  "zooms": [{"start": 0.4, "end": 1.4, "factor": 1.12, "x": 0.5, "y": 0.5}],
  "texts": [
    {"text": "First title", "start": 0, "end": 2, "position": "top", "size": 44, "box": true},
    {"text": "Şimdi İzle ğüşıöç", "start": 2, "end": 8, "position": "bottom", "size": 42}
  ],
  "subtitles": {"path": "$TMP/captions.srt"},
  "overlays": [{"path": "$TMP/logo.png", "position": "top-right", "width": 120, "opacity": 0.65, "start": 0, "end": 8}],
  "music": {"path": "$TMP/music.wav", "volume": 0.2, "fade_in": 0.1, "fade_out": 0.3,
            "loop": true, "duck": true, "duck_threshold": 0.03, "duck_ratio": 6},
  "audio": {"loudnorm": true, "target_lufs": -14}
}
EOF

if "$RENDER" "$TMP/edit.json" "$TMP/render.mp4" >"$TMP/render.log" 2>&1; then
    printf 'PASS: full feature render\n'
else
    cat "$TMP/render.log"
    printf 'FAIL: full feature render\n'
    FAILURES=$((FAILURES + 1))
fi
check 'output file exists' test -s "$TMP/render.mp4"
check '1080x1920 dimensions' bash -c 'ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0 "$1" | grep -qx "1080,1920"' _ "$TMP/render.mp4"
check 'audio and video streams present' bash -c 'test "$(ffprobe -v error -show_entries stream=codec_type -of csv=p=0 "$1" | sort -u | tr "\n" " ")" = "audio video "' _ "$TMP/render.mp4"
check 'transition-adjusted duration' python3 - "$TMP/render.mp4" <<'PY'
import json
import subprocess
import sys
info = json.loads(subprocess.check_output([
    "ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", sys.argv[1]
]))
actual = float(info["format"]["duration"])
expected = (4 / 1.5) + (3 / 0.5) - 0.5
raise SystemExit(0 if abs(actual - expected) <= 0.3 else 1)
PY
check 'output loudness between -16 and -12 LUFS' python3 - "$TMP/render.mp4" <<'PY'
import re
import subprocess
import sys
result = subprocess.run([
    "ffmpeg", "-hide_banner", "-i", sys.argv[1], "-af",
    "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=summary", "-f", "null", "-"
], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, check=False)
match = re.search(r"Output Integrated:\s*(-?[0-9.]+) LUFS", result.stderr)
raise SystemExit(0 if match and -16 <= float(match.group(1)) <= -12 else 1)
PY

if "$RENDER" "$TMP/edit.json" "$TMP/never-created.mp4" --print-graph >"$TMP/graph.txt"; then
    check 'print-graph includes xfade and acrossfade' grep -q 'xfade=transition=fade' "$TMP/graph.txt" && grep -q 'acrossfade' "$TMP/graph.txt"
else
    printf 'FAIL: print-graph\n'
    FAILURES=$((FAILURES + 1))
fi

cat > "$TMP/invalid.json" <<EOF
{"inputs":[{"id":"voice","path":"$TMP/with-audio.mp4"}],
 "output":{"width":320,"height":568,"fps":24},
 "segments":[{"source":"missing","start":0,"end":2}]}
EOF
if "$RENDER" "$TMP/invalid.json" "$TMP/invalid.mp4" >"$TMP/invalid.log" 2>&1; then
    printf 'FAIL: unknown source id rejected\n'
    FAILURES=$((FAILURES + 1))
else
    check 'unknown source id rejected without traceback' grep -q "unknown input 'missing'" "$TMP/invalid.log"
fi

cat > "$TMP/out-of-bounds.json" <<EOF
{"inputs":[{"id":"voice","path":"$TMP/with-audio.mp4"}],
 "output":{"width":320,"height":568,"fps":24},
 "segments":[{"source":"voice","start":0,"end":9}]}
EOF
if "$RENDER" "$TMP/out-of-bounds.json" "$TMP/oob.mp4" >"$TMP/oob.log" 2>&1; then
    printf 'FAIL: source bounds rejected\n'
    FAILURES=$((FAILURES + 1))
else
    check 'source end beyond duration rejected' grep -q 'exceeds source' "$TMP/oob.log"
fi

cat > "$TMP/overlap.json" <<EOF
{"inputs":[{"id":"voice","path":"$TMP/with-audio.mp4"}],
 "output":{"width":320,"height":568,"fps":24},
 "segments":[{"source":"voice","start":0,"end":2,"transition":{"type":"fade","duration":2}},
              {"source":"voice","start":2,"end":4}]}
EOF
if "$RENDER" "$TMP/overlap.json" "$TMP/overlap.mp4" >"$TMP/overlap.log" 2>&1; then
    printf 'FAIL: overlong transition rejected\n'
    FAILURES=$((FAILURES + 1))
else
    check 'transition longer than segment rejected' grep -q 'overlaps longer' "$TMP/overlap.log"
fi

if (( FAILURES > 0 )); then
    printf 'FAIL: %s checks failed\n' "$FAILURES"
    exit 1
fi
printf 'PASS: all render_edl checks\n'

#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
PASS=0
FAIL=0
check() {
  local name="$1"
  shift
  if "$@"; then
    printf 'PASS: %s\n' "$name"
    PASS=$((PASS + 1))
  else
    printf 'FAIL: %s\n' "$name"
    FAIL=$((FAIL + 1))
  fi
}
probe_duration() {
  ffprobe -v error -show_entries format=duration -of csv=p=0 "$1"
}
probe_has_stream() {
  ffprobe -v error -select_streams "$2" -show_entries stream=index -of csv=p=0 "$1" | grep -q .
}
probe_dimensions() {
  local actual
  actual="$(ffprobe -v error -select_streams v:0 -show_entries stream=width,height \
    -of csv=s=x:p=0 "$1")"
  [[ "$actual" == "$2" ]]
}
within_duration() {
  local path="$1" expected="$2" tolerance="$3"
  python3 - "$path" "$expected" "$tolerance" <<'PY'
import subprocess
import sys
actual = float(subprocess.check_output([
    "ffprobe", "-v", "error", "-show_entries", "format=duration",
    "-of", "csv=p=0", sys.argv[1]], text=True))
raise SystemExit(0 if abs(actual - float(sys.argv[2])) <= float(sys.argv[3]) else 1)
PY
}
assert_segments() {
  python3 - "$1" <<'PY'
import json
import sys
with open(sys.argv[1], encoding="utf-8") as handle:
    rows = json.load(handle)
raise SystemExit(0 if len(rows) == 2 and rows[0]["end"] < 2.3 and rows[1]["start"] > 3.7 else 1)
PY
}
assert_edl() {
  python3 - "$1" <<'PY'
import json
import sys
with open(sys.argv[1], encoding="utf-8") as handle:
    data = json.load(handle)
raise SystemExit(0 if data["inputs"][0]["id"] == "source" and len(data["segments"]) == 2 else 1)
PY
}
assert_ass() {
  grep -q '^PlayResX: 320$' "$1" && grep -q '^PlayResY: 568$' "$1" && grep -q '^Dialogue:' "$1"
}

ffmpeg -hide_banner -loglevel error -y -f lavfi -i 'testsrc2=size=320x568:rate=24:duration=6' \
  -f lavfi -i 'aevalsrc=0.3*sin(2*PI*440*t)*if(lt(t\,2)+gte(t\,4)\,1\,0):s=44100:d=6' \
  -c:v libx264 -pix_fmt yuv420p \
  -c:a aac "$TMP/source.mp4"

python3 "$ROOT/scripts/silence_cut.py" "$TMP/source.mp4" --threshold -35 \
  --min-silence 0.5 --padding 0.12 --min-keep 0.2 --segments-json "$TMP/segments.json"
check 'silence-cut segments JSON keeps both audible regions' assert_segments "$TMP/segments.json"
python3 "$ROOT/scripts/silence_cut.py" "$TMP/source.mp4" --threshold -35 \
  --min-silence 0.5 --padding 0.12 --min-keep 0.2 --emit-edl "$TMP/cuts.edl"
check 'silence-cut EDL has source and two segments' assert_edl "$TMP/cuts.edl"
python3 "$ROOT/scripts/silence_cut.py" "$TMP/source.mp4" "$TMP/cut.mp4" \
  --threshold -35 --min-silence 0.5 --padding 0.12 --min-keep 0.2
check 'silence-cut render exists' test -s "$TMP/cut.mp4"
check 'silence-cut render keeps source dimensions' probe_dimensions "$TMP/cut.mp4" 320x568
check 'silence-cut render has video and audio' probe_has_stream "$TMP/cut.mp4" v:0
check 'silence-cut render retains audio' probe_has_stream "$TMP/cut.mp4" a:0
check 'silence-cut render is shorter' within_duration "$TMP/cut.mp4" 4.0 0.7
python3 "$ROOT/scripts/silence_cut.py" "$TMP/source.mp4" "$TMP/dry-run.mp4" \
  --threshold -35 --dry-run >"$TMP/dry-run.txt"
check 'silence-cut dry-run prints ffmpeg command' grep -q '^ffmpeg ' "$TMP/dry-run.txt"
check 'silence-cut dry-run does not render' test ! -e "$TMP/dry-run.mp4"

cat > "$TMP/turkish.words.json" <<'JSON'
[
  {"word":"İstanbul", "start":0.10, "end":0.62, "prob":0.99},
  {"word":"ışık", "start":0.64, "end":1.00, "prob":0.98},
  {"word":"güzel", "start":1.05, "end":1.43, "prob":0.97},
  {"word":"çalışıyor", "start":2.20, "end":2.80, "prob":0.96}
]
JSON
python3 "$ROOT/scripts/transcribe.py" --from-words "$TMP/turkish.words.json" \
  --out-dir "$TMP/from-words"
check 'from-words creates SRT' test -s "$TMP/from-words/turkish.srt"
check 'from-words creates text' test -s "$TMP/from-words/turkish.txt"
check 'from-words creates word JSON' test -s "$TMP/from-words/turkish.words.json"
check 'from-words creates segment JSON' test -s "$TMP/from-words/turkish.segments.json"
check 'from-words keeps Turkish text' grep -q 'İstanbul' "$TMP/from-words/turkish.txt"

for preset in tiktok-bold karaoke-highlight minimal youtube; do
  python3 "$ROOT/scripts/captions_ass.py" "$TMP/turkish.words.json" "$TMP/$preset.ass" \
    --width 320 --height 568 --preset "$preset" --uppercase
  check "$preset ASS has resolution and dialogue" assert_ass "$TMP/$preset.ass"
done
check 'Turkish uppercase maps dotted and dotless i' grep -q 'İSTANBUL IŞIK' "$TMP/tiktok-bold.ass"
python3 "$ROOT/scripts/captions_ass.py" "$TMP/turkish.words.json" \
  "$TMP/karaoke-k.ass" --width 320 --height 568 --preset karaoke-highlight \
  --karaoke-mode k
check 'karaoke k mode writes timed syllable tags' grep -Fq '{\k' "$TMP/karaoke-k.ass"
python3 "$ROOT/scripts/captions_ass.py" "$TMP/from-words/turkish.srt" \
  "$TMP/from-srt.ass" --video "$TMP/source.mp4" --preset minimal
check 'SRT input and video dimension probe work' assert_ass "$TMP/from-srt.ass"
ffmpeg -hide_banner -loglevel error -y -i "$TMP/source.mp4" \
  -vf "subtitles=$TMP/tiktok-bold.ass" -c:v libx264 -crf 20 -c:a copy "$TMP/burned.mp4"
check 'ASS subtitles burn successfully' test -s "$TMP/burned.mp4"
check 'burned output has video stream' probe_has_stream "$TMP/burned.mp4" v:0
check 'burned output keeps source dimensions' probe_dimensions "$TMP/burned.mp4" 320x568

set +e
python3 "$ROOT/scripts/transcribe.py" "$TMP/source.mp4" --out-dir "$TMP/real" \
  >"$TMP/transcribe.out" 2>"$TMP/transcribe.err"
transcribe_status=$?
set -e
if [[ $transcribe_status -eq 2 ]]; then
  check 'missing Whisper exits 2 with install hint' \
    grep -q 'pip install faster-whisper' "$TMP/transcribe.err"
elif [[ $transcribe_status -eq 0 ]]; then
  check 'installed Whisper creates word output' test -s "$TMP/real/source.words.json"
else
  printf 'FAIL: real transcription exited with status %s\n' "$transcribe_status"
  FAIL=$((FAIL + 1))
fi

printf 'Checks: %s passed, %s failed\n' "$PASS" "$FAIL"
[[ "$FAIL" -eq 0 ]]

#!/usr/bin/env bash
# Tests for voiceover.py and EDL voiceovers. Backends that are not installed are
# skipped (SKIP), so the suite passes on machines without TTS; argument checks and
# the EDL mixing test always run.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VO="$ROOT/scripts/voiceover.py"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
fails=0

pass() { echo "PASS: $1"; }
fail() { echo "FAIL: $1"; fails=$((fails + 1)); }
duration() { ffprobe -v error -show_entries format=duration -of csv=p=0 "$1" 2>/dev/null; }
between() { awk -v d="$1" -v lo="$2" -v hi="$3" 'BEGIN { exit !(d >= lo && d <= hi) }'; }
expect_code() {  # expect_code CODE NAME CMD...
  local want="$1" name="$2"; shift 2
  "$@" >"$TMP/out.log" 2>&1
  local got=$?
  if [ "$got" = "$want" ]; then pass "$name"; else fail "$name (exit $got, want $want)"; fi
}

# --- argument handling (no backend needed) ---
expect_code 2 "missing text rejected" python3 "$VO" "$TMP/x.wav" --backend piper --lang tr
expect_code 2 "speed out of range rejected" python3 "$VO" "$TMP/x.wav" --text hi --speed 3 \
  --backend piper --lang tr
expect_code 2 "kokoro refuses Turkish" python3 "$VO" "$TMP/x.wav" --text Merhaba \
  --backend kokoro --lang tr
expect_code 2 "ref-audio needs chatterbox" python3 "$VO" "$TMP/x.wav" --text hi \
  --backend kokoro --ref-audio "$TMP/none.wav"
expect_code 2 "non-wav output rejected" python3 "$VO" "$TMP/x.mp3" --text hi \
  --backend piper --lang tr

installed() {  # does the TTS venv import this module?
  local py="${ZAPZUP_TTS_HOME:-$HOME/.local/share/zapzup-edit}/venv/bin/python"
  [ -x "$py" ] && "$py" -c "import $1" >/dev/null 2>&1
}

synth_check() {  # synth_check NAME MODULE OUT LO HI ARGS...
  local name="$1" module="$2" out="$3" lo="$4" hi="$5"; shift 5
  if ! installed "$module"; then echo "SKIP: $name ($module not installed)"; return; fi
  if python3 "$VO" "$out" "$@" >"$TMP/synth.log" 2>&1; then
    local d; d="$(duration "$out")"
    if [ -n "$d" ] && between "$d" "$lo" "$hi"; then
      pass "$name ($(tail -1 "$TMP/synth.log"))"
    else
      fail "$name: duration '$d' not in $lo..$hi"
    fi
  else
    fail "$name: $(tail -3 "$TMP/synth.log")"
  fi
}

TR_TEXT="Merhaba, bu bir deneme. Şimdi İzle!"
synth_check "kokoro English" kokoro_onnx "$TMP/en.wav" 1 12 \
  --backend kokoro --lang en --text "This is a test. It should sound natural." \
  --srt-out "$TMP/en.srt"
synth_check "piper Turkish" piper "$TMP/tr_piper.wav" 1 12 \
  --backend piper --lang tr --text "$TR_TEXT"
synth_check "chatterbox Turkish" chatterbox "$TMP/tr_cb.wav" 1 15 \
  --backend chatterbox --lang tr --seed 7 --text "$TR_TEXT"

if [ -f "$TMP/en.srt" ]; then
  if grep -q -- "-->" "$TMP/en.srt" && [ "$(grep -c -- '-->' "$TMP/en.srt")" = 2 ]; then
    pass "SRT has one cue per sentence"
  else
    fail "SRT cues wrong: $(cat "$TMP/en.srt")"
  fi
fi

# --- EDL with a voiceover, muted program audio and ducked music ---
voice="$TMP/tr_piper.wav"
[ -f "$voice" ] || voice="$TMP/en.wav"
if [ ! -f "$voice" ]; then
  ffmpeg -v error -y -f lavfi -i "sine=frequency=300:duration=2" -ar 48000 "$TMP/tone.wav"
  voice="$TMP/tone.wav"
fi
ffmpeg -v error -y -f lavfi -i testsrc2=size=320x240:rate=24:duration=4 \
  -f lavfi -i sine=frequency=880:duration=4 -c:v libx264 -pix_fmt yuv420p -c:a aac \
  -shortest "$TMP/clip.mp4"
ffmpeg -v error -y -f lavfi -i "sine=frequency=220:duration=1.5" -ar 48000 "$TMP/music.wav"
cat >"$TMP/edl.json" <<EOF
{
  "inputs": [{"id": "clip", "path": "$TMP/clip.mp4"}],
  "output": {"width": 320, "height": 240, "fps": 24, "preset": "ultrafast"},
  "segments": [{"source": "clip", "start": 0, "end": 4}],
  "voiceovers": [{"path": "$voice", "start": 0.5, "volume": 1.0, "fade_in": 0.05,
                  "fade_out": 0.1}],
  "music": {"path": "$TMP/music.wav", "volume": 0.2, "loop": true, "duck": true},
  "audio": {"program_volume": 0, "loudnorm": true, "target_lufs": -16}
}
EOF
if python3 "$ROOT/scripts/render_edl.py" "$TMP/edl.json" "$TMP/out.mp4" >"$TMP/render.log" 2>&1
then
  d="$(duration "$TMP/out.mp4")"
  if between "$d" 3.8 4.3; then pass "EDL with voiceover renders (${d}s)"; else
    fail "EDL duration $d"; fi
  if ffprobe -v error -select_streams a -show_entries stream=codec_type -of csv=p=0 \
    "$TMP/out.mp4" | grep -q audio; then pass "output has audio"; else fail "no audio"; fi
  if grep -q "program_volume\|volume=0\[progvol\]" <(python3 "$ROOT/scripts/render_edl.py" \
    --print-graph "$TMP/edl.json" "$TMP/out2.mp4" 2>&1); then
    pass "program_volume applied in graph"
  else
    fail "program_volume missing from graph"
  fi
else
  fail "EDL with voiceover: $(tail -3 "$TMP/render.log")"
fi

if [ "$fails" -gt 0 ]; then echo "voiceover: $fails failure(s)"; exit 1; fi
echo "PASS: all voiceover checks"

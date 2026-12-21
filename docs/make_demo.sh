#!/usr/bin/env bash
# Rebuild the README demo assets in docs/ using zapzup-edit's own scripts.
# Needs ffmpeg with libass + drawtext. Run: bash docs/make_demo.sh
# Source footage is generated (no third-party video), so the output is free to redistribute.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
S="$ROOT/scripts"
OUT="$ROOT/docs"
T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT
FONT="${DEMO_FONT:-$(fc-match -f '%{file}' 'Inter:bold' 2>/dev/null || echo DejaVuSans-Bold.ttf)}"

# 1) Synthetic 16:9 "talking head" source: animated gradient, a waveform as the "speaker",
#    a 1.5 s silent gap in the middle (the kind of dead air silence_cut removes).
# A voice-like tone (tremolo) drawn as a waveform stands in for a speaker; it goes flat in the gap.
ffmpeg -v error -y \
  -f lavfi -i "gradients=s=1280x720:c0=0x1e1b4b:c1=0x6d28d9:x0=0:y0=0:x1=1280:y1=720:speed=0.004:rate=30,format=yuv420p" \
  -f lavfi -i "sine=frequency=140:sample_rate=48000,volume=6,tremolo=f=4:d=0.9,tremolo=f=1.3:d=0.6" \
  -filter_complex "[1:a]volume='if(between(t,3,4.5),0,1)':eval=frame,asplit[a][wa];\
[wa]showwaves=s=1000x320:mode=cline:rate=30:colors=0x67e8f9:draw=full,format=rgba[w];\
[0:v][w]overlay=x=140:y=200:shortest=1,\
drawtext=fontfile='$FONT':text='16\\:9 kaynak':fontsize=40:fontcolor=white:x=40:y=40,\
drawtext=fontfile='$FONT':text='%{pts\\:hms}':fontsize=28:fontcolor=white@0.8:x=w-tw-40:y=40[v]" \
  -map "[v]" -map "[a]" -t 8 -c:v libx264 -pix_fmt yuv420p -c:a aac "$T/source.mp4"

# 2) Remove the silent gap, then reframe to 9:16 with a blurred background.
python3 "$S/silence_cut.py" "$T/source.mp4" "$T/tight.mp4" >/dev/null
python3 "$S/reframe.py" "$T/tight.mp4" "$T/vertical.mp4" --aspect 9:16 --mode blur-pad --width 720 >/dev/null

# 3) Word-by-word captions (word timings written by hand; transcribe.py makes these from speech).
cat > "$T/talk.words.json" <<'JSON'
[
  {"word":"Bu","start":0.20,"end":0.45},
  {"word":"videoyu","start":0.45,"end":0.95},
  {"word":"tek","start":0.95,"end":1.20},
  {"word":"cümleyle","start":1.20,"end":1.80},
  {"word":"editledim.","start":1.80,"end":2.50},
  {"word":"Sessizlik","start":2.70,"end":3.30},
  {"word":"gitti,","start":3.30,"end":3.80},
  {"word":"altyazı","start":3.90,"end":4.50},
  {"word":"geldi!","start":4.50,"end":5.40}
]
JSON
DUR=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$T/vertical.mp4")
python3 "$S/captions_ass.py" "$T/talk.words.json" "$T/talk.ass" --video "$T/vertical.mp4" \
  --preset tiktok-bold --max-words 2 --uppercase --font Inter --size 64 --position center >/dev/null
ffmpeg -v error -y -i "$T/vertical.mp4" -vf "ass=$T/talk.ass" -c:v libx264 -pix_fmt yuv420p -an "$T/final.mp4"

# 4) Side-by-side before/after GIF with the request typed on top.
PROMPT='> "sessizlikleri at, dikey yap, altyazı ekle"'
ffmpeg -v error -y -i "$T/source.mp4" -i "$T/final.mp4" -filter_complex "\
color=c=0x0b0b10:s=1200x760:r=12[bg];\
[0:v]fps=12,scale=640:360,setsar=1[b];\
[1:v]fps=12,scale=360:640,setsar=1,tpad=stop_mode=clone:stop_duration=8[a];\
[bg][b]overlay=x=60:y=250:shortest=1[t1];\
[t1][a]overlay=x=790:y=100[t2];\
[t2]drawtext=fontfile='$FONT':text='$PROMPT':fontsize=30:fontcolor=0xa5f3fc:x=60:y=40,\
drawtext=fontfile='$FONT':text='ÖNCE · BEFORE':fontsize=22:fontcolor=white@0.7:x=60:y=210,\
drawtext=fontfile='$FONT':text='SONRA · AFTER':fontsize=22:fontcolor=white@0.7:x=790:y=60,\
drawtext=fontfile='$FONT':text='→':fontsize=72:fontcolor=white:x=715:y=390,\
drawtext=fontfile='$FONT':text='zapzup-edit':fontsize=22:fontcolor=white@0.5:x=60:y=h-50,\
split[s0][s1];[s0]palettegen=max_colors=64:stats_mode=diff[p];\
[s1][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle" -t "$DUR" -loop 0 "$OUT/demo.gif"

# 5) Still frame of the vertical result, for places that do not play GIFs.
ffmpeg -v error -y -ss 1.5 -i "$T/final.mp4" -frames:v 1 "$OUT/after-vertical.png"

echo "wrote $OUT/demo.gif ($(du -h "$OUT/demo.gif" | cut -f1)) and $OUT/after-vertical.png"

# Speech transcription and caption styling

## Transcription workflow

Run `python3 ~/.claude/skills/zapzup-edit/scripts/transcribe.py INPUT --language auto --model small --output transcript`. faster-whisper is preferred for lower memory use; openai-whisper is fallback. Install one separately when authorized: `pip install faster-whisper` or `pip install openai-whisper`. The script should write `transcript.words.json`, `transcript.segments.json`, `transcript.srt`, and `transcript.txt`. Select `tr` for Turkish or `en` for English where detection is unreliable. Word timestamps need manual review around music, overlap and proper nouns. Never assume model output is verbatim or correct.

## ASS generation

`captions_ass.py WORDS.json captions.ass --preset tiktok-bold --width 1080 --height 1920 --position bottom --max-words 4`. Presets: `tiktok-bold` (large outlined, compact phrase chunks), `karaoke-highlight` (word timing and highlight), `minimal` (smaller unobtrusive), `youtube` (landscape subtitle style). Limit line width with max chars; use `--uppercase` only when requested or when the design needs it. Set font explicitly if Arial is unavailable.

ASS events use centiseconds (`h:mm:ss.cc`). Define PlayRes to match output resolution. Bottom captions should sit above app controls (roughly lower-middle, not at the canvas edge); top and center positions need similar clearance. Use `MarginV` or explicit `\pos`. Use a thick outline and subtle shadow for variable footage. Avoid relying only on color for karaoke; preserve legibility in grayscale. Burn captions only after reviewing SRT and sampled frames.

Example filter: `ffmpeg -i input.mp4 -vf "ass=captions.ass" -c:v libx264 -crf 20 -c:a copy output.mp4`. If input/output audio timing differs, re-encode audio and inspect sync.

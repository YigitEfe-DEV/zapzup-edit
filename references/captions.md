# Captions

Use `scripts/transcribe.py INPUT --language tr --output BASE` for Turkish or omit language for detection. It prefers faster-whisper, then openai-whisper, and writes word-level JSON plus SRT. Inspect and correct proper nouns, punctuation, and timing before burning in. `captions_ass.py WORDS.json out.ass --preset tiktok-bold|karaoke-highlight|minimal --max-words 4` emits ASS. Burn with `ffmpeg -i in.mp4 -vf "ass=out.ass" -c:a copy out.mp4` (escape paths as required by ffmpeg).

For shorts, use 1–5 words per event, high contrast, bold sans serif, outline or shaded box, and position in the central safe region. Karaoke mode highlights each word in yellow. For accurate true per-word timing, transcribe with word timestamps; group events without stretching timing. Always review Turkish diacritics and names.

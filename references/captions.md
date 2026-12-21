# Transcription and captions

This workflow creates a word-timed transcript, groups it into readable caption lines, writes
an ASS subtitle file, and burns that file into a rendered video. Keep the original media and
write each generated artifact to a new path.

## 1. Transcribe

Run `scripts/transcribe.py INPUT --out-dir DIR`. It extracts 16 kHz mono WAV audio with
FFmpeg, then uses `faster-whisper` when installed and falls back to `openai-whisper`.
The default model is `small`; `--model medium` or `large-v3` may improve recognition at the
cost of memory and speed. Set `--language tr`, `--language en`, or another Whisper language
code when the language is known. `auto` is the default. `--device auto` lets faster-whisper
select its runtime; use `cuda` or `cpu` to choose explicitly.

The output directory receives `STEM.words.json` (one record per word with `word`, `start`,
`end`, and `prob`), `STEM.segments.json`, `STEM.srt`, and `STEM.txt`. Transcription quality
is model-dependent. Review names, punctuation, numbers, and timing before delivery. To rebuild
SRT and text files from an edited word list without a model, run:

```sh
scripts/transcribe.py --from-words reviewed.words.json --out-dir captions
```

## Turkish transcription tips

Use `--language tr` for Turkish speech. Listen for proper names and borrowed words, and check
apostrophes on suffixes attached to proper names. Turkish uses dotted `İ/i` and dotless `I/ı`;
check that these remain distinct. Automatic recognition can miss diacritics such as `ş`, `ğ`,
`ı`, `ö`, `ü`, and `ç`. Correct the JSON or SRT text before building the final captions. The
`captions_ass.py --uppercase` option applies Turkish-aware uppercase conversion (`i` to `İ`,
`ı` to `I`).

## 2. Build ASS captions

```sh
scripts/captions_ass.py clip.words.json clip.ass --video clip.mp4 --preset tiktok-bold
```

Alternatively provide both `--width` and `--height`. Those values become `PlayResX` and
`PlayResY`, so use the dimensions of the final video. Supported presets:

| Preset | Appearance |
| --- | --- |
| `tiktok-bold` | Large bold white type, thick black outline, center-lower placement |
| `karaoke-highlight` | A line stays visible while active and its current word is highlighted |
| `minimal` | Smaller clean white captions with a restrained outline |
| `youtube` | Bottom captions with a semi-transparent background box |

The karaoke preset uses timed per-word dialogue events by default. Use
`--karaoke-mode k` for a single line with ASS `\\k` karaoke tags. `--max-words` and
`--max-chars` constrain line size; a pause over 0.6 seconds starts a new line. Tune
`--font`, `--size`, `--position bottom|center|top`, `--primary-color`, and
`--highlight-color` as needed. Colors accept `#RRGGBB` or ASS `&HAABBGGRR&` values.

## ASS styling fields

The generated file uses one `Default` style. The `Style:` row follows the `Format:` fields:

| Field | Effect |
| --- | --- |
| Fontname / Fontsize | Typeface and size in PlayRes pixels |
| PrimaryColour | Main text color (ASS alpha, blue, green, red order) |
| SecondaryColour | Karaoke secondary/highlight color |
| OutlineColour / BackColour | Outline and shadow/box colors |
| Bold / Italic | Font emphasis flags (`-1` means enabled) |
| BorderStyle | `1` outline/shadow; `3` opaque or semi-transparent box |
| Outline / Shadow | Outline thickness and shadow depth |
| Alignment | ASS keypad placement: 2 bottom-center, 5 center, 8 top-center |
| MarginL / MarginR / MarginV | Safe padding from the aligned screen edges |

ASS colors are written `&HAABBGGRR&`: alpha first, then blue, green, and red. `00` alpha is
opaque and `FF` is transparent. For BorderStyle 3, `BackColour` controls the caption box.

## 9:16 safe zones

For portrait video, keep captions away from app controls and overlays. The default bottom
position uses a larger lower margin so text sits above roughly the bottom 20% of the frame.
Check the result on the target platform because interface overlays vary. Keep important text
inside the central safe area, avoid the top title region, and inspect long lines at the final
phone resolution. Use `--position center` when the bottom area is busy.

## 3. Burn captions with FFmpeg

The subtitles filter renders ASS directly. Escape a path for FFmpeg's filter syntax if it
contains a colon, quote, comma, brackets, or backslash. `fontsdir` can point to a directory
containing a font file when the system does not have the selected typeface.

```sh
ffmpeg -i clip.mp4 -vf "subtitles=clip.ass:fontsdir=./fonts" \
  -c:v libx264 -crf 20 -c:a aac captioned.mp4
```

Use the filter against the final composition so PlayRes and safe zones match its dimensions.
Probe the result and inspect the opening, middle, and ending frames for legibility, clipping,
correct word timing, and the platform safe zone.

## Suggested workflow

1. Probe the source, then transcribe to a separate output directory.
2. Correct Turkish spelling, punctuation, names, and timing in the word JSON.
3. Generate ASS with the final output dimensions and chosen preset.
4. Burn captions after the final crop and canvas operations.
5. Check stream presence, duration, and dimensions with ffprobe and visually inspect frames.

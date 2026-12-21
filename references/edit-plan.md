# Edit decision list format

`render_edl.py` reads UTF-8 JSON and writes H.264/AAC. All times are seconds.
Segment `start`/`end` are source times; zoom, text, overlay, and subtitle times
are on the assembled output timeline. Paths are relative to the current
working directory or absolute. Output must differ from every input path.

## Schema

- `inputs` (required): non-empty array of `{ "id": string, "path": string }`.
  IDs are unique and referenced by segments.
- `output` (required): `{ "width": integer, "height": integer, "fps": number,
  "fit": "crop" | "pad" | "blur-pad", "crf": integer, "preset": string }`.
  Fit defaults to `crop`; CRF and preset default to 20 and `medium`. Crop fills
  then crops, pad fits with black bars, and blur-pad puts a blurred copy behind
  the fitted foreground.
- `segments` (required): ordered array of
  `{ "source": input-id, "start": number, "end": number, "speed": number }`.
  Speed defaults to 1. Any positive speed is supported through chained `atempo`
  stages. Segments normalize to output dimensions, frame rate, `yuv420p`, and
  48 kHz stereo. Missing source audio is replaced with silence. End must be
  within source duration.
- `transitions` (optional): one entry per boundary (`segments.length - 1`),
  either `null` or `{ "type": FFmpeg-xfade-name, "duration": seconds }`.
  Alternatively put `transition` on the preceding segment. Examples include
  `fade`, `wipeleft`, and `slideup`. Video uses xfade and audio uses acrossfade.
  Duration must be shorter than either adjacent segment. Final duration is the
  sum of speed-adjusted segment durations minus transition durations.
- `zooms` (optional): array of
  `{ "start": number, "end": number, "factor": number, "x": number,
  "y": number }`. Coordinates are normalized focal positions from 0 to 1;
  defaults are center (0.5, 0.5). Zooms apply on the output timeline.
- `texts` (optional): array with required `text`, `start`, and `end`; optional
  `position` (`top`, `center`, `bottom`), `x`, `y`, `size`, `color`, `box`,
  `box_color`, and `font_file`. Explicit x/y are FFmpeg expressions and
  override preset coordinates. Text uses UTF-8 text files, preserving Turkish
  characters. Box defaults false.
- `subtitles` (optional): `{ "path": .srt-or-.ass-path }`, burned in with
  FFmpeg's subtitles filter.
- `overlays` (optional): array with required `path`; optional `position`
  (`top-left`, `top-right`, `bottom-left`, `bottom-right`), `x`, `y`, `width`,
  `opacity`, `start`, and `end`. Explicit coordinates override corner presets.
  Defaults: bottom-right, native image width, opacity 1, start 0, end final
  duration.
- `music` (optional): `{ "path": audio-path, "volume": number, "fade_in":
  seconds, "fade_out": seconds, "loop": true, "duck": boolean,
  "duck_threshold": number, "duck_ratio": number }`. Music loops, trims to the
  final duration, fades, and mixes with the edit. Ducking uses sidechaincompress
  with the voice as key. Defaults: volume 0.15, duck false, threshold 0.03,
  ratio 8. The renderer loops music to cover the composition.
- `audio` (optional): `{ "loudnorm": boolean, "target_lufs": number, "program_volume": number }`.
  `program_volume` scales the original (segment) audio before voiceovers and music are
  mixed: 1 keeps it, 0.3 lowers it under a narration, 0 mutes it (replace audio with a
  voiceover).
  Loudness normalization defaults to -14 LUFS when enabled.

`--dry-run` prints the command without rendering. `--print-graph` prints only
the filter_complex graph.

## Full examples

### Vertical Reel with two sources and a wipe

```json
{
  "inputs": [
    {"id": "intro", "path": "media/intro.mp4"},
    {"id": "detail", "path": "media/detail.mp4"}
  ],
  "output": {"width": 1080, "height": 1920, "fps": 30, "fit": "blur-pad", "crf": 20, "preset": "medium"},
  "segments": [
    {"source": "intro", "start": 0, "end": 4.5, "speed": 1},
    {"source": "detail", "start": 1, "end": 6, "speed": 1.25,
     "transition": {"type": "wipeleft", "duration": 0.6}}
  ],
  "zooms": [{"start": 2, "end": 4, "factor": 1.25, "x": 0.5, "y": 0.42}],
  "texts": [
    {"text": "Yeni koleksiyon", "start": 0.4, "end": 3.4, "position": "top", "size": 64, "color": "white", "box": true, "box_color": "black@0.55"},
    {"text": "Şimdi İzle ğüşıöç", "start": 3, "end": 7, "position": "bottom", "size": 52}
  ],
  "subtitles": {"path": "media/captions.srt"},
  "overlays": [{"path": "media/logo.png", "position": "top-right", "width": 160, "opacity": 0.8, "start": 0, "end": 8.9}],
  "music": {"path": "media/bed.wav", "volume": 0.14, "fade_in": 0.5, "fade_out": 1, "loop": true, "duck": true, "duck_threshold": 0.025, "duck_ratio": 8},
  "audio": {"loudnorm": true, "target_lufs": -14}
}
```

### Landscape interview with explicit coordinates

```json
{
  "inputs": [{"id": "interview", "path": "media/interview.mp4"}],
  "output": {"width": 1920, "height": 1080, "fps": 25, "fit": "pad", "crf": 19, "preset": "slow"},
  "segments": [
    {"source": "interview", "start": 12, "end": 23.5, "speed": 1},
    {"source": "interview", "start": 31, "end": 39, "speed": 0.8}
  ],
  "transitions": [null],
  "zooms": [{"start": 4, "end": 8, "factor": 1.18, "x": 0.58, "y": 0.45}],
  "texts": [{"text": "Dr. Ayşe Yılmaz", "start": 0, "end": 5, "x": "80", "y": "80", "size": 42, "color": "white", "box": true}],
  "subtitles": {"path": "media/interview.ass"},
  "overlays": [{"path": "media/brand.png", "x": "W-w-48", "y": "H-h-48", "width": 220, "opacity": 0.7, "start": 0, "end": 21.5}],
  "audio": {"loudnorm": true, "target_lufs": -14}
}
```

### Square product cut with a slide and music

```json
{
  "inputs": [
    {"id": "wide", "path": "media/product-wide.mp4"},
    {"id": "closeup", "path": "media/product-closeup.mp4"}
  ],
  "output": {"width": 1080, "height": 1080, "fps": 30, "fit": "crop", "crf": 21, "preset": "fast"},
  "segments": [
    {"source": "wide", "start": 0.5, "end": 5, "speed": 1.5},
    {"source": "closeup", "start": 0, "end": 4, "speed": 0.5}
  ],
  "transitions": [{"type": "slideup", "duration": 0.4}],
  "texts": [{"text": "Sade tasarım. Güçlü etki.", "start": 0.2, "end": 8, "position": "center", "size": 48, "color": "white", "box": true, "box_color": "black@0.6"}],
  "overlays": [{"path": "media/logo.png", "position": "bottom-right", "width": 96, "opacity": 0.85, "start": 0, "end": 10.6}],
  "music": {"path": "media/music.wav", "volume": 0.18, "fade_in": 0.4, "fade_out": 0.8, "loop": true, "duck": false},
  "audio": {"loudnorm": true, "target_lufs": -14}
}
```

### Voiceovers

- `voiceovers` (optional): array of `{ "path": audio-path, "start": output-timeline-seconds,
  "volume": number, "fade_in": seconds, "fade_out": seconds }`. Voiceover audio is delayed
  and mixed with program audio. When `music.duck` is true, music ducks under both program
  speech and voiceovers.

Example:

```json
"voiceovers": [{"path": "edit/narration.wav", "start": 2.5, "volume": 1.0,
                "fade_in": 0.1, "fade_out": 0.2}]
```

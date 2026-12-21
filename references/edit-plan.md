# Edit plan (EDL)

JSON object: `source` is the input path; `segments` is an ordered list of source intervals with seconds-based `start`, `end`, and optional positive `speed`. Optional `scale` is `[width,height]`, optional `text` is one centered title. Example:

```json
{"source":"input.mp4","segments":[{"start":0,"end":4},{"start":7.5,"end":12,"speed":1.2}],"scale":[1080,1920],"text":"A title"}
```

Intervals must be within source duration and `end > start`. Renderer currently supports hard cuts, speed, scale, and one title; use ffmpeg recipes for transitions, music, and richer overlays.

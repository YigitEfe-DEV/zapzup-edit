# FFmpeg recipes

Use argument arrays (not shell-concatenated user strings) in scripts. Probe first; preserve source and encode a new file.

- Trim: `-ss 2 -i in.mp4 -t 5 -c:v libx264 -c:a aac out.mp4`. For frame-accurate cuts, put `-ss` after `-i` and re-encode.
- Concat: normalize dimensions, fps, pixel format, and audio first; then concat filter. Stream-copy concat only for matching codecs and parameters.
- Reframe: crop `crop=ih*9/16:ih`, then scale `1080:1920`; smart center can follow a tracked face, otherwise center crop. Blur-pad: scale a background to fill, blur, overlay a foreground fitted with `force_original_aspect_ratio=decrease`.
- Scale: `scale=1920:-2:flags=lanczos`. Speed: video `setpts=(PTS-STARTPTS)/1.25`, audio `atempo=1.25` (chain atempo for factors outside 0.5–2).
- Fade: `fade=t=in:st=0:d=.4,fade=t=out:st=END:d=.5`; audio `afade`. Crossfade clips with `xfade` after matching fps/size/timebase and `acrossfade` for audio.
- Overlay/watermark: `overlay=W-w-24:H-h-24`; use `format=rgba,colorchannelmixer=aa=0.5` for opacity. Text: `drawtext` with escaped text and font path; prefer a generated text file for arbitrary strings.
- ASS subtitles: `-vf ass=captions.ass`; style with a readable font, outline, shadow, safe margins. Use word-level ASS events for karaoke.
- Music ducking: `sidechaincompress` with dialogue as detector, or lower music (`volume=0.12`) and mix; `amix=duration=first:dropout_transition=2`. Loudness target: `loudnorm=I=-14:TP=-1.5:LRA=11`, then measure and optionally apply measured second pass.
- Silence removal: `silencedetect=noise=-35dB:d=0.5`, parse boundaries and retain padded intervals; avoid cutting breaths. Jump cuts are ordered trimmed segments joined by concat.
- Color: `eq=contrast=1.05:saturation=1.05:brightness=0.01`; LUT: `lut3d=file.cube`. Check skin and highlights on representative frames.
- Stabilize: two-pass `vidstabdetect` then `vidstabtransform` where FFmpeg is built with vid.stab; inspect crop/edges.
- GIF: `fps=12,scale=480:-1:flags=lanczos`, palettegen/paletteuse. Thumbnail: extract a representative frame with `-ss` and `-frames:v 1`.
- Hardware: software libx264 is portable; NVENC/QSV/VideoToolbox can accelerate but vary in availability and quality. Check `ffmpeg -encoders`; don’t assume hardware exists. Use `-pix_fmt yuv420p` for broad playback.

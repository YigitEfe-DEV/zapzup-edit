# FFmpeg recipes

These recipes assume a recent FFmpeg with libx264, libass, and common filters. Check `ffmpeg -filters` and `ffmpeg -encoders` on the target machine. Use argument arrays in scripts; quote shell paths. Never overwrite the source.

## Inspect and trim

```sh
ffprobe -v error -show_format -show_streams -of json input.mp4
ffmpeg -ss 12.5 -i input.mp4 -t 8 -map 0:v:0 -map 0:a? -c:v libx264 -crf 20 -c:a aac output.mp4
```

Input seeking is fast but keyframe approximate. For frame-accurate trim, place `-ss` after `-i`, re-encode, and verify endpoints.

## Concatenation

Stream-copy concat requires matching stream layouts, codecs, timebases, dimensions and parameters. Otherwise normalize each input to common dimensions, frame rate, pixel format, sample rate and channel layout, then use the concat filter. Reset timestamps before joining. Inspect audio continuity and frame boundaries.

```sh
ffmpeg -i a.mp4 -i b.mp4 -filter_complex '[0:v]scale=1280:720,fps=30,setsar=1,setpts=PTS-STARTPTS[v0];[1:v]scale=1280:720,fps=30,setsar=1,setpts=PTS-STARTPTS[v1];[0:a]aresample=48000,asetpts=PTS-STARTPTS[a0];[1:a]aresample=48000,asetpts=PTS-STARTPTS[a1];[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]' -map '[v]' -map '[a]' -c:v libx264 -crf 20 -c:a aac out.mp4
```

## Crop, fit, scale and speed

- Scale preserving ratio: `scale=1920:-2:flags=lanczos`.
- Center crop to 9:16: `crop=ih*9/16:ih,scale=1080:1920`.
- Square center crop: `crop=min(iw\,ih):min(iw\,ih),scale=1080:1080`.
- Portrait 4:5: crop to `ih*4/5:ih`, then scale to 1080×1350.
- Pad: `scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black`.
- Blur background: split input; scale/crop one branch to canvas and blur it; scale the foreground to fit; overlay centered.
- Speed 1.5x: video `setpts=(PTS-STARTPTS)/1.5`, audio `atempo=1.5`. Chain atempo factors to keep each in 0.5–2.0.

## Fades and transitions

Fade video in/out with `fade=t=in:st=0:d=0.4` and `fade=t=out:st=9.5:d=0.5`; audio uses `afade`. Crossfade two normalized clips with `xfade=transition=fade:duration=0.5:offset=...` and audio `acrossfade=d=0.5:c1=tri:c2=tri`. Offset is the first clip duration minus crossfade duration. Normalize timebase, fps, size and SAR before xfade. For many segments compute offsets from actual post-speed durations.

## Overlays and text

```sh
ffmpeg -i in.mp4 -i logo.png -filter_complex '[1:v]format=rgba,colorchannelmixer=aa=0.65[logo];[0:v][logo]overlay=W-w-32:H-h-32' -c:a copy out.mp4
ffmpeg -i in.mp4 -vf "drawtext=text='Hello':x=(w-text_w)/2:y=h*0.2:fontsize=52:fontcolor=white:box=1:boxcolor=black@0.5" -c:a copy out.mp4
```

For arbitrary text use `textfile=`. Escape colon, backslash, quote and commas in filter values. Use a known font path if fontconfig lookup is unreliable.

## Subtitles and captions

Burn ASS with `-vf ass=captions.ass`; SRT can use `subtitles=captions.srt`. ASS supports precise placement, outline, shadow and karaoke tags. Caption text should remain inside the platform safe region. Review spelling and timing before burn-in because burned text cannot be edited afterward.

## Audio mix, ducking and loudness

Use `volume=0.12` for a quiet bed. Use `sidechaincompress` with voice as detector to lower music during speech; ensure both tracks have matching sample rate/channel layout. Fade music at both ends with `afade`. Mix voice and music using `amix=inputs=2:duration=first:dropout_transition=2`. Add `loudnorm=I=-14:TP=-1.5:LRA=11` at final audio stage; measure output and avoid clipping. Integrated loudness target is a delivery choice, not a guarantee of platform normalization behavior.

## Silence, jump cuts and color

Detect pauses: `-af silencedetect=noise=-35dB:d=0.5`. Keep padding around speech to preserve breaths and consonants. Join retained ranges using timestamp-reset concat. Jump cuts are simply ordered trimmed segments; inspect for abrupt mouth/gesture discontinuity. Basic grade: `eq=contrast=1.04:saturation=1.05:brightness=0.01`; LUT: `lut3d=file=look.cube`. Compare skin tones and highlights before/after.

## Stabilization, GIF and thumbnails

Stabilization needs a two-pass vid.stab build: `vidstabdetect` then `vidstabtransform`; inspect borders and crop. GIF: generate palette using `fps=12,scale=480:-1:flags=lanczos,palettegen`, then paletteuse. Thumbnail: seek to a representative frame and extract one PNG/JPEG; avoid black transitions and motion blur.

## Hardware and export

Portable default: H.264 `libx264 -crf 20 -preset medium -pix_fmt yuv420p`, AAC 192k. Lower CRF improves quality and increases size. Hardware encoders (NVENC, QSV, VideoToolbox) depend on platform/build and can differ in quality; check availability first. Preserve source frame rate unless the destination requires another cadence. Verify dimensions, duration, streams and sampled frames after every render.

# FFmpeg recipes

Examples use shell quoting for readability; automation should pass argument arrays,
never `shell=True`. Keep source files intact and write to a distinct output path.
Check installed filters with `ffmpeg -filters` and encoders with `ffmpeg -encoders`.

## Probe and trim

```sh
ffprobe -v error -show_format -show_streams -of json input.mp4
# Fast seek: usually starts at a nearby keyframe when stream copying.
ffmpeg -ss 12.5 -i input.mp4 -t 8 -map 0:v:0 -map '0:a?' -c copy fast.mp4
# Accurate seek: decode/re-encode from the requested timestamp.
ffmpeg -i input.mp4 -ss 12.5 -t 8 -map 0:v:0 -map '0:a?' -c:v libx264 -crf 20 -c:a aac accurate.mp4
```

For frame-accurate boundaries, put `-ss` after `-i` and re-encode. Input seeking is
faster for long files but may include earlier frames when copying. Verify endpoints.

## Cut out a middle section

Trim the ranges before and after the unwanted interval, reset timestamps, then concat.
For example, remove 5–8 seconds from a 20-second source:

```sh
ffmpeg -i input.mp4 -filter_complex "[0:v]trim=0:5,setpts=PTS-STARTPTS[v0];[0:a]atrim=0:5,asetpts=PTS-STARTPTS[a0];[0:v]trim=8:20,setpts=PTS-STARTPTS[v1];[0:a]atrim=8:20,asetpts=PTS-STARTPTS[a1];[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]" -map '[v]' -map '[a]' -c:v libx264 -c:a aac out.mp4
```

## Concatenate clips

Stream copy requires matching codecs, stream layouts, time bases, dimensions, and
parameters. Normalize streams and use the concat filter for mixed sources:

```sh
ffmpeg -i a.mp4 -i b.mp4 -filter_complex "[0:v]scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,fps=30,setsar=1,setpts=PTS-STARTPTS[v0];[1:v]scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,fps=30,setsar=1,setpts=PTS-STARTPTS[v1];[0:a]aresample=48000,aformat=channel_layouts=stereo,asetpts=PTS-STARTPTS[a0];[1:a]aresample=48000,aformat=channel_layouts=stereo,asetpts=PTS-STARTPTS[a1];[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]" -map '[v]' -map '[a]' -c:v libx264 -crf 20 -c:a aac out.mp4
```

## Speed, reverse, crop, and canvas

```sh
# 1.5x picture and sound
ffmpeg -i in.mp4 -vf "setpts=(PTS-STARTPTS)/1.5" -af "atempo=1.5" out.mp4
# Slow to half speed; audio pitch-preserving slowdown
ffmpeg -i in.mp4 -vf "setpts=2*(PTS-STARTPTS)" -af "atempo=0.5" out.mp4
# Reverse a short clip (memory use grows with clip duration)
ffmpeg -i in.mp4 -vf reverse -af areverse out.mp4
# Crop 9:16, then scale to an even canvas
ffmpeg -i in.mp4 -vf "crop=ih*9/16:ih,scale=1080:1920,setsar=1" out.mp4
# Fit and pad
ffmpeg -i in.mp4 -vf "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black,setsar=1" out.mp4
```

Each `atempo` stage should stay between 0.5 and 2.0; chain stages for more extreme
speed changes. Crop dimensions must be even for common 4:2:0 encoders.

## Blur background reframe, rotate, and flip

```sh
ffmpeg -i in.mp4 -filter_complex "[0:v]split[bg][fg];[bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=20:10[blur];[fg]scale=1080:1920:force_original_aspect_ratio=decrease[fit];[blur][fit]overlay=(W-w)/2:(H-h)/2" -c:v libx264 -c:a copy out.mp4
ffmpeg -i in.mp4 -vf "transpose=clock" -metadata:s:v:0 rotate=0 out.mp4
ffmpeg -i in.mp4 -vf hflip out.mp4
ffmpeg -i in.mp4 -vf vflip out.mp4
```

## Fades and transitions

```sh
ffmpeg -i in.mp4 -vf "fade=t=in:st=0:d=0.4,fade=t=out:st=9.5:d=0.5" -af "afade=t=in:st=0:d=0.4,afade=t=out:st=9.5:d=0.5" out.mp4
# Two already-normalized clips; offset is first duration minus overlap
ffmpeg -i a.mp4 -i b.mp4 -filter_complex "[0:v][1:v]xfade=transition=fade:duration=0.5:offset=4.5[v];[0:a][1:a]acrossfade=d=0.5:c1=tri:c2=tri[a]" -map '[v]' -map '[a]' out.mp4
```

Normalize frame rate, size, pixel format, and time base before `xfade`. Compute each
later offset from cumulative durations minus all earlier overlaps. Supported transition
names depend on FFmpeg version (`fade`, `wipeleft`, `circleopen`, and others).

## Picture-in-picture, watermark, and text

```sh
ffmpeg -i main.mp4 -i inset.mp4 -filter_complex "[1:v]scale=320:-2[pip];[0:v][pip]overlay=W-w-32:H-h-32" -c:a copy pip.mp4
ffmpeg -i in.mp4 -i logo.png -filter_complex "[1:v]format=rgba,colorchannelmixer=aa=0.65[mark];[0:v][mark]overlay=W-w-32:H-h-32" -c:a copy logo.mp4
ffmpeg -i in.mp4 -vf "drawtext=text='Hello':x=(w-text_w)/2:y=h*0.2:fontsize=52:fontcolor=white:box=1:boxcolor=black@0.5" -c:a copy title.mp4
ffmpeg -i in.mp4 -vf "drawtext=textfile=title.txt:reload=0:x=40:y=h-160:fontsize=48:fontcolor=white" out.mp4
```

Use `textfile=` for arbitrary text and escape filter punctuation in paths. Select a
known font with `fontfile=` when fontconfig lookup is unavailable.

## Subtitles and audio

```sh
ffmpeg -i in.mp4 -vf "subtitles=captions.srt" -c:a copy burned.mp4
ffmpeg -i in.mp4 -vn -c:a pcm_s16le audio.wav
ffmpeg -i video.mp4 -i replacement.wav -map 0:v -map 1:a -c:v copy -c:a aac replaced.mp4
ffmpeg -i video.mp4 -i music.wav -filter_complex "[1:a]volume=0.12[m];[0:a][m]amix=inputs=2:duration=first:dropout_transition=2[a]" -map 0:v -map '[a]' mixed.mp4
ffmpeg -i in.mp4 -af "volume=0.8" out.mp4
```

For ducking, put dialogue on the detector input of `sidechaincompress` and music on its
main input. Match sample rate and channel layout first. Use fades on music beds to
avoid clicks at boundaries.

## Loudness, denoise, silence, and freeze

```sh
# First pass prints measured values; copy them into the second-pass filter.
ffmpeg -i in.wav -af loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json -f null -
ffmpeg -i in.wav -af "loudnorm=I=-14:TP=-1.5:LRA=11:measured_I=-20:measured_TP=-2:measured_LRA=6:measured_thresh=-30:offset=5" out.wav
ffmpeg -i in.mp4 -af "highpass=f=80,lowpass=f=12000,afftdn" out.mp4
ffmpeg -i in.mp4 -af "silencedetect=noise=-35dB:d=0.5" -f null -
ffmpeg -i in.mp4 -vf "tpad=stop_mode=clone:stop_duration=2" -t 12 freeze.mp4
```

Review speech after denoising; aggressive filtering damages consonants. Silence
removal requires detecting ranges, retaining a little padding, then joining those ranges.

## Zoom, slideshow, color, and sharpen

```sh
ffmpeg -i in.mp4 -vf "zoompan=z='min(zoom+0.002,1.15)':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920" zoom.mp4
ffmpeg -loop 1 -t 5 -i still.jpg -vf "zoompan=z='min(zoom+0.001,1.1)':d=125:s=1920x1080:fps=25" still.mp4
ffmpeg -i in.mp4 -vf "eq=contrast=1.04:saturation=1.05:brightness=0.01,curves=all='0/0 0.5/0.52 1/1'" grade.mp4
ffmpeg -i in.mp4 -vf "lut3d=file=look.cube" lut.mp4
ffmpeg -i in.mp4 -vf "unsharp=5:5:0.5:5:5:0.0" sharp.mp4
```

For a slideshow, normalize each still to a fixed size and frame rate, give it a duration,
then concatenate segments. Choose zoom direction and framing to preserve the subject.

## Stabilization, GIF, and thumbnails

```sh
ffmpeg -i in.mp4 -vf " vidstabdetect=shakiness=5:accuracy=15:result=transforms.trf" -f null -
ffmpeg -i in.mp4 -vf "vidstabtransform=input=transforms.trf:smoothing=20:crop=black" -c:v libx264 stabilized.mp4
ffmpeg -i in.mp4 -vf deshake fallback.mp4
ffmpeg -ss 3 -i in.mp4 -frames:v 1 -vf "scale=640:-2" thumb.png
ffmpeg -i in.mp4 -filter_complex "[0:v]fps=12,scale=480:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse" out.gif
```

`vidstabdetect` and `vidstabtransform` need a build with libvidstab and a two-pass
workflow. GIF palette generation usually gives better color than direct GIF encoding.

## Size targets and hardware encoding

For a target file size, compute total average bits per second as `target_bytes * 8 /
duration`. Subtract audio bitrate and reserve container overhead before setting `-b:v`.
Use two-pass encoding for tighter size targets. CRF is quality-based and does not
promise a file size.

```sh
ffmpeg -i in.mp4 -c:v libx264 -b:v 1800k -pass 1 -an -f mp4 /dev/null
ffmpeg -i in.mp4 -c:v libx264 -b:v 1800k -pass 2 -c:a aac -b:a 128k out.mp4
# Hardware options vary by host; inspect encoders before use.
ffmpeg -i in.mp4 -c:v h264_nvenc -cq 21 -c:a aac nvenc.mp4
ffmpeg -vaapi_device /dev/dri/renderD128 -i in.mp4 -vf format=nv12,hwupload -c:v h264_vaapi out.mp4
```

## Common pitfalls

- Stream-copy cuts begin on keyframes; re-encode when exact boundaries matter.
- Input `-ss` is fast; output `-ss` is accurate but can decode more frames.
- Set `-pix_fmt yuv420p` for broad player compatibility.
- Add `-movflags +faststart` for MP4 files intended for progressive web playback.
- Scale or crop to even dimensions for common 4:2:0 encoders.
- `-c:a copy` is only valid when the target container supports the source audio codec.
- Filter graphs with optional audio need explicit mapping or a silent audio source.
- Always inspect duration, dimensions, audio presence, and representative frames afterward.

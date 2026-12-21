# Platform delivery guide

Upload specifications can change by account, region, and app version. Treat these as
sensible export targets, then check the current upload UI for strict delivery work.
All bitrate values are video bitrate targets; use AAC audio at 128–192 kbit/s.

| Destination | Resolution / aspect | Typical maximum length | FPS | Video bitrate | Codec / container | File size and caption safe area |
| --- | --- | --- | --- | --- | --- | --- |
| TikTok | 1080×1920, 9:16 | 10 min upload; some accounts allow longer | 30 or 60 | 4–8 Mbit/s | H.264, MP4 | Keep text 120 px from left/right, 250 px from top, 420 px from bottom |
| Instagram Reels | 1080×1920, 9:16 | 3 min | 30 | 4–8 Mbit/s | H.264, MP4 | Keep text 120 px from sides, 250 px top, 420 px bottom |
| YouTube Shorts | 1080×1920, 9:16 | 3 min | 30 or 60 | 8–12 Mbit/s | H.264, MP4 | Keep text 100 px from sides, 180 px top, 300 px bottom |
| YouTube | 1920×1080, 16:9 | 12 hours | 24, 25, 30, 50, or 60 | 8 Mbit/s at 30 fps; 12 at 60 | H.264, MP4 | Keep titles and lower thirds 5% inside each edge |
| X | 1280×720, 16:9 (also vertical) | 2 min 20 sec | 30 | 5–8 Mbit/s | H.264, MP4 | Keep captions 5% inside each edge; preview mobile crop |
| LinkedIn | 1920×1080 or 1080×1920 | 10 min | 30 | 5–8 Mbit/s | H.264, MP4 | Keep captions 120 px from sides and 180 px from top/bottom |

Safe zones are conservative composition guides for a 1080×1920 canvas. Interface
controls vary, so keep critical words, faces, and logos in the central 840×1250 area.
Preview both the full-screen player and any profile-grid crop before delivery.

## Export presets

TikTok / Reels / Shorts vertical:

```sh
ffmpeg -i input.mp4 -vf "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2,setsar=1" -r 30 -c:v libx264 -crf 20 -preset medium -pix_fmt yuv420p -c:a aac -b:a 160k -movflags +faststart output.mp4
```

YouTube landscape:

```sh
ffmpeg -i input.mp4 -vf "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1" -r 30 -c:v libx264 -crf 20 -preset medium -pix_fmt yuv420p -c:a aac -b:a 192k -movflags +faststart output.mp4
```

X and LinkedIn landscape:

```sh
ffmpeg -i input.mp4 -vf "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,setsar=1" -c:v libx264 -crf 21 -pix_fmt yuv420p -c:a aac -b:a 160k -movflags +faststart output.mp4
```

Use `-r` only when a frame-rate conversion is intended. Avoid needlessly upscaling
small sources. For a strict size cap, calculate an average bitrate from target bytes,
duration, and audio bitrate, then leave 5–10% container overhead.

# Motion graphics escalation

Use FFmpeg for trims, reframes, captions, fades, simple titles and image overlays. Escalate to Remotion when an intro/outro needs coordinated typography, animated shapes, charts, repeated data-driven scenes or precise frame-based easing. HTML/CSS/canvas is suitable for simpler branded motion if browser rendering is already available. Avoid adding dependencies solely for a simple cut or title.

## Minimal Remotion approach

1. Create a composition with fixed width, height, fps and duration; define every asset explicitly.
2. Animate from frame numbers using interpolation with clamped endpoints; avoid wall-clock time.
3. Use local fonts/assets and keep text within safe margins. Render a short preview first.
4. Render a video or image sequence with Remotion CLI, inspect frames, then mux/normalize audio in FFmpeg.

Example conceptual component:

```tsx
const frame = useCurrentFrame();
const opacity = interpolate(frame, [0, 18], [0, 1], { extrapolateRight: "clamp" });
return <AbsoluteFill style={{backgroundColor: "#10131a"}}><h1 style={{opacity}}>A clear title</h1></AbsoluteFill>;
```

## HTML/canvas to FFmpeg

Render deterministic numbered PNG frames from a local HTML page at fixed viewport and fps using an existing browser automation setup. Keep the page self-contained and use `requestAnimationFrame` only if animation is driven by a supplied frame/time parameter. Then encode: `ffmpeg -framerate 30 -i frame-%05d.png -c:v libx264 -pix_fmt yuv420p motion.mp4`. Add source audio with `-i source.mp4` and map streams deliberately; trim or pad to match duration. Inspect first/middle/last frames before delivery. Never install browser or Node packages without user authorization.

These patterns are original summaries informed by common Remotion and HTML-video workflows; they do not reproduce repository code.

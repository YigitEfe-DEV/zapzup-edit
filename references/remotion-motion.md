# Motion graphics: when ffmpeg is not enough

Most edits never need this file. Read it when the user asks for an animated intro or outro,
kinetic typography, lower-thirds that slide in, animated charts or counters, or "motion
graphics". Pick the lightest tier that does the job.

| Tier | Tool | Good for | Cost |
|---|---|---|---|
| 1 | ffmpeg expressions | fading or sliding titles, simple lower-thirds, pop-in words | none, already installed |
| 2 | HTML/CSS page rendered frame by frame | branded cards, layouts, gradients, icons, web fonts | needs a headless browser (Chrome/Chromium + Node or Playwright) |
| 3 | Remotion (React) | multi-scene sequences, springs, data-driven templates, reusable brand kits | Node 18+, npm packages; check Remotion license for company use |

Ask before installing Node packages or a browser. Never install anything only to add a static
title: tier 1 covers that.

## Rules for every tier

- **Deterministic frames.** Every frame is a pure function of its frame number. No wall-clock
  timers, `Date.now()`, CSS transitions that run on real time, or unseeded randomness.
- **Same canvas as the edit.** Render at the output width, height and fps of the EDL.
- **Render overlays with transparency** (PNG sequence, ProRes 4444 or WebM VP9 with alpha)
  and composite them in ffmpeg, so the main edit stays in one place.
- **Text inside safe zones** (`platforms.md`), local font files only, check Turkish glyphs.
- **Short draft first**, look at a few frames, then render the full piece.

## Tier 1: ffmpeg-only animation

Slide-in title from the left with fade, visible 0.5 s to 3.5 s:

```bash
ffmpeg -i in.mp4 -vf "drawtext=textfile=title.txt:fontfile=/usr/share/fonts/TTF/DejaVuSans-Bold.ttf:\
fontsize=72:fontcolor=white:borderw=4:bordercolor=black:\
x='if(lt(t,0.5),-tw,min((w-tw)/2,-tw+(t-0.5)*(w)*2))':y=h*0.2:\
alpha='if(lt(t,0.5),0,if(lt(t,0.8),(t-0.5)/0.3,if(lt(t,3.2),1,max(0,(3.5-t)/0.3))))':\
enable='between(t,0.5,3.5)'" -c:a copy out.mp4
```

Lower-third bar that grows, then text (two filters chained):

```bash
-vf "drawbox=x=60:y=ih-260:w='min(700,(t-1)*1400)':h=110:color=0xFF3B30@0.9:t=fill:enable='gte(t,1)',\
drawtext=textfile=name.txt:fontfile=FONT.ttf:fontsize=52:fontcolor=white:x=90:y=ih-235:enable='between(t,1.4,6)'"
```

`drawbox` width does not take `t` on older ffmpeg builds: if it errors, use a pre-made PNG bar
with `overlay=x='-w+min(w,(t-1)*1400)':y=H-260`.

Pop-in caption words are better done as ASS events (`captions_ass.py`, karaoke preset) than
with drawtext.

## Tier 2: HTML page to frames

1. Write one self-contained `motion/index.html` (inline CSS, local fonts via `@font-face`,
   images next to it). The page exposes `window.renderFrame(n)` that sets every animated
   property from `n / fps`. No CSS animations; compute styles in JS.
2. Use a transparent body background when the result is an overlay.
3. Capture frames with whatever browser automation is installed (Playwright or Puppeteer):
   set the viewport to the canvas, then for each `n`: call `renderFrame(n)`, screenshot with
   `omitBackground: true` to `frames/f_%05d.png`.
4. Encode and composite:

```bash
# overlay with alpha, starting at 2.0 s in the edit
ffmpeg -i edit.mp4 -framerate 30 -i frames/f_%05d.png \
  -filter_complex "[1:v]setpts=PTS-STARTPTS+2.0/TB[ov];[0:v][ov]overlay=0:0:eof_action=pass[v]" \
  -map "[v]" -map 0:a? -c:v libx264 -crf 20 -pix_fmt yuv420p -c:a copy out.mp4

# full-screen intro (opaque): encode, then use concat.py to put it in front
ffmpeg -framerate 30 -i frames/f_%05d.png -c:v libx264 -crf 18 -pix_fmt yuv420p intro.mp4
```

The `setpts=...+T/TB` shift makes frame 0 of the overlay appear at time T. Without it, the
overlay starts at 0 and you see its middle during the window.

HyperFrames (heygen-com/hyperframes) is a ready-made tool for this tier: HTML compositions
with data attributes for timing, rendered by its CLI. Use it if it is already installed and
read its current docs first; do not guess its flags.

## Tier 3: Remotion

Use when the piece has several scenes, springs, or must be re-used as a template.

```bash
npx create-video@latest motion   # blank TypeScript template, inside edit/
cd motion && npx remotion studio # optional preview
```

Minimal composition:

```tsx
// src/Title.tsx
import {AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';

export const Title: React.FC<{text: string}> = ({text}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const pop = spring({frame, fps, config: {damping: 200}});
  const fadeOut = interpolate(frame, [75, 90], [1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  return (
    <AbsoluteFill style={{justifyContent: 'center', alignItems: 'center'}}>
      <h1 style={{fontSize: 120, color: 'white', transform: `scale(${pop})`, opacity: fadeOut,
                  fontFamily: 'Inter', textShadow: '0 6px 24px rgba(0,0,0,.6)'}}>{text}</h1>
    </AbsoluteFill>
  );
};
```

Register it in `src/Root.tsx` with `<Composition id="Title" component={Title}
durationInFrames={90} fps={30} width={1080} height={1920} defaultProps={{text: 'Hello'}} />`.

Render as a transparent overlay and composite:

```bash
npx remotion render Title ../title.mov --codec=prores --prores-profile=4444 \
  --pixel-format=yuva444p10le --props='{"text":"Şimdi izle"}'
ffmpeg -i edit.mp4 -i ../title.mov -filter_complex \
  "[1:v]setpts=PTS-STARTPTS+0.5/TB[t];[0:v][t]overlay=0:0:eof_action=pass[v]" \
  -map "[v]" -map 0:a? -c:v libx264 -crf 20 -pix_fmt yuv420p -c:a copy out.mp4
```

Animation habits that read as designed rather than template:

- One accent color, one or two fonts. Ease-out entrances (springs with high damping, no
  overshoot) and quicker exits.
- Stagger elements by 3-6 frames instead of animating everything at once.
- Hold text long enough to read: about 0.3 s per word, minimum 1.2 s.
- Keep motion out of the caption area so it never fights the subtitles.

Remotion's API changes between majors: check `npm ls remotion` and remotion.dev before using an
API you are unsure about.

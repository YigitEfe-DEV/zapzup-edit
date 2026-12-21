# Motion graphics escalation

Use Remotion or HTML-based rendering when the request needs animated typography, data-driven layouts, branded intros, coordinated shapes, or repeated parameterized scenes that are awkward in filters. Keep ordinary cuts, crops, captions, and simple fades in FFmpeg.

Minimal route: create a small React composition with explicit width, height, fps, and duration; use frame-based interpolation for every animation; render frames/video with Remotion CLI; then mux/normalize audio with FFmpeg. Keep assets local, define fonts, render a short preview, inspect frames, then render final. Requires Node and Remotion installed separately; do not install dependencies without the user's direction.

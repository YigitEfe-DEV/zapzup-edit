# Platform framing and delivery

Platform requirements change. Treat these as practical defaults and verify current upload limits when the user requests a strict specification.

| Destination | Common canvas | Notes |
| --- | --- | --- |
| TikTok | 1080×1920, 9:16 | Keep title/captions clear of top navigation and bottom/right controls. |
| Instagram Reels | 1080×1920, 9:16 | Keep essential text in central safe area; preview profile/feed crop too. |
| YouTube Shorts | 1080×1920, 9:16 | Mobile controls cover edges; use concise centered captions. |
| YouTube landscape | 1920×1080, 16:9 | Preserve safe margins for title cards and lower thirds. |
| Square feed | 1080×1080, 1:1 | Use when requested; verify crop in feed preview. |
| Portrait feed | 1080×1350, 4:5 | Useful for feed placements where full vertical is not requested. |

Encode H.264, AAC, `yuv420p`, source-matched frame rate where possible. 30 fps is a practical social default only when conversion is needed. Avoid upscaling small inputs unnecessarily. For vertical output, center-crop only if the subject remains visible; otherwise use a blurred background or ask about reframing. Keep important visual content roughly within the central 80% and captions away from the bottom controls. Always inspect a contact sheet and phone-sized preview. Use CRF 18–23 as a quality/size range; default CRF 20.

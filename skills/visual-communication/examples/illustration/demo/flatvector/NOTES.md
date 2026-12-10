# Flat vector demo — "Evening at the Lake"

> ⚠ **Secondary alternative, last resort only.** Use an illustration style only when the primary visuals (Mermaid, `figure`, charts/tables, `vc.py` figures, animations) definitely won't suffice. Gate: `SKILL.md` §3a.

- **Subject:** a mountain lake at sunset in a travel-poster flat-vector look: four receding ridge bands (pink → plum →
  violet → indigo), a big low sun with a stepped glow, its light broken into flat dashes on the water, mirrored ridges,
  dark pine silhouettes framing both shores, a small cabin with one lit window, five birds, a short spaced title.
- **Background:** full-bleed stepped sunset sky (10 flat bands, `#2b1b4d` deep purple → `#f9b85c` amber at the
  horizon), banding instead of a smooth gradient because the engine's identity is "no gradients". Lake and shores are
  dark purples to the bottom edge. 40-px border strip mean RGB ≈ (57, 32, 74); brightest border pixel-mean 159
  (the orange horizon band where it meets the left/right edges); corners ≈ (43, 27, 77) top, (31, 22, 55) bottom. No white anywhere at the edges.
- **Engine:** `flatvector.FlatVector` subclassed in-script as `DemoFV` (fibre 0.008 → 0.005, grain 0.011 → 0.006,
  plum shadow tint); used `backdrop`, `rect/poly/circle/ellipse/capsule/profile`, `fill(lift=…)`, `face`, `glow`,
  `pine`, `tone`, `mix`. Ridges are custom jagged polygons with per-peak kinked shade faces on the side away from
  the sun. 1600×1000, `seed=7`, ~2.3 s on CPU. lib/ untouched.
- **Render rounds:** v1 sun too high and orange bands hidden behind tall ridges → ridges squashed (×0.78), sky bands
  redistributed; vertical seams in shade faces → kinked faces ending in a diagonal valley foot; v3 muddy translucent
  reflections → opaque mixed tones plus two darker near-water bands; v4 window glow halo spilled over water and
  "reflection" dashes sat on land → glow clipped to the cabin wall, dashes removed.
- **Limitations:** the sky is banded, not a continuous gradient (deliberate, style-true); the sun-column dashes are
  very regular; at 400 px the birds and cabin door nearly vanish (sun, ridges, pines and window survive).

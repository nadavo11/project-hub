# PLAY — soft 3D demo (`play_soft3d`)

> ⚠ **Secondary alternative, last resort only.** Use an illustration style only when the primary visuals (Mermaid, `figure`, charts/tables, `vc.py` figures, animations) definitely won't suffice. Gate: `SKILL.md` §3a.

- **Subject:** toy-like candy still life — puffy extruded "PLAY" (one candy colour per letter, slight lean/turn) on a
  two-tier pink/lilac pearl podium; stacked rounded blocks + ball (left), puck stack (right), a ring lying on the
  floor cradling a yellow ball, capsules and glossy (`candy`) / matte (`satin`) balls scattered in depth.
- **Background:** full-bleed coral studio floor (`#f2836f`) fading through haze into a coral horizon (`#f58a78`) and up
  into deep violet (`#5a2f9e`). The engine's backdrop sweep was widened by monkeypatching `s._backdrop` in the script
  (smoothstep −0.02…0.2 instead of −0.01…0.3) so the violet reaches the top of the frame. No white anywhere.
- **Engine params:** `Soft3D(1920×1080, seed=11, eye=(0,2.35,−9.6), target=(0,1.2,1.2), fov=34)`;
  `lens(focus=word, aperture=0.0035, max_blur=0.008)`; `sky(strength=0.95, haze=14, haze_start=9)`;
  key −42°/52° 1.6, rim 160° 1.2 pink, softbox 0.7; `film(bloom=0.12, vignette=0.14, grain=0.004)`; `save(ss=1.5)`.
  Letter colours set by swapping each glyph hero's material after `text()`.
- **Render:** ≈134 s full size on 20 cores (≈10 s at `--scale 0.5 --ss 1`). Deterministic.
- **Border check (40 px strip):** mean RGB (184, 113, 143); corners TL/TR ≈ (104, 56, 143), BL/BR ≈ (228, 149, 141)
  → mean ≈ 172, well below 225.
- **Iterations:** r1 camera too close (clipping), standing ring read as "PLAY O", near-white podium, floor balls
  intersecting the podium → pulled camera back, ring laid flat, podium saturated, objects moved; r2 capsule clipped
  the podium rim → moved to the foreground.
- **Remaining flaws:** the foreground mint capsule is slightly soft (DOF) and large; podium top is lit close to pale
  pink; puck stack on the right is partly hidden behind balls; large calm coral area above the word.

# Floating island café (isometric 2.5D demo)

> ⚠ **Secondary alternative, last resort only.** Use an illustration style only when the primary visuals (Mermaid, `figure`, charts/tables, `vc.py` figures, animations) definitely won't suffice. Gate: `SKILL.md` §3a.

`make_floating_island_isometric.py` → `floating_island_isometric.png` (1680×1050) plus `@1100` and `@400` previews. Render time is about 5–8 s on CPU. Uses `Isometric(seed=21)` and fixed seeds throughout.

- **Subject:** a toy-like floating island at dusk. It has a grass-topped earth block with layered strata, inverted earth cones underneath, and two tiny rock islets drifting nearby. On top are a cream café with a coral gable roof, warm lit windows (`mat="card"`, so they stay bright under dim light), a striped awning, a "CAFÉ" sign on the gable, and a chimney. Around it are a stone path, a lamp post, a bench, a table with stools, a round pond with lily pads and a rock rim, round, pine and poplar trees, flowering bushes, a small wind turbine (`iso.windmill`) and two pink clouds.
- **Background:** a full-bleed twilight gradient set with `iso.backdrop("#191a48", "#e0907a", "#7f63b8")`: deep indigo at the top, peach at the bottom and a violet glow behind the island. A 2D finish (a monkeypatched `_draw_overlays`) adds:
  - sparse stars, drawn only on background pixels (from `iso.dep`) in the upper sky;
  - a screen-blended warm glow around the windows, door and lamp;
  - a faint violet shadow ellipse far below the island.
- **Lighting changes:** the engine's light colours are overridden for dusk: `sun_c` is a warm peach ×0.60, `sky_c`, `hor_c` and `gnd_c` are violet, and `sun=(0.30,-0.80,0.40)`. Camera settings are `scale=96`, `look=(3.5,3.5,-1.6)`, `at=(0.585,0.56)` and `floor=-7.5`. The underside cones have to reach z ≈ −5 to show below the block's front corner in isometric view.
- **Border check:** the 40 px strips have mean RGB values of top 46.5, bottom 149.6, left 103.4 and right 106.2. Corners range from 44 to 161. Nothing is near-white.
- **Limitations:** the floor shadow is painted in 2D because the engine floor sits off-frame. The engine has no emissive light, so warm light does not spill onto the ground from the windows except through the 2D glow. The "windmill" is the engine's modern turbine, not a classic sail mill.

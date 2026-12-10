# ISLAND OF LAYERS — overlay-sheets demo

> ⚠ **Secondary alternative, last resort only.** Use an illustration style only when the primary visuals (Mermaid, `figure`, charts/tables, `vc.py` figures, animations) definitely won't suffice. Gate: `SKILL.md` §3a.

`make_island_overlay.py` → `island_overlay.png` (1600×1000) + `@1100` / `@400` previews, `island_overlay.gif`
(12 frames at 960 px: lamp warms up, then each sheet is lifted in and laid down; the title film is left slightly askew).

- **Subject:** a fictional mountain-lake hiking island (no real place, no data). Geography is a seeded height field
  (warped elliptical dome + two Gaussian peaks + value noise), a lake basin flattened into it, and a river traced
  by steepest descent from the lake outlet to the sea.
- **Sheets (one ink each, multiplied like real separations):** base `#5c2f17` (contours every 0.07, index contours
  every 4th, coastline, peaks, neatline) · water `#127a90` (sea tint 0.30, five water-lining rings, lake, tapering
  river) · forest `#2e7d3b` (patchy tint + tree stipple) · trails `#b0142c` (dashed routes, hut glyphs) · clear film
  `#241a3a` (title + compass rose). A separation strip in the bottom margin names each sheet in its own ink.
- **Background:** the engine composites inks multiplicatively over the light-box emission, so instead of a dark
  ground (which would swallow the inks) the emission itself is replaced: subclass `AmberTable` overrides
  `lightbox`/`_emission` so the whole canvas is a lit panel, saffron `#f2c46e` at centre falling off to terracotta
  `#8a3a22` at the corners. No desk, bezel, peg bar or tape. 40-px border strip mean RGB ≈ (190, 112, 55);
  corners 160–179 R.
- **Engine parameters:** `Overlay(seed=7)`; colour sheets `drafting` with frost 0.008, formation 0.003, fibres 0;
  base sheet `base` kind with the same preset; film `film` kind. Sheets cut with ±6–14 px differences so the stack
  edges show; final film placed with `lift=0.10, rot=-0.9°` (crosses visibly misregister on that one sheet only).
  Labels knock a halo out of the sheets beneath them (contours only on the base; the land tone is restored).
  Post: vignette 0.05·2.2·r², grain 1.2 %. Render ≈ 17–22 s on CPU.
- **Limitations:** multiply over saffron turns the teal sea into an olive-teal (physically honest, but not blue);
  the "Ridge Hut" label halo nicks the water-lining at the east coast; the GIF is ~3.4 MB (no delta encoding).

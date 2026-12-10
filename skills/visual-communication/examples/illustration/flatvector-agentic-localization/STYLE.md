# Flat vector — "Agentic Localization" cover

> ⚠ **Secondary alternative, last resort only.** Use an illustration style only when the primary visuals (Mermaid, `figure`, charts/tables, `vc.py` figures, animations) definitely won't suffice. Gate: `SKILL.md` §3a.

Engine `lib/flatvector.py` (`FlatVector`): stacked flat layers, lit/shade faces, soft ambient seams, no outlines.
Output: `agentic_localization_flat.png` (+ `@1100`, `@400`), stage animation `.gif` / `.mp4` (6 stages, 0.47 MB).

## When to use it in research
- Project covers / thumbnails and "what is the task" hero images: a few big shapes, one story, one accent.
- Schematic maps traced from real imagery (land use, roads, water, key buildings) where the *layout* matters but
  photographic detail would distract.
- Explaining a query → answer relation (crop → location, input → output) with one accent colour carrying the link.
- **Not** for results, error maps, measured geometry or anything a reader could measure: shapes are traced by eye.
  Use a real overlay on the orthophoto for that.

## Research preset (vs upstream defaults)
- Fibre streak amplitude `0.008 → 0.004` (`_texture` override); board grain `0.011 → 0.004` (`render` override).
- `shadow_tint`: upstream `mix(NIGHT, PLUM)` → `mix(palette night, palette muted, 0.3) * 0.9` (seams stay neutral).
- Per-layer `texture=` 0–0.6 (upstream 1.0); text, accent shapes and pin use `texture=0`.
- No stars, moon, sparkles, clouds, smoke, pebbles, tufts, shooting stars; no night sky — cream paper ground.
- Upstream 7-hue palette replaced by `vi.palette("flatvector")`; `intervene` is the only accent (card band,
  trail, map frame, pin). Water/roof blues are low-chroma tones of `input`, not accents.

## API cheat-sheet (calls actually used)
- `FlatVector(W, H, seed)` — board; subclassed as `ResearchFV` (preset above), engine untouched.
- `fv.backdrop(c)` — ground colour.
- `fv.poly(pts, round=r)` / `fv.rect(...)` / `fv.circle(...)` / `fv.ellipse(...)` / `fv.capsule(p0, p1, r)` → `Mask`.
- `Mask | & -` — union, clip (every map/card fill is `& view.clip`), cut-outs (frame band = rect − inner rect).
- `fv.fill(m, colour, lift=px, texture=k, alpha=a)` — one layer with its ambient seam.
- `fv.face(m, p0, p1, colour)` — shade face (tree canopies, pin, roof halves), away from the upper-left light.
- `fv.trail(pts, colour, width, dash, gap)` — dashed query → answer trail.
- `core.spline(pts, per)` — smooth road/rail centre lines, then capsules per segment.
- `fv.stage(name)` / `fv.save(path, stages_dir=)` — draw-on snapshots.
- `Mask(x0, y0, a)` from a PIL text raster — type as a flat layer (inside the stages).
- `vi.palette`, `vi.badge`, `vi.previews`, `vi.stages_gif`, `vi._font`.

## Failure checklist (upstream table adapted + own renders)
- Same-hue neighbours vanish (no outlines): plan every shape against what is behind it. Accent only on
  cream/grey/sand, never next to another warm hue; terracotta roofs desaturated to `mix(sand, muted)`.
- Translucent shapes over multi-colour regions go muddy: the camera footprint (alpha 0.22) sits on cream only.
- Seams on tiny shapes look like outlines: lifts 2–10 px; rails and lane lines have no lift.
- A "map" that is a generic city is a failure for a project cover — trace from the real image (gridded
  downscale in source px), keep the source pixel frame in code so map and card share one geometry.
- Own render, v1: query card showed only sand + roof (unrecognisable) → crop moved to include Sonnenallee.
- v2: Sonnenallee traced too narrow/too far north (card missed it), tree row sat on the carriageway → road
  widened to 140 src px and re-centred on (1024, 1040); trees moved to the south pavement.
- v3: crop size 480 px did not match the project's 400 px (80 m) query crops → set to 400, subtitle corrected
  (the agent localizes on a semantic map built from the orthophoto, not on the photo itself).
- v4: "agent's answer" overflowed its chip → chip width from `font.getlength`.
- Review: a pin exactly on the crop read as a successful model result → relabelled "true location", badge adds
  "not a model output"; subtitle no longer calls the drawn panel the semantic map; 100 m scale bar added
  (1080 px / (2048 px × 0.2 m) = 2.64 px/m, panel ≈ 410 m).
- At 400 px the subtitle and labels are unreadable by design; title, map, accent frame, pin and card survive.

## Render time and seed
~10–13 s on CPU (1920×1080, incl. GIF/MP4). `seed=18` (fibre/grain fields and tree jitter); no other randomness.

## Data sources
- Layout: `~/describe-atlas/data/agentic/data/scenes/estrel-2025.jpg` (2048×2048, 0.2 m/px), traced by eye.
- Crop size 400 px = 80 m and "2011 + 2025 queries": Project Hub log#18 contract (Agentic Localization, log#18–26).
- No results or scores are shown; the pin ("true location") marks the crop's true centre, not an agent answer.
- Scale bar: computed in the script from the trace scale and GSD 0.2 m/px (log#18).

# Overlay sheets — HSA estrel-2025 as separations on a light box

> ⚠ **Secondary alternative, last resort only.** Use an illustration style only when the primary visuals (Mermaid, `figure`, charts/tables, `vc.py` figures, animations) definitely won't suffice. Gate: `SKILL.md` §3a.

`make_hsa_overlay_sheets.py` → `hsa_overlay_sheets.png` (+ `@1100`, `@400`), `.gif`/`.mp4` (sheets laid down one by one).
Engine: `backends/illustration/lib/overlay.py` (`Overlay`, `Sheet`), unmodified.

## When to use it in research
- A map or image annotation that is **literally a stack of layers over one geometry** (semantic classes, model outputs
  per class, prediction vs. ground truth, before/after masks): each layer is one sheet in one ink, and the
  multiplication of inks shows overlaps honestly.
- Teaching how a representation is *built*: the staged GIF (sheet lifted → laid on its registration crosses) is the
  style's real value.
- Showing one entity's hierarchy/selection on top of context (a clear film in the single accent).
- **Not** for: quantitative comparisons (use charts), more than ~5 colour sheets (inks multiply to mud), pipelines
  without spatial geometry, or anything where the light-box metaphor would be mistaken for a measurement.

## Research preset (vs upstream `overlay_city_map.py` / `PAPERS` defaults)
- Colour sheets: kind `drafting` with `P.frost 0.022 → 0.010`, `formation 0.009 → 0.003`, `fibres 0.20 → 0`,
  `tint → (0.990, 0.990, 0.986)`. Hierarchy film: `film`, `frost 0`, same tint. Base: `fibre=0`, `formation 0.010 → 0.004`.
- No tape (upstream: 7 pieces), no curls (upstream: 3), no lamp-off/warm stages.
- Post: vignette `0.07·2.2·r² → 0.025·2.2·r²`, grain `1 % → 0` (overrode `o._post`).
- Ink tints: area fill 0.34 + 1.6 px outline at full ink; accent fill only 0.12 so the violet below stays visible.
- Kept (style identity): light box, peg bar with punched sheets, registration crosses, lifted-sheet blur/shadow in GIF.
- Seeds: `Overlay(seed=18)`, sheet seeds 101–107. Output is byte-identical across runs (checked).

## API cheat-sheet (calls used)
- `o = Overlay(W, H, seed, keep_stages=True)`; `o.desk()`; `o.lightbox(x0,y0,x1,y1)`; `o.lamp(1.0)`
- `o.peg_bar(x0, x1, y0, y1, pegs)` + `sheet.punch(x,y,r)` / `sheet.punch_slot(x,y,w,h)` — sheets hang on pegs
- `s = o.sheet(x, y, w, h, kind, ink='#hex', seed=)`; tune research preset via `s.P.update(frost=…, fibres=…)`
- `o.poly(pts)` → canvas mask; subtract hole masks yourself (engine has no even-odd fill)
- `s.fill(mask, cover)` tint; `s.lines(paths, width, cover, closed=True, dash=(on,off))` many outlines in one pass
- `s.dots(pts, r)`, `s.circle(x, y, r, width=)`, `s.cross(x, y, size, r)` registration marks (same points on every sheet)
- `s.text(str, x, y, size, 'map_bold'|'map'|'map_italic'|'title', cover, anchor=, spacing=)`
- `o.rrect(...)` swatches / scale bar; `o.place(s, lift=1, dx, dy, rot)` then `o.place(s)` to lay it down
- `o.stage(name)`; `o.save(png, stages_dir=)`; `vi.badge`, `vi.previews`, `vi.stages_gif(stages, gif, width=960)`

## Failure checklist (upstream table, adapted + own findings)
- Stack goes grey/dirty with ≥ 3 sheets → frost ≤ 0.01, no fibres; verify the base's dashed region lines still read
  in the final frame (they do here with 5 sheets).
- Two inks look alike → pick sheet inks with distinct hue; amber (reuse) vs accent orange-red is the tightest pair here.
- Accent over a dark ink (orange × violet) turns maroon → keep accent fill ≤ 0.12, carry it with the outline width.
- Labels crossing routes → no map labels at all; names live in the legend card (own choice for this map).
- Legend title overflowed the card at 52 px (round 2) → 46 px. Mini-tree connectors overlapped the line above → start
  connector 15 px below the previous baseline.
- Scale bar collided with the mini-tree on the card → moved to the base sheet's bottom margin (registered geometry).
- Counts that mix entities and drawable shapes → legend shows both (`98 entities · 89 drawn`; families have no geometry).
- Badge collided with the card corner → card shortened to y 990.
- Lifted sheets in the GIF overhang the light-box edge by ~30 px: acceptable, reads as a hand holding the sheet.
- Upstream GIF-size warnings: here 13 frames at 960 px → 2.5 MB GIF without the engine's delta encoder.

## Render time
~30 s on CPU (13 stage snapshots included); seed 18.

## Data sources
- `~/describe-atlas/data/hsa/maps/estrel-2025-hsa/v003.json`: `entities[].geometry` (scene px, 2048², 0.2 m/px),
  `coarse_class`, `level`, `links` (parent → child for `contains`/`part_of`/`member_of`), `stats`.
- Asserted in the script: per-class counts == `stats.by_coarse_class`; 206 == `stats.n_semantic_entities`;
  206 + 22 fallback tiles == `stats.n_entities` (228).
- Hierarchy film: E0008 *Central construction site* ⊃ E0037 *Angular landmark building* ⊃ 13 `part_of`
  descendants (10 parts, 3 landmarks), traversed from `links`.

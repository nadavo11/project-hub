# Blueprint — flat-port refraction, section A-A

> ⚠ **Secondary alternative, last resort only.** Use an illustration style only when the primary visuals (Mermaid, `figure`, charts/tables, `vc.py` figures, animations) definitely won't suffice. Gate: `SKILL.md` §3a.

`make_flat_port_blueprint.py` → `flat_port_blueprint.png` (+ `@1100`, `@400`, `.gif`, `.mp4`). Engine: `lib/blueprint.py` (`Blueprint`).

## When to use it in research
- Physical setups whose argument is **geometry**: optics/ray paths, sensor rigs, housings, mounts, calibration targets — where dimensions, angles and a scale are the content.
- "Model vs reality" diagrams: one assumption drawn dashed, the true path solid, the discrepancy redlined (the red pencil is the one accent = intervene/what is wrong or changes).
- Method sheets that combine a section view, a detail callout with the governing equation, and a small computed table.
- **Not** for data plots, measured results, network/pipeline diagrams or anything without a spatial layout; not when the audience may read the "engineering drawing" as a real manufactured design (badge it).

## Research preset (vs upstream defaults)
- No `fold`, `fade`, `grime`, `stain`, `tack`, `tear` calls (upstream example uses all six).
- Subclass `_fields()`: `skip` ×0 (upstream pen starvation removes up to 45 % ink → text drop-outs); `coat` deviation ×0.5 (streaks 0.035, mottle 0.07, wash runs 0.10 halved); `lamp` falloff ×0.5 (≈0.15 r² instead of 0.30 r²).
- `expose(time=1.0, contact=0.5)` (upstream contact 1.0) → crisper line edges, lettering stays sharp at 1100 px.
- `blueprint.RED` ← `vi.palette('blueprint')['redline']` (#d9480f, the intervene token) instead of the engine's wax-pencil red.
- Lettering cap height ≥ 14 px (body 16, titles 20–26) at 1920 px; subscripts 0.72× (0.62× was unreadable at 1100).
- Added stroke glyphs `Θ` and `−` to `blueprint.GLYPHS` (stroke font is capitals only: d → D, n → N, θa → Θ_A).

## API cheat-sheet (calls used)
- `Blueprint(1920, 1080, seed=7)`; `bp.expose(time, contact)` — exposure and frame contact.
- `bp.box / bp.line(pts, pen) / bp.dashed(pts, pen, dash)` — pens: heavy, thick, medium, thin, fine.
- `bp.centerline(pts)` — optical axis, normals.
- `bp.hatch([poly], angle=45, spacing)` — cut material (housing walls).
- `bp.arc(cx, cy, r, a0, a1)` — angle arcs (degrees CCW, y up on paper).
- `bp.dim(p0, p1, offset, text)` — dimension with extension lines; scrapes text background (`clear=True`).
- `bp.leader(pts, text, end='dot'|'arrow')`, `bp.bubble(x, y, r, '1')`, `bp.view_title(x, y, title, sub, bubble=)`.
- `bp.scale_bar(x, y, px_per_unit, units, label=)` — graphic scale in metres (px per metre!).
- `bp.table(x0, y0, widths, heights)` — error table and title block; `bp.text(s, x, y, size, anchor, rot=)`.
- `bp.red(pts, width)` — red pencil; own `red_text()` re-uses the stroke glyphs (engine `red_text` needs a hand font that is not installed, falls back to DejaVu Sans).
- `bp.stage(name)`; `bp.save(path, stages_dir=)`; `vi.badge`, `vi.previews`, `vi.stages_gif` (MP4) + own red-safe GIF palette.

## Failure checklist (upstream table, adapted + own renders)
- Thin text blurs → no pen starvation, contact 0.5, cap height ≥ 14 px; check the @1100 preview, not the full-size image.
- Dimension figures sit on lines → keep `dim(clear=True)`; put tight dims' text outside (d = 0.10 is lettered left of its dim).
- Scale bar wrong → `scale_bar` takes **px per metre**; the section uses one scale on both axes (470 px/m, Z not compressed); the enlarged detail is marked "NOT TO SCALE" (angles true).
- GIF turns red pencil grey-blue (seen in round 3: 0 red pixels) → palette = 238 median-cut colours + 17 cut from red pixels (fixed: 432 red px in the last frame).
- Own renders: title-block text overran its cells (now auto-fit to the cell width); a scraped cell erased the title (removed); θa arc drawn on the wrong side of the normal in detail 1 (fixed: 180°→215°); red label crossed the dashed ray (now placed by computing the ray height under the text's left end); footnote collided with the title block.
- Review fixes: the table footnote now says "each column rounded independently", because ERROR is rounded from unrounded values and can differ from the printed columns by 0.001. The scale bar's "0.25" left of 0 read as a negative distance, so it is scraped off with `erase`. Multi-line `text(anchor='ms')` grows upwards, so set y to the last line's baseline.
- Remaining: main-view θa arc (r = 30 px) is cramped inside the housing — detail 1 carries the readable version; red label sits close to the true ray at its right end.

## Render time and seed
~8 s for PNG + 3 stage renders + GIF/MP4 on CPU (1920×1080, ss = 3). Seed 7 (`Blueprint(seed=7)`); red-pencil jitter also from it. Deterministic.

## Data sources
None external. All numbers computed in the script from Snell's law: d = 0.10 m, Z = 2.0 m, n = 1.333, thin port, Z from camera centre;
x_pin = Z tan θa, x_true = d tan θa + (Z − d) tan θw, sin θw = sin θa / n, error = x_pin − x_true. Asserted: 35° → θw 25.49°, 0.425 m;
40° → θw 28.83°, error 0.5485 m (printed 0.548 at 3 decimals). Housing/camera proportions are illustrative.

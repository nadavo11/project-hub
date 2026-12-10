# Geometric / Bauhaus — Householder reflection (exact geometry, to scale)

> ⚠ **Secondary alternative, last resort only.** Use an illustration style only when the primary visuals (Mermaid, `figure`, charts/tables, `vc.py` figures, animations) definitely won't suffice. Gate: `SKILL.md` §3a.

Engine: `backends/illustration/lib/bauhaus.py` (class `Bauhaus`), wrapped by `ExactBauhaus` in `make_householder_geometric.py`.
Output: `householder_geometric.png` (+ `@1100`, `@400`), `householder_geometric.gif` / `.mp4` (grid → x → mirror → reflection → invariant circle → legend).
Regenerate: `TMPDIR=~/.cache/projecthub-visual/tmp ~/.cache/projecthub-visual/venv/bin/python make_householder_geometric.py`

## When to use it in research
- Explaining a geometric fact of linear algebra / optimisation (reflections, projections, rotations, invariants) where every shape *is* the claim and can be drawn exactly on a module grid (1 module = 1 unit).
- Poster-style teaching figures or section openers that must stay rigorous: primaries map to roles (blue input, black output/construction, red = the single accent, yellow = invariant).
- A worked example small enough to compute in the script; numbers in the legend come from the same arrays that draw the shapes.
- **Not** for measured data, dense plots, many-series comparisons or anything needing > 4 colours; not for schematic architectures (use flat-vector/blueprint) — and if anything is not to scale, badge it `illustrative`.

## Research preset (vs upstream defaults)
- `misreg=2.6 → 0.0`; screen rotation `rot ~ N(0, 3.2e-4) → 0` (overridden `_screen`).
- Ink film: squeegee streaks / bands / blotches / end-of-stroke thinning (`film`, ±4–6 %) → flat `film = 1`; pinholes (`W·H/16000` dust specks) → none; mesh-edge noise `fine` → constant 0.5.
- Geometry pulled with `edge=0` (exact anti-aliased masks); type with `edge ≤ 0.6` (upstream up to 1).
- Paper: `paper()` replaced by `paper_clean()`: cloud tone 0.22 → 0.10 (warm `#ece1c8`), fibres off (`fibre = 1`), pulp flecks off, cockle 0.022 → 0, vignette 0.06 → 0, light gradient 0.03 → 0.012; paper tooth contrast halved so no bare pits show.
- Kept (identity): cream stock `#f3ede0`, pale construction grid (tint screen, 1.5 px), heavy geometric sans (URW Gothic Demi/Book via `INKPAINT_FONT_GEO*`, engine fell back to DejaVu Bold here), knocked-out black bar, crop marks + Y·R·B·K colour bar, semi-opaque overprint (yellow 0.62).
- Never use `density < 1` with this engine: a thin film turns into bare-tooth grain (dashes became speckle in round 1); use a muted ink instead.

## API cheat-sheet (calls used)
- `Bauhaus(1920, 1080, seed=7, misreg=0.0)` · then set `b.x0, b.y0, b.x1, b.y1, b.M` for a custom module (80 px, 22 × 12).
- `b.at(col, row)` → pixels (origin of the plane at module (6, 6)).
- `b.marks(crop=True, bar=(x, y), inks=(...))` crop marks + colour bar, printed by each screen.
- construction grid: the `b.grid()` mask (1.5 px, tint screen) rebuilt in the script and stopped behind the legend column (`b.pull(mask * (1 - b.rect(...)), TINT)`).
- `b.bar(x0, y0, x1, y1, w)` rules, vectors, dimension bars, dashes · `b.poly(pts)` arrowheads, rotated rules.
- `b.circle(cx, cy, r)` points · `b.ring(cx, cy, r, w)` the invariant circle · `b.rect(...)` formula bar, norm/perp rules.
- `b.text_mask(s, x, y, size, font, anchor, rot=, spacing=)` + `b.pull(mask, ink, knock=, edge=, opacity=)`.
- `b.text_width(s, size, font)` layout (title fitted to 10 modules).
- `b.stage(name)` / `b.save(path, stages_dir)` → `vi.stages_gif(stages_dir, gif)`; `vi.palette('bauhaus')`; `vi.previews(png)`.

## Failure checklist (upstream table, adapted + own findings)
- Grain / pinholes / mis-registration make exact geometry look approximate → preset above; check edges at 100 %.
- Labels touching lines (an earlier figure of this example put labels on the mirror) → the script intersects every label mask with every geometry mask (axes, x, v, mirror, Hx, bars, dashes, right angles, ring) and prints `COLLISION`; final render: none.
- Missing glyphs: neither URW Gothic nor DejaVu has a good `‖`, URW `⊥` is tiny, no font has superscript `ᵀ` → norm and perp drawn as rules, `T`/subscripts set by the `rich()` helper.
- `−0` from floating point in printed vectors → `num()` normalises signed zero.
- Overprint: yellow ring darkened the endpoint dots → dots reprinted after the ring.
- Black annotation on a dark solid unreadable → knock it out (`knock=`), as in the formula bar.
- Margin type / colour bar on crop marks → slugs start at x ≥ 100, bar ends ≥ 90 px from the crop line.
- Small legend lines at 1100 px: keep ≥ 23 px at 1920 width.
- Grid lines running through legend text, legend icons that don't match the figure (review) → grid stopped behind the text column; the EQUAL DISTANCES icon is the same tick-ended dimension bar as in the figure.

## Render time and seed
~5–7 s for the poster, ~8.5 s wall including previews, GIF (960 px, ~0.3 MB) and MP4. Seed 7 (only the faint paper cloud is random).

## Data sources
None external. `x = (3, 4)`; `v = x − ‖x‖e₁ = (−2, 4)`, `vᵀv = 20`, `H = I − 2vvᵀ/vᵀv`, `Hx = (5, 0)`, `proj_v x = (−1, 2)`, foot on the mirror `(4, 2)`, distance `|vᵀx|/‖v‖ = √5 ≈ 2.236`, mirror direction `(2, 1)` (slope 0.5) — all computed with numpy in the script and asserted (`H² = I`, `Hᵀ = H`, `‖Hx‖ = ‖x‖`). No badge: everything drawn is exact geometry to scale, stated in the caption.

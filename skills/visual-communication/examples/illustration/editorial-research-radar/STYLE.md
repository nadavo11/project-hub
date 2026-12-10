# Editorial (spot inks · overprint · halftone) — Research Radar header

> ⚠ **Secondary alternative, last resort only.** Use an illustration style only when the primary visuals (Mermaid, `figure`, charts/tables, `vc.py` figures, animations) definitely won't suffice. Gate: `SKILL.md` §3a.

`research_radar_editorial.png` (1920×800, badged *illustrative*), `@1100`, `@400`, draw-on `.gif` / `.mp4` (6 frames).
Regenerate: `TMPDIR=~/.cache/projecthub-visual/tmp ~/.cache/projecthub-visual/venv/bin/python make_research_radar_editorial.py`

## When to use it in research
- Report headers, project covers and section openers where one warm metaphor (radar over a stream of papers)
  should state what a tool *does*, not show results.
- Concept explainers for non-specialists: big simple shapes, 4–5 inks, one accent on "what is kept / what changes".
- Not for data, measured pipelines or anything a reader might quantify: use a chart or a vc diagram instead.
  Not when exact geometry matters (wobbly line, overprint shifts hues).

## Research preset (vs upstream `Editorial` defaults) — subclass `ResearchEditorial` in the script
| param | upstream | here |
|---|---|---|
| `misreg` (per-ink registration offset) | 3.0 px | 0.8 px |
| speck dropout `grain` in `fill` / `line` / `halftone` | 0.22 / 0.12 / 0.10 | capped at 0.02 |
| meaning of `density` | share of pixels that take ink (stipple) | ink opacity (smooth) |
| density unevenness noise | 0.08 | 0.03 |
| paper specks | ~0.07 % pixels, 25 % dark | removed |
| paper mottling | ±1.5 % | ±0.6 % |
| `line` wobble default | 1.6 | 0.9 (0.25–0.6 for text rules, axes) |
| `fill` blur | 0.45 | 0.35 |
| `tint` (added) | — | alpha scale; 0.4 = lighter screen of the same ink for fallback streams |
| `stars` sparkles / random floating dots | used in example | not used |
Kept for identity: cream stock, spot inks with multiply overprint, halftone shading, hand-drawn ink line.

## API cheat-sheet (calls used)
- `vi.palette('editorial')['inks']` → input blue, intervene accent, light amber, output green, ink; `['stock']` cream.
- `Editorial(W, H, seed, stock, misreg)` canvas; `e.XX, e.YY` pixel grids for analytic masks.
- `e.circle(cx, cy, r)` / `e.rrect(x0, y0, x1, y1, r)` / `e.poly(pts)` → anti-aliased masks.
- `e.fill(mask, ink, density)` spot ink, multiplies onto what is already printed (overprint).
- `e.halftone(mask * gradient, ink, cell, angle, amount)` dot shading (radar rim, sweep trail).
- `e.line(pts, ink, width, wobble, closed)` ink line; `e.dashes(pts, ink, width, dash, gap)` dashed paths.
- `core.spline(pts, per)` smooth curves; `core.text_mask(H, W, s, font, xy, anchor)` + `fill` = printed type.
- `vi._font(size, weight)` the design-system sans (used inside `text_mask`).
- `e.stage(name)` snapshot; `e.save(png, stages_dir=...)` writes stage frames.
- `vi.badge(png, text, corner='tr')`, `vi.previews(png)`, `vi.stages_gif(stages_dir, gif, width=960)`.

## Failure checklist (upstream table adapted + own renders)
- Flat vector look → keep light grain/unevenness, do not go to 0; but for research cap grain ≈ 0.02 (white specks
  in large fills and thick accent strokes read as dirt at 1100 px — found in round 4, fixed in round 5).
- Too many colours → 5 inks max; overlaps make the rest. Accent only on picked papers + their path to the store
  (round 3 removed an accent underline under the subtitle).
- Stacked translucent accent sheets multiply into near-black mud → stack in white, accent only on top (round 2).
- Halftone over a whole disc turns it into a grey screen → restrict to rim/trail, amount ≤ 0.25 (round 2).
- Many crossing accent dashes → route kept items through one exit gate, then one thick arrow (round 2).
- Canvas crop: captions below a big circle fall off a wide header; size the disc to H (round 2).
- Badge collides with captions → put it in empty top-right (round 4).
- Metaphor must match control flow: providers are tried in order (first non-empty wins), not in parallel →
  primary solid, fallbacks faded + bracket (review fix). Blip spacing is now asserted in the script
  (rings > 116 px apart, muted sheets > 52 px from accent paths, > 80 px from kept sheets).

## Rounds
1. First render: radar too big (caption cut), mud stack, dense halftone, tangled accent paths, badge over roles.
2. Smaller radar, rim-only halftone, white stack, gate + single arrow, labels lifted off stream lines.
3. Accent off subtitle rule. 4. Badge to top-right. 5. Grain capped for crisp edges at 1100 px.
6. Review: sequential fallback drawn (OpenAlex solid; arXiv/Crossref faded, bracketed); kept rings and accent
   paths spaced from other sheets.

## Render time & seed
~55 s CPU (1920×800, numpy masks per fill); seeds: `Editorial(seed=4127)`, sheet tilts `default_rng(7)`.

## Data sources
- `research_radar/retrieval.py`: providers tried in order `openalex, arxiv, crossref`, returning at the first that
  stores papers; failures/empty results fall through (order asserted in script); relevance
  screen = query-token overlap + publication-date bounds.
- `research_radar/README.md`: OpenAlex primary, arXiv/Crossref fallbacks; dedup by DOI / arXiv id / title;
  models get no tools. Sheet count and which are picked: illustrative.
- `research_radar/core.py`: `("max_papers", 1, 25)` pilot cap (asserted); `len(ROLES)` = 6 role contexts (imported).

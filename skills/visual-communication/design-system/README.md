# Design system

`tokens.json` is the single source. Both `vc.py` and `vc_plot.py` read it; the HTML template is filled from it.

## Colour = meaning (the same in every figure)

| Role | Meaning | Paper | Dark |
|---|---|---|---|
| `input` | data entering the system | blue | light blue |
| `transform` | neutral processing | slate | light slate |
| `output` | result | green | green |
| `intervene` | **ours / what changes** (the only accent) | vermilion | orange |
| `fresh` / `reuse` | computed now vs reused from a cache | blue / amber | |
| `memory` | stored state, maps, caches | violet | |
| `truth` / `predict` / `error` | ground truth / prediction / error | green / vermilion / red | |
| `uncertain` | unknown or illustrative | grey | |

Series colours (`series`) are Okabe–Ito and safe for colour-blind readers. Use `sequential: viridis` and
`diverging: RdBu_r` for heatmaps, and always show a scale.

## Type and space

- Inter, with sizes from `font.size`. **Design at display scale**: on a 1600 px canvas shown at ~1100 px, the
  minimum is 13.5 px (renders at ≥ 9 px).
- 8-px grid (`space.unit`), 16-px gaps, radius 7, strokes 1.25 and arrows 1.6.
- Use title-case headings only for panel titles. Use sentence case elsewhere.

## Four directions (one token set, different composition)

| Direction | Use | Composition |
|---|---|---|
| **Academic** | method and results figures | white, panels (a)(b)(c), restrained accent, LaTeX, direct labels; example: Pilot A, D |
| **Research editorial** | teasers, thumbnails, report headers | one big idea, real imagery, strong hierarchy, generous negative space; the dark theme suits cards; example: Pilot B |
| **Explorable** | interactive demos | data first, controls second, tabular numbers, keyboard shortcuts; example: Pilot E |
| **Technical motion** | mechanism animations | dark, 3–5 chapters, one change per beat, a hold on each state, the numbers on screen computed; example: Pilot C |

Each project keeps its own identity through **its own imagery and mechanism glyph** (SoftCache: the jump
arcs; HSA: the orthophoto and entity polygons), not through a new palette.

## Avoid

- Gradients, glows, drop shadows, decorative 3-D, emoji icons, nested rounded cards, centred paragraphs.
- More than one accent colour, or rainbow categorical colour where order matters.
- Text over busy imagery without a halo or wash; threshold lines that cut through labels (use a shaded
  zone); one glyph with two meanings.

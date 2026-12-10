---
name: visual-communication
description: Visual judgment and production for research communication. Use whenever a diagram, figure, chart, mathematical illustration, animation, teaser, project thumbnail or interactive demo would explain something better than text: explaining a paper, mechanism, pipeline, transformation or temporal process; presenting results or failures; introducing a project; or when asked to draw, plot, illustrate, animate or visualise. Chooses the cheapest sufficient backend (rich blocks, Mermaid, SVG primitives, matplotlib, animation, Manim, interactive HTML) and mode (QUICK, POLISHED, SHOWCASE), with render, inspect and refine checks and scientific-integrity rules. Also holds seven raster illustration styles (flat vector, editorial, blueprint, isometric, overlay sheets, geometric/Bauhaus, soft 3D) as a SECONDARY, last-resort option, only when no standard visual (Mermaid, figure, chart, vc.py figure, animation) can do the job.
---

# Visual communication

The goal is visual **judgment**: knowing when a picture beats prose, what it must show, and when the first
render is not good enough. Drawing tools are secondary.

## 1. Decide whether to draw at all

Draw when the reader must grasp **structure** (pipeline, architecture), **geometry** (a transformation, a
camera, a projection), **change over time** (diffusion steps, training, a trajectory), **comparison** (methods,
before/after, failures) or **data**. Do not draw for definitions, short facts, opinions or anything a
three-line answer settles. Never add a visual that only repeats the prose.

## 2. Pick the mode: use the cheapest that is sufficient (no approval gates)

| Mode | When | Steps |
|---|---|---|
| **QUICK** (default) | everyday chat, routine diagrams, Log tables, simple charts | pick a backend → write it → one check → send |
| **POLISHED** | method figures, thumbnails, report figures, substantial explanations | objective in one line → (reference from `references/library.md` if useful) → compose → **render and look at the PNG** → fix what you see → keep the source |
| **SHOWCASE** | paper teasers, flagship demos, animations | storyboard (3–6 beats) → compose → render keyframes → independent review (`review/critique-prompt.md`, another model) → iterate until `review/checklist.md` passes or limits are stated |

No spec, plan file, Log node or sub-agent for QUICK. POLISHED uses a sub-agent only if it clearly helps.

## 3. Pick the backend from the intent (the user never has to name one)

| Intent | Backend | Where |
|---|---|---|
| Flowchart, state machine, sequence, timeline | Mermaid fence (renders natively) | QUICK |
| Results, benchmark numbers | `metrics`, `chart` or `table` rich blocks; matplotlib via `components/vc_plot.py` for multi-panel or publication figures | `projecthub-presentation` skill |
| Geometry, mechanism sketch, small inline diagram (≤150 KB) | `figure` block (inline SVG), hand-written or from `vc.Fig` | QUICK/POLISHED |
| Method figure, multi-panel scientific figure, CV composition (images, crops, heatmaps, tensors, frustums, matches) | `components/vc.py` → SVG, PNG and PDF | POLISHED |
| Project thumbnail or teaser | `vc.py`, built from the project's **real** imagery and mechanism | POLISHED/SHOWCASE |
| Temporal process or mechanism animation | `vc.animate` (SVG frames → MP4, GIF and an HTML player) | SHOWCASE |
| Equation-heavy 3Blue1Brown-style animation | Manim in its isolated env (`backends/manim.md`) | SHOWCASE |
| Parameter intuition (one slider) | `demo` rich block | QUICK |
| Explorable demo over real data | self-contained HTML (`templates/explorer.html`) shown via `artifact` | POLISHED/SHOWCASE |
| Feature matches, masks, overlays, poses, maps | `correspondences`, `overlay`, `compare`, `scene3d`, `map` blocks | QUICK |
| ⚠ **Secondary, last resort only.** Illustration (cover, report header, engineering sheet, layer build-up, geometry poster, diorama), *only* after the rows above have been considered and definitely won't suffice | `components/vc_illustrate.py` + one of 7 vendored raster styles (§3a, read its gate first) | POLISHED/SHOWCASE |

Details, rejected tools and licences: `backends/README.md`, `references/adoption-matrix.md`.

### 3a. Illustration styles: SECONDARY ALTERNATIVES, last resort only

> **⚠ Secondary alternatives, not a default.** The backends in §3 are the primary tools. Use an
> illustration style **only when all of the following hold**:
> 1. you have checked the §3 backends for this intent and they **definitely won't suffice**. A Mermaid
>    chart, a `figure` SVG, a chart/table, a `vc.py` method figure, a teaser built from real imagery or an
>    animation cannot convey it;
> 2. the job is genuinely illustrative (a cover, a report header, a problem setting, a showcase), never
>    results, never a method figure, never a routine chat answer;
> 3. the operator asked for it or the deliverable is SHOWCASE-level.
>
> An explicit operator request for a specific illustration style satisfies the gate. Otherwise, if any of these
> fails, do not use an illustration style. In doubt, don't. They are slow (2 s–4 min per render),
> raster-only, and add no evidence. State in your reply why the primary visuals were not enough.

Seven styles from Claude Drawing (MIT, vendored in `backends/illustration/`), each with a research preset
(no folds, stains, grime or heavy grain; one accent = `intervene`) and a worked example on real hub material:

| Style | Research job | Example |
|---|---|---|
| **Blueprint** | engineering drawing with real dimensions, scale bar, redline on the error/change | `examples/illustration/blueprint-flat-port/` |
| **Overlay sheets** | how a representation is built from layers (one ink per layer), laid down stage by stage | `examples/illustration/overlay-hsa-layers/` |
| **Geometric (Bauhaus)** | exact, to-scale geometric explanation of one operation on a module grid | `examples/illustration/geometric-householder/` |
| **Isometric 2.5D** | problem setting as a diorama: sensor, frustum, ground texture, data cards | `examples/illustration/isometric-drone-ortho/` |
| **Flat vector** | project thumbnail/cover traced from the project's real layout | `examples/illustration/flatvector-agentic-localization/` |
| **Editorial** | report header whose metaphor matches the real mechanism | `examples/illustration/editorial-research-radar/` |
| **Soft 3D** | teaser/cover with few big soft objects encoding a real quantity | `examples/illustration/soft3d-softcache-cover/` |

Start from the matching example's `make_*.py` and `STYLE.md` (preset parameters, API, failure checklist);
routing and shared rules: `backends/illustration/README.md`. Illustrations never replace a plot or method
figure for results; anything schematic carries `vi.badge(..., "illustrative · …")`. Non-research style demos
(what each engine can look like, on coloured grounds): `examples/illustration/demo/`.

## 4. Non-negotiable integrity rules

- **Never invent data.** Every number, heatmap, mask, match, schedule or curve comes from a file, a run or a
  computation that you can name. If none exists, draw a schematic and label it `illustrative`
  (`Fig.badge_illustrative`). Mark numbers **measured**, **reported** (from a paper) or **illustrative**.
- Use LaTeX for maths (`$…$` inside `vc` text is rendered by MathJax). Define every quantity on the figure or in
  its caption.
- Keep colour meaning fixed (`design-system/tokens.json` roles). The accent `intervene` is reserved for "ours"
  or "what changes".
- Keep the regeneration script next to the output. Quote the data source in the caption.
- **Never let a schematic suggest a result.** Toy counts, such as "4 vs 9 passes", read as findings. Remove them,
  or grey them out and label them "toy". Show uncertainty for small n (Wilson interval or replicate range).
  Label a hand-picked example as one ("example success").
- **Keep dense data legible and out of the prose.** Subsample matches to 40–80, spread over the image, before
  using `correspondences`. Split pooled bars when the split changes the story (per year, per split). Keep large
  payloads in a file and link it, rather than inlining kilobytes of JSON in a reply.

## 5. Render, inspect, refine (POLISHED and SHOWCASE)

1. **Design at display scale.** Chat shows images at the column width (~900–1100 px) and caps their height
   at 560 px. Use a wide canvas (aspect ≥ 1.7) and text ≥ 13.5 px on a 1600 px canvas, so it reaches ≥ 9 px
   on screen.
2. `fig.save(...)`, `fig.render(png)`, then `fig.check(display_width=1100)`. It flags clipped, overlapping
   and illegible text measured in the browser.
3. **Open the PNG and look at it.** The check covers only text; it cannot see colliding bars, arrows through
   labels, dead space or a muddled story. Go through `review/checklist.md`; most first renders fail two or
   three items.
4. Fix, re-render, look again. Two or three rounds are normal for a method figure.

## 6. Deliver inside ProjectHub

- **Chat:**
  - `images` or `compare` for PNGs (keep the SVG/PDF beside them);
  - `figure` for small inline SVGs;
  - `artifact` (sandboxed iframe) for HTML players and explorers. It has no network access, so inline every
    asset as a data URI. MP4 plays inside the HTML player; a GIF can go in `images`.
- **Log:** put the PNG under `data/log-assets/<project>/` and reference it as
  `{"format": "image", "path": "…"}` in `diagrams`. Asset paths must match `[A-Za-z0-9._-]` per segment, so
  `name@1100.png` is refused (404). Copy previews as `name_1100.png`. An entry takes at most 6 `diagrams`
  and a 1500-character `summary`. A new figure **revises** an existing entry
  (`"number": N`); it does not get a node of its own.
- **Files:** keep `make_*.py`, the SVG (editable), PNG (preview), PDF (print), and MP4/GIF/HTML (motion) in
  the project's `figures/` folder or next to the report.
- Examples of every type are in `examples/` (`examples/README.md` shows each before/after).

## 7. Setup (lazy, isolated, no GPU)

`bash tools/setup.sh` creates `~/.cache/projecthub-visual/` (a venv with matplotlib, numpy and Playwright
Chromium; mathjax-full; the Inter font). Manim is optional, in a separate micromamba env. Nothing is
installed into project environments. Run scripts with `~/.cache/projecthub-visual/venv/bin/python`.

API summary: `components/README.md`. Palette and type: `design-system/README.md`.

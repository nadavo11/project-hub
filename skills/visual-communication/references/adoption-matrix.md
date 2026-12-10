# Adoption matrix — external tools for visual communication

Verified 2026-12-10 via the GitHub REST/search API (`license.spdx_id`, `pushed_at`,
`stargazers_count`, `archived`), raw READMEs/LICENSE files, and GitHub web pages.
Anything not confirmed from a primary source is marked **UNVERIFIED**.

**Context.** ProjectHub already renders Markdown, KaTeX, Mermaid, Plotly, three.js
(vendored), a `figure` block (inline SVG) and an `artifact` block (sandboxed HTML).
Our `vc.py` composes SVG from semantic design tokens and rasterizes through Playwright
Chromium. Constraints: Linux, no root, no LaTeX, no cairo/pango dev libs, `/tmp` unusable
(scratch → `~/.cache/projecthub-visual/tmp`), ffmpeg (libx264, vp9, gif) available.
Therefore heavy toolchains are **REFERENCE** or optional, never required.

Decision key: **REUSE** = use as-is · **ADAPT** = take ideas/code with attribution ·
**REFERENCE** = read for method only, no code/assets copied · **REJECT** = do not use.

| Tool | Verified license | Last push | Stars | What it actually does | Footprint under our constraints | Decision | Reason |
|---|---|---|---|---|---|---|---|
| [cloveric/claude-drawing-skill](https://github.com/cloveric/claude-drawing-skill) | MIT | 2026-11-08 | ~10² (618) | Procedural illustration skill: 83 painterly styles drawn with numpy + Pillow on CPU; stage snapshots → draw-on GIFs | Pure Python/Pillow; runs on CPU (1–100 s per image) | **REUSE** (7 engines vendored) + **ADAPT** (workflow + checklists) | Seven engines (flat vector, editorial, blueprint, isometric, overlay, Bauhaus, soft 3D) vendored unmodified at `6af36dc` in `backends/illustration/` with research presets; process transfers too; the other 76 styles do not. See next section |
| [plbbl/academic-diagram-skill](https://github.com/plbbl/academic-diagram-skill) | NOASSERTION (MIT for original instructions only; LICENSE explicitly excludes third-party `references/`) | 2026-09-05 | ~10¹ (42) | Compact skill for editable academic architecture diagrams with 30 attributed paper-figure references | Text only | **REFERENCE** | Useful taxonomy; reference figures are third-party and not relicensed — never copy them |
| [SocraLee/auto-figures](https://github.com/SocraLee/auto-figures) | none (API `license: null`; no license file found) | 2026-03-14 | ~10⁰ (1) | Python figure-automation experiment | Python | **REFERENCE** | No license → all rights reserved; read only |
| [google-research/papervizagent](https://github.com/google-research/papervizagent) (PaperBanana) | Apache-2.0 | 2026-02-27 | ~10² (619) | Multi-agent pipeline: retriever (reference examples) → planner (description) → stylist (style refinement) → visualizer (diagram image or matplotlib code) → critic | Depends on hosted models | **ADAPT** (agent roles) | We mirror the roles inside one agent loop with local rendering; no hosted-model dependency |
| [d2lang/d2](https://github.com/d2lang/d2) (formerly terrastruct/d2; redirect) | MPL-2.0 (from GitHub page + LICENSE.txt; API record not retrievable) | 2026-12-10 (commit feed) | ~10⁴ (26.1k) | Text → diagram language with layout engines (dagre default, ELK, TALA — TALA licensing UNVERIFIED), SVG export | Single Go binary, installable without root | **REFERENCE** (optional) | Good auto-layout for large graphs, but generic look; Mermaid already covers quick graphs |
| [bassfredes/d2-diagrams-skill](https://github.com/bassfredes/d2-diagrams-skill) | NOASSERTION | 2026-12-03 (**archived**) | ~10⁰ (0) | D2 skill with self-checking render loop | Requires D2 | **REJECT** | Archived, unclear license; render-loop idea already covered |
| [jgraph/drawio-mcp](https://github.com/jgraph/drawio-mcp) | Apache-2.0 | 2026-12-09 | ~10³ (5,969) | Official draw.io MCP/plugins: XML/CSV/Mermaid → editable `.drawio`; export needs draw.io Desktop or a local Chrome | Hosted app server or npm; export via Chromium possible | **REFERENCE** (optional) | Valuable only when a user needs a hand-editable diagram; not our default path |
| [mermaid-js/mermaid](https://github.com/mermaid-js/mermaid) | MIT | 2026-12-10 | ~10⁴ (91k) | Markdown-like text → flowcharts, sequence, state, etc. | Already in ProjectHub | **REUSE** | Fast structural diagrams in reports; not for camera-ready method figures |
| [excalidraw/excalidraw](https://github.com/excalidraw/excalidraw) | MIT | 2026-12-10 | ~10⁵ (137k) | Hand-drawn-style virtual whiteboard (React) | Large web app | **REFERENCE** | Sketch aesthetic is wrong for CVPR/SIGGRAPH figures |
| [coleam00/excalidraw-diagram-skill](https://github.com/coleam00/excalidraw-diagram-skill) | none detected (API `license: null`; no `LICENSE` at HEAD) | 2026-03-01 | ~10³ (5.4k) | Skill: "diagrams that argue" (shape mirrors concept), single palette file, Playwright render-and-fix loop | Python + uv + Playwright | **REFERENCE** | Good principles (structure mirrors meaning, palette in one file); no license, so no code reuse |
| [K-Dense-AI/scientific-agent-skills](https://github.com/K-Dense-AI/scientific-agent-skills) → `skills/scientific-visualization` | MIT (repo and SKILL.md front-matter) | 2026-12-07 | ~10⁴ (60k) | Guardrails for truthful, accessible publication figures (Matplotlib/Seaborn/Plotly): no data alteration, redundant colour, inspect delivered files | Python 3.11+, uv | **ADAPT** | Its integrity guardrails map directly onto our quantitative-figure review checklist (attributed) |
| [matplotlib/matplotlib](https://github.com/matplotlib/matplotlib) | Matplotlib License (PSF-style, from `LICENSE/LICENSE`; API `spdx_id` not reported) | 2026-12-09 | ~10⁴ (23.6k) | Static plotting; SVG/PDF/PNG via Agg (no cairo needed) | pip wheel, no system deps | **REUSE** (optional) | Paper-grade static plots when Plotly is not desired; emit SVG and style with our tokens |
| [vega/vega-lite](https://github.com/vega/vega-lite) | BSD-3-Clause | 2026-12-10 | ~10³ (5.6k) | Declarative grammar of interactive graphics | npm; would be a new renderer | **REFERENCE** | Plotly already covers interactive charts; keep one charting stack |
| [plotly/plotly.py](https://github.com/plotly/plotly.py) | MIT | 2026-12-08 | ~10⁴ (19k) | Interactive charts (JSON spec rendered by plotly.js) | Already rendered in ProjectHub | **REUSE** | Default for quantitative results in reports |
| [ManimCommunity/manim](https://github.com/ManimCommunity/manim) | MIT | 2026-12-07 | ~10⁴ (44k) | Programmatic mathematical animation | No py3.12 Linux wheels for ManimPango/pycairo on PyPI; installed manim 0.19.1 from conda-forge via micromamba in `~/.cache/projecthub-visual/manim-env`. No LaTeX → `MathTex` unavailable | **REUSE** (optional, isolated env) | Best tool for 3B1B-style math animation; feed equations as SVG from mathjax-full instead of `MathTex` |
| [motion-canvas/motion-canvas](https://github.com/motion-canvas/motion-canvas) | MIT | 2026-07-02 | ~10⁴ (21k) | TypeScript, generator-based programmatic animation with editor | npm + Vite; frames via browser | **REFERENCE** | Strong timeline model; we already animate SVG/HTML + ffmpeg |
| [remotion-dev/remotion](https://github.com/remotion-dev/remotion) | NOASSERTION — custom; **paid company license required for for-profit orgs with >3 employees** ([LICENSE.md](https://github.com/remotion-dev/remotion/blob/main/LICENSE.md)) | 2026-12-10 | ~10⁴ (79k) | Videos programmatically with React | npm + headless Chrome | **REJECT** (default) | License risk for org use; same capability from HTML + Playwright + ffmpeg |
| [remotion-dev/agent-plugin](https://github.com/remotion-dev/agent-plugin) | MIT (plugin only; Remotion itself remains under its own license) | 2026-12-07 | ~10¹ (11) | Agent plugin teaching Remotion video workflows | Requires Remotion | **REJECT** | Inherits Remotion's licensing constraint |
| [mrdoob/three.js](https://github.com/mrdoob/three.js) | MIT | 2026-12-10 | ~10⁵ (121k) | WebGL/WebGPU 3D library | Already vendored | **REUSE** | Cameras, point clouds, frusta, Gaussians in `artifact`/scene blocks |
| [d3/d3](https://github.com/d3/d3) | ISC | 2026-11-23 | ~10⁵ (114k) | Low-level data-driven SVG/Canvas toolkit | npm or single bundle inside `artifact` | **REUSE** (in artifacts) | Bespoke explorable explanations (scales, brushes, force layouts) |
| [visgl/deck.gl](https://github.com/visgl/deck.gl) | MIT | 2026-12-10 | ~10⁴ (15k) | WebGL2 large-data/geospatial layers | Heavy bundle | **REFERENCE** | Only for million-point or map data; three.js suffices otherwise |
| [mathjax/MathJax-src](https://github.com/mathjax/MathJax-src) (npm `mathjax-full` 3.2.2) | Apache-2.0 | 2026-12-04 | ~10³ (2.4k) | TeX → SVG/MathML in Node | Pure JS, no LaTeX needed | **REUSE** | Our LaTeX→SVG path for figures and Manim (glyphs as paths, no fonts needed) |
| [penrose/penrose](https://github.com/penrose/penrose) | MIT | 2026-11-06 | ~10³ (8k) | Notation → diagrams via constraint optimisation (Domain/Substance/Style) | npm/TypeScript | **REFERENCE** | Its separation of *what* (substance) from *how* (style) is the model for our semantic tokens |
| [typst/typst](https://github.com/typst/typst) + [cetz-package/cetz](https://github.com/cetz-package/cetz) | Apache-2.0 / LGPL-3.0 | 2026-12-10 / 2026-11-28 | ~10⁴ (58k) / ~10³ (1.9k) | Typesetting with TikZ-like drawing; SVG/PDF export | Single binary, no root, no LaTeX | **REFERENCE** (optional) | Fallback when a TikZ-style figure is demanded; not part of default stack |
| [cduck/drawsvg](https://github.com/cduck/drawsvg) | MIT | 2026-11-19 | ~10² (701) | Python SVG builder with SMIL animation | Pure Python for SVG; PNG/video export relies on cairo (cairosvg) — unavailable here | **REFERENCE** | `vc.py` already plays this role; rasterize via Chromium instead |

## What we salvage from Claude Drawing

Upstream: [SKILL.md](https://github.com/cloveric/claude-drawing-skill/blob/main/SKILL.md)
(MIT, written in Chinese; line numbers as of 2026-12-10). We adapt its *process* (below) and
**reuse seven of its engines** — flat vector, editorial, blueprint, isometric, overlay sheets,
geometric (Bauhaus) and soft 3D — vendored unmodified in `backends/illustration/lib/` and driven
through `components/vc_illustrate.py` with research presets (no ageing artefacts, semantic palette,
one accent). Worked examples on hub material: `examples/illustration/`. No upstream artwork is copied.

1. **Composition planning before drawing** — §一 "流程", step 1
   ([L190–197](https://github.com/cloveric/claude-drawing-skill/blob/main/SKILL.md?plain=1#L190-L197)):
   decide depth layers, a single focal point, enough whitespace, 1–2 accent colours, and
   "the picture must illustrate the content itself". **Adapted:** every figure starts
   with a written plan — the one claim it makes, reading order, focal element, the one
   accent token, label placement.
2. **Render → inspect → critique → refine** — step 3
   ([L201–203](https://github.com/cloveric/claude-drawing-skill/blob/main/SKILL.md?plain=1#L201-L203)):
   render, open the PNG, check against the style's failure list, 2–4 rounds, fix only
   the most visible problem per round, keep `_v1/_v2` for comparison. **Adapted:**
   `vc.py` renders via Chromium; review is done on the raster at target size (and at
   thumbnail size), versions are kept in scratch.
3. **Style-specific failure checklists** — §三 "毛病清单"
   ([L1478+](https://github.com/cloveric/claude-drawing-skill/blob/main/SKILL.md?plain=1#L1478)),
   tables of *problem → fix* observed in real renders. Styles whose lessons translate
   to scientific figures:
   - **Flat vector / 扁平矢量** ([L2346](https://github.com/cloveric/claude-drawing-skill/blob/main/SKILL.md?plain=1#L2346)) —
     shapes vanish without an outline when they sit on the same hue; semi-transparent
     shapes only on a single flat background. → contrast rule for overlays/masks.
   - **Editorial / 编辑风手绘** ([L1530](https://github.com/cloveric/claude-drawing-skill/blob/main/SKILL.md?plain=1#L1530)) —
     4–5 spot colours, derive the rest by overprinting. → limited categorical palette.
   - **Blueprint / 蓝图工程图** ([L2098](https://github.com/cloveric/claude-drawing-skill/blob/main/SKILL.md?plain=1#L2098)) —
     thin text blurs at sub-pixel sigma; tiny strokes (decimal points) disappear;
     dimension labels must clear lines behind them; scale bars in real units.
     → minimum stroke/label sizes, label knockouts, true-unit scale bars.
   - **Isometric 2.5D / 等轴** ([L1666](https://github.com/cloveric/claude-drawing-skill/blob/main/SKILL.md?plain=1#L1666)) —
     data cards placed next to their object with short leader lines that never cross
     the subject; leave margin around the model. → callout placement in 3D/scene figures.
   - **Tracing-paper overlay / 描图纸叠层** ([L2399](https://github.com/cloveric/claude-drawing-skill/blob/main/SKILL.md?plain=1#L2399)) —
     stacked translucent sheets turn grey/dirty; lines sharing a path must be offset;
     labels must not cross routes. → layered "exploded" representation figures.
   - **Geometric / 包豪斯几何** ([L1752](https://github.com/cloveric/claude-drawing-skill/blob/main/SKILL.md?plain=1#L1752)) —
     lay out on a fixed module grid; dark labels on dark fills must knock out; keep
     margins clear of crop lines. → grid-based layout and label contrast.
   - **Soft 3D / 柔光 3D** ([L1695](https://github.com/cloveric/claude-drawing-skill/blob/main/SKILL.md?plain=1#L1695)) —
     supersample then downscale against jaggies; fog colour = horizon colour; shadows
     need material-tinted fill, not grey. → teaser/thumbnail renders from three.js.
4. **Deterministic seeds** — every style constructor takes `seed` (e.g.
   [L370](https://github.com/cloveric/claude-drawing-skill/blob/main/SKILL.md?plain=1#L370)).
   **Adapted:** any jitter, sampling or layout randomness in `vc.py`/animations is seeded
   and the seed is recorded with the artifact.
5. **Stage-by-stage GIF** — §四 "做成动画"
   ([L2868+](https://github.com/cloveric/claude-drawing-skill/blob/main/SKILL.md?plain=1#L2868)):
   `stage(name)` snapshots, 900 ms hold per stage, short cross-fades, long final hold;
   weighted palettes so small accent colours survive quantisation; fixed 4×4 Bayer
   dither against banding; check decoded frames. **Adapted:** pipeline figures reveal
   stage by stage (input → each module → output) and are encoded with ffmpeg
   (`palettegen`/`paletteuse` or MP4/WebM); the accent token must survive encoding.

**Deliberately NOT enabled:** watercolour, ink wash, pencil sketch, coloured pencil,
oil impasto, crayon, ukiyo-e, retro/synthwave, VHS, CRT, cyberpunk, pixel art, cross-stitch,
mosaic, stained glass, and all other painterly or nostalgic styles. Texture, grain and
mis-registration add visual noise that competes with data and hurts legibility at
paper/thumbnail scale.

## Recommended stack

1. Structure: `vc.py` semantic-token SVG → `figure` block; Chromium (Playwright) raster.
2. Quick graphs in reports: Mermaid (already rendered).
3. Quantitative: Plotly (interactive, default); matplotlib → SVG for static camera-ready.
4. Math: KaTeX in Markdown; mathjax-full 3.2.2 for TeX→SVG paths in figures/animations.
5. 3D / scenes: three.js (vendored) in `artifact` or scene blocks.
6. Explorables: plain HTML + d3 in sandboxed `artifact`.
7. Animation: SVG/HTML frames via Playwright → ffmpeg; Manim 0.19.1 (isolated env) for math.
8. Optional on request: D2 or drawio-mcp (editable diagrams), Typst+CeTZ (TikZ-like).
9. Never: Remotion (licence), painterly styles, copying third-party reference figures.

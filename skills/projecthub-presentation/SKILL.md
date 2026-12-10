---
name: projecthub-presentation
description: Rich-reply component schemas and presentation guide for ProjectHub chat threads (chart, table, metrics, images, compare, overlay, sources, links, artifact, callout, tabs, details, figure, demo, correspondences, scene3d, map, mermaid). Use when answering in a ProjectHub hub thread with results, pipelines, benchmarks, model comparisons, computer-vision outputs, papers, failed experiments, campaign summaries, Research Log links, or long-running background work that needs a registered wake-up.
---

# ProjectHub presentation

ProjectHub renders Markdown, KaTeX (`$…$`, `$$…$$`), Mermaid diagrams and the **rich component
blocks** below, identically in Chat, Notes, Issues and Research Log reports. This skill tells you which block to use, its exact schema, and what a good answer looks like.
The source of truth for the schema is `static/rich-schema.json` in the hub repository. Check a draft before sending it with the
`validate_components` tool, or `python3 <hub>/rich_components.py reply.md`.

Worked examples, one per scenario, are in `references/examples.md`.

## 0. Quick reference: question → default form
Run `log_search` first (then `log_get` on the best hits) and cite `log#N`. If MCP tools are blocked, use the shell:
`python3 <hub>/hub_mcp.py call log_search '{"query": "…"}'`; validate a draft with
`python3 <hub>/hub_mcp.py call validate_components --markdown reply.md` (or `--markdown -` with a heredoc).

| Question | Default reply |
| --- | --- |
| Benchmark / results | `metrics` header (headline numbers, `href` → `log#N`/file) + `chart` bar with `reference`, or `table` with `better`, from the real result file; caption n, split, source |
| Why did it fail | `callout` tone failure/warning (expected → observed → rules out) + real failure `images`/`compare` (`log-asset:` or project paths) + ranked causes labelled hypothesis/measured + `log#N` |
| What have we achieved / status | `metrics` (counts, best numbers) + `links` to key log entries + one `chart` only if a real trend exists |
| How does the method work | mermaid flowchart (inputs → stages with shapes → outputs, `:::intervene`) + key equation + `log#N` |
| Compare methods / runs | `table` with `better`; `compare` images on the same input |
| Speed vs accuracy trade-off | `chart` scatter with `point_labels` + `pareto` |
| Uncertainty over a sweep | `chart` line with `band_lower`/`band_upper` (say how the band was computed) |
| Geometry, frames, architecture schematic | `figure` (inline SVG); add `"illustrative": true` if not drawn from data |
| Intuition for a parameter or formula | `demo` (sliders → formula, text, plot) |
| Feature matches between two images | `correspondences` (inliers/outliers from the real run) |
| 3D reconstruction, poses, point cloud | `scene3d` (points/PLY + camera frusta + trajectory) |
| Locations, tracks, search areas | `map` (offline, over a local georeferenced image) |
| Long answer with several facets | `tabs` (Result / Method / Data); derivations and raw tables in `details` |
| Simple factual / general | plain prose, no components |

No data for a visual → say so; never draw invented numbers.

## 1. Rules for every block
- A block is a fenced code block. Its info string is the type, and its body is **one strict JSON object**:
  no comments, no trailing commas, no NaN. Prose and blocks can be interleaved freely.
- Unknown fields are rejected. A block may be at most 200 KB. Inline `chart` data is capped at 5000 records and inline `table` rows at 200;
  for more, write a csv/tsv/json file and use `source`.
- `title` (≤200 characters) and `caption` (≤2000 characters, plain text) exist on most types. Use `caption` for n, data split
  and provenance, e.g. `"n = 8 locations; log#24"`.
- **Files** (`src`, `source`, `path`) can be:
  - a path relative to the thread's project, or an absolute path inside allowed roots;
  - `log-asset:<rel>` for Research Log assets (find these with `log_get` → `images`);
  - a small `data:image/png|jpeg|webp|gif;base64,…`.
  
  Remote http(s) images are click-to-load only. Data files can be csv, tsv or json in one of three shapes: `[{…}]`,
  `{"columns":[…],"rows":[[…]]}` or `{"data":[{…}]}`.
- **Link targets** (`links.target`, `metrics.href`, markdown links) can be `log#N`, `#log/N`, `#chat/N`,
  `#chat/N/thread/M`, `#issues/N`, `project:<id>` or `http(s)://…`. A bare `log#N` in prose becomes a link. Get
  verified targets from `hub_links`.
- A block that is invalid renders as an error card, while the rest of the message still renders. Validate rather than guess.
- **Outside chat** (Notes, Research Log bodies) there is no thread folder: images, PLY files and map images must be
  `log-asset:<rel>` (copy them under `data/log-assets/` first) or a `data:` image.
- `illustrative: true` (chart, figure, demo, scene3d) shows an **Illustrative** badge. Use it for synthetic or explanatory
  content; never for measured results. `demo` is illustrative by default.
- Nothing in a block executes: SVG and Mermaid output are shown as images, `demo` expressions are a small arithmetic
  language, and `map` never fetches tiles.

## 2. Schemas (`*` = required, `[default]`)

**chart** draws Plotly line, bar, scatter, area, histogram or heatmap charts, and lets the reader toggle a data table.

| Field | Meaning |
| --- | --- |
| `chart_type` [line] | Chart kind. |
| `data` \| `source` \| `matrix` | Exactly one is required. `data` is records, `source` is a file, `matrix` is `{values*: [[num]], x, y}` and is for heatmaps only. |
| `x` [first column] | X column. |
| `y` [numeric columns except x] | A column name or a list of them. |
| `z` | Heatmap value column. |
| `group_by` | One series per value. |
| `error_y` | A column, or a list aligned with `y`. |
| `x_label`, `y_label`, `x_unit`, `y_unit` | Axis labels and units. |
| `log_x`, `log_y` | Log scales. |
| `x_range`, `y_range` | `[min, max]`; null means auto. |
| `stacked` | Bar and area only. |
| `horizontal` | Bar only. |
| `bins` | Histogram only. |
| `reference` | `[{value*, axis x\|y [y], label}]`, e.g. a baseline to beat. |
| `band_lower`, `band_upper` | Columns (aligned with `y`) with the edges of a shaded band, e.g. a 95% CI. Give both. |
| `point_labels` | Scatter only: a column whose values label each point. |
| `pareto` | Scatter only: `{x*: lower\|higher, y*: lower\|higher}` draws the Pareto front over all points. |
| `illustrative` | Badge for synthetic data. |
| `height` 180–900 [340] | Chart height. |

**table** is sortable and highlights the best value in each column.

| Field | Meaning |
| --- | --- |
| `rows` (≤200) \| `source` | Exactly one is required. `rows` can be arrays or objects. |
| `columns` | Strings, or `{key*, label, unit, align left\|center\|right, better higher\|lower}`. Required when rows are arrays, and its length must match the rows. |
| `sortable` [true] | Lets the reader sort columns. |

**metrics** shows KPI cards. `items`* holds 1–12 items, each with:
- `label`* and `value`* (string or number);
- `unit`, `delta`, `note`, `href` (a link target);
- `direction` up_good|down_good|neutral [up_good].

**images** shows a grid; click an image to enlarge it.
- `items`* holds 1–24 items, each with `src`*, `label`, `caption` and `alt`.
- `columns` 1–6 [1 image → 1 column, 2 → 2, otherwise 3].

**compare** is a before/after slider.
- `before`* and `after`* each take `{src*, label, caption, alt}`.
- `mode` is slider|side_by_side [slider]. The two images must be aligned and the same size.

**overlay** draws a base image with toggleable layers.
- `base`* is a src, with an optional `base_label`.
- `layers`* holds 1–8 layers, each with:
  - `src`* and `label`;
  - `opacity` 0–1 [0.5];
  - `blend` normal|multiply|screen|overlay|lighten|darken|difference [normal];
  - `visible` [true].

**sources** lists references. `items`* holds 1–50 items, each with:
- `title`*;
- at most one of `url` (http/https), `log` (an entry number) or `path`;
- `kind` paper|repo|dataset|web|log|file|other;
- `authors`, `year` and `note`.

**links** shows navigation chips. `items`* holds 1–30 items, each with `label`*, `target`* and `note`.

**artifact** shows a project HTML or SVG file in a sandboxed iframe, with an open-in-tab button.
- `path`* is the file. `title` and `caption` are optional.
- `height` 200–1400 [520].

**callout** has `text`* (markdown, ≤4000), `tone` info|warning|success|failure [info] and `title`.

**tabs** shows 2–8 related views; only the open tab is built.
- `tabs`* items: `label`* (≤40) and at least one of `text` (markdown, may contain fences) or `blocks`.
- `blocks` are nested components: `[{"type": "chart", "spec": {…}}]` or `[{"type": "mermaid", "source": "flowchart LR …"}]`.
- `selected` [0], `title`, `caption`.

**details** is a collapsible section, closed by default and built on first open.
- `summary`* (≤200), and at least one of `text` or `blocks` (as in tabs); `open` [false].

**figure** is a precise vector drawing written as inline SVG, shown as an inert image (click to enlarge).
- `svg`* (`<svg …>…</svg>`, ≤150 KB): use explicit colours, a `viewBox`, and the system font.
- `alt`, `background` none|paper|dark [none], `max_height`, `illustrative`.
- For method figures, teasers, thumbnails, animations (MP4/GIF/HTML player) and explorable demos, use the
  `visual-communication` skill (`skills/visual-communication/SKILL.md`). It covers backend choice, SVG
  primitives with LaTeX, render-and-inspect checks and the house style.

**demo** is an interactive explainer without code: controls drive templates.
- `params`* (1–8): `{id*, label, control range|select|toggle [range], min, max, step, value, unit, options [{value*, label}]}`.
- `derived`: named expressions evaluated after the params, e.g. `{"fwhm": "2*sqrt(2*log(2))*sigma"}`.
- At least one of `svg`, `tex` (display LaTeX), `text` (markdown) or `plot`. Templates insert `{{expr}}` or `{{expr | digits}}`.
- `plot`: `{x_range*: [expr, expr], series*: [{y*: expr in x, label, colour}], y_range, points [{x*, y*, label}], samples, x_label, y_label, height}`.
- Expressions: numbers, params, `x`, `+ - * / ^ %`, comparisons, `a ? b : c`, `pi`, `e`, and the usual maths functions
  (`sin … atan2`, `exp`, `log`, `sqrt`, `abs`, `min`, `max`, `clamp`, `round`, `hypot`, …). Anything else is an error.

**correspondences** draws matches between two images.
- `left`* and `right`*: `{src*, label, caption, alt}`.
- `matches`: `[x1, y1, x2, y2]` or `[x1, y1, x2, y2, inlier]` (≤5000); `max_lines` [400] caps drawn lines, counts use all. For legibility, set `max_lines` to 40–80; denser line sets render as an unreadable mat.
- `coords` pixels|normalized [pixels], `layout` horizontal|vertical, `keypoints {left, right}`, `boxes {left, right}` with `[{box*: [x, y, w, h], label, colour}]`.

**scene3d** is an interactive WebGL view (orbit, pan, zoom, layer toggles), loaded when scrolled into view.
- At least one of `points`, `cameras`, `lines`, `meshes`. Coordinates are scene units; `up` z|y|-y [z] (use `-y` for
  OpenCV/COLMAP worlds). `axes` [true], `grid` [true], `height` 200–900 [440], `illustrative`.
- `points` (≤8 clouds): exactly one of `positions` (`[[x, y, z]]`, ≤50 000) or `src` (a `.ply` file, binary or ASCII,
  vertex colours used); colour by `colours` (`[[r, g, b]]` 0–255), `values` (viridis ramp) or `colour`; `size` px [2]; `label`.
- `cameras` (≤500): `position`*, at most one of `rotation` (3×3 camera-to-world, rows, OpenCV: x right, y down, z
  forward) or `look_at` (default: the scene centre); `fov` (vertical degrees) [60], `aspect` [1.333], `size`, `label`, `colour`.
- `lines`: `{points*: [[x, y, z]], label, colour, closed}`; `meshes`: `{vertices*, faces* [[i, j, k]], label, colour, opacity, wireframe}`;
  `labels`: `[{position*, text*}]`.
- Pages keep at most 6 live 3D views; ones scrolled away pause to a snapshot and resume when scrolled back.

**map** is an offline map: nothing is fetched from the internet.
- At least one of `layers` or `image`. `image`: `{src*, bounds*: [[south, west], [north, east]], label, opacity}`, a north-up
  image whose edges lie on those latitudes/longitudes (orthophoto, rendered map, heatmap).
- `layers` (≤20): `{type*: points|line|polygon, coords*: [[lat, lon]], labels (per point), label, colour, radius, fill_opacity, dashed}`.
- Shows a graticule, scale bar and north arrow; wheel zooms around the cursor, drag pans, hover shows coordinates.
  Projection: local equirectangular (fine for city-scale areas, not continents).

**mermaid** is plain source, not JSON.
- **Flowcharts** (`flowchart`/`graph`, LR|RL|TB|TD|BT) use the hub's own renderer: clickable nodes in Log reports and
  `:::intervene` to mark an intervention point. Node shapes `[ ]`, `( )`, `{ }`, `(( ))`, `([ ])`, `[[ ]]`, `[( )]`, `{{ }}`;
  edges `-->`, `-- label -->`, `-->|label|`, `-.->`, `==>`, `A & B --> C`.
- **Every other Mermaid type** is rendered by Mermaid itself (strict security, no HTML labels) as an image: sequenceDiagram,
  classDiagram, stateDiagram(-v2), erDiagram, gantt, pie, journey, gitGraph, mindmap, timeline, quadrantChart,
  xychart-beta, sankey-beta, block-beta, packet-beta, architecture-beta, kanban, requirementDiagram, C4*, radar-beta,
  treemap-beta. Invalid source shows the parse error and the source. The library (≈5.7 MB) loads on first use.

## 3. Selection guide

| Content | Use | Not |
| --- | --- | --- |
| Trend over steps, epochs or sizes | `chart` line (use `log_x` for scale sweeps) | A table of 40 numbers |
| A few methods on one metric | `chart` bar with a `reference` baseline | A pie chart, or 3D |
| Many metrics × methods | `table` with `better` on each metric column | One chart per metric |
| 2–6 headline numbers | `metrics` with `delta`/`direction` and `href` to the source | Prose with bold numbers |
| Qualitative outputs | `images` (label each one with case/id) | Describing images in words |
| Input vs output, or A vs B on the same image | `compare` | Two separate images |
| Masks or heatmaps on an image | `overlay` | Pre-blended screenshots only |
| Pipeline or algorithm | `mermaid` flowchart (inputs → stages → outputs) | ASCII art |
| Protocol, state machine, schedule | `mermaid` sequenceDiagram / stateDiagram / gantt | A numbered list of messages |
| Coordinate frames, projection geometry | `figure` (SVG drawing) | A diagram described in words |
| How a parameter changes behaviour | `demo` with a slider | Five static plots |
| Matches between two images | `correspondences` | A side-by-side screenshot with no counts |
| Camera poses, point clouds, trajectories | `scene3d` | Matplotlib 3D screenshots |
| Papers, repos, datasets you used | `sources` | Bare URLs scattered in text |
| Hub navigation (log, threads, apps) | `links`, or inline `log#N` | Invented anchors |
| Locations, errors on the ground, search areas | `map` over the local orthophoto (offline) | A map described in words |
| A full app or rich report | `links` → `project:<id>` (Atlas app), or `artifact` | Screenshots of the app |
| Long answer: result + method + data | `tabs`; derivations, raw tables in `details` | One very long scroll |
| Caveats, failures, decisions | `callout` (`warning`/`failure`/`success`) | Hiding them in a footnote |

Default to **no component** for short or simple answers. One good visual beats five weak ones.
A visual earns its place only when it shows a trend, a comparison, structure or spatial or visual evidence
better than a sentence can.

## 4. Integrity rules
- Never invent numbers, sources, paths or links. Read them from files and tools: `log_get`, `log_search`,
  `hub_links` and `list_projects`.
- Say what each number is: the metric definition, the dataset or split, n, units, and the source (`log#N` or a file).
- Separate **measured**, **reported** (from a paper or log) and **hypothesis/illustrative**. If a figure uses made-up
  values, set `"illustrative": true` (where available) and say so in the caption.
- Compare like with like. Flag numbers from a subset, a different protocol or a different resolution in a `warning` callout.
- Report negative results plainly, using a `failure` callout that gives what was expected, what happened and why it matters.

## 5. Good and bad, by scenario
Each scenario gives a short recipe. The full worked examples are in `references/examples.md`.

1. **Explaining a paper.**
   - Good: one sentence on the problem; a mermaid flowchart of the method; its key equation in LaTeX; a `table` of
     its reported results, labelled *reported*; a `sources` block with the arXiv link; then how it relates to our
     work, with `log#N` links.
   - Bad: an abstract paraphrased paragraph by paragraph, no figure, uncited numbers.
2. **Algorithmic pipeline.**
   - Good: a mermaid flowchart whose nodes name the operation and its tensor or data shapes, with `:::intervene` on the
     stage we change; then a short list defining the inputs, outputs and success criterion.
   - Bad: a diagram that only says `Input --> Model --> Output`.
3. **Benchmark.**
   - Good: `metrics` for the headline, a `chart` bar with a `reference` baseline, a `table` for the full grid with
     `better`, and a caption giving n, the split and `log#N`.
   - Bad: a markdown table with no units, and best values not identifiable.
4. **Comparing models.**
   - Good: the same metrics, the same data and protocol, a `table` with `better` per column, plus a `compare` on a
     representative input; a cost column (time or memory) where relevant.
   - Bad: mixing numbers from different papers' protocols without a warning.
5. **Computer-vision qualitative results.**
   - Good: `images` with labelled successes **and** failures (`columns: 3`), an `overlay` for masks, and a
     `compare` for before/after, all with real paths from the run directory.
   - Bad: cherry-picked successes only, or describing an image in words.
6. **Failed experiment.**
   - Good: a `failure` callout first (hypothesis → result → what it rules out), the evidence as a chart or table
     against the success criterion, a diagnosis labelled as hypothesis, the next step, and `log#N`.
   - Bad: "didn't quite work, will try again" without numbers.
7. **Campaign summary.**
   - Good: a `metrics` overview, a `table` of runs (status, key metric, link), a `chart` of the best-so-far
     curve, a `links` block to the log entries and runs, and open questions.
   - Bad: a chronological diary of every command.
8. **Linking a log entry.**
   - Good: inline `log#24` in prose, or a `links` item `{"label": "Pilot B", "target": "log#24"}`. Get the
     target from `hub_links` or `log_search`.
   - Bad: `[report](http://localhost:8765/log/24)`, or an entry number you did not look up.
9. **Long-running background task.**
   - Good:
     1. Call `run_background` (or `schedule_wakeup`, `wait_for_*`).
     2. Quote the watch id and expiry it returned ("Watch #12, exit of run 4, expires 21:40").
     3. Say what will be checked on wake-up.
     4. End with `TASK_STATUS: IN_PROGRESS`.
   - Bad: "I'll keep an eye on it", or "check back in an hour" with no wait registered, `sleep` loops, or ending
     with `TASK_STATUS: DONE`, which cancels the wait.

## 6. Minimal valid examples

```chart
{"chart_type": "line", "title": "Hit rate vs crop size", "data": [{"crop_m": 160, "top1": 0.875, "top3": 1.0}, {"crop_m": 80, "top1": 0.625, "top3": 0.875}, {"crop_m": 40, "top1": 0.625, "top3": 0.75}, {"crop_m": 20, "top1": 0.125, "top3": 0.375}], "x": "crop_m", "y": ["top1", "top3"], "x_label": "Crop side", "x_unit": "m", "log_x": true, "y_range": [0, 1], "caption": "n = 8 locations per size (log#24)."}
```

```table
{"columns": ["Backend", {"key": "t", "label": "Time", "unit": "s", "better": "lower"}, {"key": "cov", "label": "Coverage", "better": "higher"}], "rows": [["SAM ViT-H AMG", 2.04, 0.672], ["UnSAMv2+", 3.82, 0.472]], "caption": "n = 1 crop (log#6)."}
```

```metrics
{"items": [{"label": "AUC@10", "value": 0.931, "delta": "+0.022", "note": "vs baseline", "href": "log#1"}, {"label": "Median time", "value": 2.72, "unit": "s/pair", "delta": "-0.66", "direction": "down_good"}]}
```

```images
{"columns": 2, "items": [{"src": "outputs/success_0003.png", "label": "success", "caption": "Urban, day"}, {"src": "outputs/fail_0007.png", "label": "failure", "caption": "Night scene"}]}
```

```compare
{"before": {"src": "outputs/ortho.jpg", "label": "Orthophoto"}, "after": {"src": "outputs/semantic.jpg", "label": "Prediction"}, "caption": "Same tile."}
```

```overlay
{"base": "outputs/ortho.jpg", "base_label": "Orthophoto", "layers": [{"src": "outputs/mask.png", "label": "Predicted mask", "opacity": 0.55}]}
```

```sources
{"items": [{"title": "RoMa v2", "url": "https://arxiv.org/abs/2511.15706", "kind": "paper", "year": 2025}, {"title": "Baseline report", "log": 1}]}
```

```links
{"items": [{"label": "Baseline report", "target": "log#1"}, {"label": "Open issue", "target": "#issues/4"}, {"label": "Atlas app", "target": "project:sample4geo"}]}
```

```artifact
{"path": "reports/failure_atlas.html", "title": "Interactive failure atlas", "height": 600}
```

```callout
{"tone": "warning", "title": "Subset numbers", "text": "Measured on a 100-pair subset; not comparable to published **full-benchmark** results."}
```

```mermaid
flowchart LR
  A[Query image 3x512x512] --> B[Encoder: features 256x64x64]
  B --> C{Matcher}:::intervene
  C --> D[(Correspondences)] --> E[RANSAC pose]
```

```mermaid
sequenceDiagram
  Agent->>Hub: reply with fenced blocks
  Hub->>Browser: markdown
  Browser-->>Browser: validate + render (no agent code runs)
```

```tabs
{"tabs": [{"label": "Result", "blocks": [{"type": "metrics", "spec": {"items": [{"label": "AUC@10", "value": 0.931, "href": "log#1"}]}}]}, {"label": "Method", "blocks": [{"type": "mermaid", "source": "flowchart LR\n  a[Image] --> b[Matcher]:::intervene --> c[Pose]"}]}]}
```

```details
{"summary": "Derivation", "text": "With $n$ trials the Wilson interval is $$\\frac{\\hat p + z^2/2n \\pm z\\sqrt{\\hat p(1-\\hat p)/n + z^2/4n^2}}{1 + z^2/n}.$$"}
```

```figure
{"title": "Pinhole projection", "illustrative": true, "svg": "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 300 120'><line x1='20' y1='60' x2='280' y2='60' stroke='#8fb3ff'/><circle cx='60' cy='60' r='4' fill='#f3cf86'/><text x='52' y='84' fill='#adb6ce' font-size='12'>C</text></svg>"}
```

```demo
{"title": "Gaussian width", "params": [{"id": "sigma", "label": "σ", "min": 0.3, "max": 3, "step": 0.1, "value": 1}], "derived": {"fwhm": "2*sqrt(2*log(2))*sigma"}, "text": "FWHM = **{{fwhm | 2}}**", "plot": {"x_range": ["-6", "6"], "series": [{"y": "exp(-x^2/(2*sigma^2))", "label": "g(x)"}]}}
```

```correspondences
{"left": {"src": "outputs/query.jpg", "label": "Query"}, "right": {"src": "outputs/ref.jpg", "label": "Reference"}, "matches": [[12, 40, 30, 44, true], [80, 22, 95, 20, false]], "caption": "2 of 412 matches shown (illustrative)."}
```

```scene3d
{"title": "Reconstruction", "up": "-y", "points": [{"label": "Sparse points", "src": "recon/points.ply"}], "cameras": [{"position": [0, 0, 0], "rotation": [[1, 0, 0], [0, 1, 0], [0, 0, 1]], "label": "query"}], "caption": "COLMAP model, 1 of 120 cameras shown."}
```

```map
{"title": "Query vs estimate", "image": {"src": "log-asset:run/ortho.jpg", "bounds": [[32.07, 34.77], [32.076, 34.779]]}, "layers": [{"type": "points", "label": "Ground truth", "coords": [[32.0731, 34.7741]]}, {"type": "line", "label": "Error", "coords": [[32.0731, 34.7741], [32.0736, 34.7752]], "dashed": true}]}
```

## 7. Waiting and background work (projecthub tools)
- **Waits:** `schedule_wakeup(seconds|at, note)`, `wait_for_process(pid)`, `wait_for_file(path)`,
  `wait_for_log(path, contains)`, `wait_for_port(port)`.
- **Background runs:** `run_background(command[], cwd, note, wake_on_exit, stall_seconds, contains)`.
- **Managing them:** `list_waits()`, `cancel_wait(id)`, `stop_background(run)`.

These waits persist in the hub and resume **this** thread when they fire. They only work during a running turn.
- Limits: at most 5 waits per call, 10 armed waits and 20 wake-ups per thread; timeouts default to 6 h and can be at most 24 h.
- If the MCP tools are not listed, use the same tools through the shell:
  `python3 <hub>/hub_mcp.py call schedule_wakeup '{"seconds": 1800, "note": "check loss"}'`.
  Or use hubctl, `python3 <hub>/hubctl.py`.

Other tools: `notify_user(title, message, level)` for toasts, and `gpu_status()` before launching GPU work. See `docs/HUB_TOOLS.md`.

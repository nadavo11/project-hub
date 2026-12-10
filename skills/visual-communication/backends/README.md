# Backends: what to use, and why

The decision is made by intent (SKILL.md §3). This file explains each choice and what was rejected.
Full survey with licences and evidence: `../references/adoption-matrix.md`.

| Backend | Use for | Output | Cost | Notes |
|---|---|---|---|---|
| **Rich blocks** (`metrics`, `chart`, `table`, `compare`, `overlay`, `correspondences`, `scene3d`, `map`, `demo`) | anything the hub already renders | JSON in the reply | ~0 | Always try first. Schema: `projecthub-presentation` skill. |
| **Mermaid** | flowcharts, sequences, state machines, Gantt charts, timelines | fenced `mermaid` | ~0 | Native in chat and the Log. Stops scaling at ~15 nodes, or whenever exact geometry matters. |
| **Inline SVG** (`figure` block) | small geometric sketches (≤150 KB) | SVG text | low | Hand-written, or `Fig(...).svg()`. It is shown as an image: no scripts, no external loads (data URIs are fine). |
| **`components/vc.py`** | method figures, CV compositions, thumbnails, teasers, failure galleries | SVG + PNG + PDF | low (render ≈ 2 s) | Exact text metrics, MathJax LaTeX, embedded images, browser-measured checks. |
| **matplotlib + `vc_plot.style()`** | quantitative panels, ECDFs, hit matrices, anything with axes | SVG + PNG + PDF | low | The house style follows the tokens. Prefer the `chart` block for simple interactive bars and lines in chat. |
| **`vc.animate`** | mechanism and timeline animations (2-D) | MP4 (H.264) + GIF + self-contained HTML player | medium (≈30 s for a 13 s clip) | Frames are SVG, so the same primitives and checks apply. The player has chapters, speed control, a scrubber and reduced-motion support. |
| **Manim** (isolated env) | equation-centric transformations and 3B1B-style geometry | MP4 | medium | See `manim.md`. LaTeX comes through MathJax because no TeX is installed. |
| **Self-contained HTML** (`templates/explorer.html`) | explorable demos over real data | one `.html`, shown with the `artifact` block | medium | No network in the sandbox: inline the data and images. Keep it ≤ 2 MB. |
| **three.js / existing viewers** | 3-D scenes, point clouds, poses | `scene3d` block or HTML | medium | Reuse `scene3d` before writing three.js. |
| **Illustration engines** (`illustration/`, via `components/vc_illustrate.py`). ⚠ **Secondary, last resort**: only when the primary backends above definitely won't suffice (SKILL.md §3a gate) | covers, report headers, engineering sheets, layer build-ups, geometric posters, dioramas | PNG + `@1100`/`@400` previews + staged GIF/MP4 | 1–100 s CPU | Seven vendored Claude Drawing styles with research presets. See `illustration/README.md`. |

## Rejected or deferred

- **Remotion**: its company licence is incompatible with default use; the `vc.animate` and Manim pipeline covers our needs.
- **D2 (TALA layout)**: proprietary layout engine. The archived Claude D2 skill is not maintained. Mermaid or `vc` covers our cases.
- **Motion Canvas**: good, but it needs a Node build and has no advantage over `vc.animate` for 2-D mechanism clips. Revisit for long narrated videos.
- **draw.io**: manual editing only. We keep editable SVG instead.
- **Blender**: too heavy for chat; use only for a flagship 3-D render, run explicitly.
- **Generative image models for figures**: never for scientific content (risk of fabrication). Use them at most for a decorative background, labelled as such.

## Display constraints (measured in this hub)

- Chat images scale to the column width (~900–1100 px) and are capped at a 560 px height. The lightbox opens at 92 vw.
- The `figure` block is inline SVG, ≤150 KB, with a max height of 620 px.
- `artifact` is a sandboxed iframe with CSP `default-src 'self' data: blob:`. There is no video block and `.mp4` is not served directly, so video plays inside the HTML player as a data-URI MP4.

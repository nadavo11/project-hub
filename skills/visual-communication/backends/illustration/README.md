# Illustration styles: SECONDARY ALTERNATIVES (last resort)

> **⚠ Not a primary backend.** Use these only when the primary visuals (Mermaid, `figure` SVG, charts and tables,
> `vc.py` method figures and teasers from real imagery, `vc.animate`, explorers) **definitely won't suffice**, the
> job is genuinely illustrative (cover, header, problem setting, showcase), and it is never results or a routine
> chat answer. An explicit operator request for a style also qualifies. Full gate: `SKILL.md` §3a. In doubt, don't.

Seven raster illustration engines from [Claude Drawing](https://github.com/cloveric/claude-drawing-skill)
(MIT, see `NOTICE.md`), pure numpy + Pillow on CPU, driven through `components/vc_illustrate.py`.
They are for **communication around research** — covers, thumbnails, report headers, problem settings,
explanatory posters — not for results. Results stay in plots, tables and method figures (`vc.py`, `vc_plot.py`).

## Pick the style from the job

| Job | Style | Engine | Why this style | Not for |
|---|---|---|---|---|
| Exact mechanism with real dimensions, tolerances, an error to call out | **Blueprint** | `blueprint.Blueprint` | dimension lines, scale bar, detail bubbles, redline = what is wrong/changed | anything without real measurements |
| How a representation is built from layers (map layers, feature levels, masks) | **Overlay sheets** | `overlay.Overlay` | one ink per translucent layer; the staged GIF lays sheets down one by one | > 5 layers (stacks go grey) |
| One exact operation in 2-D geometry (reflection, projection, rotation) | **Geometric (Bauhaus)** | `bauhaus.Bauhaus` | module grid, primaries = semantic roles, to-scale shapes | data plots, dense labels |
| Problem setting in 3-D: sensor, frustum, ground, data cards | **Isometric 2.5D** | `isometric.Isometric` | analytic ray-traced solids incl. frustums/ellipsoids; textures from real images | precise metric 3-D (use `scene3d`) |
| Project thumbnail/cover recognisable at 400 px | **Flat vector** | `flatvector.FlatVector` | few flat layered shapes, strong silhouette | detail, text-heavy content |
| Report header with a metaphor for the mechanism | **Editorial** | `editorial.Editorial` | 4–5 spot inks, overprint, halftone | literal technical claims |
| Teaser/cover with few big soft objects encoding a quantity | **Soft 3D** | `soft3d.Soft3D` | soft materials and light; balls/capsules/extruded text | quick turnaround (~100 s render) |

Grouping by the brief's visual directions: **Academic** — blueprint, geometric, overlay;
**Research editorial** — flat vector, editorial, isometric, soft 3D; **Technical motion** — any style's
`stage()` snapshots → `vi.stages_gif` (GIF + MP4).

## Shared research preset

1. Plan first (3–5 lines at the top of `make_*.py`): the one claim, focal element, reading order, where the accent goes.
2. Switch off ageing: folds, stains, grime, tack holes, coffee rings, dust, heavy grain, strong mis-registration,
   strong vignette/bloom, random props. Keep the style's identity (what it was chosen for).
3. Colours from `vi.palette(style)`; `intervene` is the only accent. One ink per meaning.
4. Every number or shape that claims something comes from a file or a computation in the script; otherwise
   `vi.badge(path, "illustrative · …")`. Mark reported numbers "reported".
5. `vi.previews(path)` → look at `@1100` (chat) and `@400` (thumbnail); 2–3 render→inspect→fix rounds.
6. Fixed seed, recorded in the script and `STYLE.md`.

## Use

```python
import sys; sys.path.insert(0, "<skill>/components")
import vc_illustrate as vi          # puts backends/illustration/lib on sys.path
from blueprint import Blueprint     # or overlay / bauhaus / isometric / flatvector / editorial / soft3d
pal = vi.palette("blueprint")
...                                  # draw, then save PNG
vi.badge(png, "illustrative · errors computed")
vi.previews(png)                     # png@1100, png@400 (local viewing only)
vi.stages_gif(stages_dir, gif)       # optional draw-on GIF + MP4
```

To show a preview in chat or the Log via `log-asset:`, copy it as `name_1100.png`: the hub refuses `@` in asset paths.

Each `examples/illustration/<style>/STYLE.md` holds the exact preset parameters, an API cheat-sheet and the
style's failure checklist (adapted from upstream SKILL.md, plus what we found). Start from that example's script.
Run with `~/.cache/projecthub-visual/venv/bin/python` and `TMPDIR=~/.cache/projecthub-visual/tmp`.

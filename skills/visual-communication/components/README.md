# Components

Run with `~/.cache/projecthub-visual/venv/bin/python`. Add `sys.path.insert(0, "<skill>/components")`.

## `vc.py`: SVG figure primitives

```python
from vc import Fig, animate, phase, lerp, ease, tex_svg_file
f = Fig(1600, 750, theme="paper")          # or "dark"; colours are semantic roles from tokens.json
```

| Group | Methods |
|---|---|
| Text | `text(x, y, s, size, weight, color, anchor, halo)` (mixed `$LaTeX$`), `para(x, y, s, width)` (wrapped), `heading`, `panel_label`, `pill`, `badge_illustrative` |
| Shapes | `rect`, `circle`, `line`, `path`, `poly`, `arrow(p1, p2, label, via, curve, dash)`, `brace`, `callout_num` |
| Layout | `box(x, y, w, h, title, sub, role)` → bbox; anchors `left/right/top/bottom(b)`; `legend(items, swatch)` |
| CV | `image(src, x, y, w, h, crop=(x0, y0, x1, y1), fit, opacity, border)` (embedded JPEG), `heatmap(M, …, cmap)` (real arrays only), `tensor(…, dims)`, `grid(rows, cols, highlight)` (patches or tokens), `frustum(cx, cy, yaw, fov)` |
| Output | `save(svg)`, `render(png, scale, pdf)`, `check(display_width, min_px)` → list of problems |
| Motion | `animate(frame_fn(i, n) -> Fig, n, out_base, fps, chapters)` → MP4, GIF, poster and HTML player; `phase(t, a, b)`, `ease`, `lerp` |
| Other | `tex_svg_file(expr, color)` (standalone LaTeX SVG, e.g. for Manim) |

`check()` renders in Chrome and measures every text group. It reports text that is clipped by the canvas,
illegible (below `min_px` at `display_width`), or overlapping other text. Pass `check=False` to `text()` to
exempt deliberate overlaps. **It does not see shapes**: look at the PNG.

## `vc_plot.py`: matplotlib house style

```python
from vc_plot import style, save
C = style("paper", base_size=10.5)   # sets rcParams (Inter, no top/right spines); returns role colours
...; save(fig, "out/results")        # svg + png(200 dpi) + pdf
```

## Adding a primitive

Add one only when a second figure needs it. Each primitive draws from data passed in, uses role colours, and
returns its bbox so that callers can attach arrows or labels.

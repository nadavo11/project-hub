# Manim (optional, SHOWCASE only)

Use Manim when the explanation **is** an equation or a geometric transformation that evolves: a rotation
matrix acting on a vector, a change of basis, a gradient flow, Fourier decomposition. For pipelines, timelines
and CV compositions, `vc.animate` is cheaper and shares the house style.

- Env: `~/.cache/projecthub-visual/manim-env`, Manim 0.19.1 from conda-forge via micromamba. It is isolated
  from projects and needs no GPU. Install it with `tools/setup.sh --manim`.
- There is **no TeX distribution**. `MathTex`/`Tex` will fail. Instead use `vc.tex_svg_file(expr, color)` and
  wrap the result in `SVGMobject` (MathJax renders the LaTeX). The tested example is `manim_example.py`.
- Render a draft with `~/.cache/projecthub-visual/manim-env/bin/manim -ql --media_dir ~/.cache/projecthub-visual/tmp/manim manim_example.py Rotate2D`
  (≈2 s). Use `-qh` for the final render.
- Deliver the MP4 through `vc.player_html(mp4, poster, chapters=...)` (an HTML artifact), and a GIF via
  `ffmpeg` palettegen (see `vc.animate`).
- Keep motion purposeful: one transformation per beat, hold 1–1.5 s on each important state, and no
  bouncing or flashing.

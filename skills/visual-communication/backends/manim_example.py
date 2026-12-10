"""Minimal tested Manim recipe without a TeX install: MathJax SVG (from vc.tex_batch) -> SVGMobject.

Render: ~/.cache/projecthub-visual/manim-env/bin/manim -ql --media_dir ~/.cache/projecthub-visual/tmp/manim \
        manim_example.py Rotate2D
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "components"))
from manim import (BLUE, ORANGE, UP, Arrow, Create, FadeIn, NumberPlane, ORIGIN, Rotate, Scene,  # noqa: E402
                   SVGMobject, PI)


def tex(expr, height=0.6, color="#ffffff"):
    """LaTeX via the vc MathJax bridge (node + mathjax-full); no TeX distribution needed."""
    from vc import tex_svg_file  # noqa: WPS433
    path = tex_svg_file(expr, color=color, out_dir=Path(tempfile.gettempdir()))
    m = SVGMobject(str(path))
    m.height = height
    return m


class Rotate2D(Scene):
    def construct(self):
        plane = NumberPlane(x_range=(-4, 4), y_range=(-3, 3), background_line_style={"stroke_opacity": 0.35})
        v = Arrow(ORIGIN, [2, 1, 0], buff=0, color=BLUE)
        eq = tex(r"R(\theta)=\begin{pmatrix}\cos\theta & -\sin\theta\\ \sin\theta & \cos\theta\end{pmatrix}", 1.1)
        eq.to_corner(UP + [-1, 0, 0])
        self.play(Create(plane), run_time=0.8)
        self.play(FadeIn(v), FadeIn(eq))
        self.play(Rotate(v, angle=PI / 3, about_point=ORIGIN), run_time=1.5)
        self.play(v.animate.set_color(ORANGE))
        self.wait(0.5)

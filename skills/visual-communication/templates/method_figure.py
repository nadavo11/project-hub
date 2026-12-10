"""Template: input -> transform -> output method figure (POLISHED). Copy, replace the content, keep the checks.

Run: ~/.cache/projecthub-visual/venv/bin/python method_figure.py  -> method_figure.{svg,png,pdf}
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "components"))
from vc import Fig  # noqa: E402

f = Fig(1440, 400, theme="paper", title="Method")
f.text(40, 50, "One-sentence claim of what the method does", size=22, weight=600)
f.text(40, 78, "Subtitle: data, setting and what is ours (in the accent colour)", size=14.5, color="muted")
a = f.box(40, 130, 300, 150, title="Input", sub="$I\\in\\mathbb{R}^{H\\times W\\times 3}$", role="input", title_size=20, sub_size=18)
b = f.box(520, 130, 360, 150, title="Our change", sub="$F=\\phi(I)$", role="intervene", filled=True, title_size=20, sub_size=18)
c = f.box(1060, 130, 340, 150, title="Output", sub="$\\hat y = g(F)$", role="output", title_size=20, sub_size=18)
f.arrow(f.right(a), f.left(b), label="features $C\\times h\\times w$", label_size=14)
f.arrow(f.right(b), f.left(c), label="scores", label_size=14)
f.legend(40, 340, [("input", "input"), ("intervene", "what we change"), ("output", "output")], size=14)
f.badge_illustrative(1060, 328, "illustrative layout", size=14)
f.save(HERE / "method_figure.svg")
f.render(HERE / "method_figure.png", scale=2, pdf=HERE / "method_figure.pdf")
print(f.check(display_width=1100) or "check ok")   # then OPEN the PNG and go through review/checklist.md

"""Template: quantitative panel in the house style (from a real results file). Replace DATA with a file read.

Run: ~/.cache/projecthub-visual/venv/bin/python results_plot.py -> results_plot.{svg,png,pdf}
"""
import sys
from pathlib import Path

import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "components"))
from vc_plot import save, style  # noqa: E402

DATA = {"Baseline": 0.42, "Ours": 0.61}            # ILLUSTRATIVE placeholder: load your measured numbers instead
C = style("paper", base_size=11)
fig, ax = plt.subplots(figsize=(5.5, 2.6))
names = list(DATA)
ax.barh(names, [DATA[n] for n in names], color=[C["faint"], C["intervene"]], height=0.55)
for i, n in enumerate(names):
    ax.text(DATA[n] + 0.01, i, f"{DATA[n]:.2f}", va="center")
ax.set_xlabel("metric ↑ (define it: what, n, split)")
ax.set_xlim(0, 1)
ax.set_title("Illustrative placeholder — replace with measured data", loc="left", fontsize=10, color=C["muted"])
save(fig, HERE / "results_plot")

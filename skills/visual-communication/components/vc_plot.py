"""Matplotlib house style from design-system/tokens.json (quantitative figures).

    from vc_plot import style, save, ROLE
    style("paper")                      # rcParams: Inter, token colours, light grid, no top/right spines
    fig, ax = plt.subplots(figsize=(7, 3.2))
    ...; save(fig, "out/figure")        # -> figure.svg + figure.png (2x) + figure.pdf

Rules encoded here: one accent (ROLE["intervene"]) for "ours"; baselines in neutrals; direct labels over legends;
text never below 9 pt at the intended display size (figsize is in inches at 100 px/in in chat).
"""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

TOKENS = json.loads((Path(__file__).resolve().parent.parent / "design-system" / "tokens.json").read_text())
FONT_DIR = Path.home() / ".local/share/fonts/inter"
ROLE: dict = {}
SERIES = TOKENS["series"]


def style(theme="paper", base_size=10.5):
    global ROLE
    for f in FONT_DIR.glob("*.ttf"):
        font_manager.fontManager.addfont(str(f))
    c = TOKENS["themes"][theme]
    ROLE = dict(c)
    plt.rcParams.update({
        "font.family": ["Inter", "DejaVu Sans"], "font.size": base_size, "axes.titlesize": base_size + 1.5,
        "axes.titleweight": 600, "axes.titlelocation": "left", "axes.labelsize": base_size,
        "axes.labelcolor": c["muted"], "xtick.color": c["muted"], "ytick.color": c["muted"],
        "xtick.labelsize": base_size - 0.5, "ytick.labelsize": base_size - 0.5,
        "axes.edgecolor": c["rule"], "axes.linewidth": 0.8, "axes.spines.top": False, "axes.spines.right": False,
        "axes.grid": True, "grid.color": c["rule"], "grid.linewidth": 0.6, "grid.alpha": 0.7, "axes.axisbelow": True,
        "figure.facecolor": c["bg"], "axes.facecolor": c["bg"], "savefig.facecolor": c["bg"], "text.color": c["ink"],
        "legend.frameon": False, "legend.fontsize": base_size - 0.5, "mathtext.fontset": "cm",
        "svg.fonttype": "path", "pdf.fonttype": 42, "figure.dpi": 100, "savefig.dpi": 200,
        "axes.prop_cycle": plt.cycler(color=SERIES),
    })
    return ROLE


def save(fig, base, formats=("svg", "png", "pdf")):
    base = Path(base)
    base.parent.mkdir(parents=True, exist_ok=True)
    for ext in formats:
        fig.savefig(base.with_suffix("." + ext), bbox_inches="tight", pad_inches=0.08)
    plt.close(fig)
    return base.with_suffix(".png")

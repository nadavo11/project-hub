"""Pilot D — figures for the HSA localization benchmark (log#21), from the real per-episode results.

Regenerate: ~/.cache/projecthub-visual/venv/bin/python make_figures.py
Writes results.{svg,png,pdf} (quantitative, matplotlib) and failures.{svg,png,pdf} (image gallery, vc.py).
"""
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "components"))
import matplotlib.pyplot as plt  # noqa: E402
from vc_plot import style, save  # noqa: E402
from vc import Fig  # noqa: E402

DA = Path.home() / "describe-atlas/data/hsa/game"
PER = [r for r in json.loads((DA / "results/per_episode.json").read_text()) if r["split"] == "test"]
EPIS = {e["episode_id"]: e for e in json.loads((DA / "episodes_private.json").read_text())["episodes"]}
METHODS = [("b1", "B1 flat text map"), ("b2_semantic__estrel-2025-hsa-v003", "B2 class raster (HSA)"),
           ("b0_dino", "B0 DINOv2 retrieval"), ("b3", "B3 HSA reader"), ("m1", "M1 iterative solver")]
R = {(r["method"], r["episode_id"], r["year"]): r for r in PER}
EPS = sorted({r["episode_id"] for r in PER})
assert len(EPS) == 16

C = style("paper", base_size=10.5)
col = {"b1": "#9aa3b5", "b2_semantic__estrel-2025-hsa-v003": "#6f8fc4", "b0_dino": "#262d3d",
       "b3": C["intervene"], "m1": C["memory"]}
ls = {"b1": (0, (4, 2.5)), "b2_semantic__estrel-2025-hsa-v003": (0, (1.2, 1.8)), "b0_dino": "-", "b3": "-", "m1": "-"}


def wilson(k, n, z=1.96):
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return n * (c - h), n * (c + h)


ALL = json.loads((DA / "results/per_episode.json").read_text())
B3_OTHER = {m: sum(bool(r["success_25m"]) for r in ALL if r["method"] == m and r["split"] == "test" and r["year"] == 2011)
            for m in sorted({r["method"] for r in ALL}) if m.startswith("b3__") and
            sum(1 for r in ALL if r["method"] == m and r["split"] == "test" and r["year"] == 2011) == 16}

fig = plt.figure(figsize=(12.2, 4.2))
gs = fig.add_gridspec(1, 3, width_ratios=[1.0, 1.05, 1.2], wspace=0.55)

# (a) success@25 m by method and year, with Wilson 95% intervals (n = 16 per bar)
ax = fig.add_subplot(gs[0])
y = np.arange(len(METHODS))
for year, off, alpha in [(2025, -0.19, 0.4), (2011, 0.19, 1.0)]:
    hits = [sum(bool(R[(m, e, year)]["success_25m"]) for e in EPS) for m, _ in METHODS]
    ax.barh(y + off, hits, height=0.36, color=[col[m] for m, _ in METHODS], alpha=alpha)
    for yi, h in zip(y, hits):
        lo, hi = wilson(h, 16)
        ax.plot([lo, hi], [yi + off] * 2, color=C["ink"], lw=0.9, alpha=0.75, solid_capstyle="butt")
        ax.plot([lo, lo], [yi + off - 0.07, yi + off + 0.07], color=C["ink"], lw=0.9, alpha=0.75)
        ax.plot([hi, hi], [yi + off - 0.07, yi + off + 0.07], color=C["ink"], lw=0.9, alpha=0.75)
        ax.text(max(hi, h) + 0.4, yi + off, f"{h}", va="center", fontsize=9.5,
                color=C["ink"] if year == 2011 else C["muted"], weight=600 if year == 2011 else 400)
ax.set_yticks(y, [lab for _, lab in METHODS])
ax.invert_yaxis()
ax.set_xlim(0, 18.8)
ax.set_xticks([0, 4, 8, 12, 16])
ax.set_xlabel("queries within 25 m, per year (n = 16 each)")
ax.grid(axis="y", visible=False)
ax.set_title("a  Success@25 m by year", pad=24)
from matplotlib.patches import Patch  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
ax.legend(handles=[Patch(color=C["faint"], alpha=0.45, label="2025 photo (map year)"),
                   Patch(color=C["transform"], label="2011 photo"),
                   Line2D([], [], color=C["ink"], lw=0.9, label="Wilson 95%")],
          loc="lower left", bbox_to_anchor=(-0.02, 0.995), ncol=3, frameon=False, fontsize=8.6,
          handlelength=1.1, columnspacing=0.8, handletextpad=0.4, borderaxespad=0)

# (b) ECDF of top-1 error, both years pooled (n = 32); direct labels at the 25 m threshold
ax = fig.add_subplot(gs[1])
lab_y = {}
for m, lab in METHODS:
    e = np.sort([R[(m, ep, yr)]["err_m"] for ep in EPS for yr in (2025, 2011)])
    yv = np.arange(1, len(e) + 1) / len(e)
    ax.step(np.r_[0.3, e], np.r_[0, yv], where="post", color=col[m], ls=ls[m],
            lw=2.6 if m == "b3" else 1.8, zorder=3 if m == "b3" else 2)
    k25 = int((e <= 25).sum())
    ax.plot(25, k25 / 32, "o", ms=5, color=col[m], mec="white", mew=0.8, zorder=4)
    lab_y[m] = (k25, lab.split(" ")[0])
ax.axvline(25, color=C["ink"], lw=1.3, ls=(0, (3, 2)), zorder=1)
ax.text(25, 1.075, "25 m", color=C["ink"], fontsize=10, weight=600, ha="center", va="bottom")
for m, (k, short) in lab_y.items():
    ax.annotate(f"{short}  {k}/32", xy=(1.0, k / 32), xycoords=("axes fraction", "data"), xytext=(6, 0),
                textcoords="offset points", va="center", fontsize=9.5, color=col[m],
                weight=700 if m == "b3" else 500, annotation_clip=False)
ax.set_xscale("log")
ax.set_xlim(0.8, 700)
ax.set_ylim(0, 1.04)
ax.set_xlabel("top-1 error (m, log scale)")
ax.set_ylabel("fraction of queries ≤ error")
ax.set_title("b  Error ECDF, n = 32 (both years)", pad=24)
ax.text(1.0, 1.075, "hits ≤ 25 m", transform=ax.get_yaxis_transform(), ha="left", va="bottom",
        fontsize=8.6, color=C["muted"])

# (c) 2011 paired outcomes per place
ax = fig.add_subplot(gs[2])
order = sorted(EPS, key=lambda e: (-sum(bool(R[(m, e, 2011)]["success_25m"]) for m, _ in METHODS), e))
M = np.array([[bool(R[(m, e, 2011)]["success_25m"]) for e in order] for m, _ in METHODS])
for i, (m, lab) in enumerate(METHODS):
    for j, e in enumerate(order):
        hit = M[i, j]
        ax.add_patch(plt.Rectangle((j + 0.08, i + 0.08), 0.84, 0.84, color=col[m] if hit else C["panel"],
                                   ec=C["panel_edge"] if not hit else "none", lw=0.6))
    ax.text(16.4, i + 0.5, f"{M[i].sum()}/16", va="center", fontsize=9.5, color=C["ink"])
ax.set_xlim(0, 17.6)
ax.set_ylim(len(METHODS), 0)
ax.set_yticks(np.arange(len(METHODS)) + 0.5, [lab.split(" ")[0] for _, lab in METHODS])
ax.set_xticks(np.arange(16) + 0.5, [e.replace("test-", "") for e in order], rotation=90, fontsize=8.5)
ax.grid(False)
for s in ax.spines.values():
    s.set_visible(False)
ax.tick_params(length=0)
ax.set_title("c  2011 queries: hit (filled) per place", pad=24)
other = "; ".join(f"{m} {k}/16" for m, k in B3_OTHER.items())
fig.text(0.01, -0.1, "Measured. Held-out test split: 16 places × {2025, 2011} queries, 80 × 80 m crops; success = top-1 centre "
         "within 25 m. Bars: canonical log#21 runs; whiskers: Wilson 95% interval for k/16.\n"
         f"Run-to-run spread: other B3 runs in the same file score 2011 = {other} (canonical b3: "
         f"{sum(bool(R[('b3', e, 2011)]['success_25m']) for e in EPS)}/16). "
         "Source: describe-atlas/data/hsa/game/results/per_episode.json.", fontsize=9, color=C["muted"], linespacing=1.5)
save(fig, HERE / "results")

# ---------------------------------------------------------------- failure gallery (real crops)
fails = [e for e in EPS if not R[("b3", e, 2011)]["success_25m"]]
# Visual observations only (read by eye from the two crops; not a verified cause of the miss).
SEEN = {"test-NE-00": "garden plots with huts → motorway",
        "test-NE-02": "garden plots with huts → motorway",
        "test-NE-05": "garden plots with huts → cleared ground",
        "test-SW-00": "paved yard + long hall → large new building",
        "test-SW-02": "rail + white hall → construction site",
        "test-SW-03": "paved yard + rail → new building, site",
        "test-SW-05": "white hall + paved yard → construction site",
        "test-SW-06": "white hall on right bank → sand, site",
        "test-SW-07": "white hall + paved yard → site, parking"}
assert set(fails) == set(SEEN), fails
cols, tw, gap_x, gap_y = 3, 128, 34, 30
pair_w = 2 * tw + 8
W = 32 * 2 + cols * pair_w + (cols - 1) * gap_x
rows = -(-len(fails) // cols)
top, cap_h = 118, 76
H = top + rows * (tw + cap_h) + (rows - 1) * gap_y + 58
f = Fig(W, H, theme="paper", title="Where the HSA reader fails: 2011 queries")
f.text(32, 40, f"Where the HSA reader (B3) fails: {len(fails)} of 16 queries from 2011", size=18, weight=600)
f.text(32, 64, "each pair: the same 80 × 80 m place · top-1 error of B3 (focus) and of the B0 DINOv2 baseline for the 2011 query",
       size=13, color="muted")
for i, e in enumerate(fails):
    r, c = divmod(i, cols)
    x = 32 + c * (pair_w + gap_x)
    y = top + r * (tw + cap_h + gap_y)
    if r == 0:
        f.text(x, y - 9, "2025 (map year)", size=12, color="muted", weight=600)
        f.text(x + tw + 8, y - 9, "2011 query", size=12, color="error", weight=600)
    q = EPIS[e]["queries"]
    f.image(DA / q["2025"]["path"], x, y, tw, tw)
    f.image(DA / q["2011"]["path"], x + tw + 8, y, tw, tw, border="error")
    b3, b0 = R[("b3", e, 2011)]["err_m"], R[("b0_dino", e, 2011)]["err_m"]
    f.text(x, y + tw + 20, e.replace("test-", ""), size=13.5, weight=600)
    xq = x + tw + 8
    f.text(xq, y + tw + 20, f"B3 {b3:.0f} m", size=13.5, color="error", weight=700)
    f.text(xq + 82, y + tw + 20, f"B0 {b0:.0f} m", size=12, color="faint")
    f.para(x, y + tw + 42, f"visible change: {SEEN[e]}", width=pair_w, size=11.5, color="muted", max_lines=2)
f.para(32, H - 34, "Measured errors from describe-atlas/data/hsa/game/results/per_episode.json (log#21, run b3). "
       "\u201cvisible change\u201d notes are by-eye observations of the two crops, not a diagnosed cause.",
       width=W - 64, size=11, color="muted")
f.save(HERE / "failures.svg")
f.render(HERE / "failures.png", scale=2, pdf=HERE / "failures.pdf")
print("failures:", f.check(display_width=min(W, 960)) or "ok")

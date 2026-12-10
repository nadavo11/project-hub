"""Pilot B — SoftCache teaser + project thumbnail.

Real: the paper's qualitative image (assets/qualitative.jpg, Fig. 4, github.com/ShimonMalnick/softcache, MIT) and the reported
speedups (arXiv 2610.22369). Computed: node decisions from softcache.method on an ILLUSTRATIVE staleness signal
(schedule.json, from simulate.py). Regenerate: python simulate.py (softcache env) && python make_teaser.py (vc env).
Outputs: softcache_teaser.{svg,png}, softcache_thumb.{svg,png} and softcache_thumb_400.png (400 px legibility check).
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "components"))
from vc import Fig  # noqa: E402

S = json.loads((HERE / "schedule.json").read_text())
NOTE, LAB, SEC = 13.5, 14.5, 16


def arc_h(dx):
    return min(44, 10 + 0.45 * dx)


def timeline(f, x0, x1, y, run, title, sub, show_jumps):
    X = lambda s: x0 + (1 - s) * (x1 - x0)  # noqa: E731
    top = 100 if show_jumps else 58
    f.text(x0, y - top, title, size=SEC, weight=600)
    f.text(x0, y - top + 22, sub, size=NOTE, color="muted")
    f.line(x0, y, x1, y, color="rule", sw=2)
    for s in S["base"][:-1]:                                  # the original 50-node schedule
        f.line(X(s), y - 5, X(s), y + 5, color="faint", sw=1.1)
    for st in run:
        xa, xb = X(st["sigma"]), X(st["next"])
        if st["action"] == "jump" and show_jumps:
            f.path(f"M{xa:.1f},{y} Q{(xa + xb) / 2:.1f},{y - arc_h(xb - xa):.1f} {xb:.1f},{y}", stroke="reuse", sw=2.2)
    for st in run:
        xa = X(st["sigma"])
        if st["action"] == "fresh":
            f.circle(xa, y, 7.5, fill="fresh", stroke="bg", sw=1.5)
        else:
            f.circle(xa, y, 5.2, fill="bg", stroke="reuse", sw=2.2)
    f.circle(X(0), y, 5, fill="ink")
    return X


# ---------------------------------------------------------------- teaser (paper theme)
W, H = 1600, 650
f = Fig(W, H, theme="paper", title="SoftCache teaser")
f.text(40, 48, "SoftCache: cache headroom decides how far a cached step jumps", size=22, weight=600)
f.text(40, 76, "Training-free acceleration of flow-matching diffusion transformers · reported 3.5×–6.9× on FLUX.1-dev, "
       "HunyuanVideo and Wan2.1", size=NOTE, color="muted")

x0, x1 = 40, 1000
GRID = S["base"][0] - S["base"][1]                         # base node spacing in σ
X = timeline(f, x0, x1, 186, S["hard"], "Hard caching (same rule, no jumps)",
             "each scheduled node either refreshes or reuses the cache", show_jumps=False)
YS = 330
timeline(f, x0, x1, YS, S["soft"], "SoftCache",
         "unspent staleness budget becomes a longer step, landing between nodes", show_jumps=True)
f.text(x0, YS + 30, "σ = 1 (noise)", size=NOTE, color="muted")
f.text(x1, YS + 30, "σ = 0 (image)", size=NOTE, color="muted", anchor="end")
f.badge_illustrative(x0, 418, "toy signal · real decision rule", size=NOTE)
f.para(x0, 458, "Synthetic staleness curve fed to softcache.method.decide(); pass and step counts here are "
       "not the paper's speedups.", 400, size=NOTE, color="muted")

# zoom inset: of the landings that are not refreshed (hollow ring), the one farthest from any scheduled node
act = {round(st["sigma"], 6): st["action"] for st in S["soft"]}
jumps = [st for st in S["soft"] if st["action"] == "jump" and st["next"] > 0 and act[round(st["next"], 6)] != "fresh"]
land = min(jumps, key=lambda st: abs(((1 - st["next"]) / GRID) % 1 - 0.5))
k = int((1 - land["next"]) / GRID)                         # land lies between base nodes k and k+1
sa, sb = S["base"][k], S["base"][k + 1]
lo, hi = sa + GRID, sb - GRID                              # window: one node either side
zx0, zx1 = X(land["next"]) - 220, X(land["next"]) + 150
zy = 470
Z = lambda s: zx0 + (lo - s) / (lo - hi) * (zx1 - zx0)     # noqa: E731
wx0, wx1 = X(lo) - 3, X(hi) + 3
f.rect(wx0, YS - 12, wx1 - wx0, 24, stroke="muted", sw=1.2, r=3)
f.rect(zx0 - 16, zy - 58, zx1 - zx0 + 32, 104, fill="bg", stroke="muted", sw=1.2, r=6)
f.line(wx0, YS + 12, zx0 - 16, zy - 58, color="muted", sw=1, dash="3 3")
f.line(wx1, YS + 12, zx1 + 16, zy - 58, color="muted", sw=1, dash="3 3")
f.line(zx0, zy, zx1, zy, color="rule", sw=2)
for s in (lo, sa, sb, hi):
    f.line(Z(s), zy - 10, Z(s), zy + 10, color="faint", sw=1.6)
f.text(Z(sa), zy + 30, f"node σ = {sa:.2f}", size=NOTE, color="muted", anchor="middle")
f.text(Z(sb), zy + 30, f"node σ = {sb:.2f}", size=NOTE, color="muted", anchor="middle")
f.path(f"M{zx0:.1f},{zy - 34:.1f} Q{(zx0 + Z(land['next'])) / 2 + 40:.1f},{zy - 44:.1f} "
       f"{Z(land['next']):.1f},{zy}", stroke="reuse", sw=2.6)
f.circle(Z(land["next"]), zy, 8, fill="bg", stroke="reuse", sw=2.8)
f.text(Z(land["next"]) + 12, zy - 18, f"off-grid: σ = {land['next']:.3f}", size=NOTE, weight=600, color="reuse",
       anchor="start", halo=True)

# legend: glyphs drawn exactly like the marks
ly = 548
f.circle(x0 + 7, ly - 5, 7.5, fill="fresh", stroke="bg", sw=1.5)
cx = x0 + 20 + f.text(x0 + 20, ly, "full forward pass", size=NOTE, color="muted")[2] + 24
f.circle(cx + 6, ly - 5, 5.2, fill="bg", stroke="reuse", sw=2.2)
f.line(cx + 18, ly - 5, cx + 36, ly - 5, color="reuse", sw=2.2)
cx += 44 + f.text(cx + 44, ly, "reused residual · jump arc", size=NOTE, color="muted")[2] + 24
f.circle(cx + 5, ly - 5, 5, fill="ink")
f.text(cx + 18, ly, "final sample at σ = 0", size=NOTE, color="muted")

f.line(x0, 572, x1, 572, color="rule")
f.text(x0, 604, "jump stride", size=NOTE, color="muted")
f.text(x0 + 110, 606, "$j = 1 + (j_{\\max}-1)\\,\\bigl(1 - s/\\tau\\bigr)$", size=17)
f.text(x0, 634, "s: staleness accumulated since the last refresh · τ: refresh budget", size=NOTE, color="muted")
f.text(x0 + 500, 604, "residual motion", size=NOTE, color="muted")
f.text(x0 + 630, 606, "$\\mathbf r = \\mathbf r_a + \\beta\\lambda\\,(\\mathbf r_a - \\mathbf r_{a-1})$", size=17)
f.text(x0 + 500, 636, "$\\mathbf r_a, \\mathbf r_{a-1}$: block residuals at the last two fresh anchors", size=NOTE,
       color="muted")

QUAL = HERE / "assets/qualitative.jpg"
TILE = {"ref": 6, "sea": 1044, "soft": 1736}         # column x-offsets in the paper figure; tiles are 340 px
ROW_Y = 858                                           # "A bird scaring a scarecrow." row
ix, tw, gp = 1072, 160, 8
f.text(ix, 150, "Same prompt and seed, FLUX.1-dev (paper figure)", size=SEC, weight=600)
f.text(ix, 172, "“A bird scaring a scarecrow.”", size=NOTE, color="muted")
for k, (key, lab, spd, role) in enumerate([("ref", "Reference", "1×", "muted"), ("sea", "SeaCache", "5.28× reported", "muted"),
                                           ("soft", "SoftCache", "5.44× reported", "intervene")]):
    x = ix + k * (tw + gp)
    f.image(QUAL, x, 196, tw, tw, crop=(TILE[key], ROW_Y, TILE[key] + 340, ROW_Y + 340),
            border="intervene" if key == "soft" else "panel_edge")
    f.text(x, 196 + tw + 22, lab, size=LAB, weight=600, color="intervene" if key == "soft" else "ink")
    f.text(x, 196 + tw + 42, spd, size=NOTE, color=role)
f.para(ix, 196 + tw + 78, "Pink ellipse (authors' annotation): a hard-caching artefact, an extra wing at a similar speed-up.",
       3 * tw + 2 * gp, size=NOTE, color="muted")
f.para(ix, 604, "source: arXiv 2610.22369 · github.com/ShimonMalnick/softcache (MIT)", 3 * tw + 2 * gp, size=NOTE,
       color="muted")
f.save(HERE / "softcache_teaser.svg")
f.render(HERE / "softcache_teaser.png", scale=2)
print("teaser:", f.check(display_width=1100) or "ok")

# ---------------------------------------------------------------- project-card thumbnail (dark, 1200x630)
# Shown at ~400 px wide (1/3 scale), so text is >= 28 px and the strip is a 3-arc pictogram, not data.
t = Fig(1200, 630, theme="dark", title="SoftCache thumbnail")
t.image(HERE / "assets/qualitative.jpg", 660, 0, 540, 630, crop=(1736, 858, 2076, 1198), radius=0, border=None)
t.text(56, 140, "SoftCache", size=72, weight=700)
t.text(56, 200, "Flow-matching DiTs:", size=34, weight=500, color="muted")
t.text(56, 244, "up to 6.9× faster (reported)", size=34, weight=500, color="muted")
gx, gs, y = 76, 60, 420                                     # pictogram: grid of 9 nodes, 3 off-grid jumps
t.line(gx - 20, y, gx + 8 * gs + 20, y, color="rule", sw=4)
for n in range(9):
    t.line(gx + n * gs, y - 14, gx + n * gs, y + 14, color="faint", sw=3)
stops = [gx, gx + 3.5 * gs, gx + 5.7 * gs, gx + 7.4 * gs]   # long stride, then shrinking ones; landings mid-gap
for xa, xb in zip(stops, stops[1:]):
    t.path(f"M{xa:.1f},{y} Q{(xa + xb) / 2:.1f},{y - 0.45 * (xb - xa) - 20:.1f} {xb:.1f},{y}", stroke="reuse", sw=6)
for xb in stops[1:]:
    t.circle(xb, y, 12, fill="bg", stroke="reuse", sw=5)
t.circle(stops[0], y, 16, fill="fresh", stroke="bg", sw=3)
t.text(56, 540, "cache headroom → longer,", size=32, weight=600)
t.text(56, 582, "off-grid steps", size=32, weight=600, color="reuse")
t.save(HERE / "softcache_thumb.svg")
t.render(HERE / "softcache_thumb.png", scale=1)
print("thumb:", t.check(display_width=400) or "ok")
from PIL import Image  # noqa: E402
Image.open(HERE / "softcache_thumb.png").resize((400, 210), Image.LANCZOS).save(HERE / "softcache_thumb_400.png")

"""Pilot A — HSA method figure (log#18 → log#21). Every value is read from the describe-atlas data files.

Regenerate:  ~/.cache/projecthub-visual/venv/bin/python make_figure.py   (writes hsa_method.{svg,png,pdf})
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "components"))
from vc import Fig, text_width  # noqa: E402

DA = Path.home() / "describe-atlas/data"
MAP = json.loads((DA / "hsa/maps/estrel-2025-hsa/v003.json").read_text())
ORTHO25 = DA / "agentic/data/scenes/estrel-2025.jpg"
EPIS = {e["episode_id"]: e for e in json.loads((DA / "hsa/game/episodes_private.json").read_text())["episodes"]}
PER = json.loads((DA / "hsa/game/results/per_episode.json").read_text())
HARV = json.loads((DA / "hsa/game/oneshot_runs/b3_test_harvest.json").read_text())

EP, YEAR = "test-NE-07", 2011
ep = EPIS[EP]
qid = ep["queries"][str(YEAR)]["query_id"]
QUERY = DA / "hsa/game" / ep["queries"][str(YEAR)]["path"]
truth = ep["centre_px"]
res = {r["method"]: r for r in PER if r["episode_id"] == EP and r["year"] == YEAR and r["split"] == "test"}
answer = json.loads(HARV[qid]["messages"][-1].strip().strip("`").removeprefix("json").strip())
top1 = answer["candidates"][0]
assert abs(res["b3"]["top1_x_px"] - top1["x_px"]) < 1 and abs(res["b3"]["top1_y_px"] - top1["y_px"]) < 1
ENT = {e["id"]: e for e in MAP["entities"]}
REL = {(r["a"], r["b"], r["type"]): r["value"] for r in MAP["relations"]}


def ring(e):
    g = e["geometry"]
    return g["coordinates"][0] if g["type"] == "Polygon" else g["coordinates"][0][0]


def year_hits(method, year):
    rows = [r for r in PER if r["method"] == method and r["split"] == "test" and r["year"] == year]
    return sum(bool(r["success_25m"]) for r in rows), len(rows)


# Layout: designed to be read at ~1100 px wide (chat column / Log report). Every text is >= 16 px on the
# 1600 px canvas, i.e. >= 11 px at display; small annotations use "muted", never "faint".
W, H = 1600, 918
f = Fig(W, H, theme="paper", title="Hierarchical Semantic Atlas: build once, localize by reading")
NOTE, LAB, HEAD, SEC = 16, 17, 21, 18
TOP, IMG_Y = 40, 100
HL = f.col("highlight")

# ---------------------------------------------------------------- (a) construction
ax = 32
f.panel_label(ax, TOP, "a", size=HEAD)
f.text(ax + 24, TOP, "Build the map once", size=HEAD, weight=600)
f.text(ax + 24, TOP + 26, "agents describe, code measures", size=NOTE, color="muted")
img = f.image(ORTHO25, ax, IMG_Y, 210, 210)
qx, qy, qs = img[0], img[1], img[2]
f.line(qx + qs / 2, qy, qx + qs / 2, qy + qs, color="#ffffff", sw=1.4, dash="5 4", opacity=0.95)
f.line(qx, qy + qs / 2, qx + qs, qy + qs / 2, color="#ffffff", sw=1.4, dash="5 4", opacity=0.95)
for i, q in enumerate(["NW", "NE", "SW", "SE"]):
    f.pill(qx + 7 + (i % 2) * qs / 2, qy + 7 + (i // 2) * qs / 2, q, role="ink", size=NOTE)
f.text(qx, qy + qs + 24, "2025 orthophoto, 0.2 m/px", size=NOTE, color="muted")
f.text(qx, qy + qs + 46, "410 × 410 m", size=NOTE, color="muted")

sx, sw_, bh, gap = ax + 226, 204, 52, 11
stages = [("Perception", "SAM + Grounding DINO", "input"), ("Stage A · 1 agent", "scene hierarchy", "transform"),
          ("Stage B · 4 agents", "one per quadrant", "transform"), ("Builder (code)", "measures relations", "output")]
prev = None
for i, (t, s_, role) in enumerate(stages):
    b = f.box(sx, qy + i * (bh + gap), sw_, bh, title=t, sub=s_, role=role, title_size=LAB, sub_size=NOTE)
    if prev:
        f.arrow(f.bottom(prev), f.top(b), sw=1.3)
    prev = b
f.text(sx, qy + 4 * (bh + gap) + 14, "Stages A, B: LLM agents", size=NOTE, color="muted")
f.text(sx, qy + 4 * (bh + gap) + 36, "(log#19)", size=NOTE, color="muted")

# ---------------------------------------------------------------- (b) the map
bx0 = 492
f.panel_label(bx0, TOP, "b", size=HEAD)
f.text(bx0 + 24, TOP, "The map: text + geometry", size=HEAD, weight=600)
st = MAP["stats"]
n_ent = sum(1 for e in MAP["entities"] if e["level"] not in ("scene", "tile"))
n_attr = sum(len(e["attributes"]) for e in MAP["entities"])
assert (n_ent, n_attr, len(MAP["relations"])) == (st["n_semantic_entities"], st["n_attributes"], st["n_relations"])
f.text(bx0 + 24, TOP + 26, f"v003: {n_ent} entities · {n_attr} attributes · {len(MAP['relations']):,} relations",
       size=NOTE, color="muted")
mi = f.image(ORTHO25, bx0, IMG_Y, 210, 210, opacity=0.5)
s = mi[2] / 2048.0
lvl_style = {"region": ("transform", 0.0, "3 2", 1.0), "family": ("memory", 0.0, None, 1.0),
             "instance": ("input", 0.16, None, 0.6), "landmark": ("intervene", 0.35, None, 0.8)}
for e in MAP["entities"]:
    if e["level"] not in lvl_style or not e["geometry"] or e["geometry"]["type"] not in ("Polygon", "MultiPolygon"):
        continue
    role, fo, dash, sw = lvl_style[e["level"]]
    f.poly([(mi[0] + x * s, mi[1] + y * s) for x, y in ring(e)], fill=role if fo else "none",
           fill_opacity=fo or None, stroke=role, sw=sw, dash=dash)
hp = [(mi[0] + x * s, mi[1] + y * s) for x, y in ring(ENT["E0105"])]
f.poly(hp, fill=HL, fill_opacity=0.95, stroke="ink", sw=1.8)
hx, hy = max(p[0] for p in hp), min(p[1] for p in hp)
f.text(hx + 4, hy - 4, "E0105", size=NOTE, weight=700, halo=True)
f.legend(bx0, mi[1] + mi[3] + 24, [("transform", "region"), ("memory", "family")],
         size=NOTE, gap=12)
f.legend(bx0, mi[1] + mi[3] + 48, [("input", "instance"), ("intervene", "landmark")], size=NOTE, gap=12)
f.rect(bx0, mi[1] + mi[3] + 62, 11, 11, fill=HL, stroke="ink", sw=1, r=2.5)
f.text(bx0 + 17, mi[1] + mi[3] + 72, "E0105, discussed at right", size=NOTE, color="muted")

tx = bx0 + 226
y = IMG_Y + 8
f.text(tx, y, "Hierarchy", size=SEC, weight=600)
chain = [("scene", "estrel-2025"), ("region", ENT["E0004"]["name"]), ("family", ENT["E0020"]["name"]),
         ("instance", "E0105 Brown hall")]
for i, (lvl, name) in enumerate(chain):
    yy = y + 27 + i * 24
    xx = tx + 4 + i * 9
    if i:
        f.path(f"M{xx - 5},{yy - 18} L{xx - 5},{yy - 5} L{xx},{yy - 5}", stroke="muted", sw=1)
    f.text(xx + 4, yy, lvl, size=NOTE, color="muted")
    if i == 3:
        f.rect(tx + 101, yy - 15, text_width(name, LAB, 600) + 6, 21,
               fill=HL, r=3)
    f.text(tx + 104, yy, name, size=LAB, weight=600 if i == 3 else 400)

y += 136
f.text(tx, y, "Atomic attributes of E0105", size=SEC, weight=600)
pick = [a for a in ENT["E0105"]["attributes"] if a["text"].startswith(("long axis", "three dark"))]
for i, a in enumerate(pick):
    yy = y + 27 + i * 48
    f.text(tx + 4, yy, f"“{a['text']}”", size=LAB)
    f.text(tx + 16, yy + 22, f"persistence $\\pi={a['persistence']:.2f}$ · recognizability $\\rho={a['recognizability']:.2f}$",
           size=NOTE, color="muted")

y += 140
f.text(tx, y, "Computed relations", size=SEC, weight=600)
pa = REL[("E0105", "E0106", "parallel")]["angle_diff_deg"]
sb = REL[("E0105", "E0106", "shares_boundary")]["length_m"]
adj = REL[("E0105", "E0108", "adjacent")]["distance_m"]
f.text(tx + 4, y + 27, f"E0105 parallel E0106: $\\Delta\\theta={pa:.0f}^\\circ$, wall {sb:.1f} m", size=LAB)
f.text(tx + 4, y + 53, f"E0105 adjacent E0108: $d={adj:.2f}$ m", size=LAB)
f.text(tx + 4, y + 77, "from polygons, never typed by an agent", size=NOTE, color="muted")

# ---------------------------------------------------------------- (c) localization
cx0 = 1100
f.panel_label(cx0, TOP, "c", size=HEAD)
f.text(cx0 + 24, TOP, "Localize by reading the map", size=HEAD, weight=600)
f.text(cx0 + 24, TOP + 26, f"held-out {EP}, {YEAR} photo (map is from 2025)", size=NOTE, color="muted")
b3_11 = year_hits("b3", YEAR)
f.pill(cx0 + 24, TOP + 38, f"example success · B3 misses {b3_11[1] - b3_11[0]}/{b3_11[1]} on {YEAR} (log#21)",
       role="intervene", size=NOTE, filled=False)
QY = IMG_Y + 18
q = f.image(QUERY, cx0, QY, 128, 128)
f.text(cx0, q[1] + q[3] + 22, f"query, {YEAR}", size=NOTE, color="muted")
rd = f.box(cx0 + 142, QY + 10, 126, 108, title="B3 reader", sub="LLM reads the whole map as text",
           role="intervene", title_size=LAB, sub_size=NOTE)
f.arrow(f.right(q), f.left(rd), sw=1.4)

zx0, zy0, zs = 1270, 500, 480  # scene-px window of the zoom
Z = f.image(ORTHO25, cx0 + 288, QY, 180, 180, crop=(zx0, zy0, zx0 + zs, zy0 + zs))
k = Z[2] / zs


def P(x, y):
    return Z[0] + (x - zx0) * k, Z[1] + (y - zy0) * k


f.arrow(f.right(rd), (Z[0] - 2, rd[1] + rd[3] / 2), sw=1.4)
for eid, n in (("E0105", 1), ("E0106", 2), ("E0108", 3), ("E0107", 4)):
    pts = [P(x, y) for x, y in ring(ENT[eid])]
    if eid == "E0105":
        f.poly(pts, fill=HL, fill_opacity=0.55, stroke="input", sw=1.6)
    else:
        f.poly(pts, fill="input", fill_opacity=0.25, stroke="input", sw=1.3)
    xs, ys = zip(*pts)
    f.callout_num(sum(xs) / len(xs), sum(ys) / len(ys), n, role="input", r=14)
tX, tY = P(*truth)
pX, pY = P(top1["x_px"], top1["y_px"])
f.circle(tX, tY, 25 / 0.2 * k, stroke="truth", sw=1.8, dash="4 3")
f.circle(tX, tY, 5, fill="truth", stroke="#ffffff", sw=1.5)
f.path(f"M{pX - 6},{pY - 6} L{pX + 6},{pY + 6} M{pX - 6},{pY + 6} L{pX + 6},{pY - 6}", stroke="#ffffff", sw=5)
f.path(f"M{pX - 6},{pY - 6} L{pX + 6},{pY + 6} M{pX - 6},{pY + 6} L{pX + 6},{pY - 6}", stroke="predict", sw=2.8)
f.legend(cx0, Z[1] + Z[3] + 24, [("truth", "truth ± 25 m"), ("predict", "B3 top-1"), ("input", "cited by B3 ①–④")],
         size=NOTE, gap=14, swatch="circle")

ey = Z[1] + Z[3] + 62
f.text(cx0, ey, "The reader's own reasoning (excerpt)", size=SEC, weight=600)
quote = ("“…parallel brown ridged halls … match the twin brown halls E0105/E0106, which run at about 131°. "
         "The parked cars along their north-east side match … E0108. A pale annex … (E0107)”")
h_ = f.para(cx0 + 12, ey + 27, quote, 456, size=NOTE, color="ink", lh=1.36)
f.rect(cx0, ey + 11, 3, h_ + 2, fill="intervene", r=1.5)

ty2 = ey + h_ + 46
f.text(cx0, ty2, "This query: top-1 error", size=SEC, weight=600)
rows = [("B3 · HSA reader", res["b3"]), ("M1 · iterative", res["m1"]), ("B0 · DINOv2", res["b0_dino"]),
        ("B1 · flat text", res["b1"])]
mx = max(r["err_m"] for _, r in rows)
BX, BL = cx0 + 132, 250
g25 = BX + BL * 25 / mx
f.rect(BX, ty2 + 12, g25 - BX, 4 * 25 + 4, fill=f.soft("truth", 0.22), r=2)
f.line(g25, ty2 + 10, g25, ty2 + 4 * 25 + 18, color="truth", sw=1.6, dash="4 3")
for i, (lab, r) in enumerate(rows):
    yy = ty2 + 32 + i * 25
    f.text(cx0 + 4, yy, lab, size=NOTE)
    L = max(3, BL * r["err_m"] / mx)
    role = "truth" if r["success_25m"] else "error"
    f.rect(BX, yy - 12, L, 14, fill=f.soft(role, 0.75), r=2)
    f.text(max(BX + L, g25) + 6, yy, f"{r['err_m']:.1f} m", size=NOTE, color=role, weight=600)
f.text(g25 + 4, ty2 + 4 * 25 + 36, "← green zone: ≤ 25 m = success", size=NOTE, color="muted")

# ---------------------------------------------------------------- bottom band: test-set result, per year
band_y = 712
f.line(32, band_y - 34, W - 32, band_y - 34, color="rule")
f.text(32, band_y, "Held-out test: success@25 m", size=SEC, weight=600)
f.text(32, band_y + 25, "n = 16 places per year; exploratory", size=NOTE, color="muted")
f.text(32, band_y + 52, "$\\lVert\\hat{\\mathbf c}-\\mathbf c\\rVert_2 \\cdot 0.2\\,\\mathrm{m/px} \\le 25\\,\\mathrm m$",
       size=LAB, color="muted")
f.text(32, band_y + 84, "Paired 95 % bootstrap, both years (n = 32, log#21):", size=NOTE, color="muted")
cis = ["B3 − B1:  +0.34  [+0.19, +0.50]", "M1 − B3:  +0.06  [0.00, +0.16]", "B0 − B3:  −0.06  [−0.22, +0.09]"]
for i, c in enumerate(cis):
    f.text(44, band_y + 108 + i * 22, c, size=NOTE, color="ink")
f.text(32, band_y + 182, "bars recomputed from per_episode.json", size=NOTE, color="muted")

methods = [("B1 · flat text map", "b1", "muted"),
           ("B2 · class raster (HSA v003)", "b2_semantic__estrel-2025-hsa-v003", "faint"),
           ("B0 · DINOv2 retrieval", "b0_dino", "transform"),
           ("B3 · HSA reader, one shot", "b3", "intervene"), ("M1 · iterative, 11.4× tokens", "m1", "memory")]
bx1 = 492
cols = [(2025, "2025 photos (same year as map)", bx1 + 262), (2011, "2011 photos (14 years older)", bx1 + 262 + 412)]
BW = 300
for yr, head, x0 in cols:
    f.text(x0, band_y, head, size=NOTE, weight=600)
    for t in (0, 8, 16):
        f.text(x0 + BW * t / 16, band_y + 172, str(t), size=NOTE, color="muted", anchor="middle")
for i, (lab, key, role) in enumerate(methods):
    yy = band_y + 30 + i * 27
    f.text(bx1, yy + 5, lab, size=NOTE, weight=600 if key == "b3" else 400)
    for yr, _, x0 in cols:
        hits, n = year_hits(key, yr)
        f.rect(x0, yy - 8, BW, 16, fill="panel", r=3)
        f.rect(x0, yy - 8, max(2, BW * hits / n), 16, fill=f.col(role) if key == "b3" else f.soft(role, 0.75), r=3)
        f.text(x0 + BW + 10, yy + 5, f"{hits}/{n}", size=NOTE, weight=600 if key == "b3" else 400)

f.save(HERE / "hsa_method.svg")
f.render(HERE / "hsa_method.png", scale=2, pdf=HERE / "hsa_method.pdf")
print("issues:", f.check(display_width=1100, min_px=11) or "none")

"""Overlay sheets: the Hierarchical Semantic Atlas (HSA) of estrel-2025 as separations on a light box.

COMPOSITION PLAN
  Claim    : the HSA map is a stack of semantic layers over one shared geometry (Project Hub log#18-log#21).
  Focal    : the registered stack on the light box (left); the top film's accent outline, the angular landmark
             building with its parts, shows the hierarchy inside a single entity.
  Reading  : light box -> base linework -> buildings -> transport -> water -> vegetation -> hierarchy film;
             the legend card (right) lists each sheet with its real entity count and the checked totals.
  Accent   : intervene orange-red, ONLY on the hierarchy film (and its legend row / mini-tree).

Regenerate (one command, ~30 s on CPU):
  TMPDIR=~/.cache/projecthub-visual/tmp ~/.cache/projecthub-visual/venv/bin/python make_hsa_overlay_sheets.py
Writes hsa_overlay_sheets.png (+ @1100/@400 previews), hsa_overlay_sheets.gif/.mp4 (sheets laid down one by one).

Data: ~/describe-atlas/data/hsa/maps/estrel-2025-hsa/v003.json -- entity polygons in scene pixel coordinates
(2048 x 2048 px at 0.2 m/px, north up), coarse_class, level, links (parent -> child: contains / part_of /
member_of) and the map's own `stats` block. Every polygon is the real map geometry, uniformly scaled; every number
on the picture is computed here and the class totals are asserted against `stats`.
Seeds: Overlay(seed=18); sheet texture seeds 101..106. Engine: backends/illustration/lib/overlay.py (unmodified).
"""
import json
import shutil
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, "/home/nadavo/project-hub/skills/visual-communication/components")
import vc_illustrate as vi  # noqa: E402  (puts the engines on sys.path)
from overlay import Overlay  # noqa: E402

T0 = time.time()
HERE = Path(__file__).resolve().parent
SLUG = "hsa_overlay_sheets"
MAP_PATH = Path.home() / "describe-atlas/data/hsa/maps/estrel-2025-hsa/v003.json"
MAP = json.loads(MAP_PATH.read_text())
ENT = {e["id"]: e for e in MAP["entities"]}
ST = MAP["stats"]
SCENE = MAP["scene"]
PAL = vi.palette("overlay")
INK = PAL["sheets"]

# ===================================================================== data -> layers (all computed)
SEM = [e for e in MAP["entities"] if e["level"] not in ("scene", "tile") and not e["fallback"]]
assert len(SEM) == ST["n_semantic_entities"], (len(SEM), ST["n_semantic_entities"])
by_class = Counter(e["coarse_class"] for e in SEM)
assert dict(by_class) == ST["by_coarse_class"], "class counts disagree with map stats"
n_tiles = sum(e["level"] == "tile" for e in MAP["entities"])
assert len(SEM) + n_tiles == ST["n_entities"]

LAYERS = [  # (key, sheet name, coarse classes, ink)
    ("built", "Buildings & roofs", ("building", "roof_structure"), INK["memory"]),
    ("transport", "Roads, rail & paved", ("road", "rail", "bridge", "paved_open"), INK["reuse"]),
    ("water", "Water", ("water",), INK["input"]),
    ("green", "Vegetation", ("vegetation",), INK["output"]),
]
BASE_ONLY = sorted(c for c in by_class if not any(c in L[2] for L in LAYERS))


def plural(cnt):
    return " + ".join(f"{n} {k}{'s' if n > 1 else ''}" for k, n in sorted(cnt.items(), key=lambda kv: kv[0] != "part"))


def has_geom(e):
    return e.get("geometry") is not None


def layer_stats(classes):
    es = [e for e in SEM if e["coarse_class"] in classes]
    return dict(n=len(es), drawn=sum(map(has_geom, es)), groups=sum(not has_geom(e) for e in es),
                parts=" + ".join(f"{c.replace('_', ' ')} {by_class[c]}" for c in classes))


# hierarchy shown on the film: links are stored parent -> child for every type
CHILD = defaultdict(list)
for l in MAP["links"]:
    CHILD[l["src"]].append((l["type"], l["dst"]))
ROOT, FOCUS = "E0008", "E0037"            # Central construction site (region) > Angular landmark building (instance)
assert ("contains", FOCUS) in CHILD[ROOT]
tiers, seen, frontier = [], {FOCUS}, [FOCUS]
while frontier:
    nxt = []
    for p in frontier:
        for t, c in CHILD[p]:
            if c not in seen and t == "part_of":
                seen.add(c); nxt.append(c)
    if nxt: tiers.append(nxt)
    frontier = nxt
DESC = [c for t in tiers for c in t]
tier_levels = [Counter(ENT[c]["level"] for c in t) for t in tiers]

# ===================================================================== layout (canvas px)
W, H = 1920, 1080
FX0, FY0, FS = 128, 168, 846                         # map frame: 2048 scene px -> 846 canvas px
SC = FS / SCENE["width"]
FX1, FY1 = FX0 + FS, FY0 + FS
BX0, BY0, BX1, BY1 = 82, 110, 1020, 1050             # base sheet
PEG_Y = 128
PEGS = [("round", 371, PEG_Y, 8), ("slot", 551, PEG_Y, 60, 14), ("round", 731, PEG_Y, 8)]
CROSS = dict(L1=(105, 380), L2=(105, 800), R1=(997, 380), R2=(997, 800), B1=(520, 1030), B2=(860, 1030))
LX0, LY0, LX1, LY1 = 1072, 74, 1852, 990            # legend card


def P(xy):
    return (FX0 + (xy[0] + 0.5) * SC, FY0 + (xy[1] + 0.5) * SC)


def rings(e):
    g = e["geometry"]
    polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
    return [[np.array([P(p) for p in r], np.float32) for r in poly] for poly in polys]


o = Overlay(W, H, seed=18, keep_stages=True)
o.desk()
o.lightbox(34, 24, 1886, 1056)
o.peg_bar(331, 771, 70, 116, PEGS)
# research preset: much weaker vignette and grain than upstream (0.07*2.2 r^2 vignette, 1 % grain)
Yg, Xg = np.mgrid[0:H, 0:W].astype(np.float32)
o._post = (1 - 0.025 * np.hypot((Xg - W / 2) / W, (Yg - H / 2) / H) ** 2 * 2.2).astype(np.float32)
del Yg, Xg
FRAME = o.rrect(FX0, FY0, FX1, FY1)


def mask(e):
    """filled polygon mask with holes (even-odd per polygon), clipped to the frame"""
    m = np.zeros((H, W), np.float32)
    for poly in rings(e):
        pm = o.poly(poly[0])
        for hole in poly[1:]:
            pm = np.clip(pm - o.poly(hole), 0, 1)
        np.maximum(m, pm, out=m)
    return m * FRAME


def outline_paths(es):
    return [r for e in es if has_geom(e) and e["geometry"]["type"] != "Point" for poly in rings(e) for r in poly]


def points(es):
    return [P(e["geometry"]["coordinates"]) for e in es if has_geom(e) and e["geometry"]["type"] == "Point"]


def research_sheet(*a, frost=0.010, **k):
    """research preset for colour sheets: drafting film, no fibres, almost no formation or frost"""
    s = o.sheet(*a, **k)
    s.P.update(frost=frost, formation=0.003, fibres=0.0, tint=(0.990, 0.990, 0.986))
    return s


def hang(s):
    s.punch(371, PEG_Y, 10.5); s.punch_slot(551, PEG_Y, 70, 20); s.punch(731, PEG_Y, 10.5)


# ===================================================================== base: black linework + grey tones
base = o.sheet(BX0, BY0, BX1 - BX0, BY1 - BY0, "base", ink=INK["base"], seed=101, fibre=0.0)
base.P.update(formation=0.004)
hang(base)
inst = [e for e in SEM if has_geom(e) and e["level"] in ("instance", "part", "landmark")
        and e["geometry"]["type"] != "Point"]
tone = np.zeros((H, W), np.float32)
for e in inst:
    np.maximum(tone, mask(e) * (0.10 if e["level"] == "instance" else 0.16), out=tone)
base.fill(tone)
regions = [e for e in SEM if e["level"] == "region"]
base.lines(outline_paths([e for e in SEM if e["level"] != "region"]), 1.05, 0.9, closed=True)
base.lines(outline_paths(regions), 1.5, 0.75, closed=True, dash=(7, 5))
base.dots(points(SEM), 2.6, 0.9)
base.line([(FX0, FY0), (FX1, FY0), (FX1, FY1), (FX0, FY1)], 2.0, 1.0, closed=True, cap=False)
n_drawn = sum(map(has_geom, SEM))
base.text(f"ESTREL-2025  ·  HSA v{MAP['version']:03d}  ·  BASE", FX0, 150, 15, "map_bold", 0.9, anchor="lm", spacing=2.4)
base.text(f"{SCENE['gsd_m']} m/px  ·  north up", FX1, 150, 15, "map_bold", 0.9, anchor="rm", spacing=2.4)
for c in CROSS.values():
    base.cross(*c, size=15, r=8.5)
SB_Y, px100 = 1031, 100 / SCENE["gsd_m"] * SC            # scale bar: 100 m in the bottom margin
for k in range(4):
    base.fill(o.rrect(FX0 + k * px100 / 4, SB_Y - 4, FX0 + (k + 1) * px100 / 4, SB_Y + 4), 1.0 if k % 2 == 0 else 0.0)
base.line([(FX0, SB_Y - 4), (FX0 + px100, SB_Y - 4), (FX0 + px100, SB_Y + 4), (FX0, SB_Y + 4)], 1.0, 1.0, closed=True, cap=False)
base.text("100 m", FX0 + px100 + 10, SB_Y, 15, "map_bold", 0.9, anchor="lm")

# ===================================================================== the four semantic sheets
SHEETS = []
offs = [(-6, 4, 8, 0), (4, -2, -2, 6), (-2, 6, 6, -4), (6, 0, -6, 4)]          # each sheet cut a little differently
lifts = [(10, -24, 0.8), (-30, -20, -1.2), (26, -28, 1.0), (-18, -26, -0.8)]
for i, (key, name, classes, ink) in enumerate(LAYERS):
    a, b, c, d = offs[i]
    s = research_sheet(BX0 + a, BY0 + b, BX1 - BX0 - a + c, BY1 - BY0 - b + d, "drafting", ink=ink, seed=102 + i)
    hang(s)
    es = [e for e in SEM if e["coarse_class"] in classes and has_geom(e)]
    area = [e for e in es if e["geometry"]["type"] != "Point" and e["level"] != "region"]
    m = np.zeros((H, W), np.float32)
    for e in area:
        np.maximum(m, mask(e), out=m)
    s.fill(m, 0.34)
    s.lines(outline_paths(area), 1.6, 1.0, closed=True)
    s.lines(outline_paths([e for e in es if e["level"] == "region"]), 2.0, 0.9, closed=True, dash=(9, 6))
    if points(es):
        s.dots(points(es), 4.0, 1.0)
    for cc in CROSS.values():
        s.cross(*cc, size=15, r=8.5)
    SHEETS.append((key, name, classes, ink, s))

# ===================================================================== hierarchy film (the one accent)
ACC = PAL["intervene"]
film = research_sheet(BX0 + 2, BY0 + 2, BX1 - BX0 - 4, BY1 - BY0 - 4, "film", ink=ACC, seed=106, frost=0.0)
hang(film)
root, focus = ENT[ROOT], ENT[FOCUS]
film.lines(outline_paths([root]), 2.6, 1.0, closed=True, dash=(11, 7))
film.fill(mask(focus), 0.12)
film.lines(outline_paths([focus]), 3.4, 1.0, closed=True)
film.lines(outline_paths([ENT[c] for c in DESC]), 1.5, 1.0, closed=True)
for p in points([ENT[c] for c in DESC]):
    film.circle(*p, 6.0, width=2.2)
for cc in CROSS.values():
    film.cross(*cc, size=15, r=8.5)

# ===================================================================== legend card (clear film, printed in black + swatches)
card = o.sheet(LX0, LY0, LX1 - LX0, LY1 - LY0, "film", ink=INK["base"], seed=107)
x, xr = LX0 + 44, LX1 - 44
card.text("DESCRIBE ANYTHING ATLAS  ·  log#18–21", x, 120, 17, "map_bold", 0.75, anchor="lm", spacing=2.6)
N_SHEETS = 2 + len(LAYERS)                              # base + colour sheets + hierarchy film (= legend rows)
card.text(f"One geometry, {['four', 'five', 'six', 'seven'][N_SHEETS - 4]} sheets", x - 3, 174, 46, "title", 1.0, anchor="lm")
card.text(f"HSA v{MAP['version']:03d} of estrel-2025: {len(SEM)} semantic entities,", x, 230, 22, "map_italic", 0.85, anchor="lm")
card.text(f"one shared geometry ({SCENE['width'] * SCENE['gsd_m']:.0f} × {SCENE['height'] * SCENE['gsd_m']:.0f} m)",
          x, 260, 22, "map_italic", 0.85, anchor="lm")
card.line([(x, 290), (xr, 290)], 2.0, 1.0, cap=False)
card.text("SHEET", x, 314, 15, "map_bold", 0.7, anchor="lm", spacing=2)
card.text("ENTITIES", xr, 314, 15, "map_bold", 0.7, anchor="rm", spacing=2)
rows = [(INK["base"], 0.85, "Base", f"all outlines · {n_drawn} drawn", len(SEM))]
for key, name, classes, ink, _ in SHEETS:
    st = layer_stats(classes)
    rows.append((ink, 0.85, name, f"{st['parts']} · {st['drawn']} drawn", st["n"]))
lv = Counter(ENT[c]["level"] for c in DESC)
rows.append((ACC, 0.85, "Hierarchy film", f"1 region › 1 building › {plural(lv)}", 2 + len(DESC)))
assert len(rows) == N_SHEETS
y = 344
for ink, cv, a, b, n in rows:
    card.fill(o.rrect(x, y - 15, x + 30, y + 15, 3), cv, ink=ink)
    card.text(a, x + 46, y - 9, 23, "map_bold", 1.0, anchor="lm")
    card.text(b, x + 46, y + 15, 17, "map", 0.8, anchor="lm")
    card.text(str(n), xr, y, 28, "map_bold", 1.0, anchor="rm")
    card.line([(x, y + 32), (xr, y + 32)], 1.0, 0.25, cap=False)
    y += 58
y += 6
sum_layers = sum(layer_stats(L[2])["n"] for L in LAYERS)
base_only = " + ".join(f"{c.replace('_', ' ')} {by_class[c]}" for c in BASE_ONLY)
card.text(f"base only: {base_only}", x, y, 18, "map", 0.85, anchor="lm")
card.text(f"{sum_layers} on colour sheets + {len(SEM) - sum_layers} base only = {len(SEM)} = stats  ✓",
          x, y + 30, 18, "map_bold", 0.95, anchor="lm")
card.text(f"+ {n_tiles} fallback tiles = {ST['n_entities']} = stats.n_entities  ✓", x, y + 58, 18, "map", 0.85, anchor="lm")
# mini-tree of the film's hierarchy
y += 96
card.text("HIERARCHY ON THE FILM", x, y, 15, "map_bold", 0.7, anchor="lm", spacing=2)
tree = [(root["level"], root["name"], 1), (focus["level"], focus["name"], 1)]
for t in tier_levels:
    tree.append((plural(t), None, 0))
y += 34
for k, (lvl, nm, cnt) in enumerate(tree):
    xi = x + 8 + k * 26
    if k:
        card.line([(xi - 20, y - 15), (xi - 20, y), (xi - 7, y)], 1.4, 0.9, ink=ACC, cap=False)
    label = nm or lvl
    card.text(label, xi, y, 20, "map", 1.0, anchor="lm")
    card.text(lvl if nm else "", xr, y, 16, "map_italic", 0.7, anchor="rm")
    y += 29

# ===================================================================== on the light box, sheet by sheet
o.lamp(1.0)
o.stage("lamp_on")
o.place(base); o.stage("base")
o.place(card); o.stage("legend")
for (key, name, classes, ink, s), (dx, dy, rot) in zip(SHEETS, lifts):
    o.place(s, lift=1.0, dx=dx, dy=dy, rot=rot); o.stage(f"{key}_lifted")
    o.place(s); o.stage(f"{key}_down")
o.place(film, lift=1.0, dx=-14, dy=-28, rot=1.2); o.stage("film_lifted")
o.place(film)
STAGES = Path.home() / ".cache/projecthub-visual/tmp/illu/overlay/stages"   # scratch, not the deliverable
shutil.rmtree(STAGES, ignore_errors=True)
out = HERE / f"{SLUG}.png"
o.save(str(out), stages_dir=str(STAGES))
vi.badge(out, f"real map geometry (v{MAP['version']:03d}) · stylised print", corner="br")
vi.previews(out)
vi.stages_gif(STAGES, HERE / f"{SLUG}.gif", width=960, hold_ms=1000, final_hold_ms=3200)
for f in HERE.iterdir():
    f.chmod(0o644)
HERE.chmod(0o755)
print(f"sheets: {[(L[1], layer_stats(L[2])) for L in LAYERS]}")
print(f"hierarchy tiers: {tier_levels}  desc={DESC}")
print(f"done in {time.time() - T0:.1f}s")

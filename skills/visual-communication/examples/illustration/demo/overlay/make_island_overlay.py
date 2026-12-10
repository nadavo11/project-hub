"""Overlay sheets demo: ISLAND OF LAYERS -- a fictional mountain-lake hiking map as stacked acetate separations.

COMPOSITION PLAN
  Focal    : the island in the middle of a stack of slightly staggered sheets, glowing on a saffron->terracotta
             light table (full bleed, no white panel: the lamp emission itself is the coloured ground).
  Sheets   : base (sepia contours + coastline + peaks) -> water (teal sea, water-lining, lake, river) ->
             forest (green tint + tree stipple) -> trails (crimson dashed paths, huts) -> clear title film
             (indigo title + compass rose), the film resting a little askew so the stack reads as acetate.
  Reading  : title top-left in the sea, compass bottom-right; a separation strip along the bottom margin names
             each sheet in its own ink. Inks multiply over the coloured light, like real separations.

Regenerate: TMPDIR=~/.cache/projecthub-visual/tmp ~/.cache/projecthub-visual/venv/bin/python make_island_overlay.py
Fictional geography; seed 7 everywhere (byte-identical reruns). Engine: backends/illustration/lib/overlay.py,
unmodified -- the coloured ground is a subclass (`AmberTable`) overriding the light box emission.
"""
import shutil
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, "/home/nadavo/project-hub/skills/visual-communication/components")
import vc_illustrate as vi  # noqa: E402  (puts the engines on sys.path)
from core import blur, noise2d, spline  # noqa: E402
from overlay import Overlay, _level, hexc  # noqa: E402

T0 = time.time()
HERE = Path(__file__).resolve().parent
SLUG = "island_overlay"
W, H = 1600, 1000
SEED = 7

INK = dict(base="#5c2f17", water="#127a90", forest="#2e7d3b", trail="#b0142c", film="#241a3a")


class AmberTable(Overlay):
    """The whole canvas is the lit panel: a warm saffron glow falling off to burnt terracotta at the edges."""

    def lightbox(self, *a, **k):
        self.box = (0, 0, self.W, self.H)
        self.panel = np.ones((self.H, self.W), np.float32)
        self._E = {}

    def _emission(self):
        key = round(self.level, 3)
        if key in self._E: return self._E[key]
        Y, X = np.mgrid[0:self.H, 0:self.W].astype(np.float32)
        r = np.hypot((X - 0.46 * self.W) / (0.62 * self.W), (Y - 0.46 * self.H) / (0.66 * self.H))
        stops = [(0.0, "#f2c46e"), (0.45, "#e9ad57"), (0.80, "#d4843f"), (1.05, "#b35a30"), (1.5, "#8a3a22")]
        E = np.stack([np.interp(r, [p for p, _ in stops], [hexc(c)[k] for _, c in stops]) for k in range(3)], -1)
        E *= (1 + 0.03 * (noise2d(self.H, self.W, 180, 3, self.seed + 3) - 0.5))[..., None]
        E = E * (0.55 + 0.45 * self.level)
        self._E[key] = E.astype(np.float32)
        return self._E[key]


o = AmberTable(W, H, seed=SEED, keep_stages=True)
o.lightbox()
Yg, Xg = np.mgrid[0:H, 0:W].astype(np.float32)
o._post = ((1 - 0.05 * np.hypot((Xg - W / 2) / W, (Yg - H / 2) / H) ** 2 * 2.2)
           * (1 + 0.012 * (noise2d(H, W, 1.0, 1, 99) - 0.5))).astype(np.float32)

# ===================================================================== geography (all fictional, seeded)
MX0, MY0, MX1, MY1 = 130, 92, 1470, 860           # map neatline
CX, CY = 800, 482
warp_x = (noise2d(H, W, 260, 3, 11) - 0.5) * 150
warp_y = (noise2d(H, W, 260, 3, 12) - 0.5) * 150
u, v = (Xg + warp_x - CX) / 470, (Yg + warp_y - CY) / 300
d = np.hypot(u, v)
hgt = 0.78 * (1 - d ** 1.6)
hgt += 0.55 * np.exp(-(((Xg - 900) / 120) ** 2 + ((Yg - 380) / 105) ** 2))      # Vellum Peak
hgt += 0.32 * np.exp(-(((Xg - 610) / 110) ** 2 + ((Yg - 560) / 95) ** 2))       # Gauze Hill
hgt += 0.22 * (noise2d(H, W, 120, 4, 13) - 0.5)
hgt = blur(hgt, 3.0)
LAKE_C = (735, 375)
lake_poly = np.array([(LAKE_C[0] + 64 * np.cos(t) * (1 + 0.16 * np.sin(3 * t + 1)),
                       LAKE_C[1] + 36 * np.sin(t) * (1 + 0.12 * np.cos(2 * t))) for t in np.linspace(0, 2 * np.pi, 40, endpoint=False)])
lake = o.poly(lake_poly, smooth=True)
lake_lvl = float(hgt[int(LAKE_C[1]), int(LAKE_C[0])])
basin = np.clip(blur(lake, 22) * 1.6, 0, 1)
hgt = hgt * (1 - basin) + np.minimum(hgt, lake_lvl) * basin
land = np.clip(0.5 + hgt / (np.hypot(*np.gradient(hgt)) + 1e-5), 0, 1)        # anti-aliased island mask
frame = o.rrect(MX0, MY0, MX1, MY1)

# river: steepest descent from the lake's south-west outlet to the sea, then smoothed
gy, gx = np.gradient(blur(hgt, 6))
p = np.array([LAKE_C[0] - 40, LAKE_C[1] + 30], np.float64)
river = [tuple(p)]
for _ in range(900):
    iy, ix = int(p[1]), int(p[0])
    g = np.array([gx[iy, ix], gy[iy, ix]]); g = -g / (np.linalg.norm(g) + 1e-9)
    p = p + 3 * (0.75 * g + 0.25 * np.array([-0.55, 0.85]))
    river.append(tuple(p))
    if hgt[int(p[1]), int(p[0])] < -0.02: break
river = spline(np.array(river[::6] + [river[-1]]), 8)

peaks = []
for x, y, n in [(900, 378, "VELLUM PEAK"), (612, 560, "Gauze Hill")]:
    k = int(np.argmax(hgt[y - 40:y + 40, x - 40:x + 40]))
    peaks.append((x - 40 + k % 80, y - 40 + k // 80, n))


# ===================================================================== sheets
def colour_sheet(x, y, w, h, ink, seed, kind="drafting", frost=0.008):
    s = o.sheet(x, y, w, h, kind, ink=ink, seed=seed)
    s.P.update(frost=frost, formation=0.003, fibres=0.0, tint=(0.992, 0.990, 0.984))
    return s


CROSS = [(100, 120), (1500, 120), (100, 830), (1500, 830)]
SX0, SY0, SX1, SY1 = 62, 40, 1538, 960            # nominal sheet; each one is cut a little differently
cuts = [(0, 0, 0, 0), (-10, 8, 12, -6), (8, -9, -6, 10), (-6, 12, 10, 6), (14, -4, -12, -10)]


def rect(i):
    a, b, c, dd = cuts[i]
    return SX0 + a, SY0 + b, SX1 - SX0 - a + c, SY1 - SY0 - b + dd


STRIP_Y = 912                                       # separation strip in the bottom margin


def strip_label(s, i, name, ink):
    x = 260 + i * 250
    s.fill(o.rrect(x, STRIP_Y - 13, x + 26, STRIP_Y + 13, 3), 0.85, ink=ink)
    s.text(name, x + 38, STRIP_Y, 19, "map_bold", 0.95, ink=ink, anchor="lm", spacing=3)


# --- base: contours, coastline, peaks, neatline
base = colour_sheet(*rect(0), INK["base"], 101, kind="base", frost=0.0)
cont = np.zeros((H, W), np.float32)
for k, lvl in enumerate(np.arange(0.07, 1.4, 0.07)):
    major = (k + 1) % 4 == 0
    np.maximum(cont, _level(hgt, lvl, 1.9 if major else 1.0) * (1.0 if major else 0.72), out=cont)
cont *= 1 - o.offset(lake, 2)
base.fill(cont * frame)
base.fill(o.edge(land, 2.6) * frame, 1.0)
base.fill(land * frame * (1 - lake), 0.07)
for x, y, n in peaks:
    base.fill([(x, y - 9), (x + 9, y + 7), (x - 9, y + 7)], 1.0)
    big = n.isupper()
    base.text(n, x, y - 26, 19 if big else 17, "map_bold" if big else "map_italic", 0.95, anchor="mm",
              spacing=3 if big else 0, halo=4)
base.line([(MX0, MY0), (MX1, MY0), (MX1, MY1), (MX0, MY1)], 2.2, 1.0, closed=True, cap=False)
base.line([(MX0 - 7, MY0 - 7), (MX1 + 7, MY0 - 7), (MX1 + 7, MY1 + 7), (MX0 - 7, MY1 + 7)], 0.9, 0.8, closed=True, cap=False)
strip_label(base, 0, "CONTOURS", INK["base"])

# --- water: sea tint, water-lining, lake, river
water = colour_sheet(*rect(1), INK["water"], 102)
water.fill((1 - land) * frame, 0.30)
for dd, wdt, cv in [(7, 1.4, 0.9), (15, 1.2, 0.75), (25, 1.1, 0.6), (38, 1.0, 0.45), (55, 0.9, 0.3)]:
    water.fill(o.contour(land, dd, wdt) * frame, cv)
water.fill(lake, 0.62)
water.fill(o.edge(lake, 1.8), 1.0)
water.fill(o.contour(lake, -6, 1.0), 0.6)
n = len(river)
for i in range(0, n - 1, 3):
    water.line(river[i:i + 4], 1.6 + 3.2 * i / n, 1.0)
water.text("Glass Lake", LAKE_C[0], LAKE_C[1] - 52, 18, "map_italic", 1.0, anchor="mm")
water.text("A C E T A T E   S O U N D", 430, 770, 22, "map_italic", 0.9, anchor="mm", rot=8)
water.text("Mylar Bay", 1285, 640, 19, "map_italic", 0.9, anchor="mm", rot=-12)
strip_label(water, 1, "WATER", INK["water"])

# --- forest: lower slopes, patchy
forest = colour_sheet(*rect(2), INK["forest"], 103)
patch = noise2d(H, W, 90, 3, 21)
wood = np.clip((patch - 0.46) / 0.06, 0, 1) * np.clip((hgt - 0.05) / 0.04, 0, 1) * np.clip((0.62 - hgt) / 0.06, 0, 1)
wood *= (1 - o.offset(lake, 10)) * (1 - o.band(river, 14)) * frame
wood = blur(wood, 1.0)
forest.fill(wood, 0.34)
forest.fill(o.edge((wood > 0.5).astype(np.float32), 1.2), 0.7)
forest.stipple((wood > 0.7).astype(np.float32), n=1500, r=2.3, cover=0.9, seed=31)
strip_label(forest, 2, "FOREST", INK["forest"])

# --- trails & huts
trails = colour_sheet(*rect(3), INK["trail"], 104)
mouth = river[-1]
PK, GH = peaks[0][:2], peaks[1][:2]
HUTS = dict(harbour=(int(mouth[0]) + 22, int(mouth[1]) - 18), lake=(LAKE_C[0] - 40, LAKE_C[1] + 70),
            summit=(PK[0] + 92, PK[1] + 36), east=(1172, 522))
routes = [
    [HUTS["harbour"], (560, 300), (590, 352), (630, 420), HUTS["lake"]],
    [HUTS["lake"], (760, 470), (840, 460), PK, HUTS["summit"]],
    [HUTS["summit"], (1060, 470), (1110, 505), HUTS["east"]],
    [HUTS["east"], (1100, 600), (960, 650), (790, 645), (690, 600), GH, (650, 480), HUTS["lake"]],
]
trails.lines(routes, 2.8, 1.0, smooth=True, dash=(11, 7))
for name, (x, y) in HUTS.items():
    trails.knock(o.circle(x, y, 15))
    trails.fill([(x - 9, y + 8), (x - 9, y - 3), (x, y - 12), (x + 9, y - 3), (x + 9, y + 8)], 1.0)
    trails.knock(o.rrect(x - 2.5, y + 1, x + 2.5, y + 8))
LBL = dict(harbour=("Harbour Hut", 18, -4, "lm"), lake=("Lake Hut", -16, 6, "rm"),
           summit=("Summit Hut", 16, 6, "lm"), east=("Ridge Hut", 16, 0, "lm"))
for k, (txt, dx, dy, anc) in LBL.items():
    x, y = HUTS[k]
    trails.text(txt, x + dx, y + dy, 17, "map_bold", 1.0, anchor=anc, halo=3)
strip_label(trails, 3, "TRAILS", INK["trail"])

# --- title film: clear acetate, rests a little askew on top
film = colour_sheet(*rect(4), INK["film"], 105, kind="film", frost=0.0)
film.text("ISLAND OF LAYERS", 176, 138, 44, "title", 1.0, anchor="lm", spacing=5)
film.text("a hiking map in five sheets", 180, 180, 21, "map_italic", 0.9, anchor="lm")
film.line([(178, 204), (520, 204)], 1.6, 0.9, cap=False)
RX, RY, RR = 1360, 760, 62                           # compass rose
star = []
for k in range(16):
    a = np.deg2rad(-90 + k * 22.5)
    r = RR if k % 4 == 0 else (RR * 0.5 if k % 2 == 0 else RR * 0.22)
    star.append((RX + r * np.cos(a), RY + r * np.sin(a)))
film.fill(star, 0.30)
for k in range(0, 16, 2):                            # half of each point solid: the classic shaded rose
    a0 = np.deg2rad(-90 + k * 22.5)
    r = RR if k % 4 == 0 else RR * 0.5
    film.fill([(RX, RY), (RX + r * np.cos(a0), RY + r * np.sin(a0)),
               (RX + RR * 0.22 * np.cos(a0 + np.deg2rad(22.5)), RY + RR * 0.22 * np.sin(a0 + np.deg2rad(22.5)))], 1.0)
film.line(star, 1.3, 1.0, closed=True)
film.line(o.circle_pts(RX, RY, RR * 0.72), 1.2, 0.8, closed=True)
film.line(o.circle_pts(RX, RY, RR * 0.78), 0.8, 0.6, closed=True)
film.text("N", RX, RY - RR - 18, 24, "title", 1.0, anchor="mm")
strip_label(film, 4, "TITLE", INK["film"])

SHEETS = [base, water, forest, trails, film]
LABELS = [(n, x, y - 26, 19 if n.isupper() else 17, "map_bold" if n.isupper() else "map_italic", "mm",
           3 if n.isupper() else 0, [water, forest, trails]) for x, y, n in peaks]
LABELS += [(LBL[k][0], HUTS[k][0] + LBL[k][1], HUTS[k][1] + LBL[k][2], 17, "map_bold", LBL[k][3], 0, [base, water, forest])
           for k in HUTS]
LABELS += [("Glass Lake", LAKE_C[0], LAKE_C[1] - 52, 18, "map_italic", "mm", 0, [base, forest, trails])]
for txt, x, y, size, fk, anc, sp, under in LABELS:
    m, oy, ox = o._text_crop(txt, x, y, size, fk, anc, sp, 0, pad=8)
    m = blur(np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(9)), np.float32) / 255, 0.8)
    for sh in under:
        sh.knock(o._expand(m, oy, ox))
base.fill(land * frame * (1 - lake), 0.07)          # restore the flat land tone: only the contour lines are cut
for s in SHEETS:
    for c in CROSS:
        s.cross(*c, size=14, r=8)

# ===================================================================== lay the stack down, sheet by sheet
lifts = [(0, -30, -1.0), (-34, -24, 1.2), (30, -30, -1.1), (-24, -28, 0.9), (26, -34, -1.6)]
FINAL_FILM = dict(lift=0.10, dx=6, dy=4, rot=-0.9)
o.lamp(0.35); o.stage("table")
o.lamp(1.0); o.stage("lamp")
for s, (dx, dy, rot) in zip(SHEETS, lifts):
    o.place(s, lift=1.0, dx=dx, dy=dy, rot=rot); o.stage("lift")
    o.place(s, **FINAL_FILM) if s is film else o.place(s)
    o.stage("down")

STAGES = Path.home() / ".cache/projecthub-visual/tmp/illu/demo_overlay/stages"
shutil.rmtree(STAGES, ignore_errors=True)
out = HERE / f"{SLUG}.png"
o.save(str(out), stages_dir=str(STAGES))
vi.previews(out)
vi.stages_gif(STAGES, HERE / f"{SLUG}.gif", width=960, hold_ms=800, final_hold_ms=3200, mp4=False)

a = np.asarray(Image.open(out).convert("RGB"), np.float32)
strip = np.concatenate([a[:40].reshape(-1, 3), a[-40:].reshape(-1, 3), a[:, :40].reshape(-1, 3), a[:, -40:].reshape(-1, 3)])
print("border-strip (40 px) mean RGB:", strip.mean(0).round(1), " corners:",
      [a[y0:y0 + 40, x0:x0 + 40].mean((0, 1)).round(0).tolist() for y0 in (0, H - 40) for x0 in (0, W - 40)])
for f in HERE.iterdir():
    f.chmod(0o644)
HERE.chmod(0o755)
print(f"done in {time.time() - T0:.1f}s")

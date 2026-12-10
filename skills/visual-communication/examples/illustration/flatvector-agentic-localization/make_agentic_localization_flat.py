"""Flat-vector cover for the "Agentic Localization" project (Project Hub log#18-log#26).

Composition plan
  claim     : an agent is shown one aerial crop and must say where on the Estrel orthophoto it was taken.
  focal     : the accent query frame + pin on the map (the true location of the crop, not a model output), echoed by the accent-framed query card.
  reading   : title (top-left) -> query card under a drone glyph -> dashed accent trail -> frame + pin on the map.
  accent    : ONE colour (palette 'intervene') for query card band, trail, map frame and pin; nothing else uses it.
  map       : right 1080x1080 square = the full 2048x2048 orthophoto footprint; every shape is a simplified trace of
              a structure visible in the 2025 orthophoto (canal, Sonnenallee + bridge, A100 + tunnel portal, Estrel
              hotel/congress blocks, new tower with blue roof, construction site, sand field, rail, tree belts).

Regenerate : TMPDIR=~/.cache/projecthub-visual/tmp ~/.cache/projecthub-visual/venv/bin/python make_agentic_localization_flat.py
Facts      : crop = 400x400 px = 80 m at 0.2 m/px, queries from 2025 and 2011 imagery (Project Hub log#18 contract).
Data source: ~/describe-atlas/data/agentic/data/scenes/estrel-2025.jpg (2048x2048; only its size is read here, the
             shapes below were traced by eye from a gridded downscale of it, in source-pixel coordinates).
Seed       : FlatVector(seed=18) for the fibre/grain fields and tree jitter; no other randomness.
"""
import os, sys, time
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, "/home/nadavo/project-hub/skills/visual-communication/components")
import vc_illustrate as vi  # noqa: E402  (puts engines on sys.path)
from flatvector import FlatVector, Mask, mix  # noqa: E402
from core import spline  # noqa: E402

t0 = time.time()
OUT = Path(__file__).resolve().parent
SLUG = "agentic_localization_flat"
SCRATCH = Path.home() / ".cache/projecthub-visual/tmp/illu/flatvector"
STAGES = SCRATCH / "stages"
ORTHO = Path.home() / "describe-atlas/data/agentic/data/scenes/estrel-2025.jpg"
SRC = Image.open(ORTHO).size[0] if ORTHO.exists() else 2048    # traced coordinates live in this pixel frame

W, H, SEED = 1920, 1080, 18
pal = vi.palette("flatvector")
ACC = pal["intervene"]
BADGE = "illustrative · layout traced from the 2025 orthophoto · not a model output"
GSD = 0.2                                           # m/px of the orthophoto (log#18 contract)


# ---------------------------------------------------------------- research preset (engine subclass, lib untouched)
class ResearchFV(FlatVector):
    FIBRE = 0.004     # upstream 0.008 (per-layer fibre streaks)
    GRAIN = 0.004     # upstream 0.011 (board grain)

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.shadow_tint = mix(pal["night"], pal["muted"], 0.3) * 0.9   # upstream mix(NIGHT, PLUM)

    def _texture(self, m, amount):
        if amount <= 0: return
        sl = self._slices(m)
        if sl is None: return
        (cy, cx), (my, mx) = sl
        ox, oy = int(self.rng.integers(0, 256)), int(self.rng.integers(0, 256))
        f = self._fibre[cy.start + oy:cy.stop + oy, cx.start + ox:cx.stop + ox]
        self.img[cy, cx] *= (1 + self.FIBRE * amount * f * m.a[my, mx])[..., None]

    def render(self):
        img = self.img * (1 + self.GRAIN * self._grain)[..., None]
        return Image.fromarray((np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8))


fv = ResearchFV(W, H, seed=SEED)

# ---------------------------------------------------------------- colours (all tones/mixes of the semantic palette)
CREAM = pal["cream"]
URBAN = mix(pal["cream"], pal["faint"], 0.30)
GREEN = mix(pal["ground"], pal["cream"], 0.15)
TREE = mix(pal["output"], pal["ground"], 0.55)
SAND = mix(pal["sand"], pal["cream"], 0.35)
WATER = mix(pal["night"], pal["input"], 0.35)
ROAD = mix(pal["cream"], "#ffffff", 0.6)
MOTOR = mix(pal["muted"], pal["cream"], 0.45)
RAIL = mix(pal["muted"], pal["ink"], 0.3)
DARK = mix(pal["ink"], pal["muted"], 0.45)
ROOF = mix(pal["faint"], pal["cream"], 0.45)
GREENROOF = mix(pal["ground"], pal["cream"], 0.35)
SHED = mix(pal["sand"], pal["muted"], 0.45)
SOLAR = mix(pal["night"], pal["muted"], 0.35)
BLUEROOF = mix(pal["input"], pal["cream"], 0.35)
STEEL = mix(pal["muted"], pal["cream"], 0.55)


# ---------------------------------------------------------------- one View = one window onto the traced scene
class View:
    """maps orthophoto pixels onto a square on the board; every fill is clipped to that square"""

    def __init__(self, x0, y0, size, sx0=0, sy0=0, ssize=SRC):
        self.x0, self.y0, self.k, self.sx0, self.sy0 = x0, y0, size / ssize, sx0, sy0
        self.clip = fv.rect(x0, y0, x0 + size, y0 + size)

    def P(self, pts):
        return [(self.x0 + (x - self.sx0) * self.k, self.y0 + (y - self.sy0) * self.k) for x, y in pts]

    def fill(self, m, colour, lift=0, texture=0.6, alpha=1.0):
        return fv.fill(m & self.clip, colour, alpha=alpha, lift=lift, texture=texture)

    def poly(self, pts, colour, lift=0, round=0, **kw):
        return self.fill(fv.poly(self.P(pts), round=round * self.k), colour, lift, **kw)

    def path(self, pts, width, colour, lift=0, smooth=True, **kw):
        P = spline(self.P(pts), 10) if smooth and len(pts) > 2 else np.asarray(self.P(pts), np.float32)
        m = None
        for a, b in zip(P[:-1], P[1:]):
            m = fv.capsule(tuple(a), tuple(b), width * self.k / 2) | m
        return self.fill(m, colour, lift, **kw)

    def tree(self, x, y, r, colour=TREE):
        (X, Y), = self.P([(x, y)])
        R = r * self.k
        m = fv.circle(X, Y, R)
        self.fill(m, colour, lift=3, texture=0.3)
        fv.face(m & self.clip, (X + R, Y - R), (X - R, Y + R), mix(colour, pal["ink"], 0.18))  # shade away from light


def scene(v, lod=1):
    """the traced Estrel area (orthophoto px); lod=2 adds fine detail for the enlarged query view"""
    # land use -----------------------------------------------------------------------------------------
    v.poly([(1528, 0), (1830, 0), (1700, 640), (1600, 1110), (1520, 1120), (1470, 520), (1468, 200)], SAND, lift=2)
    v.poly([(1680, 840), (1900, 640), (2048, 560), (2048, 1500), (1900, 1560), (1640, 1380)], SAND, lift=2)
    v.poly([(470, 940), (880, 1230), (1160, 1470), (1240, 1480), (1150, 2048), (300, 2048), (420, 1300)], SAND, lift=2)
    for g in ([(0, 420), (120, 440), (130, 1380), (0, 1420)],
              [(60, 0), (300, 0), (260, 250), (90, 330)],
              [(1950, 480), (2048, 420), (2048, 1450), (1960, 1500)],
              [(1780, 1820), (2048, 1660), (2048, 2048), (1820, 2048)],
              [(520, 300), (620, 300), (640, 640), (540, 680)]):
        v.poly(g, GREEN, lift=2, round=40)
    lb = [(394, 0), (382, 500), (330, 1000), (262, 1500), (140, 2048)]          # canal banks
    rb = [(516, 0), (504, 500), (458, 1000), (392, 1500), (282, 2048)]
    v.poly([(x - 34, y) for x, y in lb] + [(x + 34, y) for x, y in rb][::-1], GREEN, lift=2)
    v.poly(lb + rb[::-1], WATER, lift=5)
    for dx in (0, 22):                                                           # rail lines
        v.path([(150 + dx, 1300), (186 + dx, 1560), (176 + dx, 1800), (150 + dx, 2048)], 9, RAIL, texture=0)
        v.path([(20 + dx, 0), (30 + dx, 200), (12 + dx, 420)], 9, RAIL, texture=0)

    # roads --------------------------------------------------------------------------------------------
    v.path([(1820, 0), (1760, 200), (1640, 500), (1500, 800), (1330, 1000), (1240, 1150)], 44, ROAD, lift=3)
    v.path([(1224, 1456), (1184, 1700), (1144, 2048)], 60, ROAD, lift=3)
    v.path([(640, 0), (628, 400), (640, 820)], 40, ROAD, lift=3)
    v.poly([(1800, 0), (2120, 0), (2000, 768), (1620, 1290), (1440, 1290), (1700, 768)], MOTOR, lift=4)   # A100 north
    v.poly([(1360, 1480), (1530, 1480), (1410, 2048), (1160, 2048)], MOTOR, lift=4)                       # A100 south
    for t in (0.25, 0.5, 0.75):                      # lane separators: what makes it read as a motorway
        v.path([(1800 + 320 * t, 0), (1700 + 300 * t, 768), (1440 + 160 * t, 1290)], 6, ROAD, texture=0)
        v.path([(1360 + 170 * t, 1480), (1160 + 250 * t, 2048)], 6, ROAD, smooth=False, texture=0)
    sonnen = [(-40, 345), (500, 650), (1024, 1040), (1408, 1340), (1700, 1520), (2090, 1720)]
    v.path(sonnen, 140, ROAD, lift=6)                # Sonnenallee: bridge over the canal, deck over the A100 tunnel
    if lod > 1:
        v.path(sonnen, 5, mix(ROAD, pal["faint"], 0.6), texture=0)

    # buildings ----------------------------------------------------------------------------------------
    hotel = [(1353, 95), (1468, 155), (1408, 330), (1373, 590), (1218, 690), (1148, 820), (1028, 860),
             (903, 690), (1008, 560), (1098, 440), (1238, 240)]
    v.poly(hotel, DARK, lift=8, texture=0.4)
    v.poly([(1238, 240), (1353, 95), (1468, 155), (1408, 330), (1300, 420)], mix(DARK, pal["cream"], 0.1), texture=0)
    v.poly([(798, 30), (918, 30), (918, 330), (798, 330)], ROOF, lift=7)
    v.poly([(898, 80), (1028, 80), (1028, 330), (898, 330)], STEEL, lift=7)
    v.poly([(1023, 100), (1218, 100), (1150, 380), (1023, 380)], GREENROOF, lift=7)
    v.poly([(868, 740), (1018, 830), (958, 920), (798, 830)], SHED, lift=6)
    v.poly([(1328, 625), (1538, 740), (1458, 875), (1268, 745)], SHED, lift=6)
    v.poly([(1090, 860), (1230, 760), (1330, 820), (1180, 1060), (1050, 1000)], SOLAR, lift=6)
    v.poly([(200, 720), (360, 700), (350, 1080), (210, 1090)], ROOF, lift=6)
    v.poly([(210, 1110), (270, 1110), (270, 1270), (210, 1270)], ROOF, lift=5)
    v.poly([(220, 140), (460, 140), (440, 480), (330, 470), (330, 300), (220, 300)], SHED, lift=6)
    v.poly([(10, 1560), (150, 1600), (150, 1860), (10, 1840)], DARK, lift=6)
    v.poly([(684, 1666), (884, 1666), (884, 1876), (684, 1876)], ROOF, lift=5)
    v.poly([(944, 1686), (1074, 1686), (1060, 2048), (930, 2048)], SOLAR, lift=5)
    v.poly([(1830, 2048), (1880, 1880), (2048, 1960), (2048, 2048)], ROOF, lift=5)
    # the new tower block (query target): blue roof, white truss, striped steel roof
    v.poly([(529, 1236), (704, 1081), (764, 1281), (834, 1451), (589, 1381)], CREAM, lift=10)
    v.poly([(529, 1236), (704, 1081), (734, 1226), (589, 1381)], BLUEROOF, texture=0.3)
    steel = [(764, 1281), (894, 1306), (1129, 1466), (1104, 1641), (834, 1451)]
    v.poly(steel, STEEL, lift=8)
    v.poly([(894, 1306), (1129, 1466), (1104, 1641), (980, 1400)], mix(STEEL, pal["ink"], 0.12), texture=0)
    v.poly([(894, 1311), (974, 1341), (914, 1386)], SHED, texture=0)
    if lod > 1:                                      # roof stripes, only in the enlarged query view
        sm = fv.poly(v.P(steel))
        for i in range(-6, 14):
            a = (760 + 40 * i, 1240)
            p0, p1 = v.P([a, (a[0] + 300, a[1] + 420)])
            v.fill(fv.capsule(p0, p1, 1.6) & sm, mix(STEEL, pal["cream"], 0.6), texture=0)

    # trees (canal banks, Sonnenallee, belts) -----------------------------------------------------------
    rng = np.random.default_rng(SEED)
    spots = ([(40 + 50 * (i % 2), 460 + 70 * i) for i in range(13)] +
             [(560, 380), (600, 470), (580, 580), (1400, 600), (1440, 470), (1470, 380)] +
             [(1000 + 120 * i, 1150 + 95 * i) for i in range(4)] +
             [(2000, 520 + 110 * i) for i in range(8)] + [(1900, 1900), (1980, 1780), (130, 60), (220, 40)] +
             [(xb + 40, yb) for xb, yb in rb[1:4]] + [(440, 1700), (380, 1900)])
    for x, y in spots:
        v.tree(x + rng.uniform(-12, 12), y + rng.uniform(-12, 12), rng.uniform(34, 48))


# ---------------------------------------------------------------- text as flat layers
def text(s, x, y, size, colour, weight=600, lift=0):
    im = Image.new("L", (W, H), 0)
    ImageDraw.Draw(im).text((x, y), s, font=vi._font(size, weight), fill=255)
    a = np.asarray(im, np.float32) / 255
    ys, xs = np.nonzero(a)
    return fv.fill(Mask(xs.min(), ys.min(), a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]), colour,
                   lift=lift, texture=0)


# ---------------------------------------------------------------- layout
MAP = View(840, 0, 1080)
CROP = (520, 980, 400)                              # query crop in orthophoto px (log#18: 400 px = 80 m)
CARD = (110, 520, 400)                               # query card on the board: x0, y0, size
CARDV = View(CARD[0], CARD[1], CARD[2], *CROP)

# 1 board, title ------------------------------------------------------------------------------------
fv.backdrop(CREAM)
fv.fill(MAP.clip, URBAN, lift=12, texture=0.5)
text("Where was", 70, 64, 92, pal["ink"], 700)
text("this taken?", 70, 166, 92, pal["ink"], 700)
text("Agentic localization: an LLM agent reads an 80 m aerial crop", 74, 300, 25, pal["muted"], 500)
text("and localizes it on a semantic map of the area", 74, 334, 25, pal["muted"], 500)
text("(Estrel, Berlin-Neukölln; 2011 + 2025 queries).", 74, 368, 25, pal["muted"], 500)
fv.stage("board")

# 2 the traced map -----------------------------------------------------------------------------------
scene(MAP)
fv.stage("map")

# 3 the query: drone, camera footprint, enlarged crop card -------------------------------------------
cx0, cy0, cs = CARD
DR = (cx0 + cs + 90, cy0 - 30)
fv.fill(fv.poly([(DR[0] - 10, DR[1]), (DR[0] + 10, DR[1]), (cx0 + cs, cy0 + cs), (cx0 + cs * 0.1, cy0)]),
        pal["faint"], alpha=0.22, texture=0)
fv.fill(fv.rect(cx0 - 12, cy0 - 12, cx0 + cs + 12, cy0 + cs + 12, round=6), ACC, lift=10, texture=0)
fv.fill(CARDV.clip, URBAN, texture=0.5)
scene(CARDV, lod=2)
for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):           # drone, seen from above
    fv.fill(fv.capsule(DR, (DR[0] + 34 * sx, DR[1] + 34 * sy), 5), pal["ink"], texture=0)
    fv.fill(fv.circle(DR[0] + 38 * sx, DR[1] + 38 * sy, 25), pal["faint"], alpha=0.55, lift=4, texture=0)
    fv.fill(fv.circle(DR[0] + 38 * sx, DR[1] + 38 * sy, 5), pal["ink"], texture=0)
fv.fill(fv.rect(DR[0] - 20, DR[1] - 15, DR[0] + 20, DR[1] + 15, round=8), pal["ink"], lift=5, texture=0)
fv.fill(fv.circle(DR[0], DR[1] + 6, 6), pal["muted"], texture=0)
text("query crop · 80 m", cx0 - 10, cy0 + cs + 26, 30, pal["ink"], 600)
fv.stage("query")

# 4 the answer: accent trail, map frame and pin -------------------------------------------------------
(fx0, fy0), (fx1, fy1) = MAP.P([(CROP[0], CROP[1]), (CROP[0] + CROP[2], CROP[1] + CROP[2])])
fv.trail([(cx0 + cs + 18, cy0 + cs * 0.55), (760, 560), (920, 520), (fx0 - 12, (fy0 + fy1) / 2 - 30)],
         colour=ACC, width=(6, 6), dash=(18, 18), gap=(12, 12))
band = fv.rect(fx0 - 6, fy0 - 6, fx1 + 6, fy1 + 6, round=4) - fv.rect(fx0 + 2, fy0 + 2, fx1 - 2, fy1 - 2)
fv.fill(band, ACC, lift=6, texture=0)
PX, PY = (fx0 + fx1) / 2, (fy0 + fy1) / 2
fv.fill(fv.ellipse(PX, PY, 16, 6), pal["ink"], alpha=0.35, texture=0)
head = fv.circle(PX, PY - 70, 30) | fv.poly([(PX - 26, PY - 56), (PX, PY), (PX + 26, PY - 56)], round=[0, 3, 0])
fv.fill(head, ACC, lift=8, texture=0)
fv.face(head, (PX, PY - 140), (PX, PY + 10), mix(ACC, pal["ink"], 0.18))
fv.fill(fv.circle(PX, PY - 70, 11), CREAM, texture=0)
tw = vi._font(28, 600).getlength("true location")
fv.fill(fv.rect(fx1 + 14, fy0 - 8, fx1 + 50 + tw, fy0 + 40, round=24), CREAM, lift=5, texture=0)
text("true location", fx1 + 32, fy0, 28, pal["ink"], 600)
fv.stage("answer")

# 5 scale bar: board px per metre from the trace scale (MAP.k board px per source px, GSD m per source px) ---------
ppm = MAP.k / GSD                                    # 1080 px / (2048 px * 0.2 m) -> panel spans ~410 m
L = 100 * ppm
sx, sy = MAP.x0 + 30, 34
fv.fill(fv.rect(sx - 16, sy - 14, sx + L + 110, sy + 44, round=12), CREAM, lift=5, texture=0)
fv.fill(fv.rect(sx, sy + 14, sx + L, sy + 22), pal["ink"], texture=0)
for x in (sx, sx + L / 2, sx + L):
    fv.fill(fv.rect(x - 2, sy + 4, x + 2, sy + 22), pal["ink"], texture=0)
text("100 m", sx + L + 14, sy + 2, 24, pal["ink"], 600)
fv.stage("scale")

# ---------------------------------------------------------------- save, badge, previews, stage GIF
png = OUT / f"{SLUG}.png"
fv.save(str(png), stages_dir=str(STAGES))
vi.badge(png, BADGE)
vi.previews(png)
for f in sorted(STAGES.glob("*.png")):
    vi.badge(f, BADGE)
res = vi.stages_gif(STAGES, OUT / f"{SLUG}.gif", width=960)
for p in OUT.iterdir():
    p.chmod(0o644)
OUT.chmod(0o755)
print(f"{png}  {time.time() - t0:.1f}s  gif={os.path.getsize(res['gif']) / 1e6:.2f} MB")

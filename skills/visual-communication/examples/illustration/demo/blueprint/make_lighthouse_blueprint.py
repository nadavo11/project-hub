"""Classic lighthouse -- front elevation, section with spiral stair, enlarged lantern detail -- blueprint style.

Composition plan:
  left    : ELEVATION (banded masonry tower, gallery, cast-iron lantern, dome) with a vertical dimension chain.
  centre  : SECTION (tapered cut walls, 7-turn spiral stair round a newel, watch room, ladder, lantern) with levels.
  right   : DETAIL 1 in a round bubble (lantern + Fresnel lens, 2.5x) with its own scale bar; notes column; title block.
  accent  : the ONLY warm colour is the lamp: a glow at the focal point in every view and the collimated beam in detail 1.
All geometry is defined in metres below and drawn through one scale (S px/m; detail SD = 2.5 S); dimension figures are
computed by the engine from the drawn pixel lengths (dim(scale=...)) and levels from the same z values.

Regenerate: TMPDIR=~/.cache/projecthub-visual/tmp ~/.cache/projecthub-visual/venv/bin/python make_lighthouse_blueprint.py
"""
import os
import sys
import time
from pathlib import Path

import numpy as np

os.environ.setdefault("TMPDIR", str(Path.home() / ".cache/projecthub-visual/tmp"))
sys.path.insert(0, "/home/nadavo/project-hub/skills/visual-communication/components")
import vc_illustrate as vi  # noqa: E402
import blueprint as bpmod  # noqa: E402
from blueprint import Blueprint  # noqa: E402
from PIL import Image  # noqa: E402

HERE = Path(__file__).resolve().parent
SLUG = "lighthouse_blueprint"
OUT = HERE / f"{SLUG}.png"
SEED = 11
t0 = time.time()

WARM = np.array([1.0, 0.70, 0.30], np.float32)
bpmod.RED = np.array([0.99, 0.68, 0.26], np.float32)        # "red pencil" layer re-used as the single warm accent


class ShowBlueprint(Blueprint):
    """Research preset (no pen starvation, half coat streaks/lamp falloff) + a warm lamp glow composited last."""
    glows = []

    def _fields(self):
        if self._F is not None:
            return self._F
        F = super()._fields()
        F["skip"] = F["skip"] * 0.0
        F["coat"] = 1.0 - 0.5 * (1.0 - F["coat"])
        F["lamp"] = 1.0 - 0.5 * (1.0 - F["lamp"])
        return F

    def render(self):
        img = np.asarray(super().render(), np.float32) / 255
        yy, xx = np.mgrid[0:self.H, 0:self.W].astype(np.float32)
        for (x, y, sig, amp) in self.glows:
            d2 = (xx - x) ** 2 + (yy - y) ** 2
            g = np.exp(-d2 / (2 * sig * sig))
            core = np.exp(-d2 / (2 * (sig * 0.22) ** 2))
            a = np.clip(amp * g, 0, 1)[..., None] * WARM
            img = 1 - (1 - img) * (1 - a)                                  # screen
            img = img + (np.array([1.0, 0.95, 0.82]) - img) * (0.85 * core)[..., None]
        return Image.fromarray((np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8))


bp = ShowBlueprint(1920, 1080, seed=SEED)
bp.expose(time=1.0, contact=0.5)

# ================================================================== geometry (metres; z up from ground ±0.00)
PLINTH_HW, PLINTH_H = 5.0, 1.5
Z_TB, Z_TT = 1.5, 23.65                 # tower shaft base / top (underside of gallery deck)
R_B, R_T = 4.0, 2.6                     # outer radius at base / top
T_B, T_T = 1.20, 0.50                   # wall thickness at base / top
Z_CORB = 22.4                           # corbel starts
DECK_R, Z_DECK = 3.7, 24.0              # gallery deck radius, deck top
RAIL_R, RAIL_H = 3.55, 1.10
LAN_R, LAN_T = 2.0, 0.25                # lantern radius, base-wall thickness
Z_GL0, Z_GL1 = 25.0, 27.8               # glazing
EAVE_R, Z_EAVE = 2.3, 28.0
Z_APEX = 29.9
BALL_Z, BALL_R = 30.25, 0.35
Z_ROD = 31.8
Z_F = 26.4                              # focal plane
LENS_R = 0.92
Z_WATCH = 20.4                          # watch-room floor (top of the stair)
NEWEL_R = 0.25
PITCH, RISE = 2.7, 0.18
N_STEPS = int(round((Z_WATCH - Z_TB) / RISE))
TURNS = (Z_WATCH - Z_TB) / PITCH
assert N_STEPS == 105 and abs(TURNS - 7.0) < 1e-9


def r_out(z):
    return R_B + (R_T - R_B) * (z - Z_TB) / (Z_TT - Z_TB)


def r_in(z):
    return r_out(z) - (T_B + (T_T - T_B) * (z - Z_TB) / (Z_TT - Z_TB))


def r_corbel(z):                        # outer face incl. the corbel flare up to the deck
    if z <= Z_CORB:
        return r_out(z)
    t = (z - Z_CORB) / (Z_TT - Z_CORB)
    return r_out(z) + (DECK_R - 0.08 - r_out(Z_TT)) * t ** 2


# lens profile: (z, r) of the outer prism rings; central belt at LENS_R
LENS_RINGS_LO = [(25.30, 0.52), (25.52, 0.64), (25.74, 0.74), (25.96, 0.83), (26.08, LENS_R)]
LENS_RINGS_HI = [(2 * Z_F - z, r) for z, r in reversed(LENS_RINGS_LO)]
Z_LENS0, Z_LENS1 = LENS_RINGS_LO[0][0], LENS_RINGS_HI[-1][0]

# ================================================================== sheet layout (px)
S = 24.0                                  # px per metre, elevation + section
GY = 958.0                                # ground line
XE, XS = 290.0, 690.0                     # elevation / section axes
SD = S * 2.5                              # detail 1
XD, YDC, ZDC, RD = 1275.0, 440.0, 27.0, 292.0     # detail axis, circle centre (px), z at circle centre, circle radius


def TE(x, z): return (XE + x * S, GY - z * S)
def TS(x, z): return (XS + x * S, GY - z * S)
def TD(x, z): return (XD + x * SD, YDC - (z - ZDC) * SD)


def P(T, pts): return [T(x, z) for x, z in pts]


bp.box(30, 24, 1890, 1056, "heavy")
bp.box(38, 32, 1882, 1048, "fine")


# ------------------------------------------------------------------ shared lantern drawing (section + detail)
def lantern(T, s, detail):
    """lantern, gallery and lens through the cutting plane, drawn with transform T (metres -> px) at s px/m"""
    pen = (lambda a, b: a if detail else b)
    deck = [(-DECK_R, Z_TT), (DECK_R, Z_TT), (DECK_R, Z_DECK), (-DECK_R, Z_DECK)]
    hole = [(0.45, Z_TT), (1.15, Z_TT), (1.15, Z_DECK), (0.45, Z_DECK)]
    bp.line(P(T, deck), pen("thick", "medium"), closed=True)
    bp.hatch([P(T, deck)], angle=45, spacing=pen(5, 3.5), kind="cross", holes=[P(T, hole)])
    bp.erase(P(T, [(0.47, Z_TT + 0.02), (1.13, Z_TT + 0.02), (1.13, Z_DECK - 0.02), (0.47, Z_DECK - 0.02)]))
    for sg in (-1, 1):
        w = [(sg * (LAN_R - LAN_T), Z_DECK), (sg * LAN_R, Z_DECK), (sg * LAN_R, Z_GL0), (sg * (LAN_R - LAN_T), Z_GL0)]
        bp.line(P(T, w), pen("thick", "medium"), closed=True)
        bp.hatch([P(T, w)], angle=45 * sg, spacing=pen(5.5, 3.5))
        for rr in (LAN_R - 0.05, LAN_R - 0.01):
            bp.line(P(T, [(sg * rr, Z_GL0), (sg * rr, Z_GL1)]), pen("thin", "fine"), pool=False)
        bp.fill(P(T, [(sg * (LAN_R - 0.12), Z_GL1 - 0.10), (sg * (LAN_R + 0.02), Z_GL1 - 0.10),
                      (sg * (LAN_R + 0.02), Z_GL1), (sg * (LAN_R - 0.12), Z_GL1)]))
        bp.line(P(T, [(sg * RAIL_R, Z_DECK), (sg * RAIL_R, Z_DECK + RAIL_H)]), pen("thick", "medium"))
    for zr in (Z_DECK + RAIL_H, Z_DECK + RAIL_H * 0.5):
        for sg in (-1, 1):
            bp.line(P(T, [(sg * RAIL_R, zr), (sg * LAN_R, zr)]), pen("thin", "fine"), pool=False)
    for th in (45, 135, 225, 315):          # back mullions of the 8-bay lantern
        x = LAN_R * np.sin(np.radians(th))
        bp.line(P(T, [(x, Z_GL0), (x, Z_GL1)]), pen("thin", "fine"), pool=False)
    bp.line(P(T, [(-LAN_R, Z_GL0), (LAN_R, Z_GL0)]), pen("medium", "thin"), pool=False)
    if detail:                              # diamond astragals on the back half, hidden behind the lens
        for k in range(-3, 4):
            for d in (1, -1):
                th = np.linspace(np.pi / 2, 3 * np.pi / 2, 120)
                z = Z_GL0 + (th - np.pi / 2) / np.pi * 1.4 * d + k * 0.7 + (0 if d > 0 else 1.4)
                x = LAN_R * np.sin(th)
                ok = (z > Z_GL0 + 0.02) & (z < Z_GL1 - 0.1) & ~((np.abs(x) < LENS_R + 0.06) & (z > Z_LENS0) & (z < Z_LENS1))
                seg = []
                for xi, zi, o in zip(x, z, ok):
                    if o:
                        seg.append((xi, zi))
                    else:
                        if len(seg) > 1:
                            bp.line(P(T, seg), "fine", pool=False)
                        seg = []
                if len(seg) > 1:
                    bp.line(P(T, seg), "fine", pool=False)
    for sg in (-1, 1):                      # cornice
        bp.fill(P(T, [(sg * (LAN_R - 0.12), Z_GL1), (sg * EAVE_R, Z_GL1), (sg * EAVE_R, Z_EAVE), (sg * (LAN_R - 0.12), Z_EAVE)]))
    ph = np.linspace(0, np.pi, 90)
    outer = [(EAVE_R * 0.93 * np.cos(p), Z_EAVE + (Z_APEX - Z_EAVE) * np.sin(p)) for p in ph]
    inner = [((EAVE_R * 0.93 - 0.10) * np.cos(p), Z_EAVE + (Z_APEX - Z_EAVE - 0.10) * np.sin(p)) for p in ph]
    if detail:
        bp.fill(P(T, outer + inner[::-1]))
    else:
        bp.line(P(T, outer), "thick")
    bp.circle(*T(0, BALL_Z), BALL_R * s, pen("medium", "thin"))
    bp.line(P(T, [(0, BALL_Z + BALL_R), (0, Z_ROD)]), pen("medium", "thin"))
    bp.line(P(T, [(-0.55, 31.15), (0.55, 31.15)]), pen("thin", "fine"))
    bp.arrowhead(T(0.62, 31.15), (1, 0), pen(10, 5))
    ped = [(-0.55, Z_DECK), (0.55, Z_DECK), (0.36, 25.08), (-0.36, 25.08)]
    bp.line(P(T, ped), pen("medium", "thin"), closed=True)
    if detail:
        bp.hatch([P(T, ped)], angle=-45, spacing=4, kind="cross")
    bp.box(*T(-0.75, 25.22), *T(0.75, 25.08), pen("medium", "thin"))
    prof = LENS_RINGS_LO + LENS_RINGS_HI
    for sg in (-1, 1):
        pts = []
        for (za, ra), (zb, rb) in zip(prof[:-1], prof[1:]):
            if ra == rb == LENS_R:          # central dioptric belt
                pts += [(sg * ra, za), (sg * rb, zb)]
            else:
                tip = 0.10 if detail else 0.0
                pts += [(sg * ra, za), (sg * (max(ra, rb) + tip), (za + zb) / 2), (sg * rb, zb)]
        bp.line(P(T, pts), pen("medium", "thin"))
    for z, r in prof:
        bp.line(P(T, [(-r, z), (r, z)]), "fine", pool=False)
    bp.line(P(T, [(-0.40, Z_LENS1 + 0.18), (0.40, Z_LENS1 + 0.18), (0.52, Z_LENS1), (-0.52, Z_LENS1)]),
            pen("thin", "fine"), closed=True)
    if detail:                              # burner below the flame
        bp.box(*T(-0.07, Z_F - 0.12), *T(0.07, Z_F - 0.55), "thin")
        bp.line(P(T, [(0, Z_F - 0.55), (0, Z_LENS0 - 0.05)]), "thin")


# ================================================================== ELEVATION
bp.view_title(XE, 88, "ELEVATION", sub="SOUTH FACE", size=24)
bp.box(*TE(-PLINTH_HW, PLINTH_H), *TE(PLINTH_HW, 0), "thick")
bp.line(P(TE, [(-PLINTH_HW, PLINTH_H - 0.25), (PLINTH_HW, PLINTH_H - 0.25)]), "thin", pool=False)
for k in range(1, 5):
    bp.line(P(TE, [(-1.3, k * 0.3), (1.3, k * 0.3)]), "thin", pool=False)
bp.line(P(TE, [(-1.3, 0), (-1.3, PLINTH_H)]), "thin", pool=False)
bp.line(P(TE, [(1.3, 0), (1.3, PLINTH_H)]), "thin", pool=False)
door = [(-0.6, Z_TB), (-0.6, 3.3)] + [(0.6 * np.cos(a), 3.3 + 0.6 * np.sin(a)) for a in np.linspace(np.pi, 0, 24)] + [(0.6, Z_TB)]
zs = np.linspace(Z_TB, Z_TT, 80)
bp.line(P(TE, [(r_corbel(z), z) for z in zs]), "heavy")
bp.line(P(TE, [(-r_corbel(z), z) for z in zs]), "heavy")
bp.line(P(TE, [(-r_out(Z_CORB), Z_CORB), (r_out(Z_CORB), Z_CORB)]), "thin", pool=False)
BANDS = [Z_TB, 5.0, 8.6, 12.2, 15.8, 19.4, Z_CORB]
WINS = [6.4, 13.4, 17.8]


def win(zc):
    return ([(-0.35, zc - 0.6), (-0.35, zc + 0.25)] +
            [(0.35 * np.cos(a), zc + 0.25 + 0.35 * np.sin(a)) for a in np.linspace(np.pi, 0, 18)] + [(0.35, zc - 0.6)])


for zb in BANDS[1:-1]:
    bp.line(P(TE, [(-r_out(zb), zb), (r_out(zb), zb)]), "thin", pool=False)
for i in range(1, len(BANDS) - 1, 2):
    z0, z1 = BANDS[i], BANDS[i + 1]
    band = [(-r_out(z0), z0), (r_out(z0), z0), (r_out(z1), z1), (-r_out(z1), z1)]
    bp.hatch([P(TE, band)], angle=55, spacing=5.0, pen="fine")
for zc in WINS:
    bp.erase(P(TE, [(-0.5, zc - 0.75), (0.5, zc - 0.75), (0.5, zc + 0.72), (-0.5, zc + 0.72)]))
    bp.line(P(TE, win(zc)), "medium", closed=True)
    bp.line(P(TE, [(0, zc - 0.6), (0, zc + 0.6)]), "fine", pool=False)
    bp.line(P(TE, [(-0.45, zc - 0.68), (0.45, zc - 0.68)]), "thin", pool=False)
bp.line(P(TE, door), "medium", closed=True)
bp.line(P(TE, [(0, Z_TB), (0, 3.3)]), "fine", pool=False)
for th in np.radians(np.arange(-80, 81, 20)):         # corbel brackets
    x0 = r_out(Z_CORB) * np.sin(th)
    bp.line(P(TE, [(x0, Z_CORB), (x0 * (DECK_R - 0.1) / r_out(Z_CORB), Z_TT)]), "fine", pool=False)
bp.box(*TE(-DECK_R, Z_DECK), *TE(DECK_R, Z_TT), "thick")
bp.line(P(TE, [(-RAIL_R, Z_DECK + RAIL_H), (RAIL_R, Z_DECK + RAIL_H)]), "medium")
bp.line(P(TE, [(-RAIL_R, Z_DECK + RAIL_H * 0.5), (RAIL_R, Z_DECK + RAIL_H * 0.5)]), "fine", pool=False)
for th in np.radians(np.arange(-90, 91, 11.25)):
    x = RAIL_R * np.sin(th)
    bp.line(P(TE, [(x, Z_DECK), (x, Z_DECK + RAIL_H)]), "medium" if abs(abs(np.degrees(th)) - 90) < 1 else "fine",
            pool=False)
bp.erase(P(TE, [(-LAN_R + 0.02, Z_DECK + 0.03), (LAN_R - 0.02, Z_DECK + 0.03), (LAN_R - 0.02, Z_GL0), (-LAN_R + 0.02, Z_GL0)]))
bp.box(*TE(-LAN_R, Z_GL0), *TE(LAN_R, Z_DECK), "medium")
bp.box(*TE(-LAN_R, Z_GL1), *TE(LAN_R, Z_GL0), "thick")
for th in (-45, 0, 45):
    x = LAN_R * np.sin(np.radians(th))
    bp.line(P(TE, [(x, Z_GL0), (x, Z_GL1)]), "medium", pool=False)
for k in range(-3, 4):
    for d in (1, -1):
        th = np.linspace(-np.pi / 2, np.pi / 2, 80)
        z = Z_GL0 + (th + np.pi / 2) / np.pi * 1.4 * d + k * 0.7 + (0 if d > 0 else 1.4)
        x = LAN_R * np.sin(th)
        idx = np.where((z > Z_GL0) & (z < Z_GL1))[0]
        if len(idx) > 1:
            bp.line(P(TE, list(zip(x[idx], z[idx]))), "fine", pool=False)
prof = LENS_RINGS_LO + LENS_RINGS_HI
for sg in (-1, 1):
    bp.line(P(TE, [(sg * r, z) for z, r in prof]), "fine", pool=False)
bp.fill(P(TE, [(-EAVE_R, Z_GL1), (EAVE_R, Z_GL1), (EAVE_R, Z_EAVE), (-EAVE_R, Z_EAVE)]))
ph = np.linspace(0, np.pi, 90)
bp.line(P(TE, [(EAVE_R * 0.93 * np.cos(p), Z_EAVE + (Z_APEX - Z_EAVE) * np.sin(p)) for p in ph]), "thick")
for th in np.radians((-50, -20, 20, 50)):            # roof ribs
    bp.line(P(TE, [(EAVE_R * 0.93 * np.sin(th) * np.cos(p), Z_EAVE + (Z_APEX - Z_EAVE) * np.sin(p))
                   for p in np.linspace(0, np.pi / 2, 30)]), "fine", pool=False)
bp.circle(*TE(0, BALL_Z), BALL_R * S, "medium")
bp.line(P(TE, [(0, BALL_Z + BALL_R), (0, Z_ROD)]), "medium")
bp.line(P(TE, [(-0.55, 31.15), (0.55, 31.15)]), "thin")
bp.arrowhead(TE(0.62, 31.15), (1, 0), 6)
bp.centerline([TE(0, -0.6), TE(0, Z_ROD + 0.8)])
bp.ground([TE(-7.6, 0), TE(7.3, 0)], depth=9, every=16)
bp.glows.append((*TE(0, Z_F), 9.0, 0.95))
# elevation dimensions: figures computed by the engine from drawn length / S
bp.dim(TE(-PLINTH_HW, 0), TE(-PLINTH_HW, PLINTH_H), 34, size=13, scale=S)
bp.dim(TE(-PLINTH_HW, PLINTH_H), TE(-PLINTH_HW, Z_DECK), 34, size=14, scale=S)
bp.dim(TE(-PLINTH_HW, Z_DECK), TE(-PLINTH_HW, Z_ROD), 34, size=14, scale=S)
bp.line([TE(-DECK_R - 0.1, Z_DECK), TE(-PLINTH_HW - 0.2, Z_DECK)], "fine", pool=False)
bp.line([TE(-0.15, Z_ROD), TE(-PLINTH_HW - 0.2, Z_ROD)], "fine", pool=False)
bp.dim(TE(-PLINTH_HW, 0), TE(-PLINTH_HW, Z_ROD), 78, size=14, scale=S)
bp.dim(TE(-PLINTH_HW, 0), TE(PLINTH_HW, 0), -32, size=14, scale=S)
bp.dim(TE(-R_B, Z_TB), TE(R_B, Z_TB), -(Z_TB * S + 64), size=14, scale=S, text=None)

# ================================================================== SECTION
bp.view_title(XS, 88, "SECTION A-A", sub="THROUGH AXIS, LOOKING NORTH", size=24)
fnd = P(TS, [(-4.6, 0), (4.6, 0), (4.6, -1.6), (-4.6, -1.6)])
plinth = P(TS, [(-PLINTH_HW, PLINTH_H), (PLINTH_HW, PLINTH_H), (PLINTH_HW, 0), (-PLINTH_HW, 0)])
bp.line(plinth, "thick", closed=True)
bp.hatch([plinth], kind="stipple", spacing=5.5, pen="thin")
bp.dashed(fnd, "thin", dash=(8, 4), closed=True)
bp.ground([TS(-7.2, 0), TS(-PLINTH_HW, 0)], depth=9, every=16)
bp.ground([TS(PLINTH_HW, 0), TS(7.2, 0)], depth=9, every=16)
OPEN = {-1: [(8.4, 9.6)], 1: [(14.4, 15.6)]}
for sg in (-1, 1):
    cuts = [Z_TB] + [v for o in OPEN[sg] for v in o] + [Z_TT]
    for z0, z1 in zip(cuts[::2], cuts[1::2]):
        zz = np.linspace(z0, z1, 60)
        poly = [(sg * r_corbel(z), z) for z in zz] + [(sg * r_in(z), z) for z in zz[::-1]]
        bp.line(P(TS, poly), "thick", closed=True)
        bp.hatch([P(TS, poly)], angle=45 * sg, spacing=5.5)
    for z0, z1 in OPEN[sg]:
        zm = (z0 + z1) / 2
        xm = sg * (r_out(zm) + r_in(zm)) / 2
        bp.line(P(TS, [(xm - 0.04, z0), (xm - 0.04, z1)]), "fine", pool=False)
        bp.line(P(TS, [(xm + 0.04, z0), (xm + 0.04, z1)]), "fine", pool=False)
bp.line(P(TS, [(-r_in(Z_TB), Z_TB), (r_in(Z_TB), Z_TB)]), "medium")
bp.line(P(TS, [(-NEWEL_R, Z_TB), (-NEWEL_R, Z_WATCH)]), "medium")
bp.line(P(TS, [(NEWEL_R, Z_TB), (NEWEL_R, Z_WATCH)]), "medium")
# spiral stair: the half behind the cutting plane (cos theta < 0) is visible
th0 = np.pi / 2


def theta(z):
    return th0 + 2 * np.pi * (z - Z_TB) / PITCH


zz = np.linspace(Z_TB, Z_WATCH, 4000)
for off, pen in ((0.0, "medium"), (-0.22, "thin")):
    seg = []
    for z in zz:
        t = theta(z)
        if np.cos(t) < 0:
            seg.append((r_in(z) * np.sin(t), z + off))
        else:
            if len(seg) > 1:
                bp.line(P(TS, seg), pen, pool=False)
            seg = []
    if len(seg) > 1:
        bp.line(P(TS, seg), pen, pool=False)
for k in range(1, N_STEPS + 1):
    z = Z_TB + k * RISE
    t = theta(z)
    xo = r_in(z) * np.sin(t)
    if np.cos(t) < 0 and abs(xo) > NEWEL_R + 0.15:
        sgn = np.sign(xo)
        bp.line(P(TS, [(sgn * NEWEL_R, z), (xo, z)]), "thin", pool=False)
        bp.line(P(TS, [(xo, z), (xo, z - RISE)]), "fine", pool=False)
fl = [(-r_in(Z_WATCH), Z_WATCH), (r_in(Z_WATCH), Z_WATCH), (r_in(Z_WATCH + 0.3), Z_WATCH + 0.3), (-r_in(Z_WATCH + 0.3), Z_WATCH + 0.3)]
fh = [(0.4, Z_WATCH - 0.1), (1.2, Z_WATCH - 0.1), (1.2, Z_WATCH + 0.4), (0.4, Z_WATCH + 0.4)]
bp.line(P(TS, fl), "medium", closed=True)
bp.hatch([P(TS, fl)], angle=45, spacing=3.5, holes=[P(TS, fh)], kind="cross")
bp.erase(P(TS, [(0.43, Z_WATCH + 0.02), (1.17, Z_WATCH + 0.02), (1.17, Z_WATCH + 0.28), (0.43, Z_WATCH + 0.28)]))
for xl in (0.55, 1.05):
    bp.line(P(TS, [(xl, Z_WATCH - 1.2), (xl, Z_DECK + 0.6)]), "thin", pool=False)
for zr in np.arange(Z_WATCH - 0.9, Z_DECK + 0.4, 0.3):
    bp.line(P(TS, [(0.55, zr), (1.05, zr)]), "fine", pool=False)
lantern(TS, S, detail=False)
bp.centerline([TS(0, -2.0), TS(0, Z_ROD + 0.8)])
bp.glows.append((*TS(0, Z_F), 9.0, 0.95))
# levels: figures from the same z values the geometry uses
xlev = XS + PLINTH_HW * S + 14
for z, name in ((0.0, "GROUND"), (Z_TB, "ENTRANCE")):
    y = GY - z * S
    bp.line([(XS + PLINTH_HW * S + 3, y), (xlev, y)], "fine", pool=False)
    bp.level(xlev, y, ("±0.00" if z == 0 else "+%.2f" % z), size=13, length=78)
    bp.text(name, xlev + 82, y + 4, 11, "ls")
xlevL = 552.0
for z, name, r0 in ((Z_WATCH, "WATCH ROOM", r_out(Z_WATCH)), (Z_DECK, "GALLERY", DECK_R), (Z_F, "FOCAL PLANE", LENS_R)):
    y = GY - z * S
    bp.line([(XS - r0 * S - 3, y), (xlevL, y)], "fine", pool=False)
    bp.level(xlevL, y, "+%.2f" % z, size=13, length=64, side="left")
    bp.text(name, xlevL - 26, y + 16, 11, "rs")
bp.dim(TS(-r_out(Z_TB), Z_TB), TS(-r_in(Z_TB), Z_TB), 30, size=12, scale=S)
LX = XS + 150
bp.leader([TS(r_in(6.0) * 0.55, 6.0), (LX, GY - 4.4 * S)], "", 12, end="dot")
bp.text("SPIRAL STAIR", LX + 16, GY - 4.4 * S - 6, 12, "ls")
bp.text("%d STEPS · %d TURNS" % (N_STEPS, round(TURNS)), LX + 16, GY - 4.4 * S + 14, 11, "ls")
bp.dim(TS(-PLINTH_HW, 0), TS(PLINTH_HW, 0), -32, size=14, scale=S)
cyc = GY - 27.4 * S
bp.circle(XS, cyc, 5.3 * S, "thin", dash=(7, 4))
bp.leader([(XS - 5.3 * S * 0.72, cyc - 5.3 * S * 0.69), (XS - 150, 158)], "", 12)
bp.bubble(XS - 172, 152, 17, "1", size=16)

# ================================================================== DETAIL 1 (enlarged 2.5x)
breakz = 22.9
for sg in (-1, 1):
    zz = np.linspace(breakz, Z_TT, 30)
    o = [(sg * r_corbel(z), z) for z in zz]
    i_ = [(sg * r_in(z), z) for z in zz]
    bp.line(P(TD, o), "thick"); bp.line(P(TD, i_), "thick")
    bp.hatch([P(TD, o + i_[::-1])], angle=45 * sg, spacing=5.5)
    bp.breakline(TD(sg * (r_corbel(breakz) + 0.25), breakz), TD(sg * (r_in(breakz) - 0.25), breakz), zig=6)
for xl in (0.55, 1.05):
    bp.line(P(TD, [(xl, breakz), (xl, Z_DECK + 0.6)]), "thin", pool=False)
for zr in np.arange(23.1, Z_DECK + 0.4, 0.3):
    bp.line(P(TD, [(0.55, zr), (1.05, zr)]), "thin", pool=False)
lantern(TD, SD, detail=True)
bp.centerline([TD(0, 22.6), TD(0, Z_ROD + 0.4)])
bp.centerline([TD(-4.3, Z_F), TD(-LENS_R - 0.05, Z_F)])
for a0 in np.radians(np.arange(0, 360, 6)):          # clip the detail to its bubble
    a1 = a0 + np.radians(6.5)
    q = [(XD + RD * np.cos(a0), YDC - RD * np.sin(a0)), (XD + (RD + 50) * np.cos(a0), YDC - (RD + 50) * np.sin(a0)),
         (XD + (RD + 50) * np.cos(a1), YDC - (RD + 50) * np.sin(a1)), (XD + RD * np.cos(a1), YDC - RD * np.sin(a1))]
    bp.erase(q)
bp.circle(XD, YDC, RD, "thick")
bp.circle(XD, YDC, RD + 6, "fine")
bp.view_title(XD + 20, 92, "DETAIL 1 · LANTERN & LENS", sub="ENLARGED 2.5 ×", size=21, bubble=("1",))
bp.dim(TD(-LAN_R, Z_GL0), TD(-LAN_R, Z_GL1), 14, size=13, scale=SD)
bp.dim(TD(-DECK_R, Z_DECK), TD(-DECK_R, Z_F), 30, size=13, scale=SD)
bp.dim(TD(RAIL_R, Z_DECK), TD(RAIL_R, Z_DECK + RAIL_H), -22, size=13, scale=SD)
bp.dim(TD(-LAN_R, Z_GL0), TD(LAN_R, Z_GL0), -(Z_GL0 - 23.15) * SD, size=13, scale=SD, text_off=5)
bp.text("FRESNEL LENS  Ø %.2f" % (2 * LENS_R), *TD(0, 28.62), 11.5, "mm", clear=True)   # inside the dome
bp.line([TD(0.25, 27.72), TD(0.25, 28.42)], "fine", pool=False)
bp.dot(*TD(0.25, 27.72), 2.0)
bp.text("FOCAL PLANE", TD(-4.25, Z_F)[0], TD(-4.25, Z_F)[1] - 6, 10.5, "ls")
phd = np.radians(125)
bp.leader([TD(EAVE_R * 0.93 * np.cos(phd), Z_EAVE + (Z_APEX - Z_EAVE) * np.sin(phd)), TD(-1.9, 30.25)], "CAST DOME", 12, end="dot")
bp.leader([TD(0.04, BALL_Z), TD(1.0, 30.95)], "VENT BALL", 12, end="dot")
# the beam: lamp rays collimated by the lens, leaving to the right (warm accent, clipped to the bubble)
fx, fy = TD(0, Z_F)
bp.glows.append((fx, fy, 22.0, 1.0))
zp, rp = [p[0] for p in prof], [p[1] for p in prof]
for dz in (-0.78, -0.55, -0.30, -0.12, 0.12, 0.30, 0.55, 0.78):
    z = Z_F + dz
    px, py = TD(np.interp(z, zp, rp), z)
    xe = XD + np.sqrt(RD ** 2 - (py - YDC) ** 2) - 6
    bp.red([(fx + 4, fy + (py - fy) * 4 / (px - fx)), (px, py)], 1.4, smooth=False)
    bp.red([(px, py), (xe, py)], 2.2, smooth=False)


def warm_text(s, x, y, size=13, width=1.8):
    """single-stroke capitals in the warm pencil (engine red_text needs a hand font we lack); baseline-left"""
    k = size / 6.0
    cx = 0.0
    for ch in s.upper():
        gw, polys = bpmod._glyph_polys(ch)
        for Pp in polys:
            bp.red([(x + cx + u * k, y + (v - 6) * k) for u, v in Pp], width, smooth=False)
        cx += gw * k + 0.22 * size


warm_text("BEAM", TD(2.55, Z_F + 0.95)[0], TD(2.55, Z_F + 0.95)[1], 15, width=2.0)

# ================================================================== PLAN at entrance level (same scale S), cut A-A
PCX, PCY, ZP = 1742.0, 728.0, 2.5
def TP(x, n): return (PCX + x * S, PCY - n * S)         # x east, n north (m)
bp.text("PLAN AT +%.2f" % ZP, PCX, 584, 16, "ms", pen=1.8)
bp.line([(PCX - 70, 591), (PCX + 70, 591)], "thick")
bp.box(*TP(-PLINTH_HW, PLINTH_HW), *TP(PLINTH_HW, -PLINTH_HW), "medium")
ro, ri = r_out(ZP), r_in(ZP)
dh = 0.6
circ = lambda r, n=120: [(r * np.cos(a), r * np.sin(a)) for a in np.linspace(0, 2 * np.pi, n, endpoint=False)]
door_p = [(-dh, -ro - 0.3), (dh, -ro - 0.3), (dh, -ri + 0.3), (-dh, -ri + 0.3)]
bp.hatch([P(TP, circ(ro))], angle=45, spacing=4.5, holes=[P(TP, circ(ri)), P(TP, door_p)])
for r in (ro, ri):
    a0 = np.degrees(np.arcsin(dh / r))
    bp.line(P(TP, [(r * np.cos(np.radians(a)), r * np.sin(np.radians(a))) for a in np.linspace(-90 + a0, 270 - a0, 140)]), "thick")
for sg in (-1, 1):
    bp.line(P(TP, [(sg * dh, -np.sqrt(ro ** 2 - dh ** 2)), (sg * dh, -np.sqrt(ri ** 2 - dh ** 2))]), "thick")
for k in range(5):                                        # entrance steps cut into the plinth
    n = -ro - 0.05 - k * (PLINTH_HW - ro) / 4.0
    bp.line(P(TP, [(-1.3, n), (1.3, n)]), "thin", pool=False)
bp.circle(*TP(0, 0), NEWEL_R * S, "medium")
for k in range(0, 15):                                    # first turn of treads (theta measured as in the section)
    t = th0 + 2 * np.pi * k / 15
    u = (np.sin(t), -np.cos(t))
    bp.line(P(TP, [(NEWEL_R * u[0], NEWEL_R * u[1]), (ri * u[0], ri * u[1])]), "thin", pool=False)
arc = [((NEWEL_R + ri) / 2 * np.sin(t), -(NEWEL_R + ri) / 2 * np.cos(t)) for t in np.linspace(th0 + 0.2, th0 + 2 * np.pi * 0.8, 60)]
bp.line(P(TP, arc), "fine", pool=False)
q1, q0 = np.array(TP(*arc[-1])), np.array(TP(*arc[-3]))
bp.arrowhead(q1, q1 - q0, 9)
bp.text("UP", *TP(1.25, -0.6), 11, "mm")
bp.cut_mark(TP(-PLINTH_HW - 0.3, 0), TP(PLINTH_HW + 0.3, 0), "A", (0, -1), size=13, arm=16)
bp.north(PCX + PLINTH_HW * S - 6, PCY - PLINTH_HW * S - 26, r=10)

# ================================================================== scales, notes, title block
bp.scale_bar(1110, 862, S, units=(0, 2, 4, 6, 8, 10), sub=4, label="SCALE · ELEVATION, SECTION, PLAN (M)", size=13, h=7)
bp.scale_bar(XD - 30, 776, SD, units=(0, 1, 2, 3), sub=4, label="SCALE · DETAIL 1 (M)", size=13, h=7)
for x0, y0, u in ((1110, 862, 2 * S), (XD - 30, 776, SD)):        # the figure left of 0 reads as negative
    bp.erase([(x0 - u - 16, y0 - 22), (x0 - u + 16, y0 - 22), (x0 - u + 16, y0 - 4), (x0 - u - 16, y0 - 4)])
NX = 1606
bp.text("NOTES", NX, 168, 17, "ls", pen=1.9)
bp.line([(NX, 176), (NX + 70, 176)], "thin", pool=False)
notes = ["1. DIMENSIONS IN METRES,", "   LEVELS FROM GROUND ±0.00",
         "2. MASONRY TOWER ON A", "   STONE PLINTH, BANDED",
         "   DAYMARK HATCHED",
         "3. WALL %.2f AT BASE," % T_B, "   %.2f UNDER GALLERY" % T_T,
         "4. %d STEPS, RISE %.2f," % (N_STEPS, RISE), "   PITCH %.2f, ROUND A NEWEL" % PITCH,
         "5. 8-BAY CAST-IRON LANTERN,", "   DIAMOND ASTRAGALS",
         "6. LENS ON PEDESTAL, LAMP", "   AT FOCAL PLANE +%.2f" % Z_F]
for i, s in enumerate(notes):
    bp.text(s, NX, 206 + i * 26, 12.5, "ls")
TBX, TBY, TBW = 1440, 900, 428
bp.table(TBX, TBY, [TBW], [52, 26, 26, 26], pen="thin", outer="thick")
title = "LIGHTHOUSE · ELEVATION & SECTION"
bp.text(title, TBX + TBW / 2, TBY + 26, min(22.0, (TBW - 26) / bp.text_width(title, 1.0)), "mm", pen=2.3)
for j, s in enumerate(["CLASSIC MASONRY TOWER WITH CAST-IRON LANTERN",
                       "DIMENSIONS IN METRES · DRAWN TO GRAPHIC SCALES",
                       "DETAIL 1 ENLARGED 2.5 ×      SHEET 1 OF 1"]):
    bp.text(s, TBX + 12, TBY + 52 + 26 * j + 13, min(12.5, (TBW - 24) / bp.text_width(s, 1.0)), "lm")

bp.save(str(OUT))
vi.previews(OUT)
for p in HERE.iterdir():
    p.chmod(0o644)
HERE.chmod(0o755)

a = np.asarray(Image.open(OUT).convert("RGB")).astype(float)
b = 40
strip = np.concatenate([a[:b].reshape(-1, 3), a[-b:].reshape(-1, 3), a[:, :b].reshape(-1, 3), a[:, -b:].reshape(-1, 3)])
print("border strip mean RGB:", strip.mean(0).round(1), " corners:", [a[y, x].round(0).tolist() for y in (0, -1) for x in (0, -1)])
print("done in %.1f s" % (time.time() - t0))

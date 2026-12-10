"""Flat-port refraction for underwater cameras -- an engineering sheet in the blueprint style.

Regenerate (one command, ~10 s on CPU):
    TMPDIR=~/.cache/projecthub-visual/tmp ~/.cache/projecthub-visual/venv/bin/python make_flat_port_blueprint.py
Data sources: none external. Every number on the sheet is computed below from Snell's law with
    d = 0.10 m (camera centre to port), Z = 2.0 m (depth from camera centre), n = 1.333 (water / air), thin port.
    pinhole x = Z tan(theta_a); true x = d tan(theta_a) + (Z - d) tan(theta_w), sin(theta_w) = sin(theta_a) / n;
    lateral error = pinhole x - true x.
Seed: Blueprint(seed=7) (paper fields, lamp, fibres, red-pencil jitter). Deterministic.

Composition plan:
  claim   : a flat port bends every off-axis ray toward the axis, so the in-air pinhole model over-predicts lateral
            position -- the error grows quickly with angle (0.425 m at 35 deg, 2 m deep).
  focal   : the two points on the object plane and the red error dimension between them.
  reading : section A-A (housing -> port -> dashed straight ray vs solid refracted ray -> object plane) ->
            detail 1 (Snell at the port) -> error table -> title block.
  accent  : the ONLY red (palette 'redline' = intervene) is the lateral-error dimension and its figure.
"""
import os
import sys
import time
from pathlib import Path

import numpy as np

os.environ.setdefault("TMPDIR", str(Path.home() / ".cache/projecthub-visual/tmp"))
sys.path.insert(0, "/home/nadavo/project-hub/skills/visual-communication/components")
import vc_illustrate as vi  # noqa: E402  (puts the engines on sys.path)
import blueprint as bpmod  # noqa: E402
from blueprint import Blueprint, _A  # noqa: E402

HERE = Path(__file__).resolve().parent
SLUG = "flat_port_blueprint"
OUT = HERE / f"{SLUG}.png"
STAGES = Path.home() / ".cache/projecthub-visual/tmp/illu/blueprint/stages"
SEED = 7
t0 = time.time()

# ------------------------------------------------------------------ physics (computed, never hard-coded)
D_PORT, Z_DEPTH, N_W = 0.10, 2.0, 1.333
ANGLES = (10, 20, 30, 35, 40)
DRAWN = 35                                          # the ray drawn in section A-A


def refract(theta_a_deg, d=D_PORT, Z=Z_DEPTH, n=N_W):
    ta = np.radians(theta_a_deg)
    tw = np.arcsin(np.sin(ta) / n)
    x_pin = Z * np.tan(ta)
    x_true = d * np.tan(ta) + (Z - d) * np.tan(tw)
    return dict(ta=theta_a_deg, tw=np.degrees(tw), x_pin=x_pin, x_true=x_true, err=x_pin - x_true)


ROWS = [refract(a) for a in ANGLES]
R = refract(DRAWN)
assert abs(refract(35)["tw"] - 25.49) < 0.01 and abs(refract(35)["err"] - 0.425) < 0.001
assert abs(refract(40)["tw"] - 28.83) < 0.01 and abs(refract(40)["err"] - 0.549) < 0.001

# ------------------------------------------------------------------ research preset (vs upstream defaults)
pal = vi.palette("blueprint")
bpmod.RED = np.array([int(pal["redline"][i:i + 2], 16) / 255 for i in (1, 3, 5)], np.float32)   # accent = intervene
bpmod.GLYPHS["Θ"] = (4.0, [_A(2.0, 3, 2.0, 3, 0, 360, 34), [(0.7, 3), (3.3, 3)]])                 # theta for the stroke font
bpmod.GLYPHS["−"] = bpmod.GLYPHS["-"]


class ResearchBlueprint(Blueprint):
    """Same print model; no pen starvation, half the coating streaks / wash runs, half the lamp falloff."""

    def _fields(self):
        if self._F is not None:
            return self._F
        F = super()._fields()
        F["skip"] = F["skip"] * 0.0                       # upstream: lines randomly lose 45 % ink -> text drop-outs
        F["coat"] = 1.0 - 0.5 * (1.0 - F["coat"])         # upstream streak 0.035, mottle 0.07, runs 0.10 -> halved
        F["lamp"] = 1.0 - 0.5 * (1.0 - F["lamp"])         # mild lamp falloff (upstream 0.30 r^2 -> ~0.15 r^2)
        return F


bp = ResearchBlueprint(1920, 1080, seed=SEED)
bp.expose(time=1.0, contact=0.5)                     # upstream contact 1.0: softer line edges -> crisper lettering


def sub_text(s, x, y, size, anchor="ls", rot=0.0, red=False):
    """stroke-font lettering with '_X' subscripts (e.g. 'SIN Θ_A'); anchor l/m/r + s (baseline) / m"""
    parts, i = [], 0
    while i < len(s):
        if s[i] == "_" and i + 1 < len(s):
            parts.append((s[i + 1], True)); i += 2
        else:
            j = i
            while j < len(s) and s[j] != "_":
                j += 1
            parts.append((s[i:j], False)); i = j
    ss = size * 0.72
    widths = [bp.text_width(p, ss if sb else size) + (size * 0.08 if sb else 0) for p, sb in parts]
    gaps = [size * 0.06 if k else 0 for k in range(len(parts))]
    total = sum(widths) + sum(gaps)
    c, sn = np.cos(np.radians(rot)), np.sin(np.radians(rot))
    ox = {"l": 0.0, "m": -total / 2, "r": -total}[anchor[0]]
    oy = {"s": 0.0, "m": size / 2}[anchor[1]]
    cx = ox
    for (p, sb), w, g in zip(parts, widths, gaps):
        cx += g
        lx, ly = cx + (size * 0.04 if sb else 0), oy + (size * 0.28 if sb else 0)
        px, py = x + lx * c + ly * sn, y - lx * sn + ly * c
        (red_text if red else bp.text)(p, px, py, ss if sb else size, anchor="ls", rot=rot)
        cx += w
    return total


def red_text(s, x, y, size=18, anchor="ls", rot=0.0, width=2.4):
    """red wax pencil in the same single-stroke capitals (the engine's red_text needs a hand font we lack)"""
    k = size / 6.0
    wpx = bp.text_width(s, size)
    ax = {"l": 0.0, "m": -wpx / 2, "r": -wpx}[anchor[0]]
    ay = {"s": -6 * k, "m": -3 * k, "t": 0.0}[anchor[1]]
    c, sn = np.cos(np.radians(rot)), np.sin(np.radians(rot))
    cx = 0.0
    for ch in s.upper():
        gw, polys = bpmod._glyph_polys(ch)
        for P in polys:
            pts = [(x + (cx + u * k + ax) * c + (v * k + ay) * sn, y - (cx + u * k + ax) * sn + (v * k + ay) * c)
                   for u, v in P]
            if len(P) == 2 and np.hypot(*(P[1] - P[0])) < 0.2:
                px, py = pts[0]
                bp.dr.ellipse(((px - 1.8) * 2, (py - 1.8) * 2, (px + 1.8) * 2, (py + 1.8) * 2), fill=255)
            else:
                bp.red(pts, width, smooth=False)
        cx += gw * k + 0.22 * size


def red_arrow(tip, direction, size=14):
    u = np.asarray(direction, float); u /= np.linalg.norm(u); n = np.array([-u[1], u[0]])
    tip = np.asarray(tip, float); back = tip - u * size
    bp.red([back + n * size * 0.32, tip, back - n * size * 0.32], 2.4, smooth=False)


# ------------------------------------------------------------------ sheet layout (px); section A-A drawn to scale
S = 470.0                                   # px per metre, BOTH axes (no compression of Z)
CX, AY = 170.0, 800.0                       # camera centre on the page, optical axis y
X = lambda z: CX + z * S                    # depth (m) -> page x
Y = lambda x: AY - x * S                    # lateral (m) -> page y
PX = X(D_PORT)                              # port plane
ZX = X(Z_DEPTH)                             # object plane
HW, WALL, BACK = 0.10, 0.014, 0.16          # housing inner half-height, wall, back of housing behind centre (m)
P_hit = (PX, Y(D_PORT * np.tan(np.radians(DRAWN))))
P_pin = (ZX, Y(R["x_pin"]))
P_true = (ZX, Y(R["x_true"]))
tw_r = np.radians(R["tw"]); ta_r = np.radians(DRAWN)

# ================================================================== stage 1: lines
bp.box(36, 28, 1884, 990, "heavy")
bp.box(44, 36, 1876, 982, "fine")
# housing in section: top wall, bottom wall, back wall (cut -> hatched), port flange stubs
x_back = X(-BACK)
walls = [
    [(x_back, Y(HW + WALL)), (PX, Y(HW + WALL)), (PX, Y(HW)), (x_back + WALL * S, Y(HW)), (x_back + WALL * S, Y(-HW)),
     (PX, Y(-HW)), (PX, Y(-HW - WALL)), (x_back, Y(-HW - WALL))],
]
bp.line(walls[0], "thick", closed=True)
bp.hatch(walls, angle=45, spacing=5.5)
bp.line([(PX, Y(HW + WALL + 0.012)), (PX, Y(-HW - WALL - 0.012))], "heavy")            # thin flat port
# camera body + lens barrel behind the centre of projection
bp.box(X(-0.125), Y(0.05), X(-0.045), Y(-0.05), "medium")
bp.line([(X(-0.045), Y(0.032)), (X(-0.012), Y(0.032)), (X(-0.012), Y(-0.032)), (X(-0.045), Y(-0.032))], "medium")
bp.circle(CX, AY, 5, "thin")
bp.dot(CX, AY, 2.2)
# optical axis and object plane
bp.centerline([(x_back - 30, AY), (ZX + 40, AY)])
bp.line([(ZX, AY + 30), (ZX, Y(R["x_pin"] + 0.12))], "thin")
# pinhole straight ray (dashed) and the true refracted ray
bp.dashed([(CX, AY), P_pin], "medium", dash=(14, 7))
bp.line([(CX, AY), P_hit, P_true], "thick")
bp.line([(P_hit[0] - 34, P_hit[1]), (P_hit[0] + 150, P_hit[1])], "fine", pool=False)    # port normal at the hit point
bp.circle(*P_pin, 7, "medium")
bp.dot(*P_true, 6.5)
# water symbol (three ruled dashes, shortening)
for wx, wy in ((520, 720), (880, 680), (360, 560)):
    for j, L in enumerate((48, 32, 16)):
        bp.line([(wx - L / 2, wy + j * 8), (wx + L / 2, wy + j * 8)], "thin", pool=False)
bp.stage("lines")

# ================================================================== stage 2: dimensions, lettering, detail, table
F = 16                                       # body lettering cap height (px at 1920)
bp.view_title(420, 82, "SECTION A-A", sub="DRAWN TO SCALE, BOTH AXES EQUAL", size=26)
bp.scale_bar(230, 168, S, units=(0, 0.25, 0.5, 0.75, 1.0), sub=5, label="GRAPHIC SCALE  (METRES)", size=20, h=10)
sx0 = 230 - 0.25 * S                        # unlabel the subdivided segment left of 0 (its "0.25" read as negative)
bp.erase([(sx0 - 30, 168 - 26), (sx0 + 30, 168 - 26), (sx0 + 30, 168 - 4), (sx0 - 30, 168 - 4)])
notes = ["AIR INSIDE HOUSING   N = 1.000", "WATER OUTSIDE   N = 1.333",
         "DASHED: IN-AIR PINHOLE (STRAIGHT RAY)", "SOLID: TRUE RAY, REFRACTED AT PORT"]
for i, s in enumerate(notes):
    bp.text(s, 110, 262 + i * 30, F)
# d and Z dimensions below the housing
bp.dim((CX, AY + 40), (PX, AY + 40), -45, text="", size=14)
bp.text("D = %.2f" % D_PORT, CX - 14, AY + 92, F, "rs")
bp.dim((CX, AY + 40), (ZX, AY + 40), -110, text="Z = %.2f" % Z_DEPTH, size=F)
# lateral positions on the object plane (to the right of it)
bp.dim((ZX, AY), (ZX, P_true[1]), -42, text="%.3f" % R["x_true"], size=F)
bp.dim((ZX, AY), (ZX, P_pin[1]), -100, text="%.3f" % R["x_pin"], size=F)
bp.text("OBJECT PLANE  Z = %.2f" % Z_DEPTH, ZX - 12, AY + 62, F, "rs")
# angles: theta_a at the centre, theta_w at the port (main view); clean version in detail 1
bp.arc(CX, AY, 30, 0, DRAWN, "thin")
bp.leader([(CX + 30 * np.cos(ta_r / 2), AY - 30 * np.sin(ta_r / 2)), (CX - 10, AY - 92)], "", F)
sub_text("Θ_A = %g°" % DRAWN, CX - 26, AY - 86, F, "ls")
bp.arc(P_hit[0], P_hit[1], 125, 0, R["tw"], "thin")
sub_text("Θ_W = %.2f°" % R["tw"], P_hit[0] + 142, P_hit[1] + 8, F, "ls")
# point and ray labels
bp.leader([(P_pin[0] - 6, P_pin[1] - 6), (P_pin[0] - 70, P_pin[1] - 60)], "IN-AIR PINHOLE POINT", F, end="dot")
bp.leader([(P_true[0] - 5, P_true[1] + 5), (P_true[0] - 70, P_true[1] + 150)], "TRUE POINT", F, end="dot")
mid = 0.50
mx, my = CX + (P_pin[0] - CX) * mid, AY + (P_pin[1] - AY) * mid
sub_text("PINHOLE ASSUMPTION: X = Z TAN Θ_A", mx - 14 * np.sin(ta_r), my - 14 * np.cos(ta_r), F, "ms", rot=DRAWN)
mx, my = P_hit[0] + (P_true[0] - P_hit[0]) * 0.52, P_hit[1] + (P_true[1] - P_hit[1]) * 0.52
bp.text("TRUE RAY, BENT AT THE PORT", mx + 34 * np.sin(tw_r), my + 34 * np.cos(tw_r), F, "ms", rot=R["tw"])
bp.leader([(PX + 2, Y(-HW - WALL - 0.014)), (PX + 46, AY + 86)], "FLAT PORT (THIN)", F, end="arrow")
# detail callout on the main view
bp.circle(PX, P_hit[1], 26, "thin", dash=(6, 4))
bp.leader([(PX + 18, P_hit[1] - 19), (PX + 60, P_hit[1] - 120)], "", F)
bp.bubble(PX + 80, P_hit[1] - 130, 20, "1", size=18)

# ---- detail 1: Snell at the port, enlarged (angles true, lengths not to scale)
DX, DY, L = 1475.0, 290.0, 175.0
bp.view_title(1575, 82, "DETAIL 1  AT PORT", sub="ENLARGED, NOT TO SCALE", size=22, bubble=("1",))
bp.line([(DX, DY - 150), (DX, DY + 150)], "heavy")
bp.centerline([(DX - L - 10, DY), (DX + L + 120, DY)])
pa = (DX - L * np.cos(ta_r), DY + L * np.sin(ta_r))
pw = (DX + L * 1.5 * np.cos(tw_r), DY - L * 1.5 * np.sin(tw_r))
ps = (DX + L * 1.5 * np.cos(ta_r), DY - L * 1.5 * np.sin(ta_r))
bp.line([pa, (DX, DY), pw], "thick")
bp.arrowhead(pw, (np.cos(tw_r), -np.sin(tw_r)), 14)
bp.dashed([(DX, DY), ps], "medium", dash=(12, 6))
bp.arc(DX, DY, 95, 180, 180 + DRAWN, "thin")
bp.arc(DX, DY, 120, 0, R["tw"], "thin")
sub_text("Θ_A", DX - 150, DY + 46, 20, "ls")
sub_text("Θ_W", DX + 128, DY - 18, 20, "ls")
bp.text("AIR", DX - 24, DY - 120, 18, "rs")
bp.text("WATER", DX + 24, DY + 140, 18, "ls")
sub_text("SIN Θ_A = N SIN Θ_W", 1575, 488, 24, "ms")
sub_text("N = %.3f    Θ_A = %g°  →  Θ_W = %.2f°" % (N_W, DRAWN, R["tw"]), 1575, 526, F, "ms")

# ---- error table (computed)
bp.text("LATERAL ERROR AT Z = %.2f M, D = %.2f M" % (Z_DEPTH, D_PORT), 1575, 572, F, "ms")
widths, hdr, rh = [96, 108, 118, 118, 118], 34, 29
cells = bp.table(1575 - sum(widths) / 2, 584, widths, [hdr] + [rh] * len(ROWS), pen="thin", outer="medium")
heads = ["Θ_A °", "Θ_W °", "PINHOLE X", "TRUE X", "ERROR"]
for (x0, y0, x1, y1), h in zip(cells[0], heads):
    sub_text(h, (x0 + x1) / 2, (y0 + y1) / 2, 14, "mm")
for row, r in zip(cells[1:], ROWS):
    vals = ["%g" % r["ta"], "%.2f" % r["tw"], "%.3f" % r["x_pin"], "%.3f" % r["x_true"], "%.3f" % r["err"]]
    for (x0, y0, x1, y1), v in zip(row, vals):
        bp.text(v, (x0 + x1) / 2, (y0 + y1) / 2, 14, "mm")
bp.text("METRES; ERROR = PINHOLE X − TRUE X\nEACH COLUMN ROUNDED INDEPENDENTLY", 1575, 584 + hdr + rh * len(ROWS) + 24 + 14 * 1.6,
        14, "ms", line_gap=1.6)

# ---- title block
TBX, TBW = 1252, 616
bp.table(TBX, 832, [TBW], [44, 27, 27, 27, 27], pen="thin", outer="thick")
bp.text("FLAT-PORT REFRACTION · SECTION A-A", TBX + TBW / 2, 854, 22, "mm", pen=2.4)
for j, s in enumerate(["THIN PORT, GLASS THICKNESS IGNORED; Z FROM CAMERA CENTRE",
                       "ERRORS COMPUTED FROM SNELL'S LAW, N = 1.333",
                       "ILLUSTRATIVE DRAWING OF GENERIC GEOMETRY",
                       "SCALE: GRAPHIC (SECTION A-A)   DETAIL 1: NTS   SHEET 1 OF 1"]):
    bp.text(s, TBX + 12, 876 + 27 * j + 13.5, min(14.0, (TBW - 24) / bp.text_width(s, 1.0)), "lm")
bp.stage("dimensions")

# ================================================================== stage 3: redline -- the lateral error
ex = ZX - 26
bp.red([(ex, P_true[1] + 2), (ex, P_pin[1] - 2)], 3.0, smooth=False)
bp.red([(ZX - 4, P_true[1]), (ex - 12, P_true[1])], 2.0, smooth=False)
bp.red([(ZX - 8, P_pin[1]), (ex - 12, P_pin[1])], 2.0, smooth=False)
red_arrow((ex, P_pin[1] + 1), (0, -1)); red_arrow((ex, P_true[1] - 1), (0, 1))
dashed_y = lambda x: AY - (x - CX) * np.tan(ta_r)
num, lab = "%.3f M" % R["err"], "LATERAL ERROR"                 # stacked under the dashed ray, inside the wedge
xr = ex - 16
b1 = dashed_y(xr - bp.text_width(num, 24)) + 10 + 24
b2 = max(b1 + 30, dashed_y(xr - bp.text_width(lab, 18)) + 10 + 18)
red_text(num, xr, b1, 24, "rs", width=2.8)
red_text(lab, xr, b2, 18, "rs")

import shutil
shutil.rmtree(STAGES, ignore_errors=True)
bp.save(str(OUT), stages_dir=str(STAGES))
vi.badge(OUT, "illustrative drawing · errors computed (Snell, n = 1.333)", corner="br")
vi.previews(OUT)
STAGES.mkdir(parents=True, exist_ok=True)
gif = vi.stages_gif(STAGES, HERE / f"{SLUG}.gif", width=960)


def red_safe_gif(stages_dir, out_gif, width=960, hold_ms=900, final_hold_ms=2600):
    """vi.stages_gif's shared median-cut palette turns the thin red pencil grey-blue (upstream failure table):
    238 colours from all frames + 17 cut from the red pixels alone, as upstream make_gif_bp.py does."""
    from PIL import Image
    ims = []
    for f in sorted(Path(stages_dir).glob("*.png")):
        im = Image.open(f).convert("RGB")
        ims.append(im.resize((width, round(im.height * width / im.width)), Image.LANCZOS))
    strip = Image.new("RGB", (width, sum(i.height for i in ims)))
    for k, i in enumerate(ims):
        strip.paste(i, (0, k * ims[0].height))
    base = strip.quantize(colors=238, method=Image.Quantize.MEDIANCUT).getpalette()[:238 * 3]
    a = np.asarray(ims[-1]).reshape(-1, 3).astype(int)
    reds = a[(a[:, 0] > a[:, 2] + 30) & (a[:, 0] > 90)]
    rim = Image.fromarray(reds.reshape(-1, 1, 3).astype(np.uint8))
    extra = rim.quantize(colors=17, method=Image.Quantize.MEDIANCUT).getpalette()[:17 * 3]
    pal = Image.new("P", (1, 1)); pal.putpalette(base + extra + [0] * (768 - len(base) - len(extra)))
    q = [i.quantize(palette=pal, dither=Image.Dither.FLOYDSTEINBERG) for i in ims]
    q[0].save(out_gif, save_all=True, append_images=q[1:], duration=[hold_ms] * (len(q) - 1) + [final_hold_ms],
              loop=0, optimize=True)


red_safe_gif(STAGES, HERE / f"{SLUG}.gif")
for p in HERE.iterdir():
    p.chmod(0o644)
HERE.chmod(0o755)
print("rows:", [(r["ta"], round(r["tw"], 2), round(r["err"], 4)) for r in ROWS])
print("done in %.1f s" % (time.time() - t0))

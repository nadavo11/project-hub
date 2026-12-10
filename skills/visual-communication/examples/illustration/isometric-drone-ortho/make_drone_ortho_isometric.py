"""Isometric 2.5D diorama: "Where is this view on the map?" -- aerial cross-view localization (OrthoTrack).

Regenerate (one command, ~20 s on CPU; writes PNG, previews, GIF + MP4 next to this script):
    TMPDIR=~/.cache/projecthub-visual/tmp ~/.cache/projecthub-visual/venv/bin/python make_drone_ortho_isometric.py [OUT_DIR]

Data sources (all read from ~/localization-models/data/orthotrack-official-test/):
  scenes/estrel/dop/2025.jpg      real orthophoto (DOP, GeoBasis-DE/LGB dl-de/by-2-0, captured 2025-08-12), 5596x5138 px
  scenes/estrel/meta.json         orthophoto bounds (local metres) and GSD 0.2 m/px, vertical FOV
  scenes/estrel/intrinsics.json   fx, fy, cx, cy of the query camera (1920x1080)
  scenes/estrel/poses.csv         ground-truth camera pose of frame 887 (position + wxyz quaternion, OpenCV camera axes)
  scenes/estrel/dsm.npz           surface heights: footprint ground plane = median DSM height inside the footprint
  scenes/estrel/video.mp4         the query frame 887 itself (extracted with ffmpeg)
  outputs/estrel/results.csv      OrthoTrack run (imported run 449e7552...): frame 887 estimated x, y and 2D error
Seed: Isometric(seed=7). Nothing random is drawn besides the engine's slab strata phase.

Composition plan
  claim:   a drone frame is localized by finding its footprint on a geo-referenced orthophoto.
  focal:   the accent (intervene) frustum from the drone camera down to its real ground footprint on the map.
  reading: title (top-left) -> drone + frustum -> highlighted footprint -> query card (the real frame) ->
           map card (tile size/GSD) -> output card (estimated position, reported error).
  accent:  only the query view: frustum edges, frustum veil, footprint outline, query-card spine.
           Map = input blue, estimated position = output green.
"""
import csv
import io
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, "/home/nadavo/project-hub/skills/visual-communication/components")
import vc_illustrate as vi  # noqa: E402  (puts the engines on sys.path)
from core import load_font  # noqa: E402
from isometric import Isometric, _tex, _c  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE
SLUG = "drone_ortho_isometric"
DATA = Path.home() / "localization-models/data/orthotrack-official-test"
SCENE, RUN = DATA / "scenes/estrel", DATA / "outputs/estrel"
FRAME = 887                                   # an accepted OrthoTrack keyframe with a steep (~46 deg) view
SEED = 7
t0 = time.time()
pal = vi.palette("isometric")
ACC, BLUE, GREEN, INKC, MUTED = pal["intervene"], pal["input"], pal["output"], pal["ink"], pal["muted"]

# ------------------------------------------------------------------ real data
meta = json.loads((SCENE / "meta.json").read_text())
dop = meta["dops"]["dop_2025"]
xmin, ymin, xmax, ymax = dop["bounds"]                       # local metres (easting, northing offsets)
GSD, PW, PH = dop["gsd"], dop["width"], dop["height"]
W_m, H_m = PW * GSD, PH * GSD                                  # 1119.2 x 1027.6 m
K = json.loads((SCENE / "intrinsics.json").read_text())
pose = next(r for r in csv.DictReader(open(SCENE / "poses.csv")) if int(r["frame_id"]) == FRAME)
res = next(r for r in csv.DictReader(open(RUN / "results.csv")) if int(r["frame_id"]) == FRAME)
assert res["is_keyframe"] == "True" and res["success"] == "True"


def rotation(q):                                               # wxyz -> camera-to-world (drone_loc/geometry.py)
    w, x, y, z = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


Cm = np.array([float(pose[k]) for k in "xyz"])
Rc = rotation([float(pose[k]) for k in ("qw", "qx", "qy", "qz")])
assert Rc[2, 2] < -0.5                                         # OpenCV axes: +z forward points down


def footprint(zg):
    pts = []
    for u, v in [(0, 0), (K["width"], 0), (K["width"], K["height"]), (0, K["height"])]:
        d = Rc @ np.array([(u - K["cx"]) / K["fx"], (v - K["cy"]) / K["fy"], 1.0])
        pts.append(Cm + (zg - Cm[2]) / d[2] * d)
    return np.array(pts)


dsm = np.load(SCENE / "dsm.npz")
Hd, gd = dsm["height"], float(dsm["gsd"])
fp = footprint(0.0)
cc, rr = np.meshgrid(np.arange(0, Hd.shape[1], 10), np.arange(0, Hd.shape[0], 10))
ex, ny = xmin + (cc + 0.5) * gd, ymax - (rr + 0.5) * gd


def inside(px, py, quad):
    s = []
    for k in range(4):
        (ax, ay), (bx, by) = quad[k, :2], quad[(k + 1) % 4, :2]
        s.append((bx - ax) * (py - ay) - (by - ay) * (px - ax))
    s = np.stack(s)
    return (s >= 0).all(0) | (s <= 0).all(0)


zg = float(np.median(Hd[rr, cc][inside(ex, ny, fp)]))
fp = footprint(zg)
fp_area = 0.5 * abs(sum(fp[k, 0] * fp[(k + 1) % 4, 1] - fp[(k + 1) % 4, 0] * fp[k, 1] for k in range(4)))
alt = Cm[2] - zg
print(f"footprint ground z={zg:.2f} m, area={fp_area / 1e4:.1f} ha, camera {alt:.0f} m above it")

# ------------------------------------------------------------------ map metres -> diorama world
# The map is turned 180 deg on the slab (a rotation, never a mirror): world x = -east, world y = -north. With the
# isometric camera this puts the drone at the back right and its westward view towards the front left, so the
# drone's nadir and the frustum never overlap on screen. North points along world -y (upper left).
U = 112.0                                                      # metres per world unit (true scale, incl. height)
LX, LY = W_m / U, H_m / U


def w(e, n, z=None):
    return np.array([(xmax - e) / U, (ymax - n) / U, 0.0 if z is None else (z - zg) / U])


def uv(P):                                                     # world point -> orthophoto (u right, v down)
    return 1.0 - P[:, 0] * U / W_m, P[:, 1] * U / H_m


tex = np.asarray(Image.open(SCENE / dop["file"]).convert("RGB").resize((2400, round(2400 * PH / PW)),
                                                                        Image.LANCZOS), np.float32) / 255
frame_png = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(SCENE / "video.mp4"), "-vf",
                            f"select=eq(n\\,{FRAME})", "-vframes", "1", "-f", "image2pipe", "-vcodec", "png", "-"],
                           capture_output=True, check=True).stdout
q_img = Image.open(io.BytesIO(frame_png)).convert("RGB")

# ------------------------------------------------------------------ scene
iso = Isometric(1920, 1080, seed=SEED, scale=74, look=(LX / 2, LY / 2, 0.6), at=(0.50, 0.56),
                bounds=(-2, -2, -1.6, LX + 2, LY + 2, 4.5))
iso.backdrop(pal["sky_top"], pal["sky_bottom"], "#fbfcff")       # neutral sky (research preset)
iso.text("AERIAL CROSS-VIEW LOCALIZATION", 96, 104, 20, MUTED, font="sans_bold", spacing=4.0)
iso.text("Where is this view on the map?", 92, 166, 50, INKC, font="sans_bold")
iso.rule(96, 192, 160, 192, MUTED, 4)                         # accent is reserved for the query view
iso.text("A drone frame is registered to a geo-referenced orthophoto:", 96, 232, 23, MUTED, font="sans")
iso.text("its camera footprint fixes the drone's (x, y) on the map.", 96, 264, 23, MUTED, font="sans")

def hull2d(pts):                                               # monotone-chain convex hull of screen points
    P = sorted(map(tuple, pts))
    def half(seq):
        h = []
        for p in seq:
            while len(h) >= 2 and (h[-1][0] - h[-2][0]) * (p[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (p[0] - h[-2][0]) <= 0:
                h.pop()
            h.append(p)
        return h
    return half(P)[:-1] + half(P[::-1])[:-1]


WASH, WASH_K = _c("#f3f1fa"), 0.34


def strata_or_map(P, n, t, layers=(("#f1dccb", 0.06), ("#dccff1", 0.30), ("#cdbfec", 0.30), ("#bfb0e6", 0.5))):
    col = np.stack([_c(c) for c, _ in layers])
    edges = np.cumsum([h for _, h in layers])
    depth = -P[:, 2]
    k = np.zeros(len(P), np.int32)
    for e in edges[:-1]:
        k += depth > e
    side = col[np.minimum(k, len(col) - 1)]
    u, v = uv(P)
    top = _tex(tex, u, v) * (1 - WASH_K) + WASH * WASH_K          # light pastel wash outside the footprint
    return np.where(n[:, 2:3] > 0.5, top, side)


iso.box(0, 0, -0.95, LX, LY, 0.0, pal["slab"], bevel=0.05, paint=strata_or_map)
iso.stage("slab")

# ------------------------------------------------------------------ drone + frustum
# true camera position and orientation from poses.csv; the drone body is an icon, not to scale
NOSHADE = dict(cast=False, ao=False)                          # drone/frustum must not darken the map texture
cam = w(Cm[0], Cm[1], Cm[2])
gnd = np.array([w(p[0], p[1]) for p in fp])
fwd = np.array([-Rc[0, 2], -Rc[1, 2], Rc[2, 2]])              # optical axis in world (map turned 180 deg)
yaw = np.degrees(np.arctan2(fwd[1], fwd[0]))
depression = np.degrees(np.arcsin(-fwd[2]))                   # optical axis below the horizon
for g in gnd:
    iso.tube(cam, g, 0.026, ACC, **NOSHADE)
body = cam + np.array([0, 0, 0.16])
iso.obox(body, (0.42, 0.26, 0.09), yaw=yaw, colour="#fbfaf8", bevel=0.02, **NOSHADE)
for a in (45, 135, 225, 315):
    d = np.array([np.cos(np.radians(a + yaw)), np.sin(np.radians(a + yaw)), 0])
    tip = body + d * 0.40 + np.array([0, 0, 0.04])
    iso.tube(body, tip, 0.022, "#e9e5f3", **NOSHADE)
    iso.cylinder(tip[0], tip[1], tip[2], tip[2] + 0.025, 0.19, "#d9d3ea", **NOSHADE)
iso.tube(body - np.array([0, 0, 0.03]), cam, 0.014, "#c9c2de", **NOSHADE)
iso.obox(cam, (0.17, 0.12, 0.12), yaw=yaw, pitch=depression, colour=ACC, bevel=0.012, **NOSHADE)
# translucent frustum veil: the engine has no transparency, so tint the frustum's screen hull minus the footprint
# (nothing stands in front of the frustum, so a 2D tint is exact). Applied to every later stage too.
veil = {"hull": hull2d([iso.iso(*cam)] + [iso.iso(*g) for g in gnd]), "hole": None,
        "alpha": 0.17}
_draw_overlays = iso._draw_overlays


def _draw_with_veil(img):
    img = _draw_overlays(img)
    mask = Image.new("L", img.size, 0); md = ImageDraw.Draw(mask)
    md.polygon(veil["hull"], fill=int(255 * veil["alpha"]))
    if veil["hole"]: md.polygon(veil["hole"], fill=0)
    return Image.composite(Image.new("RGB", img.size, ACC), img, mask)


iso._draw_overlays = _draw_with_veil
iso.stage("frustum")


# ------------------------------------------------------------------ footprint
# a plate just above the map, painted with the same orthophoto in full colour, with an accent outline
def fp_paint(P, n, t):
    u, v = uv(P)
    c = _tex(tex, u, v)
    d = np.full(len(P), np.inf)
    for k in range(4):
        a, b = gnd[k, :2], gnd[(k + 1) % 4, :2]
        ab = b - a; ap = P[:, :2] - a
        s = np.clip((ap @ ab) / (ab @ ab), 0, 1)
        d = np.minimum(d, np.hypot(*(ap - s[:, None] * ab).T))
    edge = (d < 0.06)[:, None]
    return np.where(edge | (n[:, 2:3] < 0.5), _c(ACC), c)


iso.prism(gnd[:, :2], -0.02, 0.006, ACC, paint=fp_paint, **NOSHADE)
veil["hole"] = [iso.iso(*g) for g in gnd]                     # the footprint itself stays untinted
iso.stage("footprint")


# ------------------------------------------------------------------ data cards
def card_tex(w_, h_, title, accent, value=None, unit=None, notes=(), image=None, ppu=180):
    TW, TH = int(w_ * ppu), int(h_ * ppu)
    im = Image.new("RGBA", (TW, TH), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    A = tuple(int(c * 255) for c in _c(accent)) + (255,)
    Kc = tuple(int(c * 255) for c in _c(INKC)) + (255,); Mc = tuple(int(c * 255) for c in _c(MUTED)) + (255,)
    U_ = lambda v: int(v * ppu)
    d.rectangle([0, 0, U_(0.07), TH], fill=A)
    x0, m = U_(0.28), U_(0.2)
    def fits(text, font, x):
        assert x + d.textlength(text, font=font) <= TW - U_(0.12), f"{text!r} overflows the card"
    ft = load_font("sans_bold", U_(0.31)); fits(title, ft, x0)
    d.text((x0, m + U_(0.16)), title, font=ft, fill=A, anchor="lm")
    y = m + U_(0.48)
    if image is not None:
        iw = TW - x0 - m; ih = round(iw * image.height / image.width)
        im.paste(image.resize((iw, ih), Image.LANCZOS).convert("RGBA"), (x0, y))
        d.rectangle([x0, y, x0 + iw, y + ih], outline=A, width=U_(0.035))
        y += ih + U_(0.12)
    if value is not None:
        fv = load_font("geometric", U_(0.78))
        fu, xu = load_font("sans", U_(0.32)), x0 + d.textlength(value, font=fv) + U_(0.08)
        fits(unit, fu, xu)
        d.text((x0 - U_(0.02), y + U_(0.74)), value, font=fv, fill=Kc, anchor="ls")
        d.text((xu, y + U_(0.74)), unit, font=fu, fill=Mc, anchor="ls")
        y += U_(0.92)
    fn = load_font("sans", U_(0.25))
    for line in notes:
        fits(line, fn, x0)
        d.text((x0, y + U_(0.18)), line, font=fn, fill=Mc, anchor="lm"); y += U_(0.34)
    assert y <= TH, f"card {title!r} overflows"
    return np.asarray(im, np.float32) / 255


def panel(sx, sy, z, w_, h_, texture, accent, anchor, leader_from):
    """a card facing the viewer (yaw 45 deg: undistorted on screen), centred on screen point (sx, sy) at height z;
    a slim leader runs from `leader_from` (card face fraction u right, v down) to the world point `anchor`."""
    c = np.array(iso.unproject(sx, sy, z))
    ex_, ey_, ez_ = np.array([1, 1, 0]) / np.sqrt(2), np.array([-1, 1, 0]) / np.sqrt(2), np.array([0, 0, 1.0])
    thick = 0.05
    cp = _c("#fdfcff"); cedge = _c(accent) * 0.35 + cp * 0.65

    def paint(P, n, t):
        dd = P - c
        rgba = _tex(texture, dd @ ey_ / w_ + 0.5, 0.5 - dd @ ez_ / h_)
        col = rgba[:, :3] * rgba[:, 3:4] + cp * (1 - rgba[:, 3:4])
        return np.where((n @ ex_ > 0.9)[:, None], col, cedge)
    iso.obox(c, (thick, w_, h_), yaw=45, colour="#fdfcff", bevel=0.02, paint=paint, mat="card", **NOSHADE)
    s = c + ex_ * thick / 2 + ey_ * (leader_from[0] - 0.5) * w_ + ez_ * (0.5 - leader_from[1]) * h_
    a = np.asarray(anchor, np.float64)
    iso.tube(s, a, 0.013, "#7d74b0", **NOSHADE)
    iso.sphere(*a, 0.045, accent, **NOSHADE)
    iso.sphere(*s, 0.028, "#7d74b0", **NOSHADE)


est = w(float(res["est_x"]), float(res["est_y"]))
col_px, row_px = (float(res["est_x"]) - xmin) / GSD, (ymax - float(res["est_y"])) / GSD
herr = float(res["horizontal_error"])
# output marker: the estimated (x, y) on the map, with a plumb line up to the drone
iso.cylinder(est[0], est[1], 0.0, 0.04, 0.30, "#fbfaf8", **NOSHADE)
iso.cylinder(est[0], est[1], 0.04, 0.07, 0.21, GREEN, **NOSHADE)
iso.cylinder(est[0], est[1], 0.07, 0.08, 0.07, "#fbfaf8", **NOSHADE)
iso.tube(est + np.array([0, 0, 0.08]), cam - np.array([0, 0, 0.06]), 0.016, "#7d74b0", **NOSHADE)

q_tex = card_tex(6.0, 4.95, "QUERY  ·  drone view", ACC, image=q_img,
                 notes=(f"frame {FRAME}  ·  {alt:.0f} m up  ·  {depression:.0f}° below horizon",
                        f"vertical FOV {meta['fov_vertical']:.1f}°  ·  footprint {fp_area / 1e4:.1f} ha"))
panel(1555, 228, 3.2, 6.0, 4.95, q_tex, ACC, cam, (0.0, 0.9))
m_tex = card_tex(5.2, 2.55, "MAP  ·  orthophoto tile", BLUE, value=f"{W_m:.0f} × {H_m:.0f}", unit="m",
                 notes=(f"GSD {GSD:g} m/px  ·  {PW} × {PH} px", f"DOP flown {dop['capture_date']}"))
panel(300, 790, 1.0, 5.2, 2.55, m_tex, BLUE, (LX, 0.0, 0.0), (0.91, 0.0))   # leader up to the slab's left corner
o_tex = card_tex(5.2, 2.55, "OUTPUT  ·  (x, y) on map", GREEN, value=f"{col_px:.0f}, {row_px:.0f}",
                 unit="px", notes=(f"2D error {herr:.2f} m  (reported)", f"OrthoTrack run, keyframe {FRAME}"))
panel(1562, 478, 1.0, 5.2, 2.55, o_tex, GREEN, est + np.array([0, 0, 0.08]), (0.0, 0.5))  # just past the back-right edge: shortest leader
iso.stage("cards")

kx, ky, kz = iso.unproject(1700, 905, iso.floor)
iso.compass(kx, ky, kz, r=0.8, north=(0, -1), colour="#8a80b8")
png = OUT / f"{SLUG}.png"
stages = Path(os.environ.get("TMPDIR", str(Path.home() / ".cache/projecthub-visual/tmp"))) / f"{SLUG}_stages"
if stages.exists():
    for f in stages.iterdir(): f.unlink()
iso.save(str(png), stages_dir=str(stages))
BADGE = "real orthophoto, pose, footprint & query frame · drone icon not to scale"
vi.badge(png, BADGE, scale=0.8)
for f in sorted(stages.iterdir()):
    vi.badge(f, BADGE, scale=0.8)
vi.stages_gif(stages, OUT / f"{SLUG}.gif", width=960)
vi.previews(png)
print(f"render {time.time() - t0:.1f}s")

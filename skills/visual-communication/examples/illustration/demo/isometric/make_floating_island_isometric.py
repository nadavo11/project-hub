"""Isometric 2.5D demo: a cosy floating island café at dusk (showcase piece, no data, no claims).

Composition plan
  focal:   the little café at the back of a chunky grass-topped earth block, its windows glowing warm.
  reading: title (top-left) -> café + glowing windows -> stone path down to the front-left corner, lamp post,
           bench -> pond with lily pads (front-right) -> trees, windmill, flowers framing the corners.
  ground:  full-bleed twilight gradient (deep indigo -> violet -> peach), sparse stars in the upper sky,
           soft violet shadow on the invisible floor below; earth stalactites make the block float.

Regenerate (~1 min on CPU):
    TMPDIR=~/.cache/projecthub-visual/tmp ~/.cache/projecthub-visual/venv/bin/python make_floating_island_isometric.py
"""
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, "/home/nadavo/project-hub/skills/visual-communication/components")
import vc_illustrate as vi  # noqa: E402  (puts the engines on sys.path)
from isometric import Isometric, _c, _hash  # noqa: E402

HERE = Path(__file__).resolve().parent
SLUG = "floating_island_isometric"
SEED = 21
t0 = time.time()
W, H = 1680, 1050
N = 7.0                                                      # island is N x N world units

iso = Isometric(W, H, seed=SEED, scale=96, look=(N / 2, N / 2, -1.6), at=(0.585, 0.56),
                bounds=(-2, -2, -6.0, N + 2, N + 2, 3.6), floor=-7.5, sun=(0.30, -0.80, 0.40), record=False)

# ---- twilight lighting: dimmer warm-peach sun, violet sky ambient, violet bounce from below
iso.sun_c = np.array([1.0, 0.80, 0.66], np.float32) * 0.60
iso.sky_c = np.array([0.66, 0.64, 0.88], np.float32)
iso.hor_c = np.array([0.66, 0.58, 0.74], np.float32)
iso.gnd_c = np.array([0.56, 0.46, 0.62], np.float32)
iso.backdrop("#191a48", "#e0907a", "#7f63b8", centre=(N / 2, N / 2, -1.2))

GRASS, GRASS2 = "#97d39c", "#86c98f"
EARTH = (("#7fc287", 0.10), ("#d6a27c", 0.24), ("#c38b68", 0.30), ("#a8735a", 0.40))
WARM, WARM_HI = "#ffcf73", "#ffe3a3"
WALL, ROOF, TRIM = "#fbf3e6", "#e9806e", "#f2e3cf"
STONE, STONE_J = "#e4dccf", "#c9bfae"
WOOD, WOOD_D = "#c99572", "#a8785a"

# ---- 1. the floating block: grass top with soft mottling, layered earth walls, hanging earth cones
gcol, gcol2 = _c(GRASS), _c(GRASS2)
layer_c = np.stack([_c(c) for c, _ in EARTH]); edges = np.cumsum([h for _, h in EARTH])


def ground(P, n, t):
    s = P[:, 0] + P[:, 1]
    depth = -P[:, 2]
    k = np.zeros(len(P), np.int32)
    for li, e in enumerate(edges[:-1]):
        wav = 0.03 * np.sin(s * 1.9 + li) + 0.015 * np.sin(s * 5.1 + 2 * li)
        k += depth > e + wav
    side = layer_c[np.minimum(k, len(layer_c) - 1)]
    m = 0.5 + 0.5 * np.sin(P[:, 0] * 2.3 + np.sin(P[:, 1] * 1.7)) * np.sin(P[:, 1] * 2.1 + 0.6)
    tuft = _hash(np.floor(P[:, 0] * 9).astype(np.int64), np.floor(P[:, 1] * 9).astype(np.int64), SEED) > 0.965
    top = gcol * (1 - 0.6 * m[:, None]) + gcol2 * (0.6 * m[:, None])
    top = np.where(tuft[:, None], gcol2 * 0.96, top)
    return np.where(n[:, 2:3] > 0.5, top, side)


iso.box(0, 0, -1.05, N, N, 0.0, GRASS, bevel=0.07, paint=ground)
ROCK = np.stack([_c(c) for c in ("#b98463", "#a8735a", "#966552", "#82584c", "#6f4d48")])


def rock_bands(P, n, t):
    """the hanging underside: earth strata that darken with depth, gently wavy"""
    s = P[:, 0] - P[:, 1]
    d = -1.05 - P[:, 2] + 0.08 * np.sin(s * 2.1) + 0.05 * np.sin(s * 5.3 + 1.0)
    return ROCK[np.clip((d / 0.85).astype(int), 0, len(ROCK) - 1)]


for (x, y, r, apex) in [(3.5, 3.5, 3.3, -5.1), (2.1, 5.0, 1.7, -3.5), (5.0, 2.1, 1.8, -3.8),
                        (5.25, 5.25, 1.55, -3.3), (1.6, 1.6, 1.3, -2.6), (4.3, 4.8, 1.2, -4.1)]:
    iso.cylinder(x, y, apex, -1.0, 0.05, "#a8735a", r1=r, paint=rock_bands)
# two tiny floating rocks drifting beside the island
for (sx_, sy_, z, r, kind) in [(360, 700, -2.6, 0.55, "round"), (1480, 800, -3.6, 0.45, "pine")]:
    x, y, _ = iso.unproject(sx_, sy_, z)
    iso.box(x - r, y - r, z - 0.3 * r, x + r, y + r, z, GRASS, bevel=0.04, paint=ground)
    iso.cylinder(x, y, z - 2.4 * r, z - 0.28 * r, 0.03, "#a8735a", r1=r * 1.05, paint=rock_bands)
    iso.tree(x, y, z, 0.95 * r / 0.55, kind, colour="#9bd99a" if kind == "round" else "#7fc795")
iso.stage("block")

# ---- 2. stone path from the café door to the front-left edge, and a round pond with lily pads
cells = [(3.0 + 0.5 * k, 2.05) for k in range(8)]
for (x, y) in cells:
    for dy in (0.0, 0.5):
        iso.box(x + 0.03, y + dy + 0.03, -0.02, x + 0.47, y + dy + 0.47, 0.035, STONE, bevel=0.018)

PX, PY, PR = 4.9, 4.9, 0.95
iso.cylinder(PX, PY, -0.06, 0.012, PR + 0.07, "#d9cfc0")                      # stone rim
def pond(P, n, t):
    k = np.clip(((P[:, 0] - PX) + (P[:, 1] - PY)) / (2 * PR) + 0.5, 0, 1)[:, None]   # far rim reflects the sky
    r = np.hypot(P[:, 0] - PX, P[:, 1] - PY)
    ring = (np.abs(r - 0.55 - 0.02 * np.sin(np.arctan2(P[:, 1] - PY, P[:, 0] - PX) * 3)) < 0.012)[:, None]
    col = _c("#b4a3dc") * (1 - k) + _c("#5f80b8") * k
    return np.where(ring, col * 1.12, col)


iso.cylinder(PX, PY, -0.05, 0.02, PR, "#6f93d4", mat="water", paint=pond)
for (dx, dy, r) in [(-0.35, 0.2, 0.13), (0.25, -0.3, 0.1), (0.4, 0.35, 0.08)]:
    iso.cylinder(PX + dx, PY + dy, 0.02, 0.03, r, "#79c08a", ao=False)
iso.sphere(PX - 0.33, PY + 0.17, 0.045, 0.03, "#f6a9c3", ao=False)               # a water-lily flower
for a in np.linspace(0, 2 * np.pi, 15, endpoint=False):
    rr = PR + 0.1 + 0.03 * np.sin(5 * a)
    iso.rock(PX + rr * np.cos(a), PY + rr * np.sin(a), 0.0, 0.075 + 0.02 * np.sin(3 * a), "#d8cfc4")
iso.stage("path_pond")

# ---- 3. the café: cream walls, coral gable roof, warm glowing windows, striped awning, sign
X0, Y0, X1, Y1, HW = 1.05, 1.05, 3.0, 3.25, 1.3
iso.building(X0, Y0, X1, Y1, z=0.0, h=HW, wall=WALL, roof="gable", roof_colour=ROOF, axis="y",
             windows=(1, 0, 0), trim=TRIM)
iso.box(1.55, 1.45, 1.6, 1.85, 1.75, 2.3, "#e2c6b0", bevel=0.02)            # chimney
iso.box(1.5, 1.4, 2.3, 1.9, 1.8, 2.36, "#cfb19b", bevel=0.015)
glow_pts = []                                                                # screen points for the 2D glow


def lit_window(face, s, z0, w=0.30, h=0.36):
    """a warm lit window: frame, emissive pane (card material stays bright at dusk), cross mullion"""
    if face == "+x":
        o, e, t = np.array([X1, s]), np.array([1.0, 0]), np.array([0, 1.0])
    else:
        o, e, t = np.array([s, Y1]), np.array([0, 1.0]), np.array([1.0, 0])

    def seg(u0, u1, a0, a1, z0_, z1_, col, **kw):
        p0, p1 = o + t * u0 + e * a0, o + t * u1 + e * a1
        iso.box(p0[0], p0[1], z0_, p1[0], p1[1], z1_, col, ao=False, **kw)
    seg(-w / 2 - 0.035, w / 2 + 0.035, -0.01, 0.02, z0 - 0.035, z0 + h + 0.035, "#fffaf2", bevel=0.006)
    wc, wh, fr = _c(WARM), _c(WARM_HI), _c("#fffaf2")

    def pane(P, n, tg):
        along = (P[:, :2] - o) @ t; vz = (P[:, 2] - z0) / h
        col = wc * (1 - 0.5 * vz[:, None]) + wh * (0.5 * vz[:, None])
        mm = (np.abs(along) < 0.012) | (np.abs(vz - 0.55) * h < 0.012)
        return np.where(mm[:, None], fr * 0.9, col)
    seg(-w / 2, w / 2, -0.01, 0.026, z0, z0 + h, WARM, bevel=0.0, paint=pane, mat="card")
    seg(-w / 2 - 0.05, w / 2 + 0.05, -0.01, 0.07, z0 - 0.06, z0 - 0.025, "#fffaf2", bevel=0.006)
    c3 = np.r_[o + e * 0.03, z0 + h / 2]
    glow_pts.append((iso.iso(*c3), 1.0))


lit_window("+x", 1.55, 0.36)
lit_window("+x", 2.85, 0.36)
lit_window("+y", 1.55, 0.36)
lit_window("+y", 2.5, 0.36)
# door on the +x wall (faces the path), warm lit pane
iso.door(X1, 2.3, 0.0, w=0.32, h=0.6, facing="+x", colour="#8f5a46", canopy=False)
glow_pts.append((iso.iso(X1 + 0.03, 2.3, 0.45), 0.6))


def stripes(P, n, t):
    k = np.floor((P[:, 1] - 1.6) / 0.14).astype(int) % 2
    return np.where(k[:, None] == 0, _c("#e9806e"), _c("#fff6ea"))


# striped awning over the +x windows and door, sloping down and out
iso.obox((X1 + 0.2, 2.25, 0.89), (0.44, 1.75, 0.04), pitch=-24, colour="#e9806e", bevel=0.01, paint=stripes)
iso.sign((X0 + X1) / 2, Y1 + 0.08, 1.42, 0.86, 0.24, "CAFÉ", facing="+y", colour="#3a2f5c", ink="#ffe3a3", font="sans_bold")
# a little table with two stools beside the door
TX, TY = 3.75, 3.6
iso.cylinder(TX, TY, 0.0, 0.32, 0.025, "#6f5a7e")
iso.cylinder(TX, TY, 0.32, 0.35, 0.17, "#fff6ea")
for (dx, dy) in [(0.0, 0.32), (0.3, 0.0)]:
    iso.cylinder(TX + dx, TY + dy, 0.0, 0.2, 0.08, "#e9806e")
iso.cylinder(TX - 0.03, TY - 0.03, 0.35, 0.42, 0.035, "#fffaf2")                         # a cup
iso.stage("cafe")

# ---- 4. lamp post and bench along the path, trees, windmill, bushes with flowers
LX_, LY_ = 4.9, 3.15
iso.cylinder(LX_, LY_, 0.0, 0.08, 0.07, "#3d3566")
iso.cylinder(LX_, LY_, 0.08, 1.25, 0.024, "#3d3566")
iso.cylinder(LX_, LY_, 1.25, 1.29, 0.09, "#3d3566")
iso.sphere(LX_, LY_, 1.37, 0.085, WARM_HI, mat="card", cast=False, ao=False)
iso.cylinder(LX_, LY_, 1.44, 1.48, 0.1, "#3d3566", r1=0.03)
glow_pts.append((iso.iso(LX_, LY_, 1.37), 1.6))

BX, BY = 5.0, 1.6                                                           # bench facing the path (+y)
for dx in (-0.3, 0.3):
    iso.box(BX + dx - 0.03, BY - 0.14, 0.0, BX + dx + 0.03, BY + 0.1, 0.2, WOOD_D, bevel=0.01)
iso.box(BX - 0.4, BY - 0.14, 0.2, BX + 0.4, BY + 0.12, 0.24, WOOD, bevel=0.012)
iso.box(BX - 0.4, BY - 0.17, 0.27, BX + 0.4, BY - 0.13, 0.45, WOOD, bevel=0.012)

TREE = ["#a6dd8e", "#94d38a", "#b2e39a", "#9bd99a"]
for i, (x, y, s, kind) in enumerate([(0.85, 3.9, 1.2, "round"), (2.45, 6.25, 1.35, "round"), (0.8, 6.35, 1.0, "pine"),
                                     (5.95, 0.8, 1.3, "round"), (6.35, 3.0, 0.95, "pine"), (3.95, 0.7, 1.0, "round"),
                                     (6.4, 6.35, 0.9, "round"), (2.75, 4.35, 0.85, "poplar"), (0.7, 2.3, 0.9, "pine")]):
    iso.tree(x, y, 0.0, s, kind, colour=TREE[i % 4] if kind != "pine" else "#7fc795")
for (x, y, fl) in [(3.55, 1.45, "#f6a9c3"), (6.55, 4.6, "#ffe3a3"), (4.0, 6.45, "#f6a9c3"), (2.2, 3.6, "#fffaf2"),
                   (6.4, 1.6, "#c9b8f2"), (5.6, 6.3, "#ffe3a3"), (6.55, 5.35, None)]:
    iso.tree(x, y, 0.0, 1.25, "bush", colour="#9adb95", flowers=fl)
iso.windmill(1.0, 5.2, 0.0, h=1.75, yaw=40, spin=25, colour="#fbf3e6", accent="#e9806e", blade=0.8)
iso.cloud(*iso.unproject(1440, 230, 3.3)[:2], 3.3, 0.75, colour="#f7d8e2", cast=False)
iso.cloud(*iso.unproject(250, 470, 1.6)[:2], 1.6, 0.6, colour="#e9d3ec", cast=False)
iso.stage("garden")

# ---- 2D finish: stars in the open sky and a soft warm glow round lit windows / the lamp
iso.text("FLOATING ISLAND", 90, 104, 20, "#c9b8f2", font="sans_bold", spacing=5.0)
iso.text("Twilight Café", 86, 172, 58, "#fbf3e6", font="sans_bold")
iso.rule(90, 198, 150, 198, "#ffcf73", 4)
iso.text("a small isometric diorama at dusk", 90, 238, 22, "#b9b0dc", font="sans")
_overlays = iso._draw_overlays


def _finish(img):
    ss = iso.ss
    bg = ~np.isfinite(iso.dep)[: H * ss, : W * ss].reshape(H, ss, W, ss).any((1, 3))
    bg = np.asarray(Image.fromarray(bg.astype(np.uint8) * 255).resize(img.size, Image.NEAREST)) > 0
    rng = np.random.default_rng(SEED)
    cx = iso.iso(N / 2, N / 2, -5.1)[0]
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    sx, sy = img.size[0] / W, img.size[1] / H
    for _ in range(170):
        x, y = rng.uniform(0, W), H * rng.uniform(0, 1) ** 1.8 * 0.62
        if not bg[min(int(y * sy), bg.shape[0] - 1), min(int(x * sx), bg.shape[1] - 1)]: continue
        r = rng.choice([0.7, 0.9, 1.2, 1.7], p=[0.45, 0.3, 0.17, 0.08]) * sx
        a = int(255 * rng.uniform(0.35, 0.9) * (1 - y / H))
        d.ellipse([x * sx - r, y * sy - r, x * sx + r, y * sy + r], fill=(255, 244, 222, a))
    img = Image.alpha_composite(img.convert("RGBA"), lay).convert("RGB")
    # a faint violet shadow far below the island (the floor is out of frame, so it is painted in 2D)
    sh = Image.new("L", img.size, 0); ImageDraw.Draw(sh).ellipse(
        [(cx - 330) * sx, (H - 70) * sy, (cx + 330) * sx, (H + 60) * sy], fill=120)
    sh = np.asarray(sh.filter(ImageFilter.GaussianBlur(50 * sx)), np.float32)[..., None] / 255 * bg[..., None]
    arr = np.asarray(img, np.float32) * (1 - 0.35 * sh * (1 - np.array([0.55, 0.45, 0.75], np.float32)) / 0.5)
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    glow = Image.new("L", img.size, 0); g = ImageDraw.Draw(glow)
    for (gx, gy), k in glow_pts:
        R = 34 * k * sx
        g.ellipse([gx * sx - R, gy * sy - R, gx * sx + R, gy * sy + R], fill=int(min(255, 150 * k)))
    glow = glow.filter(ImageFilter.GaussianBlur(26 * sx))
    a = np.asarray(glow, np.float32)[..., None] / 255 * 0.55
    arr = np.asarray(img, np.float32)
    arr = arr + (255 - arr) * a * np.array([1.0, 0.78, 0.45], np.float32)       # screen-blend a warm light
    return _overlays(Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)))


iso._draw_overlays = _finish
png = HERE / f"{SLUG}.png"
iso.save(str(png))
png.chmod(0o644)
vi.previews(png)
im = np.asarray(Image.open(png).convert("RGB"), np.float32)
b = 40
strips = {"top": im[:b], "bottom": im[-b:], "left": im[:, :b], "right": im[:, -b:]}
print({k: round(float(v.mean()), 1) for k, v in strips.items()},
      "corners", [round(float(im[sl].mean()), 1) for sl in [np.s_[:b, :b], np.s_[:b, -b:], np.s_[-b:, :b], np.s_[-b:, -b:]]])
print(f"render {time.time() - t0:.1f}s")

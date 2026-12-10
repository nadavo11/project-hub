"""Flat-vector demo: a mountain lake at sunset (travel-poster look, no research content).

Composition plan
  ground  : full-bleed stepped sunset sky (deep purple top -> magenta -> pink -> orange -> amber at the horizon),
            flat bands not a gradient -- the flat-vector way of drawing a gradient.
  focal   : a big low sun sinking behind four receding ridge bands, its column of light broken into flat dashes
            on the lake; mountains mirrored as faint darker shapes in the water.
  frame   : dark pine silhouettes on both foreground shores; a small cabin on the right shore with one lit window
            (the single warm point in the dark), a few birds over the left sky; short spaced title top-left.

Regenerate : TMPDIR=~/.cache/projecthub-visual/tmp ~/.cache/projecthub-visual/venv/bin/python make_mountain_lake_flat.py
Seed       : FlatVector(seed=7) for fibre/grain fields; pine jitter uses np.random.default_rng(7). No other randomness.
"""
import sys, time
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, "/home/nadavo/project-hub/skills/visual-communication/components")
import vc_illustrate as vi  # noqa: E402  (puts engines on sys.path)
from flatvector import FlatVector, Mask, mix, tone  # noqa: E402

t0 = time.time()
OUT = Path(__file__).resolve().parent
SLUG = "mountain_lake_flat"
W, H, SEED = 1600, 1000, 7
HORIZON = 640                      # lake surface line

# ---------------------------------------------------------------- palette: one sunset family
SKY = ["#2b1b4d", "#3d2160", "#5a2870", "#7c2f78", "#a2397a", "#c84a72", "#e2626a", "#f07f5e", "#f69d58",
       "#f9b85c"]                                              # top -> horizon
SUN = "#ffd98a"
SUN_RING = "#fbc56c"
RIDGES = ["#d8737a", "#a84a78", "#6e3270", "#3e2357"]        # far -> near (atmospheric bands)
LAKE = "#4a2a63"
SHORE = "#1f1638"
PINE = "#22203f"
CABIN = "#3a2340"
ROOF = "#2a1730"
WINDOW = "#ffc55c"
BIRD = "#3a1f4f"
TEXT = "#ffe2b0"


class DemoFV(FlatVector):
    """quieter textures for big smooth sky bands; shadows tinted plum so seams stay in the sunset family"""
    FIBRE, GRAIN = 0.005, 0.006

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.shadow_tint = mix("#1a1030", "#6e3270", 0.35) * 0.95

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


fv = DemoFV(W, H, seed=SEED)
rng = np.random.default_rng(SEED)


def text(s, x, y, size, colour, weight=700, spacing=0):
    im = Image.new("L", (W, H), 0)
    d, f = ImageDraw.Draw(im), vi._font(size, weight)
    for ch in s:
        d.text((x, y), ch, font=f, fill=255)
        x += f.getlength(ch) + spacing
    a = np.asarray(im, np.float32) / 255
    ys, xs = np.nonzero(a)
    return fv.fill(Mask(xs.min(), ys.min(), a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]), colour, texture=0)


# ---------------------------------------------------------------- 1 sky: stepped bands, tighter near the horizon
fv.backdrop(SKY[0])
edges = [0, 110, 190, 258, 318, 372, 420, 464, 505, 548, HORIZON]
for i, c in enumerate(SKY[1:], 1):
    fv.fill(fv.rect(-20, edges[i], W + 20, HORIZON + 40), c, lift=3, shadow=0.18, texture=0.4)
fv.stage("sky")

# ---------------------------------------------------------------- 2 sun: stepped glow, big disc
SX, SY, SR = 1010, 528, 122
fv.glow(SX, SY, SR * 2.1, SR * 2.1, SUN_RING, rings=3, alpha=0.09, shrink=0.8)
fv.fill(fv.circle(SX, SY, SR), SUN, lift=6, shadow=0.15, texture=0)
fv.fill(fv.circle(SX, SY, SR) - fv.circle(SX - 18, SY - 18, SR), "#fcc874", texture=0)   # quiet lower-right crescent
fv.stage("sun")

# ---------------------------------------------------------------- 3 birds (before ridges: they are far)
for bx, by, s in ((330, 250, 26), (395, 215, 20), (440, 268, 16), (520, 190, 13), (1290, 300, 14)):
    fv.fill(fv.capsule((bx - s, by - s * 0.35), (bx, by + s * 0.1), 2.6, 1.8) |
            fv.capsule((bx, by + s * 0.1), (bx + s, by - s * 0.45), 1.8, 2.6), BIRD, texture=0)
fv.stage("birds")


# ---------------------------------------------------------------- 4 ridges: four receding bands, lit / shade faces
def ridge(pts, colour, lift, shade=-0.16):
    """jagged ridge polygon down to the horizon; each peak gets a shade face on its right (light from the sun side)"""
    P = [(-30, HORIZON + 4)] + pts + [(W + 30, HORIZON + 4)]
    m = fv.poly(P, round=[0] + [6] * len(pts) + [0])
    fv.fill(m, colour, lift=lift, shadow=0.32, texture=0.5)
    for (x0, y0), (x1, y1), (x2, y2) in zip(pts[:-2], pts[1:-1], pts[2:]):
        if y1 < y0 and y1 < y2:                                    # a peak: shade the side facing away from the sun
            away = 1 if x1 > SX else -1
            foot = (x1 + away * 0.22 * (HORIZON - y1), HORIZON + 10)
            vx, vy = (x2, y2) if away > 0 else (x0, y0)            # the valley on the shade side
            vfoot = (vx + away * 0.5 * (HORIZON - vy), HORIZON + 10)
            kink = (x1 + away * 0.05 * (HORIZON - y1), y1 + 0.45 * (HORIZON - y1))
            fv.fill(fv.poly([(x1, y1), kink, foot, vfoot, (vx, vy)]) & m, tone(colour, shade), texture=0)
    return P


R0 = [(0, 470), (120, 430), (230, 455), (360, 380), (470, 430), (560, 405), (700, 470), (820, 520),
      (1150, 530), (1290, 445), (1400, 400), (1500, 440), (1600, 420)]
R1 = [(0, 520), (90, 490), (210, 420), (300, 365), (380, 410), (470, 470), (600, 510), (760, 560), (900, 580),
      (1040, 570), (1180, 500), (1320, 460), (1420, 500), (1600, 470)]
R2 = [(0, 560), (150, 520), (280, 555), (420, 515), (560, 585), (700, 600), (860, 615), (1000, 605), (1120, 560),
      (1220, 530), (1330, 575), (1460, 545), (1600, 580)]
R3 = [(0, 600), (130, 585), (260, 610), (420, 595), (600, 625), (800, 632), (1000, 628), (1180, 615),
      (1330, 598), (1460, 612), (1600, 600)]
squash = lambda pts: [(x, HORIZON - (HORIZON - y) * 0.78) for x, y in pts]
R0, R1, R2, R3 = map(squash, (R0, R1, R2, R3))
ridges = []
for pts, c, lift in zip((R0, R1, R2, R3), RIDGES, (4, 5, 6, 7)):
    ridges.append(ridge(pts, c, lift))
fv.stage("ridges")

# ---------------------------------------------------------------- 5 lake: flat surface, mirrored ridges, sun column
lake = fv.rect(-20, HORIZON, W + 20, H + 40)
fv.fill(lake, LAKE, lift=3, shadow=0.25, texture=0.4)
for i, c in enumerate(("#5e3170", "#743877", "#8c4079")):         # sky reflection bands near the horizon
    fv.fill(fv.rect(-20, HORIZON, W + 20, HORIZON + 46 - 14 * i), c, texture=0.3)
for P, c in zip(ridges, RIDGES):                                    # mirror images of the ridges, flattened
    Q = [(x, HORIZON + (HORIZON - y) * 0.8) for x, y in P]
    fv.fill(fv.poly(Q), mix(c, LAKE, 0.55), texture=0.3)
for y, c in ((835, "#43265d"), (905, "#3b2256")):                  # water darkens toward the viewer
    fv.fill(fv.rect(-20, y, W + 20, H + 40), c, lift=2, shadow=0.15, texture=0.3)
for k, (dy, w, a) in enumerate(((10, 150, 0.95), (26, 132, 0.9), (44, 118, 0.85), (64, 96, 0.8), (88, 84, 0.7),
                                (116, 62, 0.62), (148, 48, 0.55), (186, 34, 0.45), (228, 22, 0.38))):
    y = HORIZON + dy
    h = 5 + k * 0.6
    off = rng.uniform(-10, 10)
    fv.fill(fv.capsule((SX - w + off, y), (SX + w + off, y), h), SUN, alpha=a, texture=0)
for _ in range(16):                                                 # sparse shimmer dashes in sky colours
    x, y = rng.uniform(80, W - 80), rng.uniform(HORIZON + 50, 880)
    if abs(x - SX) < 230: continue
    L = rng.uniform(30, 90) * (y - HORIZON) / 200
    fv.fill(fv.capsule((x, y), (x + L, y), 2.2), "#a4527f", alpha=0.75, texture=0)
fv.stage("lake")

# ---------------------------------------------------------------- 6 shores and cabin
left_shore = fv.profile([(-40, 770), (120, 760), (300, 800), (430, 880), (520, 960), (560, 1060)], bottom=H + 60)
fv.fill(left_shore - fv.rect(560, 0, W + 100, H + 100), SHORE, lift=9, shadow=0.4, texture=0.6)
right_shore = fv.poly([(1080, H + 60), (1120, 900), (1200, 850), (1330, 822), (1460, 800), (1640, 790),
                       (1640, H + 60)], round=[0, 40, 50, 40, 40, 0, 0])
fv.fill(right_shore, SHORE, lift=9, shadow=0.4, texture=0.6)
fv.fill(fv.rect(-40, 960, W + 40, H + 60), SHORE, lift=6, texture=0.6)   # near shore line across the bottom

CX, CB = 1260, 850                                                  # cabin: x centre, base line
cw, ch = 150, 78
body = fv.rect(CX - cw / 2, CB - ch, CX + cw / 2, CB)
fv.fill(fv.rect(CX + 30, CB - ch - 70, CX + 52, CB - ch), ROOF, lift=4)           # chimney
fv.fill(body, CABIN, lift=6)
fv.face(body, (CX + cw / 2 - 26, CB + 5), (CX + cw / 2 - 26, CB - ch - 5), tone(CABIN, -0.2))
roof = fv.poly([(CX - cw / 2 - 22, CB - ch + 6), (CX - 6, CB - ch - 62), (CX + 6, CB - ch - 62),
                (CX + cw / 2 + 22, CB - ch + 6)], round=[3, 5, 5, 3])
fv.fill(roof, ROOF, lift=6)
fv.face(roof, (CX, CB - ch - 70), (CX, CB), tone(ROOF, -0.18))
WX, WY = CX - 34, CB - 52
for k in (1.0, 0.7):                                                # lamplight on the wall only
    fv.fill(fv.ellipse(WX + 17, WY + 16, 62 * k, 44 * k) & body, WINDOW, alpha=0.08, texture=0)
win = fv.rect(WX, WY, WX + 34, WY + 32, round=3)
fv.fill(win, WINDOW, texture=0)
fv.fill(fv.rect(WX + 15.5, WY, WX + 18.5, WY + 32) | fv.rect(WX, WY + 14.5, WX + 34, WY + 17.5), CABIN, texture=0)
fv.fill(fv.rect(CX + 14, CB - 50, CX + 44, CB), tone(CABIN, -0.35), texture=0)    # door
fv.fill(fv.capsule((CX - 80, CB + 2), (CX + 80, CB + 2), 4), ROOF, texture=0)      # porch step
fv.stage("cabin")

# ---------------------------------------------------------------- 7 pines: dark silhouettes framing both sides
trees = [(40, 980, 430), (150, 990, 330), (250, 975, 250), (330, 945, 170), (395, 925, 120), (-20, 960, 300),
         (1160, 995, 230), (1150, 935, 150), (1380, 840, 150), (1450, 1000, 400), (1545, 980, 470), (1340, 990, 220)]
for x, base, h in sorted(trees, key=lambda t: t[2]):
    x += rng.uniform(-6, 6)
    fv.pine(x, base, h, colour=mix(PINE, SHORE, rng.uniform(0, 0.4)), tiers=4 if h > 260 else 3, width=0.5,
            shade=-0.25, trunk=SHORE, lift=6)
fv.stage("pines")

# ---------------------------------------------------------------- 8 title (short, spaced, in the dark-purple sky)
text("EVENING AT THE LAKE", 72, 70, 44, TEXT, 700, spacing=9)
fv.fill(fv.rect(74, 136, 374, 140), TEXT, alpha=0.85, texture=0)
fv.stage("title")

png = OUT / f"{SLUG}.png"
fv.save(str(png))
vi.previews(png)
for p in OUT.iterdir():
    p.chmod(0o644)
OUT.chmod(0o755)

a = np.asarray(Image.open(png).convert("RGB"), np.float32)
B = 40
strip = np.concatenate([a[:B].reshape(-1, 3), a[-B:].reshape(-1, 3), a[:, :B].reshape(-1, 3), a[:, -B:].reshape(-1, 3)])
corners = {k: a[ys, xs].reshape(-1, 3).mean(0).round(1).tolist() for k, (ys, xs) in
           dict(tl=(slice(0, B), slice(0, B)), tr=(slice(0, B), slice(-B, None)),
                bl=(slice(-B, None), slice(0, B)), br=(slice(-B, None), slice(-B, None))).items()}
print(f"{png}  {time.time() - t0:.1f}s  border mean RGB={strip.mean(0).round(1).tolist()} "
      f"max-pixel-mean={strip.mean(1).max():.1f}  corners={corners}")

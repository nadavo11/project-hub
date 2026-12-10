"""JAZZ IN SHAPES — a Bauhaus concert poster (fictional event), screen-printed on a deep navy stock.

Composition plan
  Ground: full-bleed deep navy stock; primaries + off-white printed as near-opaque screen inks on top.
  Focal element: a diagonal trumpet (off-white tube, valve discs, yellow cone bell) blasting red / yellow /
         off-white / blue sound-wave arcs toward the top-right, where a big red sun sits behind the word JAZZ.
  Reading order: JAZZ (giant) -> IN SHAPES knocked out of a red bar -> trumpet + waves -> module-grid waveform
         bars -> piano keyboard bleeding off the bottom edge -> small credit line.
  Asymmetry: heavy mass top-left (type) and bottom (keys), energy on the up-right diagonal, a blue quarter disc
         anchoring the bottom-right corner.

Regenerate:
    TMPDIR=~/.cache/projecthub-visual/tmp ~/.cache/projecthub-visual/venv/bin/python make_jazz_bauhaus.py
"""
import os
import sys
import time
from pathlib import Path

os.environ.setdefault('TMPDIR', str(Path.home() / '.cache/projecthub-visual/tmp'))
for k, f in (('GEO', 'URWGothic-Demi.otf'), ('GEO_BOOK', 'URWGothic-Book.otf')):
    p = f'/usr/share/fonts/opentype/urw-base35/{f}'
    if os.path.exists(p):
        os.environ.setdefault(f'INKPAINT_FONT_{k}', p)

sys.path.insert(0, '/home/nadavo/project-hub/skills/visual-communication/components')
import vc_illustrate as vi  # noqa: E402
import numpy as np  # noqa: E402
from bauhaus import Bauhaus, hexc  # noqa: E402
from core import noise2d  # noqa: E402

HERE = Path(__file__).resolve().parent
OUT = HERE / 'jazz_bauhaus.png'
SEED = 11
t0 = time.time()

NAVY = '#14203a'
GRIDC = '#22325a'
RED, YELLOW, BLUE, CREAM, BLACK = '#e03a2c', '#f4bd1f', '#3567d0', '#f1e8d4', '#0c0f18'
OPA = {RED: 0.95, YELLOW: 0.95, BLUE: 0.95, CREAM: 0.97, BLACK: 0.97, GRIDC: 0.9}


class NavyBauhaus(Bauhaus):
    """Bauhaus on a dark stock: gentle, even ink film (no pinholes, no streaks), a whisper of registration error."""

    def _screen(self, ink):
        if ink in self.screens:
            return self.screens[ink]
        H, W, r = self.H, self.W, self.rng
        a = r.uniform(0, 2 * np.pi)
        mag = self.misreg * r.uniform(0.6, 1.0)
        blot = noise2d(H, W, 90, 3, self._seed())
        film = (1.0 - 0.025 * (blot - 0.5)).astype(np.float32)
        self.screens[ink] = dict(t=(np.cos(a) * mag, np.sin(a) * mag), rot=0.0, film=film,
                                 pins=np.zeros((H, W), np.float32), fine=np.full((H, W), 0.5, np.float32),
                                 roll=(0, 0))
        return self.screens[ink]

    def stock(self, colour):
        H, W = self.H, self.W
        cloud = noise2d(H, W, 380, 3, self._seed())
        base = hexc(colour)[None, None, :] * (1 + 0.06 * (cloud - 0.5))[..., None]
        self.img = base.astype(np.float32)
        self.paper_col = hexc('#f0e7d4')            # reference white for the multiplying part of the inks
        grain = noise2d(H, W, 1.5, 1, self._seed())
        self.fibre = (1 + 0.018 * (grain - 0.5)).astype(np.float32)
        vig = 1 - 0.10 * (((self.XX - W * 0.5) / W) ** 2 + ((self.YY - H * 0.5) / H) ** 2) * 2
        self.light = vig.astype(np.float32)
        self.tooth = (0.5 + (self.tooth - 0.5) * 0.4).astype(np.float32)


W, H = 1200, 1600
b = NavyBauhaus(W, H, seed=SEED, misreg=1.2)
b.stock(NAVY)
M = 90
b.x0, b.y0, b.x1, b.y1, b.M = 60, 80, 1140, 1520, M          # 12 x 16 modules


def pull(mask, ink, **kw):
    b.pull(mask, ink, edge=kw.pop('edge', 0.0), opacity=kw.pop('opacity', OPA[ink]), **kw)


# ---------------------------------------------------------------- construction grid (tint, very quiet)
gx = np.mod(b.XX - b.x0 + M / 2, M) - M / 2
gy = np.mod(b.YY - b.y0 + M / 2, M) - M / 2
gm = np.maximum(np.clip(0.6 - np.abs(gx) + 0.5, 0, 1), np.clip(0.6 - np.abs(gy) + 0.5, 0, 1))
gm *= (np.clip(np.minimum(b.XX - b.x0, b.x1 - b.XX) + 1, 0, 1) * np.clip(np.minimum(b.YY - b.y0, b.y1 - b.YY) + 1, 0, 1))
pull(gm, GRIDC, opacity=0.8)
b.stage('grid')

# ---------------------------------------------------------------- the sun and the yellow half-disc
SX, SY, SR = 880, 330, 250
BAR0, BAR1 = b.y0 + 4 * M + 14, b.y0 + 5 * M + 14
ins = b.text_mask('IN SHAPES', b.x0 + 24, (BAR0 + BAR1) / 2, 62, anchor='lm', spacing=6)
pull(b.sector(150, 80, 150, 180, 360), YELLOW)                 # half-disc hanging from the top edge
# sun and the IN SHAPES bar in one pull of the red screen (no red-on-red seam), the title knocked out
pull(np.maximum(b.circle(SX, SY, SR), b.rect(-10, BAR0, SX, BAR1)), RED, knock=ins)
pull(b.triangle(80, 220, 830), BLUE)                           # a small blue triangle in the open left field
b.stage('sun')

# ---------------------------------------------------------------- trumpet on the up-right diagonal
ang = np.deg2rad(24)
ux, uy = np.cos(ang), -np.sin(ang)                              # along the horn, screen coords
nx_, ny_ = -uy, ux                                              # perpendicular (pointing down-right)
MX, MY = 70, 1070                                               # mouthpiece end
L_tube, L_cone = 560, 250


def along(s, t=0.0):
    return MX + ux * s + nx_ * t, MY + uy * s + ny_ * t


TUBE = 26
tube = b.bar(*along(40), *along(L_tube + 10), TUBE)
mouth = np.maximum(b.circle(*along(34), 30), b.bar(*along(30), *along(60), 16))
# tuning slide: a U-shaped loop under the tube
lc = along(330, 95)
loop = np.maximum.reduce([b.bar(*along(200, 0), *along(200, 95 + TUBE / 2), TUBE),
                          b.bar(*along(200 - TUBE / 2, 95), *along(332, 95), TUBE)])
slide_arc = b.arc(*along(330, 47.5), 47.5, np.degrees(ang) - 90, np.degrees(ang) + 90, TUBE)
# cone bell (triangle) and bell rim
c0 = along(L_tube, 0)
bell_tip = [along(L_tube, -TUBE / 2), along(L_tube, TUBE / 2)]
mouth_c = along(L_tube + L_cone)
BR = 165
cone = b.poly([bell_tip[0], along(L_tube + L_cone, -BR), along(L_tube + L_cone, BR), bell_tip[1]])
rim = b.bar(*along(L_tube + L_cone - 6, -BR - 18), *along(L_tube + L_cone - 6, BR + 18), 30)

# ---------------------------------------------------------------- sound waves (concentric arcs from the bell)
a_mid = np.degrees(ang)
waves = [(215, RED, 30), (290, CREAM, 18), (365, YELLOW, 30), (440, BLUE, 18)]
for i, (r, ink, w) in enumerate(waves):
    spread = 36 - i * 3
    pull(b.arc(*mouth_c, r, a_mid - spread, a_mid + spread, w), ink)
b.stage('waves')

pull(cone, YELLOW)
pull(np.maximum.reduce([tube, mouth, loop, slide_arc]), CREAM)
pull(rim, RED)
# three valves: stems and caps above the tube, black buttons
for s in (250, 300, 350):
    stem = b.bar(*along(s, -TUBE / 2 + 2), *along(s, -78), 22)
    pull(stem, CREAM)
    pull(b.circle(*along(s, -86), 19), YELLOW)
    pull(b.circle(*along(s, -86), 7), BLACK)
pull(b.circle(*along(34), 11), BLACK)
b.stage('trumpet')

# ---------------------------------------------------------------- module-grid waveform (bars on the grid)
base_y = b.y0 + 13 * M - 22                                     # sits on a grid line above the keys
cols = np.arange(5, 12)
for k, c in enumerate(cols):
    hgt = int(round(M * (0.7 + 1.9 * abs(np.sin(0.85 * k + 0.6)))))
    x = b.x0 + c * M + 16
    ink = (BLUE, CREAM, YELLOW, RED)[k % 4]
    top = base_y - hgt
    pull(np.maximum(b.rect(x, top, x + M - 32, base_y), b.circle(x + (M - 32) / 2, top, (M - 32) / 2)), ink)
b.stage('bars')

# ---------------------------------------------------------------- piano keyboard, bleeding off the bottom-left
KY0, KY1 = b.y0 + 13 * M + 14, b.y1 - 30
KW, KG = 74, 8
keys = np.zeros((H, W), np.float32)
key_x = [b.x0 + i * (KW + KG) for i in range(10)]
for x in key_x:
    keys = np.maximum(keys, b.rect(x, KY0, x + KW, KY1))
pull(b.sector(W, H, 300, 90, 180), BLUE)                       # quarter disc anchoring the bottom-right corner
pull(keys, CREAM)
pull(b.circle(1035, 1430, 48), YELLOW)                        # a yellow note on the blue
blacks = np.zeros((H, W), np.float32)
pattern = [1, 1, 0, 1, 1, 1, 0]                                 # a black key after C D, F G A
for i, kx in enumerate(key_x[:-1]):
    if pattern[i % 7]:
        cx = kx + KW + KG / 2
        blacks = np.maximum(blacks, b.rect(cx - 24, KY0, cx + 24, KY0 + 150))
pull(blacks, BLACK)
pull(b.rect(b.x0, KY0 - 14, W + 10, KY0), RED)                   # red key-bed rail, bleeding off the right
b.stage('keys')

# ---------------------------------------------------------------- lettering
tsize = 330
jz = b.text_mask('JAZZ', b.x0 - 10, b.y0 + 4 * M - 10, tsize)
pull(jz, CREAM, edge=0.4)
sub = b.text_mask('AN EVENING OF SWING, BRASS & KEYS', b.x0 + 2, BAR1 + 52, 27, font='geo_book', spacing=2.5)
pull(sub, CREAM, edge=0.2)
sub2 = b.text_mask('OPEN-AIR STAGE  \u00b7  DOORS AT DUSK', b.x0 + 2, BAR1 + 92, 27, font='geo_book', spacing=2.5)
pull(sub2, YELLOW, edge=0.2)
b.stage('type')

b.save(str(OUT), None)
print(f'{OUT} render {time.time() - t0:.1f}s')
vi.previews(OUT)

im = np.asarray(__import__('PIL.Image', fromlist=['Image']).open(OUT).convert('RGB'), np.float32)
s = 40
border = np.concatenate([im[:s].reshape(-1, 3), im[-s:].reshape(-1, 3), im[:, :s].reshape(-1, 3), im[:, -s:].reshape(-1, 3)])
corners = {n: im[ys, xs].reshape(-1, 3).mean(0).round(1) for n, ys, xs in
           (('TL', slice(0, s), slice(0, s)), ('TR', slice(0, s), slice(-s, None)),
            ('BL', slice(-s, None), slice(0, s)), ('BR', slice(-s, None), slice(-s, None)))}
print('border mean RGB', border.mean(0).round(1), 'corners', corners)
for f in HERE.iterdir():
    f.chmod(0o644)
HERE.chmod(0o755)
print(f'total {time.time() - t0:.1f}s')

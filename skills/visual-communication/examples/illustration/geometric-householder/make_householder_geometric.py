"""Householder reflection — a geometric (Bauhaus) explanation poster, exact geometry drawn to scale on the module grid.

Regenerate (one command, ~CPU only):
    TMPDIR=~/.cache/projecthub-visual/tmp ~/.cache/projecthub-visual/venv/bin/python make_householder_geometric.py
Writes householder_geometric.png (+ @1100 / @400 previews) and householder_geometric.gif / .mp4 (draw-on stages:
grid -> x -> mirror -> reflection -> invariant circle -> legend). Scratch stage frames go to
~/.cache/projecthub-visual/tmp/illu/bauhaus/stages/.
Data sources: none external. Every coordinate, length and number is computed below from x = (3, 4) with numpy:
    v = x - ||x|| e1,  H = I - 2 v v^T / (v^T v),  Hx,  proj_v x,  distance to the mirror.
Seed: 7 (Bauhaus(seed=7)); with the research preset below the render has no visible randomness left.

Composition plan
  Claim: H reflects x across the mirror line orthogonal to v; the length is invariant and x, Hx sit at equal
         distances on both sides of the mirror.
  Focal element: the red mirror line (the single accent) with blue x and black Hx mirrored across it, inside the
         yellow circle of radius ||x|| = 5.
  Reading order: HOUSEHOLDER title -> formula (black bar, knocked out) -> figure (x, mirror, Hx, circle) -> legend
         rows with the computed numbers -> "exact geometry, to scale" caption.
  Accent: red only on the mirror (what H acts across); blue = input, black = output / construction, yellow = invariant.
"""
import os
import sys
import time
from pathlib import Path

os.environ.setdefault('TMPDIR', str(Path.home() / '.cache/projecthub-visual/tmp'))
# geometric sans (URW Gothic = Avant Garde Gothic metric clone) instead of the DejaVu fallback the engine finds here
for k, f in (('GEO', 'URWGothic-Demi.otf'), ('GEO_BOOK', 'URWGothic-Book.otf')):
    p = f'/usr/share/fonts/opentype/urw-base35/{f}'
    if os.path.exists(p):
        os.environ.setdefault(f'INKPAINT_FONT_{k}', p)

sys.path.insert(0, '/home/nadavo/project-hub/skills/visual-communication/components')
import vc_illustrate as vi  # noqa: E402
import numpy as np  # noqa: E402
from bauhaus import Bauhaus, TINT  # noqa: E402

HERE = Path(__file__).resolve().parent
SLUG = 'householder_geometric'
OUT = HERE / f'{SLUG}.png'
SCRATCH = Path.home() / '.cache/projecthub-visual/tmp/illu/bauhaus'
STAGES = SCRATCH / 'stages'
SEED = 7
t0 = time.time()

# ------------------------------------------------------------------ the mathematics (everything drawn comes from here)
x = np.array([3.0, 4.0])
e1 = np.array([1.0, 0.0])
nx = float(np.linalg.norm(x))                               # 5
v = x - nx * e1                                             # (-2, 4)
vtv = float(v @ v)                                          # 20
Hm = np.eye(2) - 2.0 * np.outer(v, v) / vtv                 # Householder matrix
Hx = Hm @ x                                                 # (5, 0)
vtx = float(v @ x)                                          # 10
proj = (vtx / vtv) * v                                      # projection of x onto v: (-1, 2)
foot = x - proj                                             # where x-Hx crosses the mirror: (4, 2)
dist = abs(vtx) / np.sqrt(vtv)                              # distance of x (and Hx) to the mirror: sqrt(5)
mdir = np.array([-v[1], v[0]]) / np.linalg.norm(v)          # mirror direction, orthogonal to v
if mdir[0] < 0:
    mdir = -mdir                                            # (2, 1)/sqrt(5)
vhat = v / np.linalg.norm(v)
slope = mdir[1] / mdir[0]
assert np.allclose(Hm @ Hm, np.eye(2)) and np.allclose(Hm, Hm.T)
assert np.allclose(Hx, nx * e1) and np.isclose(np.linalg.norm(Hx), nx)
assert np.isclose(abs((Hx - foot) @ vhat), dist) and np.isclose(np.linalg.norm(proj), dist)
assert np.isclose(foot @ vhat, 0)                           # the foot lies on the mirror


def num(a):
    """compact number: integers without decimals, unicode minus"""
    a = float(a) + 0.0
    s = f'{round(a):d}' if np.isclose(a, round(a)) else f'{a:.3f}'
    return s.replace('-', '\u2212')


def vec(p):
    return f'({num(p[0])}, {num(p[1])})'


# ------------------------------------------------------------------ the sheet: research preset of the engine
pal = vi.palette('bauhaus')
BLUE, RED, YELLOW, BLACK, PAPER = pal['blue'], pal['red'], pal['yellow'], pal['black'], pal['paper']
MUTED = pal['muted']
OPA = {BLUE: 0.9, RED: 0.9, YELLOW: 0.62, BLACK: 0.97, MUTED: 0.9}       # upstream covering powers (yellow most transparent)


class ExactBauhaus(Bauhaus):
    """Bauhaus with the press defects switched off: no registration error or screen rotation, a flat ink film
    (no squeegee streaks, blotches or end-of-stroke thinning), no pinholes, no ragged mesh edge noise."""

    def _screen(self, ink):
        if ink in self.screens:
            return self.screens[ink]
        H, W = self.H, self.W
        self.screens[ink] = dict(t=(0.0, 0.0), rot=0.0, film=np.ones((H, W), np.float32),
                                 pins=np.zeros((H, W), np.float32), fine=np.full((H, W), 0.5, np.float32),
                                 roll=(0, 0))
        self._print_marks(ink)
        return self.screens[ink]

    def paper_clean(self, colour, warm='#ece1c8'):
        """flat cream stock: a faint warm cloud only -- no fibres, no pulp flecks, no cockle, no vignette"""
        H, W = self.H, self.W
        self.paper_col = vi_c(colour)
        cloud = __import__('core').noise2d(H, W, 420, 3, self._seed())
        t = np.clip((cloud - 0.35) / 0.55, 0, 1)[..., None] * 0.10
        self.img = (self.paper_col * (1 - t) + vi_c(warm) * t).astype(np.float32)
        self.fibre = np.ones((H, W), np.float32)
        self.light = (1 + 0.012 * (0.5 - (self.XX / W * 0.65 + self.YY / H * 0.35))).astype(np.float32)
        self.tooth = (0.5 + (self.tooth - 0.5) * 0.5).astype(np.float32)   # no bare pits under a full film


def vi_c(h):
    h = h.lstrip('#')
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32) / 255


b = ExactBauhaus(1920, 1080, seed=SEED, misreg=0.0)
W, H = b.W, b.H
b.paper_clean(PAPER)
M = 80                                                      # 1 grid module = 1 unit of the example
b.x0, b.y0, b.x1, b.y1, b.M = 80, 60, 1840, 1020, M        # 22 x 12 modules
OX, OY = b.at(6, 6)                                         # origin of the plane at module (6, 6)


def P(p):
    """plane coordinates (units, y up) -> pixels"""
    return OX + M * p[0], OY - M * p[1]


def pull(mask, ink, **kw):
    b.pull(mask, ink, edge=kw.pop('edge', 0.0), opacity=OPA[ink], **kw)


def arrow(p0, p1, width, head=30, ink=BLACK):
    (ax, ay), (bx, by) = P(p0), P(p1)
    L = np.hypot(bx - ax, by - ay)
    ux, uy = (bx - ax) / L, (by - ay) / L
    hx, hy = bx - ux * head, by - uy * head
    shaft = b.bar(ax, ay, hx + ux * 2, hy + uy * 2, width)
    hw = head * 0.55
    tip = b.poly([(bx, by), (hx - uy * hw, hy + ux * hw), (hx + uy * hw, hy - ux * hw)])
    return np.maximum(shaft, tip)


def seg(p0, p1, width, cap='butt'):
    (ax, ay), (bx, by) = P(p0), P(p1)
    return b.bar(ax, ay, bx, by, width, cap)


def dashed(p0, p1, width, dash=14, gap=10):
    (ax, ay), (bx, by) = P(p0), P(p1)
    L = np.hypot(bx - ax, by - ay)
    ux, uy = (bx - ax) / L, (by - ay) / L
    m = np.zeros((H, W), np.float32)
    s = 0.0
    while s < L:
        e = min(L, s + dash)
        m = np.maximum(m, b.bar(ax + ux * s, ay + uy * s, ax + ux * e, ay + uy * e, width))
        s += dash + gap
    return m


def dimension(p0, p1, width=10, tick=26, gap=5):
    """a measured length: a heavy bar with perpendicular end ticks, pulled back `gap` px at each end"""
    (ax, ay), (bx, by) = P(p0), P(p1)
    L = np.hypot(bx - ax, by - ay)
    ux, uy = (bx - ax) / L, (by - ay) / L
    ax, ay, bx, by = ax + ux * gap, ay + uy * gap, bx - ux * gap, by - uy * gap
    m = b.bar(ax, ay, bx, by, width)
    for cx, cy in ((ax, ay), (bx, by)):
        m = np.maximum(m, b.bar(cx - uy * tick / 2, cy + ux * tick / 2, cx + uy * tick / 2, cy - ux * tick / 2, 4))
    return m


def right_angle(corner, a, c, s=0.32, width=3.5):
    p, q, r = corner + s * a, corner + s * (a + c), corner + s * c
    return np.maximum(seg(p, q, width, 'square'), seg(q, r, width, 'square'))


SUP = 0.62
DRAWN = {'\u2016': 0.38, '\u22a5': 0.78}                     # norm and perp are drawn as rules (missing / tiny glyphs)


def split_drawn(t):
    out, cur = [], ''
    for ch in t:
        if ch in DRAWN:
            out += [cur, ch] if cur else [ch]
            cur = ''
        else:
            cur += ch
    return out + ([cur] if cur else [])


def drawn_glyph(ch, x, base, sz, font, rot=0.0):
    """rule-built glyph at pen position x on baseline `base`; rot (deg ccw) about (x, base)"""
    bw = sz * (0.075 if font == 'geo' else 0.05)
    if ch == '\u2016':
        rects = [(x + sz * u - bw / 2, base - sz * 0.80, x + sz * u + bw / 2, base + sz * 0.16) for u in (0.10, 0.26)]
    else:
        rects = [(x + sz * 0.39 - bw / 2, base - sz * 0.70, x + sz * 0.39 + bw / 2, base),
                 (x + sz * 0.10, base - bw, x + sz * 0.68, base)]
    if not rot:
        return np.maximum.reduce([b.rect(*r) for r in rects])
    t = np.deg2rad(rot)
    c, s_ = np.cos(t), np.sin(t)
    rp = lambda px, py: (x + (px - x) * c + (py - base) * s_, base - (px - x) * s_ + (py - base) * c)
    return np.maximum.reduce([b.poly([rp(r[0], r[1]), rp(r[2], r[1]), rp(r[2], r[3]), rp(r[0], r[3])]) for r in rects])


def rich(parts, x0, y0, size, font='geo', anchor='l'):
    """lettering with superscripts / subscripts: parts = [(text, 'n' | 'sup' | 'sub'), ...]; returns (mask, width)"""
    widths = [sum(DRAWN[q] * size * (SUP if k != 'n' else 1) if q in DRAWN else
                  b.text_width(q, size * (SUP if k != 'n' else 1), font) for q in split_drawn(t)) for t, k in parts]
    total = sum(widths)
    x = x0 - {'l': 0, 'm': total / 2, 'r': total}[anchor]
    m = np.zeros((H, W), np.float32)
    for (t, k), w in zip(parts, widths):
        sz = size * (SUP if k != 'n' else 1)
        dy = {'n': 0, 'sup': -size * 0.42, 'sub': size * 0.16}[k]
        for piece in split_drawn(t):
            if piece in DRAWN:
                m = np.maximum(m, drawn_glyph(piece, x, y0 + dy, sz, font))
                x += DRAWN[piece] * sz
            elif piece:
                m = np.maximum(m, b.text_mask(piece, x, y0 + dy, sz, font))
                x += b.text_width(piece, sz, font)
    return m, total


def ink_text(mask, ink=BLACK, size=30):
    b.pull(mask, ink, edge=float(np.clip((size - 14) / 50, 0, 0.6)), opacity=OPA[ink])


labels = {}                                                 # name -> mask (checked against the geometry below)
geometry = {}                                               # name -> mask of every line / shape in the figure

# ------------------------------------------------------------------ stage 1: grid, title, formula
b.marks(targets=(), crop=True, bar=(1652, 1034), patch=20, gap=4, inks=(YELLOW, RED, BLUE, BLACK))
# construction grid (as Bauhaus.grid, width 1.5) stopped behind the text column under the title; outer frame kept
gx = np.mod(b.XX - b.x0 + M / 2, M) - M / 2
gy = np.mod(b.YY - b.y0 + M / 2, M) - M / 2
gm = np.maximum(np.clip(0.75 - np.abs(gx) + 0.5, 0, 1), np.clip(0.75 - np.abs(gy) + 0.5, 0, 1))
gm *= (np.clip(np.minimum(b.XX - b.x0, b.x1 - b.XX) + 1, 0, 1) * np.clip(np.minimum(b.YY - b.y0, b.y1 - b.YY) + 1, 0, 1))
gm *= 1 - b.rect(1036, 206, 1836, 1016)
b.pull(gm, TINT, edge=0.0)
# thin axes through the origin (the plane's reference frame)
axes = np.maximum(seg((-5.6, 0), (5.6, 0), 2), seg((0, -5.6), (0, 5.6), 2))
pull(axes, MUTED)
geometry['axes'] = axes

RX0, RX1 = 1040, 1840                                       # right column: modules 12 .. 22
tsize = 140
while b.text_width('HOUSEHOLDER', tsize) > RX1 - RX0 + 6:
    tsize -= 1
ink_text(b.text_mask('HOUSEHOLDER', RX0 - 4, 196, tsize), size=tsize)
sub, _ = rich([('a reflection that sends x to ', 'n'), ('\u2016x\u2016 e', 'n'), ('1', 'sub')], RX0, 250, 28,
              font='geo_book')
ink_text(sub, size=28)
# formula knocked out of a black bar (2 modules tall)
FB0, FB1 = 300, 460
fs = 64
lhs = 'H = I \u2212 2 '
lw = b.text_width(lhs, fs)
num_parts = [('v v', 'n'), ('T', 'sup')]
den_parts = [('v', 'n'), ('T', 'sup'), (' v', 'n')]
nw = sum(b.text_width(t, fs * (SUP if k != 'n' else 1)) for t, k in num_parts)
dw = sum(b.text_width(t, fs * (SUP if k != 'n' else 1)) for t, k in den_parts)
fw = max(nw, dw) + 24
fx = RX0 + (RX1 - RX0 - (lw + fw)) / 2
mid = (FB0 + FB1) / 2
knock = b.text_mask(lhs, fx, mid, fs, anchor='lm')
nm, _ = rich(num_parts, fx + lw + fw / 2, mid - 16, fs, anchor='m')
dm, _ = rich(den_parts, fx + lw + fw / 2, mid + 16 + fs * 0.72, fs, anchor='m')
knock = np.maximum.reduce([knock, nm, dm, b.bar(fx + lw, mid, fx + lw + fw, mid, 6)])
pull(b.rect(RX0, FB0, RX1, FB1), BLACK, knock=knock)
b.stage('grid')

# ------------------------------------------------------------------ legend helper (right column, one module per row)
LX = RX0 + 96                                               # text column; swatches sit in the first module
ROW0, ROWH = 520, 76


def legend(i, head_parts, line_parts, swatch, ink):
    y = ROW0 + i * ROWH
    pull(swatch(RX0, y), ink)
    h, _ = rich(head_parts, LX, y + 22, 27)
    ink_text(h, size=27)
    if line_parts:
        ln, _ = rich(line_parts, LX, y + 54, 23, font='geo_book')
        ink_text(ln, size=23)


def sw_arrow(x0, y):
    return np.maximum(b.bar(x0 + 4, y + 18, x0 + 46, y + 18, 12),
                      b.poly([(x0 + 68, y + 18), (x0 + 44, y + 4), (x0 + 44, y + 32)]))


# ------------------------------------------------------------------ stage 2: the input x (blue)
xm = arrow((0, 0), x, 16, 36)
pull(xm, BLUE)
pull(b.circle(*P(x), 11), BLUE)
geometry['x'] = xm
lab = b.text_mask('x', *P(x + 0.62 * x / nx + np.array([-0.05, 0.0])), 54, anchor='mm')
ink_text(lab, BLUE, 54)
labels['x'] = lab
legend(0, [('INPUT   x = ' + vec(x), 'n')], [('\u2016x\u2016 = ' + num(nx), 'n')], sw_arrow, BLUE)
b.stage('x')

# ------------------------------------------------------------------ stage 3: v and the mirror (the red accent)
T = 5.9
mirror = seg(-T * mdir, T * mdir, 10)
pull(mirror, RED)
geometry['mirror'] = mirror
vm = arrow((0, 0), v, 4, 22)
pull(vm, BLACK)
geometry['v'] = vm
lab = b.text_mask('v', *P(v + np.array([-0.38, -0.05])), 46, anchor='mm')
ink_text(lab, BLACK, 46)
labels['v'] = lab
# mirror label, written along the line in the empty lower-left quadrant, below it
ang = np.degrees(np.arctan2(mdir[1], mdir[0]))
c = -3.4 * mdir + 0.42 * np.array([mdir[1], -mdir[0]])
ms, w1, gp = 30, b.text_width('MIRROR', 30, spacing=2), 14
w_all = w1 + gp + DRAWN['\u22a5'] * ms + 12 + b.text_width('v', ms)
cx_, cy_ = P(c)
ux_, uy_ = np.cos(np.radians(ang)), -np.sin(np.radians(ang))   # along the line, in pixels
along = lambda d: (cx_ + ux_ * (d - w_all / 2), cy_ + uy_ * (d - w_all / 2))
capm = 0.5 * 0.72 * ms                                      # baseline sits half a cap height below the centre line
base_off = lambda d: (along(d)[0] - uy_ * capm, along(d)[1] + ux_ * capm)
lab = np.maximum.reduce([b.text_mask('MIRROR', *base_off(0), ms, anchor='ls', rot=ang, spacing=2),
                         drawn_glyph('\u22a5', *base_off(w1 + gp), ms, 'geo', rot=ang),
                         b.text_mask('v', *base_off(w1 + gp + DRAWN['\u22a5'] * ms + 12), ms, anchor='ls', rot=ang)])
ink_text(lab, RED, 30)
labels['mirror'] = lab
legend(1, [('MIRROR   the line \u22a5 v through 0', 'n')],
       [(f'direction (2, 1) \u00b7 slope {mdir[1] / mdir[0]:.1f}', 'n')],
       lambda x0, y: b.bar(x0 + 2, y + 30, x0 + 66, y + 6, 10), RED)
legend(2, [('v = x \u2212 \u2016x\u2016 e', 'n'), ('1', 'sub'), (' = ' + vec(v), 'n')],
       [('v', 'n'), ('T', 'sup'), (f'v = {num(vtv)}', 'n')],
       lambda x0, y: b.bar(x0 + 4, y + 18, x0 + 66, y + 18, 4), BLACK)
b.stage('mirror')

# ------------------------------------------------------------------ stage 4: the reflection Hx and the equal distances
hm = arrow((0, 0), Hx, 16, 36)
pull(hm, BLACK)
pull(b.circle(*P(Hx), 11), BLACK)
geometry['Hx'] = hm
bars = np.maximum.reduce([dimension(x, foot), dimension(foot, Hx), dimension((0, 0), proj)])
pull(bars, BLACK)
geometry['bars'] = bars
pa = dashed(x, proj, 3.5, dash=16, gap=11)
pull(pa, BLACK)
geometry['dashed'] = pa
ra = np.maximum(right_angle(foot, mdir, vhat), right_angle(proj, mdir, -vhat))
pull(ra, BLACK)
geometry['right_angles'] = ra
pull(b.circle(*P(foot), 7), BLACK)
pull(b.circle(*P(proj), 7), BLACK)
pull(b.circle(OX, OY, 8), BLACK)
lab = b.text_mask('Hx', *P(Hx + np.array([-0.55, -0.62])), 50, anchor='mm')
ink_text(lab, BLACK, 50)
labels['Hx'] = lab
# the three equal lengths: labels sit beside each bar, on the side toward the origin (parallel to the mirror)
for name, a0, a1, side in (('d1', x, foot, -1), ('d2', foot, Hx, -1), ('d3', (0, 0), proj, -1)):
    m_ = (np.asarray(a0) + np.asarray(a1)) / 2 + side * 0.48 * mdir
    lab = b.text_mask('\u221a5', *P(m_), 30, anchor='mm')
    ink_text(lab, BLACK, 30)
    labels[name] = lab
lab, _ = rich([('proj', 'n'), ('v', 'sub'), (' x', 'n')], *P(proj + np.array([-0.3, 0.3])), 24, font='geo_book',
              anchor='r')
ink_text(lab, BLACK, 22)
labels['proj'] = lab
legend(3, [('OUTPUT   Hx = x \u2212 2 (v', 'n'), ('T', 'sup'), ('x / v', 'n'), ('T', 'sup'),
           (f'v) v = {vec(Hx)}', 'n')],
       [('= \u2016x\u2016 e', 'n'), ('1', 'sub'), ('   \u00b7   H', 'n'), ('2', 'sup'), (' = I,  H', 'n'), ('T', 'sup'),
        (' = H', 'n')], sw_arrow, BLACK)
legend(4, [('EQUAL DISTANCES   |v', 'n'), ('T', 'sup'), (f'x| / \u2016v\u2016 = \u221a5 \u2248 {dist:.3f}', 'n')],
       [('x and Hx sit \u221a5 either side of the mirror;  \u2016proj', 'n'), ('v', 'sub'),
        (' x\u2016 = \u221a5 too', 'n')],
       lambda x0, y: np.maximum.reduce([b.bar(x0 + 6, y + 20, x0 + 64, y + 20, 10)]
                                       + [b.bar(xx, y + 7, xx, y + 33, 4) for xx in (x0 + 6, x0 + 64)]), BLACK)
b.stage('reflection')

# ------------------------------------------------------------------ stage 5: the invariant circle (yellow)
ringm = b.ring(OX, OY, M * nx, 16)
pull(ringm, YELLOW)
pull(b.circle(*P(x), 11), BLUE)                            # endpoints reprinted over the yellow
pull(b.circle(*P(Hx), 11), BLACK)
geometry['ring'] = ringm
legend(5, [(f'INVARIANT   \u2016Hx\u2016 = \u2016x\u2016 = {num(np.linalg.norm(Hx))}', 'n')],
       [('H is orthogonal: it preserves every length', 'n')],
       lambda x0, y: b.ring(x0 + 34, y + 20, 20, 9), YELLOW)
b.stage('circle')

# ------------------------------------------------------------------ captions in the margins
cap, _ = rich([('exact geometry, to scale  \u00b7  1 grid module = 1 unit  \u00b7  all numbers computed in the script', 'n')],
              RX0, 996, 19, font='geo_book')
ink_text(cap, size=19)
ink_text(b.text_mask('HOUSEHOLDER REFLECTION  \u00b7  WORKED EXAMPLE  x = (3, 4)', 100, 44, 14, font='geo_book',
                     spacing=1.5), size=14)
ink_text(b.text_mask('SCREENS  Y \u00b7 R \u00b7 B \u00b7 K', 1630, 1052, 13, font='geo_book', anchor='rs',
                     spacing=1.5), size=13)

# ------------------------------------------------------------------ integrity check: no label touches a line
for ln, lm in labels.items():
    for gn, gm in geometry.items():
        ov = float(np.minimum(lm, gm).sum())
        if ov > 0.5:
            print(f'COLLISION label {ln!r} x {gn!r}: {ov:.1f} px')

SCRATCH.mkdir(parents=True, exist_ok=True)
if STAGES.exists():
    for f in STAGES.iterdir():
        f.unlink()
b.save(str(OUT), str(STAGES))
print(f'{OUT}  render {time.time() - t0:.1f}s')
print(f'x={vec(x)} v={vec(v)} Hx={vec(Hx)} proj={vec(proj)} foot={vec(foot)} dist={dist:.4f} slope={slope:.2f}')
vi.previews(OUT)
vi.stages_gif(STAGES, HERE / f'{SLUG}.gif', width=960)
for f in HERE.iterdir():
    f.chmod(0o644)
HERE.chmod(0o755)
print(f'total {time.time() - t0:.1f}s')

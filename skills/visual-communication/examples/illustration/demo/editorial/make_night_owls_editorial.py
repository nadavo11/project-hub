"""Night Owls — editorial / risograph demo (5 spot inks on midnight-blue stock).

Composition plan
  Focal element: a reader in a coral armchair under the warm cone of an arched floor lamp (right-centre).
  Counterweight: a tall arched window (left) with teal night sky, crescent moon, rooftops and a cat on the sill.
  Reading order: lamp glow -> reader + open book -> cat looking out -> moon; book stacks anchor the floor; title top-right.
  Inks: yellow (lamp light), coral (chair), teal (sky, sweater, rug), cream (moon, frame, pages, type), deep navy (line,
  silhouettes). Light inks print opaque-ish on the dark stock (riso on coloured paper); the lamp light SCREENS; shadows overprint.

Regenerate: TMPDIR=~/.cache/projecthub-visual/tmp ~/.cache/projecthub-visual/venv/bin/python make_night_owls_editorial.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, "/home/nadavo/project-hub/skills/visual-communication/components")
import vc_illustrate as vi  # noqa: E402  (puts the engines on sys.path)
import numpy as np  # noqa: E402
from editorial import Editorial, _c  # noqa: E402
from core import spline, noise2d, smoothstep, blur, text_mask  # noqa: E402

OUT = Path(__file__).resolve().parent
SLUG = "night_owls_editorial"
W, H = 1600, 1000
SEED = 2207

STOCK = "#18244a"     # midnight-blue paper stock (full bleed)
YELLOW = "#ffc44d"
CORAL = "#ff6a5c"
TEAL = "#2db3a3"
CREAM = "#f3e3c3"
DEEP = "#0a1130"


class NightEditorial(Editorial):
    """Editorial on dark stock. The upstream engine only multiplies inks onto cream paper, which would make every ink
    darker than the midnight ground. Here each print call picks a blend: 'normal' (opaque-ish riso ink on coloured
    stock, the default), 'multiply' (overprint shading) or 'screen' (lamp light). Grain capped, specks removed."""

    def __init__(self, W, H, seed, stock):
        super().__init__(W, H, seed=seed, stock=stock, misreg=1.2)
        self.mode = "normal"
        g = np.ones((H, W, 3), np.float32) * _c(stock)
        g *= (0.975 + 0.05 * noise2d(H, W, 260, 3, 5))[..., None]                 # soft stock mottling
        self.img = g

    def fill(self, mask, ink, density=0.92, grain=0.04, mode=None):
        mode = mode or self.mode
        grain = min(grain, 0.05)
        col = _c(ink)
        m = self._shift(mask, ink if isinstance(ink, str) else tuple(ink))
        uneven = density - 0.05 * noise2d(self.H, self.W, 140, 3, self._seed())
        g = self.rng.random((self.H, self.W)).astype(np.float32)
        keep = smoothstep(-0.02, 0.02, (1 - grain) - g) if grain else 1.0
        a = (np.clip(blur(np.clip(m, 0, 1) * keep, 0.4), 0, 1) * np.clip(uneven, 0, 1))[..., None]
        if mode == "multiply":
            self.img *= 1 - a * (1 - col)
        elif mode == "screen":
            self.img = 1 - (1 - self.img) * (1 - a * col)
        else:
            self.img = self.img * (1 - a) + col * a

    def _with(self, mode, fn, *a, **k):
        old, self.mode = self.mode, mode or self.mode
        try:
            fn(*a, **k)
        finally:
            self.mode = old

    def halftone(self, mask, ink, cell=11, angle=0.5, amount=0.6, mode=None):
        self._with(mode, super().halftone, mask, ink, cell, angle, amount)

    def line(self, pts, ink=DEEP, width=4, wobble=0.9, closed=False, breaks=0.0, mode=None):
        self._with(mode, super().line, pts, ink, width, wobble=wobble, closed=closed, breaks=breaks)

    def text(self, s, xy, size, ink=CREAM, weight=700, anchor="la", density=0.96, spacing=0.0):
        f = vi._font(size, weight)
        self.fill(text_mask(self.H, self.W, s, f, xy, anchor=anchor, spacing=spacing), ink, density=density, grain=0)

    def radial(self, cx, cy, r, p=1.6):
        return np.clip(1 - np.hypot(self.XX - cx, self.YY - cy) / r, 0, 1) ** p


def build():
    t0 = time.time()
    e = NightEditorial(W, H, SEED, STOCK)
    rng = np.random.default_rng(11)
    FLOOR = 900

    # ------------------------------------------------------------ wall + floor
    e.halftone(np.clip((e.YY - 120) / 780, 0, 1) * 0.5, DEEP, cell=9, angle=0.78, amount=0.35)   # dusk toward floor
    e.fill((e.YY >= FLOOR).astype(np.float32), DEEP, density=0.55)
    e.line([(0, FLOOR), (W, FLOOR)], DEEP, 4, wobble=0.4)
    e.stage("ground")

    # ------------------------------------------------------------ window: sky, moon, rooftops
    WX0, WX1, WY, WTOP = 130, 620, 660, 300
    WCX, WR = (WX0 + WX1) / 2, (WX1 - WX0) / 2
    win = np.maximum(e.rrect(WX0, WTOP, WX1, WY, 1) * (e.YY >= WTOP),
                     e.ellipse(WCX, WTOP, WR, 200) * (e.YY < WTOP + 1))
    win = np.clip(win, 0, 1)
    e.fill(win, TEAL, density=0.30)
    e.halftone(win * np.clip(1 - (e.YY - 100) / 520, 0, 1), DEEP, cell=8, angle=0.4, amount=0.45)
    MX, MY = 505, 225
    e.halftone(win * e.radial(MX, MY, 170, 1.3), CREAM, cell=7, angle=0.9, amount=0.35)          # moon halo
    moon = np.clip(e.circle(MX, MY, 52) - e.circle(MX + 26, MY - 16, 46), 0, 1)
    e.fill(moon, CREAM, density=0.97)
    for _ in range(26):                                                                         # stars
        x, y = rng.uniform(WX0 + 20, WX1 - 20), rng.uniform(130, 440)
        if np.hypot(x - MX, y - MY) < 95 or win[int(y), int(x)] < 0.9:
            continue
        e.fill(e.circle(x, y, rng.uniform(1.4, 2.8)), CREAM, density=0.9)
    # rooftops (left to right): (x0, x1, wall top, roof kind)
    roofs = [(110, 205, 500, "pitch"), (205, 290, 545, "flat"), (290, 395, 470, "pitch"), (395, 455, 560, "flat"),
             (455, 560, 515, "pitch"), (560, 640, 540, "flat")]
    sky_city = np.zeros((H, W), np.float32)
    lit = []
    for x0, x1, top, kind in roofs:
        pts = [(x0, WY), (x0, top)]
        pts += [((x0 + x1) / 2, top - 42)] if kind == "pitch" else [(x0 + 8, top - 6), (x1 - 8, top - 6)]
        pts += [(x1, top), (x1, WY)]
        sky_city = np.maximum(sky_city, e.poly(pts))
        for wx in np.arange(x0 + 14, x1 - 18, 24):
            for wy in np.arange(top + 18, WY - 40, 30):
                if rng.random() < 0.22:
                    lit.append((wx, wy))
    sky_city = np.maximum(sky_city, e.rrect(330, 418, 346, 470, 1))                               # chimneys
    sky_city = np.maximum(sky_city, e.rrect(505, 462, 519, 515, 1))
    e.fill(sky_city * win, DEEP, density=0.6)
    for wx, wy in lit:
        e.fill(e.rrect(wx, wy, wx + 10, wy + 14, 1) * win, YELLOW, density=0.85)
    # frame + mullions
    th = np.linspace(np.pi, 2 * np.pi, 60)
    arch = [(WX0, WY)] + [(WCX + WR * np.cos(t), WTOP + 200 * np.sin(t)) for t in th] + [(WX1, WY)]
    e.line(arch, CREAM, 12, wobble=0.7)
    e.line([(WCX, 100), (WCX, WY)], CREAM, 7, wobble=0.5)
    e.line([(WX0, 420), (WX1, 420)], CREAM, 7, wobble=0.5)
    e.fill(e.rrect(100, 652, 650, 684, 6), CREAM, density=0.92)                                  # sill
    e.fill(e.rrect(100, 676, 650, 684, 2), DEEP, density=0.35, mode="multiply")
    e.stage("window")

    # ------------------------------------------------------------ cat on the sill
    CX = 470
    cat = np.maximum(e.ellipse(CX, 604, 50, 54), e.circle(CX, 528, 33))
    cat = np.maximum(cat, e.poly([(CX - 31, 520), (CX - 26, 478), (CX - 6, 500)]))
    cat = np.maximum(cat, e.poly([(CX + 31, 520), (CX + 26, 478), (CX + 6, 500)]))
    e.fill(cat, DEEP, density=0.98)
    tail = spline([(CX + 40, 640), (CX + 72, 662), (CX + 80, 700), (CX + 66, 742)], 16)
    e.line(tail, DEEP, 13, wobble=0.5)
    rim = [(CX + 50 * np.cos(t), 604 + 54 * np.sin(t)) for t in np.linspace(-1.3, 1.0, 30)]
    e.line(rim, CORAL, 3.4, wobble=0.3)
    e.line([(CX + 33 * np.cos(t), 528 + 33 * np.sin(t)) for t in np.linspace(-0.9, 0.9, 20)], CORAL, 3, wobble=0.3)
    for dx in (-12, 12):
        e.fill(e.ellipse(CX + dx, 526, 5.5, 4), YELLOW, density=0.97)
    e.stage("cat")

    # ------------------------------------------------------------ lamp glow (screened light on the wall)
    LX, LY = 1020, 325                                                     # bulb under the shade
    e.fill(e.radial(LX, LY, 520, 1.8), YELLOW, density=0.42, mode="screen")
    e.halftone(e.radial(LX, LY, 540, 1.2) * (1 - e.radial(LX, LY, 250, 1.0)) * (e.YY < FLOOR), YELLOW,
               cell=10, angle=0.3, amount=0.16, mode="screen")
    e.stage("glow")

    # ------------------------------------------------------------ book stacks
    def stack(cx, base, books, tilt_rng):
        y = base
        for i, (h, w, ink) in enumerate(books):
            off = tilt_rng.uniform(-14, 14)
            x0, x1 = cx - w / 2 + off, cx + w / 2 + off
            e.fill(e.rrect(x0, y - h, x1, y, 4), ink, density=0.93)
            e.fill(e.rrect(x0, y - h, x1, y - h + 6, 2), DEEP, density=0.18, mode="multiply")
            e.line([(x0, y - h), (x1, y - h), (x1, y), (x0, y)], DEEP, 2.6, closed=True, wobble=0.4)
            band = x0 + 14 + tilt_rng.uniform(0, 12)
            e.line([(band, y - h + 5), (band, y - 5)], DEEP, 2.2, wobble=0.2)
            e.line([(band + 8, y - h + 5), (band + 8, y - 5)], DEEP, 2.2, wobble=0.2)
            y -= h
        return y
    brng = np.random.default_rng(3)
    inks = [CORAL, TEAL, CREAM, YELLOW, TEAL, CORAL, CREAM, TEAL, YELLOW]
    books_r = [(int(brng.integers(26, 42)), int(brng.integers(150, 210)), inks[i]) for i in range(9)]
    top = stack(1395, FLOOR, books_r, brng)
    # mug with steam on the tall stack
    e.fill(e.rrect(1372, top - 52, 1418, top, 8), CREAM, density=0.95)
    e.line([(1418, top - 40), (1436, top - 36), (1436, top - 18), (1418, top - 14)], CREAM, 5, wobble=0.3)
    e.line([(1372, top - 52), (1418, top - 52), (1418, top), (1372, top)], DEEP, 2.6, closed=True, wobble=0.3)
    for sx in (1386, 1404):
        e.line(spline([(sx, top - 62), (sx - 8, top - 82), (sx + 6, top - 102), (sx - 2, top - 122)], 10),
               CREAM, 3, wobble=0.4)
    books_l = [(34, 200, TEAL), (28, 170, CORAL), (38, 185, YELLOW), (26, 150, CREAM)]
    stack(330, FLOOR, books_l, brng)
    e.stage("books")

    # ------------------------------------------------------------ rug
    rug = e.ellipse(940, 935, 440, 46)
    e.fill(rug, TEAL, density=0.55)
    e.halftone(rug * np.clip((e.XX - 520) / 860, 0, 1), DEEP, cell=8, angle=1.2, amount=0.4)
    e.line([(940 + 440 * np.cos(t), 935 + 46 * np.sin(t)) for t in np.linspace(0, 2 * np.pi, 90)], CREAM, 2.4,
           wobble=0.5)
    e.stage("rug")

    # ------------------------------------------------------------ armchair
    back = e.rrect(790, 455, 1070, 800, 70)
    armL, armR = e.rrect(742, 625, 842, 885, 40), e.rrect(1018, 625, 1118, 885, 40)
    seat = e.rrect(820, 742, 1040, 812, 22)
    e.fill(back, CORAL, density=0.94)
    e.halftone(back * np.clip((1040 - e.XX) / 260, 0, 1), DEEP, cell=9, angle=0.6, amount=0.38, mode="multiply")
    for xl in (770, 1090):
        e.fill(e.rrect(xl - 6, 870, xl + 6, 905, 2), DEEP, density=0.95)
    e.fill(seat, CORAL, density=0.94)
    e.fill(seat * np.clip((e.YY - 790) / 22, 0, 1), DEEP, density=0.4, mode="multiply")
    e.stage("chair")

    # ------------------------------------------------------------ reader
    PX = 930
    # legs (navy trousers) + cream socks/shoes
    for kx, fx in ((893, 880), (967, 985)):
        e.line([(kx, 790), (fx, 880)], DEEP, 40, wobble=0.4)
        e.fill(e.ellipse(fx + (-8 if fx < PX else 8), 886, 28, 12), CREAM, density=0.95)
    e.fill(e.rrect(860, 735, 1000, 805, 30), DEEP, density=0.97)                                   # lap
    torso = e.rrect(866, 568, 994, 760, 46)
    e.fill(torso, TEAL, density=0.96)
    e.halftone(torso * np.clip((975 - e.XX) / 120, 0, 1), DEEP, cell=7, angle=0.2, amount=0.45, mode="multiply")
    e.fill(e.rrect(912, 548, 948, 580, 10), CREAM, density=0.95)                                   # neck
    e.fill(e.circle(PX, 515, 44), CREAM, density=0.97)                                             # face
    e.fill(e.circle(PX, 515, 44), CORAL, density=0.12, mode="multiply")
    hair = np.maximum(e.ellipse(PX, 496, 50, 36) * (e.YY < 506 + 0.25 * (e.XX - PX)), e.circle(PX - 8, 456, 22))
    e.fill(hair, DEEP, density=0.97)
    for gx in (913, 949):                                                                          # round glasses
        th = np.linspace(0, 2 * np.pi, 36)
        e.line(np.c_[gx + 13 * np.cos(th), 524 + 13 * np.sin(th)], DEEP, 3.2, wobble=0.2)
    e.line([(926, 522), (936, 522)], DEEP, 3, wobble=0.1)
    e.line(spline([(921, 549), (930, 554), (940, 549)], 6), DEEP, 2.6, wobble=0.1)
    # open book held at the chest
    e.fill(e.poly([(860, 640), (930, 654), (1000, 640), (1004, 704), (930, 716), (856, 704)]), CORAL, density=0.96)
    e.fill(e.poly([(866, 636), (930, 650), (930, 706), (864, 694)]), CREAM, density=0.97)
    e.fill(e.poly([(994, 636), (930, 650), (930, 706), (996, 694)]), CREAM, density=0.97)
    e.line([(930, 650), (930, 706)], DEEP, 2.4, wobble=0.1)
    for k in range(4):
        y = 662 + k * 9
        e.line([(876, y - 3 + k * 0.3), (918, y + 3)], DEEP, 1.6, wobble=0.15)
        e.line([(942, y + 3), (984, y - 3)], DEEP, 1.6, wobble=0.15)
    # arms + hands
    e.line(spline([(880, 590), (858, 640), (866, 690)], 8), TEAL, 26, wobble=0.3)
    e.line(spline([(980, 590), (1002, 640), (994, 690)], 8), TEAL, 26, wobble=0.3)
    e.fill(e.circle(866, 694, 13), CREAM, density=0.97)
    e.fill(e.circle(994, 694, 13), CREAM, density=0.97)
    # chair arms in front of the reader's elbows
    e.fill(armL, CORAL, density=0.95)
    e.fill(armR, CORAL, density=0.95)
    e.halftone(armL * np.clip((842 - e.XX) / 100, 0, 1), DEEP, cell=9, angle=0.6, amount=0.55, mode="multiply")
    e.halftone(armR * np.clip((1118 - e.XX) / 100, 0, 1) * 0.5, DEEP, cell=9, angle=0.6, amount=0.4, mode="multiply")
    for x0, x1 in ((742, 842), (1018, 1118)):
        e.line([(x0 + 40, 625), (x1 - 40, 625)], DEEP, 3, wobble=0.3)
    e.stage("reader")

    # ------------------------------------------------------------ lamp + its cone of light
    e.fill(e.ellipse(1200, 898, 62, 13), CREAM, density=0.95)
    e.fill(e.ellipse(1200, 898, 62, 13) * (e.YY > 898), DEEP, density=0.3, mode="multiply")
    pole = spline([(1200, 896), (1200, 560), (1198, 300), (1178, 230), (1120, 204), (1058, 210), (1022, 232)], 16)
    e.line(pole, CREAM, 7, wobble=0.4)
    cone = e.poly([(958, 318), (1084, 318), (1190, 860), (760, 860)])
    fade = np.clip(1 - (e.YY - 318) / 600, 0, 1) ** 1.3
    e.fill(cone * fade, YELLOW, density=0.30, mode="screen")
    e.halftone(cone * fade, YELLOW, cell=8, angle=0.25, amount=0.18, mode="screen")
    e.fill(e.radial(LX, 322, 120, 1.4), YELLOW, density=0.8, mode="screen")                       # hot bulb
    shade = e.poly([(990, 232), (1052, 232), (1094, 322), (948, 322)])
    e.fill(shade, YELLOW, density=0.97)
    e.halftone(shade * np.clip((1030 - e.XX) / 90, 0, 1), CORAL, cell=6, angle=0.9, amount=0.55, mode="multiply")
    e.line([(990, 232), (1052, 232), (1094, 322), (948, 322)], DEEP, 3, closed=True, wobble=0.3)
    e.stage("lamp")

    # ------------------------------------------------------------ framed owl print + title
    FX0, FY0, FX1, FY1 = 1300, 300, 1480, 500
    e.fill(e.rrect(FX0, FY0, FX1, FY1, 4), CREAM, density=0.95)
    e.fill(e.rrect(FX0 + 16, FY0 + 16, FX1 - 16, FY1 - 16, 2), TEAL, density=0.9)
    ox, oy = (FX0 + FX1) / 2, (FY0 + FY1) / 2 + 12
    owl = np.maximum(e.ellipse(ox, oy + 10, 46, 58), e.poly([(ox - 44, oy - 30), (ox - 38, oy - 70), (ox - 10, oy - 42),
                                                            (ox + 10, oy - 42), (ox + 38, oy - 70), (ox + 44, oy - 30)]))
    e.fill(owl, CORAL, density=0.95)
    e.halftone(e.ellipse(ox, oy + 26, 30, 34), DEEP, cell=6, angle=0.5, amount=0.4, mode="multiply")
    for dx in (-19, 19):
        e.fill(e.circle(ox + dx, oy - 22, 15), YELLOW, density=0.97)
        e.fill(e.circle(ox + dx, oy - 22, 6), DEEP, density=0.97)
    e.fill(e.poly([(ox - 6, oy - 10), (ox + 6, oy - 10), (ox, oy + 2)]), YELLOW, density=0.97)
    e.line([(FX0, FY0), (FX1, FY0), (FX1, FY1), (FX0, FY1)], DEEP, 2.6, closed=True, wobble=0.3)

    e.text("Night Owls", (1555, 44), 84, CREAM, 700, anchor="ra")
    e.text("reading by lamplight", (1555, 146), 28, YELLOW, 600, anchor="ra", spacing=1.5)
    e.fill(e.rrect(1335, 190, 1555, 196, 3), CORAL, density=0.95)
    e.stage("title")

    png = OUT / f"{SLUG}.png"
    e.save(str(png))
    vi.previews(png)
    for f in OUT.iterdir():
        f.chmod(0o644)
    print(f"saved {png}  ({time.time() - t0:.1f}s)")


if __name__ == "__main__":
    build()

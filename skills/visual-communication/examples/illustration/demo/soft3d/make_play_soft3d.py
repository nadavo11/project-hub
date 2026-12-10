"""PLAY (soft 3D demo): a toy-like candy still life on a coral-to-violet studio cyclorama.

Composition plan
    Focal element: the puffy four-colour word "PLAY" standing on a two-tier pearl podium, centre frame.
    Supporting cast: stacked rounded blocks (left), a standing ring (right), capsules and glossy/matte balls
        scattered in depth so the eye zig-zags front-left -> word -> ring -> back.
    Ground: full-bleed coral floor fading by haze into the same coral horizon, then up into deep violet --
        no white anywhere; contact shadows and AO ground every object.
Regenerate: TMPDIR=~/.cache/projecthub-visual/tmp ~/.cache/projecthub-visual/venv/bin/python make_play_soft3d.py
    (--scale 0.5 --ss 1 for a quick preview). Seed 11; output is deterministic.
"""
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, "/home/nadavo/project-hub/skills/visual-communication/components")
import vc_illustrate as vi  # noqa: E402
from soft3d import Soft3D  # noqa: E402

HERE = Path(__file__).resolve().parent
SLUG = "play_soft3d"


def arg(name, default, cast=float):
    return cast(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default


SCALE, SS = arg("--scale", 1.0), arg("--ss", 1.5)
OUT = Path(arg("--out", str(HERE), str))
t0 = time.time()

# candy palette
PINK, BERRY, MINT, SKY, BUTTER, LILAC, PEACH, TEAL = ("#ff7aa8", "#e2457a", "#7fe0c0", "#73b8ff",
                                                     "#ffd166", "#b99cff", "#ffb08a", "#2fc6c0")
FLOOR, HORIZON, TOP = "#f2836f", "#f58a78", "#5a2f9e"

s = Soft3D(int(1920 * SCALE), int(1080 * SCALE), seed=11, eye=(0.0, 2.35, -9.6), target=(0.0, 1.2, 1.2),
           fov=34, record=False)
s.floor(FLOOR, mat="matte")


def _backdrop(D):  # wider cyclorama sweep than the engine's: coral at the horizon -> violet near the top edge
    from soft3d import smoothstep
    e = s.env
    t = smoothstep(-0.02, 0.2, D[:, 1])[:, None] ** 0.9
    return (e["hor"] * (1 - t) + e["top"] * t) * e["k"] * 1.12


s._backdrop = _backdrop

# podium: two rounded pucks
s.cylinder((0.0, 0.11, 1.4), 3.0, 0.22, round=0.08, colour="#c58af0", mat="pearl")
s.cylinder((0.0, 0.40, 1.4), 2.55, 0.36, round=0.12, colour="#f29cc6", mat="pearl")
PODIUM_TOP = 0.58

word = s.text("PLAY", at=(0.0, PODIUM_TOP - 0.02, 1.55), size=1.75, depth=0.6, colour=PINK, mat="candy",
              spacing=0.06, bob=[0.0, 0.0, 0.0, 0.0], roll=[-4, 3, -3, 5], turn=[8, -4, 4, -8])
for hid, col in zip(word["heroes"], (BERRY, BUTTER, SKY, MINT)):
    s.heroes[hid]["mat"] = s._mat(col, "candy")

# little balls on the podium lip
for x, z, r, c, m in [(-2.05, 0.55, 0.17, LILAC, "candy"), (2.0, 0.45, 0.14, PEACH, "satin"),
                      (1.45, 0.0, 0.1, BUTTER, "candy"), (-1.35, -0.05, 0.11, TEAL, "satin")]:
    s.ball(x, PODIUM_TOP + r, z, r, c, mat=m)

# left: stacked rounded blocks
bx, bz = -4.25, 0.9
y = 0.0
for (w, h, d), c, yaw in [((1.25, 0.62, 1.25), SKY, 12), ((1.0, 0.55, 1.0), BUTTER, -14), ((0.78, 0.5, 0.78), PINK, 28)]:
    s.rbox((bx, y + h / 2, bz), (w, h, d), radius=0.16, colour=c, mat="satin" if c == BUTTER else "candy", yaw=yaw)
    y += h
s.ball(bx + 0.05, y + 0.3, bz, 0.3, MINT, mat="candy")
s.rbox((-3.0, 0.22, -0.75), (0.5, 0.44, 0.5), radius=0.13, colour=LILAC, mat="satin", yaw=-25)

# right: a stack of pucks; front: a ring lying on the floor cradling a ball
s.cylinder((4.3, 0.15, 1.9), 0.62, 0.3, round=0.1, colour=LILAC, mat="satin")
s.cylinder((4.3, 0.45, 1.9), 0.48, 0.3, round=0.1, colour=PEACH, mat="candy")
s.cylinder((4.3, 0.75, 1.9), 0.34, 0.3, round=0.1, colour=SKY, mat="satin")
s.torus((3.25, 0.17, -1.85), 0.55, 0.17, colour=BERRY, mat="candy", pitch=12, yaw=20)
s.ball(3.25, 0.5, -1.85, 0.4, BUTTER, mat="candy")
s.capsule((3.0, 0.62, 2.3), 0.85, 0.3, colour=TEAL, mat="satin")
s.capsule((0.95, 0.2, -3.0), 0.9, 0.2, colour=MINT, mat="candy", yaw=70, roll=90)
s.capsule((-1.5, 0.16, -2.05), 0.6, 0.16, colour=LILAC, mat="candy", yaw=25, roll=90)

# loose balls on the floor: a mix of glossy candy and matte satin
for x, z, r, c, m in [(-2.25, -1.0, 0.42, PEACH, "satin"), (1.45, -1.85, 0.3, PINK, "candy"),
                      (0.3, -2.25, 0.16, SKY, "candy"), (-0.5, -2.35, 0.2, MINT, "satin"),
                      (4.6, -0.35, 0.36, LILAC, "candy"), (3.85, 0.05, 0.16, MINT, "candy"),
                      (-3.5, 2.6, 0.5, TEAL, "candy"), (-5.6, -0.2, 0.26, BERRY, "satin"),
                      (5.6, 2.4, 0.45, BUTTER, "satin"), (1.0, 3.6, 0.3, SKY, "satin"),
                      (-1.5, 3.4, 0.24, PINK, "candy"), (-3.25, -2.2, 0.14, BUTTER, "candy")]:
    s.ball(x, r, z, r, c, mat=m)

s.lens(focus=word, aperture=0.0035, max_blur=0.008)
s.sky(top=TOP, horizon=HORIZON, ground=FLOOR, strength=0.95, haze=14, haze_start=9)
s.key(azimuth=-42, elevation=52, colour="#fff2e6", strength=1.6, size=12)
s.rim(azimuth=160, elevation=26, colour="#ffd2f0", strength=1.2)
s.softbox(azimuth=30, elevation=36, width=24, height=10, strength=0.7)
s.film(bloom=0.12, vignette=0.14, grain=0.004)

png = OUT / f"{SLUG}.png"
s.save(str(png), ss=SS)
t_render = time.time() - t0
vi.previews(png)
for p in OUT.glob(f"{SLUG}*.png"):
    p.chmod(0o644)

from PIL import Image  # noqa: E402
a = np.asarray(Image.open(png).convert("RGB"), np.float32)
b = int(40 * a.shape[1] / 1920)
strip = np.concatenate([a[:b].reshape(-1, 3), a[-b:].reshape(-1, 3), a[:, :b].reshape(-1, 3), a[:, -b:].reshape(-1, 3)])
corners = {k: a[sl].reshape(-1, 3).mean(0).round(1).tolist() for k, sl in
           {"tl": np.s_[:b, :b], "tr": np.s_[:b, -b:], "bl": np.s_[-b:, :b], "br": np.s_[-b:, -b:]}.items()}
print(f"border strip mean RGB {strip.mean(0).round(1).tolist()}, max-channel-mean {strip.mean(0).max():.1f}; "
      f"corners {corners}")
print(f"render {t_render:.1f}s -> {png}")

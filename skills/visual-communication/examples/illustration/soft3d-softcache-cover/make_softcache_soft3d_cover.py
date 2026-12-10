"""SoftCache cover (soft 3D): the denoising trajectory as a row of soft balls on a sigma rail.

Regenerate (one command, ~2-3 min on CPU at full quality):
    TMPDIR=~/.cache/projecthub-visual/tmp ~/.cache/projecthub-visual/venv/bin/python make_softcache_soft3d_cover.py
    options: --scale 0.5 --ss 1.0 (fast preview)   --out DIR (default: this directory)   --no-gif
Data sources:
    ../../pilot-b-softcache/schedule.json  "soft" schedule = softcache.method.decide()/regrid_tail() (the paper's
        real decision rule, tau=0.8, beta=0.5, jf_max=8) run on an ILLUSTRATIVE toy staleness signal (simulate.py).
        Ball positions, colours, counts and jump arcs below are read from it; nothing is measured on a model.
    "3.5-6.9x" speedups: REPORTED in arXiv 2610.22369 (FLUX.1-dev, HunyuanVideo, Wan2.1), as quoted in
        ../../pilot-b-softcache/make_teaser.py. Not measured here.
Seed: Soft3D(seed=7) (ball sea jitter/colours, part() heap). Film grain uses the engine's fixed rng(7).

Composition plan
    Claim: SoftCache walks the sigma axis in few steps -- a handful of fresh passes, short cached reuses, and long
           hops that land BETWEEN the nodes of the original 50-node grid.
    Focal element: the accent hop arcs (intervene) springing over the rail of grid pearls.
    Reading order: puffy "SoftCache" title (back) -> rail left (sigma=1, noise) -> arcs -> green ball (sigma=0).
    Accent: only the jumps (arcs + jump balls) use intervene; fresh = input blue, cached reuse = reuse amber,
            clean sample = output green; everything else is a pale neutral sea.
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, "/home/nadavo/project-hub/skills/visual-communication/components")
import vc_illustrate as vi  # noqa: E402  (puts the engines on sys.path)
from soft3d import Soft3D  # noqa: E402

HERE = Path(__file__).resolve().parent
SRC = HERE.parent.parent / "pilot-b-softcache" / "schedule.json"
SLUG = "softcache_soft3d_cover"
SEED = 7


def arg(name, default, cast=float):
    return cast(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default


SCALE, SS = arg("--scale", 1.0), arg("--ss", 1.5)
OUT = Path(arg("--out", str(HERE), str))
GIF = "--no-gif" not in sys.argv
OUT.mkdir(parents=True, exist_ok=True)
t0 = time.time()

# ------------------------------------------------------------------ data
S = json.loads(SRC.read_text())
soft, hard, base = S["soft"], S["hard"], S["base"]
n_steps = len(soft)
n_fresh = sum(st["action"] == "fresh" for st in soft)
n_cache = sum(st["action"] == "cache" for st in soft)
n_jump = sum(st["action"] == "jump" for st in soft)
n_grid = len(base) - 1
hard_fresh = sum(st["action"] == "fresh" for st in hard)
GRID = base[0] - base[1]
off_grid = [st for st in soft if st["action"] == "jump" and st["next"] > 0
            and min(abs(st["next"] - b) for b in base) > 0.05 * GRID]
print(f"soft: {n_steps} steps ({n_fresh} fresh, {n_cache} cache, {n_jump} jump; {len(off_grid)} land off-grid); "
      f"hard: {len(hard)} steps, {hard_fresh} fresh")

# ------------------------------------------------------------------ scene
P = vi.palette("soft3d")
L = 9.4                                    # rail length (world units) for sigma 1 -> 0


def X(sig):
    return -L / 2 + (1 - sig) * L


# the set is laid out facing the camera, then turned YAW degrees about the rail centre so the rows of the ball
# sea run diagonally (straight rows read as striped wallpaper -- upstream lesson)
YAW = float(arg("--yaw", -22.0))
cY, sY = np.cos(np.radians(YAW)), np.sin(np.radians(YAW))


def T(x, y, z):
    return (x * cY + z * sY, y, -x * sY + z * cY)


RAIL_TOP, RAIL_D = 0.2, 0.62
s = Soft3D(int(1920 * SCALE), int(1080 * SCALE), seed=SEED, eye=T(0.0, 2.1, -7.3), target=T(0.0, 1.05, 1.0),
           fov=42, record=GIF)
s.lens(focus=T(0.0, 0.5, 1.4), aperture=0.0012, max_blur=0.004)   # nearly everything sharp (research preset)

SEA = ["#ece7e1", "#e7e1da", "#f1ede8", "#e9e4e6"]
s.floor("#ddd6ce")
s.ball_field(-16, 16, -6, 22, r=0.07, gap=0.012, colours=SEA, weights=[30, 30, 25, 15])
s.stage("sea")

word = s.text("SoftCache", at=T(0.0, -0.05, 3.7), yaw=YAW, size=2.1, depth=0.5, colour="#4a5670", mat="candy",
              spacing=0.02, bob=[0.05] * 9)
s.rbox(T(0.0, RAIL_TOP / 2 - 0.02, 0.0), (L + 0.5, RAIL_TOP + 0.04, RAIL_D), radius=0.08, colour="#f8f5f0", mat="pearl",
       yaw=YAW)
moved = s.part(heap=0.04, reach=0.45, pile=4, pile_top=0.16)
s.stage("title_and_rail")

# grid: one pearl per node of the original 50-node schedule, along the front edge of the rail
for b in base:
    s.ball(*T(X(b), RAIL_TOP + 0.022, -RAIL_D / 2 + 0.07), 0.03, "#b9bfcc", mat="pearl")

COL = {"fresh": P["input"], "cache": P["reuse"], "jump": P["intervene"]}
for st in soft:
    r = 0.092 if st["action"] == "fresh" else 0.082
    s.ball(*T(X(st["sigma"]), RAIL_TOP + r, 0.0), r, COL[st["action"]], mat="candy")
s.ball(*T(X(0.0), RAIL_TOP + 0.13, 0.0), 0.13, P["output"], mat="candy")        # the clean sample at sigma = 0

# each jump: a half-ring standing on the rail from the step's start to where it lands (the lower half is hidden
# inside the rail and under the floor)
for st in soft:
    if st["action"] != "jump":
        continue
    a, b = X(st["sigma"]), X(st["next"])
    s.torus(T((a + b) / 2, RAIL_TOP, 0.0), (b - a) / 2, 0.042, colour=P["intervene"], mat="candy", pitch=90, yaw=YAW)
s.stage("trajectory")

s.sky(top=P["sky_top"], horizon=P["horizon"], strength=1.18, haze=40, haze_start=10)   # haze colour = horizon
s.stage("sky")
s.key(azimuth=-48, elevation=50, colour="#fff6ee", strength=1.55, size=13)
s.rim(azimuth=155, elevation=24, colour="#f3e6ff", strength=1.1)
s.softbox(azimuth=28, elevation=36, width=24, height=10, strength=0.6)
s.stage("light")
s.film(bloom=0.06, vignette=0.06, grain=0.003)

stages_dir = OUT / "_stages" if GIF else None
png = OUT / f"{SLUG}.png"
s.save(str(png), stages_dir=str(stages_dir) if stages_dir else None, ss=SS)
t_render = time.time() - t0

# ------------------------------------------------------------------ 2D labels (computed positions, few and big)
im = Image.open(png).convert("RGB")
W, H = im.size
k = W / 1920
d = ImageDraw.Draw(im)
f_lab, f_leg, f_sub = vi._font(int(30 * k), 600), vi._font(int(27 * k), 600), vi._font(int(24 * k), 500)
INK, MUTED = P["ink"], P["muted"]


def proj(x, y, z):
    px, py, _ = s.project(*T(x, y, z), scale=W / s.W)
    return px, py


x0, y0 = proj(X(1.0), 0.0, -RAIL_D / 2)
x1, y1 = proj(X(0.0), 0.0, -RAIL_D / 2)


def pill(x, y, text, font, fill, anchor):
    bx = d.textbbox((x, y), text, font=font, anchor=anchor)
    px, py = 14 * k, 8 * k
    d.rounded_rectangle([bx[0] - px, bx[1] - py, bx[2] + px, bx[3] + py], radius=(bx[3] - bx[1]) / 2 + py,
                        fill="#fbf9f6")
    d.text((x, y), text, font=font, fill=fill, anchor=anchor)


pill(x0 + 10 * k, y0 + 12 * k, "σ = 1 · noise", f_lab, MUTED, "lt")
pill(x1 - 10 * k, y1 + 12 * k, "σ = 0 · clean", f_lab, P["output"], "rt")

# subtitle in the sky; legend on a panel bottom-left (wording of the claim as in pilot-b-softcache/make_teaser.py)
d.text((60 * k, 58 * k), "Training-free caching for flow-matching diffusion transformers", font=vi._font(int(40 * k), 600),
       fill=INK, anchor="lt")
d.text((60 * k, 112 * k), "cache headroom decides how far a cached step jumps", font=vi._font(int(30 * k), 500),
       fill=MUTED, anchor="lt")
pill(60 * k + 14 * k, 172 * k, "reported 3.5–6.9× faster (FLUX, HunyuanVideo, Wan) · arXiv 2610.22369",
     vi._font(int(24 * k), 600), MUTED, "lt")
gap = 34 * k
lx, ly = 60 * k, H - 36 * k - 5 * gap
d.rounded_rectangle([lx - 22 * k, ly - 30 * k, lx + 700 * k, H - 30 * k], radius=22 * k, fill="#fbf9f6",
                    outline=P["faint"], width=max(1, int(1.5 * k)))
items = [(P["input"], "fresh full pass"), (P["reuse"], "cached reuse"),
         (P["intervene"], "cached jump (most land between grid nodes)")]
for i, (c, t) in enumerate(items):
    cy = ly + i * gap
    d.ellipse([lx, cy - 13 * k, lx + 26 * k, cy + 13 * k], fill=c)
    d.text((lx + 40 * k, cy), t, font=f_leg, fill=INK, anchor="lm")
d.text((lx, ly + 3 * gap), "grey pearls: the original step grid", font=f_sub, fill=MUTED, anchor="lm")
d.text((lx, ly + 4 * gap), "one toy run of the real decide() rule · counts are not results", font=f_sub, fill=MUTED,
       anchor="lm")
im.save(png)

vi.badge(png, "illustrative schedule · real decision rule, toy signal", corner="br", scale=1.25)
vi.previews(png)

if GIF:
    for p in sorted(stages_dir.iterdir()):         # every frame of the draw-on carries the same badge
        vi.badge(p, "illustrative schedule · real decision rule, toy signal", corner="br", scale=1.25)
    vi.stages_gif(stages_dir, OUT / f"{SLUG}.gif", width=800)
    for p in stages_dir.iterdir():
        p.unlink()
    stages_dir.rmdir()

for p in OUT.glob(f"{SLUG}*"):
    p.chmod(0o644)
print(f"pushed aside {moved}; render {t_render:.1f}s, total {time.time() - t0:.1f}s -> {png}")

"""Research Radar — editorial report header (spot inks, overprint, halftone, wobbly ink line).

Regenerate (one command, ~1 min CPU):
    TMPDIR=~/.cache/projecthub-visual/tmp ~/.cache/projecthub-visual/venv/bin/python make_research_radar_editorial.py
Writes research_radar_editorial.png (+ @1100/@400 previews, .gif/.mp4 draw-on) next to this script.

Composition plan
  Claim: Research Radar sweeps a bounded stream of public literature and keeps only the few screened papers
         as evidence for its role agents.
  Focal element: the radar disc; inside it the sweep picks out a few accent sheets among muted ones.
  Reading order: title (top-left) -> sources tried in order: OpenAlex solid, fallbacks faded (left) -> radar screen (centre) -> evidence store with
         the 25-paper cap and six role contexts (right).
  Accent (intervene) is used ONLY on the picked / kept papers and their path to the store.

Data sources (every number / name on the picture):
  research_radar/retrieval.py  providers tried in order ("openalex", "arxiv", "crossref"); relevance screen =
                               "Query-token overlap plus configured publication-date boundaries"; dedup by paper_key
  research_radar/README.md     OpenAlex primary, arXiv + Crossref fallbacks; dedup by DOI, arXiv id, normalized title
  research_radar/core.py       ("max_papers", 1, 25) pilot paper cap; ROLES = 6 role contexts (models get no tools)
  Number of sheets and which are picked is illustrative (badge says so).
Seed: Editorial(seed=4127); sheet layout rng = numpy default_rng(7).
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, "/home/nadavo/project-hub/skills/visual-communication/components")
import vc_illustrate as vi  # noqa: E402  (puts the engines on sys.path)
import numpy as np  # noqa: E402
from editorial import Editorial, _c  # noqa: E402
from core import spline, noise2d, smoothstep, blur, text_mask  # noqa: E402

sys.path.insert(0, "/home/nadavo/project-hub")
from research_radar.core import ROLES  # noqa: E402

OUT = Path(__file__).resolve().parent
SLUG = "research_radar_editorial"
SCRATCH = Path.home() / ".cache/projecthub-visual/tmp/illu/editorial"
W, H = 1920, 800
SEED = 4127

# ---- facts read from the code (not typed by hand)
_retr = (Path("/home/nadavo/project-hub/research_radar/retrieval.py")).read_text()
assert '("openalex", self.openalex), ("arxiv", self.arxiv), ("crossref", self.crossref)' in _retr
SOURCES = ["OpenAlex", "arXiv", "Crossref"]
_core = (Path("/home/nadavo/project-hub/research_radar/core.py")).read_text()
assert '("max_papers", 1, 25)' in _core
PAPER_CAP = 25
N_ROLES = len(ROLES)

pal = vi.palette("editorial")
BLUE, ACC, SAND, GREEN, INK = pal["inks"]
STOCK = pal["stock"]


class ResearchEditorial(Editorial):
    """Research preset: identity kept (spot inks, multiply overprint, halftone, ink line); ageing reduced.
    misreg 3.0 -> 0.8 px, grain 0.22/0.12/0.10 (fill/line/halftone) -> capped at 0.02, density unevenness 0.08 -> 0.03, paper specks removed,
    paper mottling 0.03 -> 0.012, line wobble 1.6 -> 0.9 (default)."""

    def __init__(self, W, H, seed, stock):
        super().__init__(W, H, seed=seed, stock=stock, misreg=0.8)
        self.tint = 1.0                          # lighter screen of the same ink (faded fallback streams)
        self.img = np.ones((H, W, 3), np.float32) * _c(stock)
        self.img *= (0.994 + 0.012 * noise2d(H, W, 220, 3, 1))[..., None]

    def fill(self, mask, ink, density=0.92, grain=0.02):
        grain = min(grain, 0.02)                 # also caps the engine's internal line (0.12) / halftone (0.1) calls
        col = _c(ink)
        m = self._shift(mask, ink if isinstance(ink, str) else tuple(ink))
        # density = ink opacity (upstream: density = share of pixels that take ink -> stipple); grain = speck share
        uneven = density - 0.03 * noise2d(self.H, self.W, 140, 3, self._seed())
        g = self.rng.random((self.H, self.W)).astype(np.float32)
        keep = smoothstep(-0.02, 0.02, (1 - grain) - g) if grain else 1.0
        a = np.clip(blur(np.clip(m, 0, 1) * keep, 0.35), 0, 1) * np.clip(uneven, 0, 1) * self.tint
        self.img *= (1 - a[..., None] * (1 - col))

    def line(self, pts, ink=INK, width=4, wobble=0.9, closed=False, breaks=0.0):
        super().line(pts, ink, width, wobble=wobble, closed=closed, breaks=breaks)

    def text(self, s, xy, size, ink=INK, weight=600, anchor="la", density=0.95, spacing=0.0):
        f = vi._font(size, weight)
        self.fill(text_mask(self.H, self.W, s, f, xy, anchor=anchor, spacing=spacing), ink, density=density, grain=0)


def rot(pts, cx, cy, a):
    c, s = np.cos(a), np.sin(a)
    return [(cx + (x - cx) * c - (y - cy) * s, cy + (x - cx) * s + (y - cy) * c) for x, y in pts]


def sheet(e, x, y, a=0.0, w=54, h=70, ink=None, density=0.55, line_ink=INK, lw=2.6, rows=3):
    """a paper sheet with a folded corner and three text rules, rotated by a (rad) about its centre"""
    k = 14
    body = [(x - w / 2, y - h / 2), (x + w / 2 - k, y - h / 2), (x + w / 2, y - h / 2 + k),
            (x + w / 2, y + h / 2), (x - w / 2, y + h / 2)]
    body = rot(body, x, y, a)
    if ink:
        e.fill(e.poly(body), ink, density=density)
    else:
        e.fill(e.poly(body), "#fffdf7", density=0.9)
    e.line(body, line_ink, lw, closed=True, wobble=0.5)
    fold = rot([(x + w / 2 - k, y - h / 2), (x + w / 2 - k, y - h / 2 + k), (x + w / 2, y - h / 2 + k)], x, y, a)
    e.line(fold, line_ink, lw * 0.8, wobble=0.3)
    for r in range(rows):
        yy = y - h / 2 + 22 + r * 13
        x1 = x + w / 2 - 10 - (14 if r == rows - 1 else 0)
        e.line(rot([(x - w / 2 + 9, yy), (x1, yy)], x, y, a), line_ink, lw * 0.7, wobble=0.25)


def build():
    t0 = time.time()
    e = ResearchEditorial(W, H, SEED, STOCK)
    rng = np.random.default_rng(7)

    # ---------------------------------------------------------------- stage 1: big shapes
    RX, RY, RR = 1000, 430, 270
    disc = e.circle(RX, RY, RR)
    e.fill(disc, SAND, density=0.55)
    e.halftone(disc * np.clip((np.hypot(e.XX - RX, e.YY - RY) - 0.68 * RR) / (0.32 * RR), 0, 1), BLUE,
               cell=12, angle=0.5, amount=0.22)
    # store panel (green) on the right
    SX0, SY0, SX1, SY1 = 1500, 190, 1820, 560
    e.fill(e.rrect(SX0, SY0, SX1, SY1, 26), GREEN, density=0.22)
    e.stage("shapes")

    # ---------------------------------------------------------------- stage 2: sources, tried in order
    # retrieval.py tries openalex -> arxiv -> crossref and returns at the first provider that yields papers:
    # OpenAlex is the solid stream; the fallbacks are faded/dashed and bracketed.
    entry = (RX - RR + 20, RY + 10)
    for i, (name, y0) in enumerate(zip(SOURCES, (300, 450, 600))):
        P = spline([(-60, y0), (220, y0), (480, (y0 + entry[1]) / 2 + (y0 - entry[1]) * 0.15), entry], 30)
        primary = i == 0
        e.tint = 1.0 if primary else 0.4
        if primary:
            e.line(P[:int(len(P) * 0.93)], BLUE, 4.5, wobble=0.6)
        else:
            e.dashes(P[:int(len(P) * 0.9)], BLUE, 3, dash=10, gap=14)
        n = len(P)
        for t in (0.2, 0.42, 0.64):
            j = int(t * (n - 1))
            dx, dy = P[min(j + 1, n - 1)] - P[j]
            sheet(e, P[j][0], P[j][1] + 6, a=float(np.arctan2(dy, dx)) * 0.6 + rng.uniform(-0.15, 0.15),
                  ink=BLUE, density=0.38 if primary else 0.5, line_ink=INK if primary else BLUE)
        e.tint = 1.0
        e.text(name, (54, y0 - 74), 30, INK if primary else pal["muted"], 700)
    e.text("primary", (54 + vi._font(30, 700).getlength("OpenAlex") + 12, 300 - 68), 22, pal["muted"], 500)
    e.line([(40, 380), (24, 380), (24, 690), (40, 690)], INK, 2.4, wobble=0.3)       # bracket over both fallbacks
    e.text("fallbacks · only if the previous source is empty or fails", (54, 690), 22, INK, 600, anchor="lm")
    e.stage("sources")

    # ---------------------------------------------------------------- stage 3: radar rings + sweep
    for r in (RR * 0.36, RR * 0.68):
        th = np.linspace(0, 2 * np.pi, 140)
        e.line(np.c_[RX + r * np.cos(th), RY + r * np.sin(th)], INK, 2.2, wobble=0.6, breaks=0.0)
    th = np.linspace(0, 2 * np.pi, 200)
    e.line(np.c_[RX + RR * np.cos(th), RY + RR * np.sin(th)], INK, 4.5, wobble=0.8)
    e.line([(RX - RR, RY), (RX + RR, RY)], INK, 1.6, wobble=0.3)
    e.line([(RX, RY - RR), (RX, RY + RR)], INK, 1.6, wobble=0.3)
    # sweep wedge: leading edge at A1, trailing halftone fades toward A0 (image coords, y down)
    A0, A1 = np.deg2rad(-150), np.deg2rad(-60)
    ang = np.arctan2(e.YY - RY, e.XX - RX)
    rel = np.mod(ang - A0, 2 * np.pi)
    span = np.mod(A1 - A0, 2 * np.pi)
    inside = (rel <= span) * disc
    trail = np.clip(rel / span, 0, 1) ** 1.6 * inside
    e.fill(inside * 0.0 + trail, BLUE, density=0.28)
    e.halftone(trail, INK, cell=10, angle=0.3, amount=0.22)
    e.line([(RX, RY), (RX + RR * np.cos(A1), RY + RR * np.sin(A1))], INK, 5, wobble=0.4)
    e.fill(e.circle(RX, RY, 11), INK)
    e.stage("sweep")

    # ---------------------------------------------------------------- stage 4: blips — screened sheets
    # muted sheets = retrieved but screened out / not kept; accent sheets = kept (illustrative selection)
    # (angle rad, radius / RR, kept); spacing is asserted below so rings and accent paths never touch other sheets
    blips = [(-2.75, 0.70, 0), (-2.05, 0.74, 1), (-2.7, 0.30, 1), (-1.5, 0.84, 0), (-0.85, 0.52, 1), (-0.05, 0.84, 0),
             (0.55, 0.62, 0), (0.95, 0.84, 0), (1.45, 0.55, 1), (1.95, 0.80, 0), (2.4, 0.5, 0), (2.95, 0.8, 0),
             (2.2, 0.15, 0)]
    gate = (RX + RR * np.cos(-0.45), RY + RR * np.sin(-0.45))            # kept papers leave the screen together
    pts = [(np.array([RX + np.cos(a) * r * RR, RY + np.sin(a) * r * RR]), k) for a, r, k in blips]
    kept_xy = [p for p, k in pts if k]
    path_pts = np.vstack([spline([tuple(p), ((p[0] + gate[0]) / 2, (p[1] + gate[1]) / 2 - 18), gate], 20)
                          for p in kept_xy])
    for i, p in enumerate(kept_xy):
        assert all(np.linalg.norm(p - q) > 2 * 48 + 20 for q in kept_xy[i + 1:]), "accent rings overlap"
    for p, k in pts:
        if not k:
            assert np.min(np.linalg.norm(path_pts - p, axis=1)) > 52, f"muted sheet under accent path {p}"
            assert min(np.linalg.norm(p - q) for q in kept_xy) > 80, f"muted sheet under accent ring {p}"
    picked = []
    for a, rr, keep in blips:
        x, y = RX + np.cos(a) * rr * RR, RY + np.sin(a) * rr * RR
        tilt = rng.uniform(-0.35, 0.35)
        if keep:
            sheet(e, x, y, a=tilt, w=58, h=74, ink=ACC, density=0.92, lw=3.0)
            picked.append((x, y))
        else:
            sheet(e, x, y, a=tilt, w=46, h=58, ink=None, line_ink=pal["muted"], lw=2.0, rows=2)
    for x, y in picked:
        th = np.linspace(0, 2 * np.pi, 60)
        e.line(np.c_[x + 48 * np.cos(th), y + 48 * np.sin(th)], ACC, 3.0, wobble=0.6)
    e.text("relevance screen: query terms + date bounds", (RX, RY + RR + 26), 26, INK, 600, anchor="mt")
    e.stage("screen")

    # ---------------------------------------------------------------- stage 5: kept papers -> evidence store
    CXs, CYs = (SX0 + SX1) / 2, 330
    for x, y in picked:
        e.dashes([(x, y), ((x + gate[0]) / 2, (y + gate[1]) / 2 - 18), gate], ACC, 3.0, dash=12, gap=10)
    arrow = spline([gate, (gate[0] + 140, gate[1] - 60), (SX0 - 60, CYs - 20), (SX0 - 12, CYs)], 20)
    e.line(arrow, ACC, 9, wobble=0.6)
    e.fill(e.poly([(SX0 - 8, CYs), (SX0 - 44, CYs - 26), (SX0 - 38, CYs + 20)]), ACC, density=0.97)
    for k in range(6):                                                   # the stack of kept papers
        top = k == 5
        sheet(e, CXs - 22 + k * 8, CYs + 50 - k * 12, a=-0.05 + 0.02 * k, w=140, h=176,
              ink=ACC if top else None, density=0.92, lw=3.0, rows=5)
    e.text(f"≤ {PAPER_CAP} papers", (CXs, 462), 36, INK, 700, anchor="mt")
    e.text("deduplicated evidence store", (CXs, 506), 22, INK, 500, anchor="mt")
    # six role contexts read the store
    for k in range(N_ROLES):
        cx = SX0 + 55 + k * (SX1 - SX0 - 110) / (N_ROLES - 1)
        e.fill(e.circle(cx, 618, 19), GREEN, density=0.85)
        e.line([(cx, 597), (cx, 562)], GREEN, 3, wobble=0.3)
    e.text(f"{N_ROLES} tool-free role contexts", (CXs, 648), 22, INK, 600, anchor="mt")
    e.stage("store")

    # ---------------------------------------------------------------- stage 6: title
    e.text("Research Radar", (36, 40), 84, INK, 800)
    e.text("bounded public retrieval · screened evidence · no tools for models", (40, 148), 26, pal["muted"], 500)
    e.fill(e.rrect(40, 192, 220, 198, 3), INK, density=0.9)

    png = OUT / f"{SLUG}.png"
    stages = SCRATCH / "stages_research_radar"
    if stages.exists():
        for f in stages.iterdir():
            f.unlink()
    e.save(str(png), stages_dir=str(stages))
    vi.badge(png, "illustrative · sources, cap and roles read from research_radar code", corner="tr")
    from PIL import Image
    Image.open(png).save(stages / f"{len(e.stages):02d}_final.png")          # final frame carries the badge
    vi.previews(png)
    vi.stages_gif(stages, OUT / f"{SLUG}.gif", width=960)
    for f in OUT.iterdir():
        f.chmod(0o644)
    print(f"saved {png}  ({time.time() - t0:.1f}s)")


if __name__ == "__main__":
    SCRATCH.mkdir(parents=True, exist_ok=True)
    build()

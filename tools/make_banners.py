#!/usr/bin/env python3
"""Generate one banner SVG per project card into static/banners/.

Each banner draws a motif that expresses the project's core idea on a
colour-keyed gradient. Output is deterministic: re-running yields identical files.
"""

import math
import random
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "static" / "banners"
W, H = 640, 300

# id -> (dark, mid, light) palette
PALETTE = {
    "default": ("#16203f", "#4a67e7", "#c9d4ff"),
    "color-pursuit": ("#3a1030", "#e0527a", "#ffd2a8"),
    "prior-art": ("#24184a", "#9266ce", "#e6d6ff"),
    "disaster-explorer": ("#3a1a12", "#e2693a", "#ffd9b8"),
    "georefer": ("#0f2a3f", "#2e9bd6", "#c7ecff"),
    "research-radar": ("#072a31", "#2c8798", "#a8f0e6"),
    "aerial": ("#0f2c3d", "#3977d8", "#cfe3ff"),
    "video-agents": ("#3a1330", "#c75a83", "#ffd0e2"),
    "sample4geo": ("#08302b", "#248b7f", "#b9f5e6"),
    "pointmatching": ("#2c1744", "#7a5ce0", "#e0d4ff"),
    "roma-v2": ("#3a1c10", "#d9822f", "#ffe0b5"),
    "temporal-survival": ("#2a2410", "#b79a2a", "#fff0a8"),
    "pointing-atlas": ("#0d2a24", "#2fa58a", "#c4ffee"),
    "describe-atlas": ("#2d1040", "#b457d6", "#f5d4ff"),
    "crossview": ("#3a2410", "#b17436", "#ffe2bd"),
    "orthotrack": ("#10203f", "#4a67e7", "#d6deff"),
}


def f(x):
    return f"{x:.1f}"


def terrain(rng, light, n=11, amp=40, opacity=0.18, y0=40):
    """Stacked contour lines, a topographic-map texture."""
    out = []
    for i in range(n):
        y = y0 + i * (H - y0) / n
        ph = rng.uniform(0, 6.28)
        fr = rng.uniform(0.008, 0.016)
        pts = [f"{f(x)},{f(y + amp * math.sin(x * fr + ph + i * .5) * (0.4 + i / n))}" for x in range(-10, W + 20, 16)]
        out.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="{light}" stroke-opacity="{opacity}" stroke-width="1.2"/>')
    return "".join(out)


def grid(light, step=32, opacity=0.08, x0=0, x1=W, y0=0, y1=H):
    out = []
    for x in range(x0, x1 + 1, step):
        out.append(f'<line x1="{x}" y1="{y0}" x2="{x}" y2="{y1}" stroke="{light}" stroke-opacity="{opacity}"/>')
    for y in range(y0, y1 + 1, step):
        out.append(f'<line x1="{x0}" y1="{y}" x2="{x1}" y2="{y}" stroke="{light}" stroke-opacity="{opacity}"/>')
    return "".join(out)


def panel(x, y, w, h, light, r=12, fill_op=0.07, stroke_op=0.45, extra=""):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{light}" fill-opacity="{fill_op}" '
            f'stroke="{light}" stroke-opacity="{stroke_op}" stroke-width="1.4" {extra}/>')


def dot(x, y, r, fill, op=1):
    return f'<circle cx="{f(x)}" cy="{f(y)}" r="{r}" fill="{fill}" fill-opacity="{op}"/>'


def blob(rng, cx, cy, r, n=9, jitter=.28):
    pts = []
    for i in range(n):
        a = i / n * 6.283
        rr = r * (1 + rng.uniform(-jitter, jitter))
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    d = f"M{f((pts[-1][0] + pts[0][0]) / 2)},{f((pts[-1][1] + pts[0][1]) / 2)}"
    for i, p in enumerate(pts):
        q = pts[(i + 1) % n]
        d += f" Q{f(p[0])},{f(p[1])} {f((p[0] + q[0]) / 2)},{f((p[1] + q[1]) / 2)}"
    return d + "Z"


# ---------- motifs ----------

def m_color(rng, c):
    d, m, l = c
    out = []
    for i, col in enumerate(["#ffb86b", "#ff6f91", "#c780ff", "#6fd3ff", "#ffe27a"]):
        cx, cy = 120 + i * 105, 150 + 45 * math.sin(i * 1.3)
        out.append(f'<path d="{blob(rng, cx, cy, rng.uniform(52, 78))}" fill="{col}" fill-opacity=".30"/>')
    # contours that dissolve: dashes get sparser left to right ("lost edges")
    for k in range(3):
        d_ = blob(rng, 320 + rng.uniform(-60, 60), 150, 110 + k * 22, n=12, jitter=.12)
        out.append(f'<path d="{d_}" fill="none" stroke="{l}" stroke-width="2.4" stroke-linecap="round" '
                   f'stroke-dasharray="{14 - k * 3} {6 + k * 14}" stroke-opacity=".85"/>')
    return "".join(out)


def m_prior(rng, c):
    d, m, l = c
    out = [grid(l, 40, .05)]
    nodes = [(rng.uniform(60, 580), rng.uniform(40, 260), rng.uniform(5, 13)) for _ in range(22)]
    for i, a in enumerate(nodes):
        for b in sorted(nodes, key=lambda b: (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2)[1:3]:
            out.append(f'<line x1="{f(a[0])}" y1="{f(a[1])}" x2="{f(b[0])}" y2="{f(b[1])}" stroke="{l}" stroke-opacity=".35"/>')
    for x, y, r in nodes:
        out.append(dot(x, y, r, l, .85) + dot(x, y, r + 7, l, .10))
    for k, (x, y) in enumerate([(430, 70), (460, 90), (490, 110)]):
        out.append(panel(x, y, 78, 100, l, 6, .16 - k * .03, .7))
        out.append(f'<path d="M{x + 12},{y + 24}h40M{x + 12},{y + 40}h52M{x + 12},{y + 56}h30" stroke="{l}" stroke-opacity=".7" stroke-width="2.4" stroke-linecap="round"/>')
    return "".join(out)


def m_disaster(rng, c):
    d, m, l = c
    out = [panel(40, 40, 270, 220, l, 14), panel(330, 40, 270, 220, l, 14), grid(l, 27, .09, 40, 310, 40, 260), grid(l, 27, .09, 330, 600, 40, 260)]
    for i in range(14):
        x, y = 60 + (i % 7) * 36, 62 + (i // 7) * 84
        out.append(f'<rect x="{x}" y="{y}" width="26" height="22" fill="{l}" fill-opacity=".42"/>')
        dx = 350 + (i % 7) * 36
        if rng.random() < .55:
            out.append(f'<path d="M{dx},{y + 22}l9,-20l7,9l10,-13v24z" fill="#ff5a36" fill-opacity=".8"/>')
        else:
            out.append(f'<rect x="{dx}" y="{y}" width="26" height="22" fill="{l}" fill-opacity=".42"/>')
    out.append(f'<text x="175" y="252" fill="{l}" fill-opacity=".6" font-size="11" text-anchor="middle" font-family="monospace">BEFORE</text>')
    out.append(f'<text x="465" y="252" fill="{l}" fill-opacity=".6" font-size="11" text-anchor="middle" font-family="monospace">AFTER</text>')
    return "".join(out)


def m_georefer(rng, c):
    d, m, l = c
    out = [panel(34, 58, 220, 184, l), panel(386, 58, 220, 184, l)]
    out.append(terrain(rng, l, 7, 10, .3, 70).replace("<polyline", "<polyline clip-path='url(#cl)'"))
    for (x, y, tx, ty) in [(120, 130, 480, 160), (190, 190, 540, 110), (80, 200, 430, 200)]:
        out.append(f'<path d="M{x},{y} C{x + 150},{y - 70} {tx - 150},{ty + 70} {tx},{ty}" fill="none" stroke="{l}" stroke-width="1.6" stroke-dasharray="5 5" stroke-opacity=".8"/>')
        out.append(dot(x, y, 6, "#fff") + dot(x, y, 14, l, .2) + dot(tx, ty, 6, "#fff") + dot(tx, ty, 14, l, .2))
    out.append(f'<text x="320" y="156" fill="{l}" font-size="34" text-anchor="middle" font-family="serif" fill-opacity=".9">“ ”</text>')
    return "".join(out)


def m_radar(rng, c):
    d, m, l = c
    cx, cy = 320, 150
    out = []
    for r in (30, 65, 100, 135, 170):
        out.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{l}" stroke-opacity=".28"/>')
    out.append(f'<line x1="{cx - 190}" y1="{cy}" x2="{cx + 190}" y2="{cy}" stroke="{l}" stroke-opacity=".2"/><line x1="{cx}" y1="{cy - 150}" x2="{cx}" y2="{cy + 150}" stroke="{l}" stroke-opacity=".2"/>')
    out.append(f'<path d="M{cx},{cy} L{cx + 190},{cy - 60} A200,200 0 0 1 {cx + 150},{cy - 130} Z" fill="url(#sweep)"/>')
    out.append(f'<line x1="{cx}" y1="{cy}" x2="{cx + 190}" y2="{cy - 60}" stroke="{l}" stroke-width="2"/>')
    for _ in range(9):
        a, r = rng.uniform(0, 6.28), rng.uniform(30, 150)
        x, y = cx + r * math.cos(a), cy + r * .85 * math.sin(a)
        out.append(dot(x, y, 4, "#fff") + dot(x, y, 11, l, .25))
    return "".join(out)


def m_aerial(rng, c):
    d, m, l = c
    out = [terrain(rng, l, 12, 34, .3, 20)]
    cx, cy = 400, 150
    out.append(f'<circle cx="{cx}" cy="{cy}" r="60" fill="none" stroke="{l}" stroke-width="1.6"/><circle cx="{cx}" cy="{cy}" r="22" fill="none" stroke="{l}" stroke-width="1.6"/>')
    out.append(f'<path d="M{cx},{cy - 90}v50M{cx},{cy + 40}v50M{cx - 100},{cy}h50M{cx + 50},{cy}h50" stroke="{l}" stroke-width="1.6"/>')
    out.append(dot(cx, cy, 4, "#fff"))
    out.append(f'<rect x="{cx - 70}" y="{cy - 70}" width="140" height="140" fill="none" stroke="{l}" stroke-dasharray="6 6" stroke-opacity=".6"/>')
    return "".join(out)


def m_video(rng, c):
    d, m, l = c
    out = []
    for i in range(5):
        x = 24 + i * 120
        out.append(panel(x, 60, 108, 74, l, 8, .08 + .03 * (i % 2), .5))
        out.append(f'<path d="M{x + 10},{120}l22,-30l16,18l14,-10l32,22z" fill="{l}" fill-opacity=".25"/>')
        out.append(dot(x + 90, 76, 5, l, .8))
    out.append(f'<rect x="24" y="48" width="588" height="3" fill="{l}" fill-opacity=".3"/>')
    nodes = [(120, 230), (250, 200), (380, 236), (500, 204)]
    for a, b in zip(nodes, nodes[1:]):
        out.append(f'<line x1="{a[0]}" y1="{a[1]}" x2="{b[0]}" y2="{b[1]}" stroke="{l}" stroke-opacity=".7" stroke-width="1.6"/>')
    for i, (x, y) in enumerate(nodes):
        out.append(f'<line x1="{x}" y1="{y}" x2="{60 + i * 120 + 40}" y2="134" stroke="{l}" stroke-opacity=".3" stroke-dasharray="3 4"/>')
        out.append(dot(x, y, 12, l, .9) + dot(x, y, 22, l, .15))
    return "".join(out)


def m_sample4geo(rng, c):
    d, m, l = c
    out = [f'<g transform="translate(60 70) skewX(-10)">{panel(0, 0, 160, 150, l, 10)}'
           f'<path d="M20,110l40,-50l30,34l22,-22l30,38z" fill="{l}" fill-opacity=".3"/></g>']
    out.append(f'<g transform="translate(330 40)">{panel(0, 0, 250, 220, l, 10)}{grid(l, 31, .18, 0, 250, 0, 220)}</g>')
    out.append(f'<path d="M240,150 C280,150 280,150 320,150" stroke="{l}" stroke-width="2" fill="none" marker-end="url(#ar)"/>')
    for _ in range(34):
        out.append(dot(rng.gauss(455, 50), rng.gauss(150, 45), 2.4, l, .55))
    out.append(dot(470, 140, 8, "#fff") + dot(470, 140, 18, l, .25))
    return "".join(out)


def m_pointmatch(rng, c):
    d, m, l = c
    out = [panel(34, 70, 220, 160, l), panel(386, 70, 220, 160, l)]
    pairs = []
    for i in range(10):
        a = (rng.uniform(50, 238), rng.uniform(86, 214))
        b = (386 + (a[0] - 34) + rng.uniform(-18, 18), a[1] + rng.uniform(-24, 24))
        pairs.append((a, b, i % 5 != 4))
    for a, b, good in pairs:
        col = l if good else "#ff6b6b"
        out.append(f'<line x1="{f(a[0])}" y1="{f(a[1])}" x2="{f(b[0])}" y2="{f(b[1])}" stroke="{col}" stroke-opacity="{.75 if good else .6}" stroke-width="1.5"/>')
        out.append(dot(*a, 4, col) + dot(*b, 4, col))
    return "".join(out)


def m_roma(rng, c):
    d, m, l = c
    out = []
    for gx in range(0, 640, 24):
        pts = []
        for y in range(0, 301, 12):
            dx = 14 * math.sin(y * .035 + gx * .012) + 10 * math.cos(gx * .02 + y * .02)
            pts.append(f"{f(gx + dx)},{y}")
        out.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="{l}" stroke-opacity=".32"/>')
    for gy in range(0, 301, 24):
        pts = []
        for x in range(0, 641, 12):
            dy = 12 * math.sin(x * .03 + gy * .02)
            pts.append(f"{x},{f(gy + dy)}")
        out.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="{l}" stroke-opacity=".32"/>')
    out.append(f'<ellipse cx="420" cy="150" rx="110" ry="70" fill="url(#hot)"/>')
    return "".join(out)


def m_temporal(rng, c):
    d, m, l = c
    out = [grid(l, 40, .06)]
    out.append(f'<path d="M40,60 C180,70 220,150 320,190 S520,240 610,246" fill="none" stroke="{l}" stroke-width="3"/>')
    for i in range(7):
        x = 60 + i * 85
        y = 60 + (246 - 60) * (1 - math.exp(-i * .45)) / (1 - math.exp(-6 * .45))
        out.append(dot(x, y, 8, "#fff", 1 - i * .1) + dot(x, y, 18, l, .22 - i * .02))
        out.append(f'<line x1="{x}" y1="{y + 12}" x2="{x}" y2="270" stroke="{l}" stroke-opacity=".25" stroke-dasharray="3 4"/>')
    return "".join(out)


def m_pointing(rng, c):
    d, m, l = c
    out = [grid(l, 36, .14, 40, 600, 30, 270)]
    out.append(f'<rect x="260" y="90" width="150" height="104" fill="none" stroke="{l}" stroke-width="2.4" rx="4"/>')
    out.append(f'<rect x="260" y="90" width="150" height="104" fill="{l}" fill-opacity=".12"/>')
    out.append(f'<path d="M180,230 L300,160" stroke="{l}" stroke-width="2.6" stroke-linecap="round"/>'
               f'<path d="M300,160 l-12,-2 M300,160 l-5,10" stroke="{l}" stroke-width="2.6" stroke-linecap="round"/>')
    out.append(dot(300, 160, 6, "#fff") + dot(300, 160, 16, l, .25))
    out.append(f'<rect x="420" y="76" width="92" height="22" rx="11" fill="{l}" fill-opacity=".9"/>')
    return "".join(out)


def m_describe(rng, c):
    d, m, l = c
    out = [terrain(rng, l, 9, 22, .22, 30)]
    out.append(f'<path d="{blob(rng, 230, 150, 80, 10, .2)}" fill="{l}" fill-opacity=".28" stroke="{l}" stroke-width="2.2"/>')
    out.append(dot(230, 150, 6, "#fff") + dot(230, 150, 16, l, .3))
    out.append(f'<path d="M300,130 C340,110 360,100 400,96" stroke="{l}" stroke-width="1.6" fill="none"/>')
    out.append(panel(400, 66, 200, 138, l, 12, .12, .6))
    for i, w in enumerate((150, 170, 120, 160, 90)):
        out.append(f'<rect x="418" y="{86 + i * 24}" width="{w}" height="8" rx="4" fill="{l}" fill-opacity="{.8 - i * .1}"/>')
    return "".join(out)


def m_crossview(rng, c):
    d, m, l = c
    out = [f'<g transform="translate(40 60) skewY(6)">{panel(0, 0, 230, 160, l)}{grid(l, 29, .15, 0, 230, 0, 160)}</g>']
    out.append(f'<g transform="translate(370 60) skewY(-6)">{panel(0, 0, 230, 160, l)}{terrain(rng, l, 6, 12, .35, 20)}</g>')
    for i in range(5):
        y = 90 + i * 24
        out.append(f'<path d="M270,{y + 14} C310,{y - 10} 330,{y + 40} 370,{y + 10}" stroke="{l}" stroke-opacity=".75" fill="none" stroke-width="1.5"/>')
    return "".join(out)


def m_orthotrack(rng, c):
    d, m, l = c
    out = [terrain(rng, l, 10, 26, .2, 20), grid(l, 40, .05)]
    pts = [(50, 230), (150, 190), (230, 210), (310, 140), (400, 160), (470, 90), (590, 60)]
    path = "M" + " L".join(f"{x},{y}" for x, y in pts)
    out.append(f'<path d="{path}" fill="none" stroke="{l}" stroke-width="3" stroke-linejoin="round" stroke-dasharray="1 0"/>')
    for i, (x, y) in enumerate(pts):
        out.append(dot(x, y, 6 if i < 6 else 9, "#fff") + dot(x, y, 15, l, .2))
    out.append(f'<rect x="{pts[-1][0] - 28}" y="{pts[-1][1] - 28}" width="56" height="56" fill="none" stroke="{l}" stroke-dasharray="5 4" rx="6"/>')
    return "".join(out)


def m_default(rng, c):
    d, m, l = c
    return terrain(rng, l, 11, 30, .25, 30) + "".join(dot(rng.uniform(40, 600), rng.uniform(40, 260), rng.uniform(3, 9), l, .5) for _ in range(18))


MOTIFS = {
    "color-pursuit": m_color, "prior-art": m_prior, "disaster-explorer": m_disaster, "georefer": m_georefer,
    "research-radar": m_radar, "aerial": m_aerial, "video-agents": m_video, "sample4geo": m_sample4geo,
    "pointmatching": m_pointmatch, "roma-v2": m_roma, "temporal-survival": m_temporal,
    "pointing-atlas": m_pointing, "describe-atlas": m_describe, "crossview": m_crossview, "orthotrack": m_orthotrack,
    "default": m_default,
}


def render(pid):
    rng = random.Random(pid)
    pal = PALETTE[pid]
    d, m, l = pal
    body = MOTIFS[pid](rng, pal)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" preserveAspectRatio="xMidYMid slice" role="img" aria-label="{pid} banner">
<defs>
<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{d}"/><stop offset="1" stop-color="{m}"/></linearGradient>
<radialGradient id="glow" cx=".78" cy=".1" r=".75"><stop offset="0" stop-color="{l}" stop-opacity=".45"/><stop offset="1" stop-color="{l}" stop-opacity="0"/></radialGradient>
<radialGradient id="hot" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#fff" stop-opacity=".75"/><stop offset=".5" stop-color="{l}" stop-opacity=".35"/><stop offset="1" stop-color="{l}" stop-opacity="0"/></radialGradient>
<linearGradient id="sweep" x1="0" y1="1" x2="1" y2="0"><stop offset="0" stop-color="{l}" stop-opacity="0"/><stop offset="1" stop-color="{l}" stop-opacity=".5"/></linearGradient>
<linearGradient id="fade" x1="0" y1="0" x2="0" y2="1"><stop offset=".55" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".35"/></linearGradient>
<marker id="ar" markerWidth="8" markerHeight="8" refX="6" refY="4" orient="auto"><path d="M0,0L8,4L0,8z" fill="{l}"/></marker>
<clipPath id="cl"><rect width="{W}" height="{H}"/></clipPath>
</defs>
<rect width="{W}" height="{H}" fill="url(#bg)"/>
<rect width="{W}" height="{H}" fill="url(#glow)"/>
<g stroke-linecap="round">{body}</g>
<rect width="{W}" height="{H}" fill="url(#fade)"/>
</svg>
'''


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for pid in MOTIFS:
        (OUT / f"{pid}.svg").write_text(render(pid), encoding="utf-8")
    print(f"wrote {len(MOTIFS)} banners to {OUT}")


if __name__ == "__main__":
    main()

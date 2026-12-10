"""vc: ProjectHub visual-communication primitives.

Compose research figures as plain SVG with semantic colours (design-system/tokens.json), exact text metrics,
real LaTeX (MathJax -> SVG paths, no TeX install), embedded real images, then render with headless Chrome,
check the *rendered* layout, and export animations (MP4 / GIF / self-contained HTML player).

Run with the isolated toolchain:  ~/.cache/projecthub-visual/venv/bin/python  (see tools/setup.sh)

    from vc import Fig
    f = Fig(960, 400, theme="paper")
    a = f.box(40, 140, 180, 90, title="Encoder", sub="$H\\times W\\times 3$", role="input")
    b = f.box(320, 140, 180, 90, title="Matcher", role="intervene")
    f.arrow(f.right(a), f.left(b), label="$F\\in\\mathbb{R}^{C\\times h\\times w}$")
    f.save("fig.svg"); f.render("fig.png")      # then: f.check() -> list of layout problems
"""
from __future__ import annotations

import base64
import hashlib
import html
import io
import json
import math
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
TOKENS = json.loads((SKILL / "design-system" / "tokens.json").read_text())
CACHE = Path(os.environ.get("VC_CACHE", Path.home() / ".cache" / "projecthub-visual"))
TMP = CACHE / "tmp"
TMP.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("TMPDIR", str(TMP))  # /tmp may be a small tmpfs
NODE_DIR = CACHE / "node"

FONT = TOKENS["font"]
SZ = FONT["size"]
SP = TOKENS["space"]
SERIES = TOKENS["series"]

# ---------------------------------------------------------------- text metrics
_FONT_FILES = {
    400: ["Inter-Regular.ttf", "Lato-Regular.ttf", "DejaVuSans.ttf"],
    500: ["Inter-Medium.ttf", "Lato-Medium.ttf", "DejaVuSans.ttf"],
    600: ["Inter-SemiBold.ttf", "Lato-Semibold.ttf", "DejaVuSans-Bold.ttf"],
    700: ["Inter-Bold.ttf", "Lato-Bold.ttf", "DejaVuSans-Bold.ttf"],
}
_font_cache: dict = {}


def _find_font(names):
    roots = [Path.home() / ".local/share/fonts", Path("/usr/share/fonts")]
    for n in names:
        for r in roots:
            hit = next(iter(r.rglob(n)), None) if r.exists() else None
            if hit:
                return str(hit)
    return None


def text_width(s: str, size: float, weight: int = 400) -> float:
    """Advance width in px of plain text, measured with the same font Chrome will use."""
    key = (weight, round(size * 4))
    if key not in _font_cache:
        from PIL import ImageFont
        path = _find_font(_FONT_FILES.get(weight, _FONT_FILES[400]))
        _font_cache[key] = ImageFont.truetype(path, size=max(1, round(size * 4))) if path else None
    f = _font_cache[key]
    return f.getlength(s) / 4 if f else 0.56 * size * len(s)


def wrap(s: str, width: float, size: float, weight: int = 400) -> list[str]:
    lines, cur = [], ""
    for word in s.split():
        trial = f"{cur} {word}".strip()
        if cur and text_width(trial, size, weight) > width:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines or [""]


# ---------------------------------------------------------------- LaTeX -> SVG (MathJax)
_TEX_JS = r"""
import {mathjax} from 'mathjax-full/js/mathjax.js';
import {TeX} from 'mathjax-full/js/input/tex.js';
import {SVG} from 'mathjax-full/js/output/svg.js';
import {liteAdaptor} from 'mathjax-full/js/adaptors/liteAdaptor.js';
import {RegisterHTMLHandler} from 'mathjax-full/js/handlers/html.js';
import {AllPackages} from 'mathjax-full/js/input/tex/AllPackages.js';
const a = liteAdaptor(); RegisterHTMLHandler(a);
const doc = mathjax.document('', {InputJax: new TeX({packages: AllPackages}), OutputJax: new SVG({fontCache: 'none'})});
let s = ''; process.stdin.on('data', d => s += d); process.stdin.on('end', () => {
  const items = JSON.parse(s);
  process.stdout.write(JSON.stringify(items.map(t => a.innerHTML(doc.convert(t, {display: false})))));
});
"""
_TEX_CACHE = CACHE / "tex-cache"


@dataclass
class Tex:
    body: str      # inner SVG markup (MathJax units)
    vb: tuple      # viewBox x, y, w, h (1000 units = 1 em)
    valign_ex: float

    def size(self, px):
        s = px / 1000.0
        return self.vb[2] * s, self.vb[3] * s


def tex_batch(exprs: list[str]) -> list[Tex]:
    _TEX_CACHE.mkdir(parents=True, exist_ok=True)
    out, todo = {}, []
    for e in exprs:
        p = _TEX_CACHE / (hashlib.sha1(e.encode()).hexdigest() + ".svg")
        if p.exists():
            out[e] = p.read_text()
        elif e not in todo:
            todo.append(e)
    if todo:
        js = NODE_DIR / "vc_tex2svg.mjs"
        if not js.exists():
            js.write_text(_TEX_JS)
        if not (NODE_DIR / "node_modules" / "mathjax-full").exists():
            raise RuntimeError("MathJax missing: run skills/visual-communication/tools/setup.sh")
        r = subprocess.run(["node", str(js)], input=json.dumps(todo), capture_output=True, text=True, cwd=NODE_DIR, check=True)
        for e, svg in zip(todo, json.loads(r.stdout)):
            if "data-mjx-error" in svg or "merror" in svg:
                raise ValueError(f"LaTeX error in {e!r}")
            (_TEX_CACHE / (hashlib.sha1(e.encode()).hexdigest() + ".svg")).write_text(svg)
            out[e] = svg
    res = []
    for e in exprs:
        svg = out[e]
        vb = tuple(float(v) for v in re.search(r'viewBox="([^"]+)"', svg).group(1).split())
        va = re.search(r"vertical-align:\s*(-?[\d.]+)ex", svg)
        inner = re.sub(r"^<svg[^>]*>|</svg>$", "", svg.strip())
        res.append(Tex(inner, vb, float(va.group(1)) if va else 0.0))
    return res


def tex_svg_file(expr: str, color: str = "#000000", out_dir=None) -> Path:
    """Standalone SVG file for one LaTeX expression (for Manim's SVGMobject, slides or other tools)."""
    t = tex_batch([expr])[0]
    out_dir = Path(out_dir or _TEX_CACHE)
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / ("tex_" + hashlib.sha1((expr + color).encode()).hexdigest()[:16] + ".svg")
    vb = " ".join(f"{v:g}" for v in t.vb)
    p.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
                 f'viewBox="{vb}" width="{t.vb[2] / 100:g}" height="{t.vb[3] / 100:g}">'
                 + t.body.replace("currentColor", color) + "</svg>")
    return p


_MATH_SPLIT = re.compile(r"(\$[^$]+\$)")


def esc(s) -> str:
    return html.escape(str(s), quote=True)


# ---------------------------------------------------------------- figure
class Fig:
    """An SVG canvas with semantic styling. Coordinates are CSS px at 1x."""

    def __init__(self, w: int, h: int, theme: str = "paper", bg: bool = True, title: str = ""):
        self.w, self.h = w, h
        self.theme = theme
        self.c = TOKENS["themes"][theme]
        self.items: list[str] = []
        self.defs: list[str] = []
        self._markers: set = set()
        self.title = title
        self.texts: list[dict] = []  # for overlap checks: x,y,w,h,label
        if bg:
            self.items.append(f'<rect width="{w}" height="{h}" fill="{self.c["bg"]}"/>')

    # -- colour helpers
    def col(self, role_or_hex: str | None, default="ink") -> str:
        if not role_or_hex:
            return self.c[default]
        if role_or_hex.startswith("#") or role_or_hex.startswith("rgb") or role_or_hex == "none":
            return role_or_hex
        if role_or_hex.startswith("series"):
            return SERIES[int(role_or_hex[6:] or 0) % len(SERIES)]
        return self.c[role_or_hex]

    @staticmethod
    def tint(hex_, a=0.12, over="#ffffff"):
        h = hex_.lstrip("#")
        o = over.lstrip("#")
        r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
        R, G, B = (int(o[i:i + 2], 16) for i in (0, 2, 4))
        mix = lambda x, y: round(y + (x - y) * a)
        return f"#{mix(r, R):02x}{mix(g, G):02x}{mix(b, B):02x}"

    def soft(self, role, a=0.12):
        return self.tint(self.col(role), a, self.c["bg"])

    def add(self, svg: str):
        self.items.append(svg)
        return self

    def group(self, inner: list[str] | str, transform="", opacity=None, cls=""):
        o = f' opacity="{opacity}"' if opacity is not None else ""
        t = f' transform="{transform}"' if transform else ""
        c = f' class="{cls}"' if cls else ""
        self.items.append(f"<g{t}{o}{c}>{''.join(inner) if isinstance(inner, list) else inner}</g>")

    # -- text (plain or mixed with $math$)
    def text(self, x, y, s, size=None, weight=400, color=None, anchor="start", italic=False, mono=False,
             halo=False, check=True, baseline="alphabetic", opacity=None, spacing=None):
        """Draw a single line. `$...$` segments are typeset with MathJax. Returns (x0, y0, w, h)."""
        size = size or SZ["label"]
        color = self.col(color, "ink")
        parts = [p for p in _MATH_SPLIT.split(str(s)) if p]
        texs = tex_batch([p[1:-1] for p in parts if p.startswith("$") and p.endswith("$") and len(p) > 2])
        ti = iter(texs)
        segs, total = [], 0.0
        for p in parts:
            if p.startswith("$") and p.endswith("$") and len(p) > 2:
                t = next(ti)
                w, h = t.size(size * 1.06)
                segs.append(("tex", t, w, h))
                total += w
            else:
                w = text_width(p, size, weight)
                segs.append(("txt", p, w, size))
                total += w
        x0 = x - (total if anchor == "end" else total / 2 if anchor == "middle" else 0)
        dy = {"alphabetic": 0, "middle": size * 0.35, "hanging": size * 0.78}[baseline]
        yb = y + dy
        out, cx = [], x0
        fam = FONT["mono"] if mono else FONT["family"]
        for kind, v, w, h in segs:
            if kind == "txt":
                st = f' font-style="italic"' if italic else ""
                ls = f' letter-spacing="{spacing}"' if spacing else ""
                stroke = (f' stroke="{self.c["bg"]}" stroke-width="3.2" stroke-linejoin="round" paint-order="stroke"'
                          if halo else "")
                out.append(f'<text x="{cx:.1f}" y="{yb:.1f}" font-family="{esc(fam)}" font-size="{size}" '
                           f'font-weight="{weight}" fill="{color}"{st}{ls}{stroke} xml:space="preserve">{esc(v)}</text>')
            else:
                s_ = size * 1.06 / 1000.0
                vx, vy, vw, vh = v.vb
                # MathJax baseline is y=0 in its coordinate system
                tx, ty = cx - vx * s_, yb
                body = v.body.replace("currentColor", color)
                halo_g = (f'<g transform="translate({tx:.2f},{ty:.2f}) scale({s_:.5f})" stroke="{self.c["bg"]}" '
                          f'stroke-width="{3.2 / s_:.0f}" stroke-linejoin="round" fill="{self.c["bg"]}">{v.body}</g>' if halo else "")
                out.append(halo_g + f'<g transform="translate({tx:.2f},{ty:.2f}) scale({s_:.5f})" fill="{color}" '
                           f'class="vc-math">{body}</g>')
            cx += w
        o = f' opacity="{opacity}"' if opacity is not None else ""
        nc = "" if check else ' data-nc="1"'
        self.items.append(f'<g class="vc-t" data-fs="{size}"{nc}{o}>{"".join(out)}</g>')
        bbox = (x0, yb - size * 0.78, total, size * 1.05)
        if check:
            self.texts.append({"bbox": bbox, "text": str(s)})
        return bbox

    def para(self, x, y, s, width, size=None, color="muted", lh=1.35, anchor="start", weight=400, max_lines=None):
        """Wrapped plain-text paragraph (no math). Returns the height used."""
        size = size or SZ["sub"]
        lines = wrap(s, width, size, weight)
        if max_lines and len(lines) > max_lines:
            lines = lines[:max_lines]
            lines[-1] = lines[-1].rstrip(".,;") + "…"
        for i, ln in enumerate(lines):
            self.text(x, y + i * size * lh, ln, size=size, color=color, anchor=anchor, weight=weight)
        return len(lines) * size * lh

    # -- shapes
    def rect(self, x, y, w, h, fill="none", stroke=None, sw=None, r=None, dash=None, opacity=None):
        st = f' stroke="{self.col(stroke)}" stroke-width="{sw or SP["stroke"]}"' if stroke else ""
        d = f' stroke-dasharray="{dash}"' if dash else ""
        o = f' opacity="{opacity}"' if opacity is not None else ""
        rr = SP["radius"] if r is None else r
        self.items.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rr}" '
                          f'fill="{self.col(fill) if fill != "none" else "none"}"{st}{d}{o}/>')

    def circle(self, cx, cy, r, fill="none", stroke=None, sw=None, dash=None, opacity=None):
        st = f' stroke="{self.col(stroke)}" stroke-width="{sw or SP["stroke"]}"' if stroke else ""
        d = f' stroke-dasharray="{dash}"' if dash else ""
        o = f' opacity="{opacity}"' if opacity is not None else ""
        f = self.col(fill) if fill != "none" else "none"
        self.items.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{f}"{st}{d}{o}/>')

    def line(self, x1, y1, x2, y2, color="rule", sw=None, dash=None, opacity=None, cap="round"):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        o = f' opacity="{opacity}"' if opacity is not None else ""
        self.items.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{self.col(color)}" '
                          f'stroke-width="{sw or SP["stroke"]}" stroke-linecap="{cap}"{d}{o}/>')

    def path(self, d, stroke="ink", sw=None, fill="none", dash=None, opacity=None, join="round"):
        dd = f' stroke-dasharray="{dash}"' if dash else ""
        o = f' opacity="{opacity}"' if opacity is not None else ""
        f = self.col(fill) if fill != "none" else "none"
        s = self.col(stroke) if stroke != "none" else "none"
        self.items.append(f'<path d="{d}" fill="{f}" stroke="{s}" stroke-width="{sw or SP["stroke"]}" '
                          f'stroke-linejoin="{join}" stroke-linecap="round"{dd}{o}/>')

    def poly(self, pts, fill="none", stroke=None, sw=None, opacity=None, fill_opacity=None, dash=None, close=True):
        d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + (" Z" if close else "")
        st = f' stroke="{self.col(stroke)}" stroke-width="{sw or SP["stroke"]}" stroke-linejoin="round"' if stroke else ""
        fo = f' fill-opacity="{fill_opacity}"' if fill_opacity is not None else ""
        o = f' opacity="{opacity}"' if opacity is not None else ""
        dd = f' stroke-dasharray="{dash}"' if dash else ""
        f = self.col(fill) if fill != "none" else "none"
        self.items.append(f'<path d="{d}" fill="{f}"{fo}{st}{o}{dd}/>')

    # -- arrows
    def _marker(self, color):
        mid = "m" + color.lstrip("#")
        if mid not in self._markers:
            self._markers.add(mid)
            self.defs.append(f'<marker id="{mid}" viewBox="0 0 10 10" refX="8.6" refY="5" markerWidth="7.5" '
                             f'markerHeight="7.5" orient="auto-start-reverse" markerUnits="userSpaceOnUse">'
                             f'<path d="M1,1.2 L9,5 L1,8.8 L2.8,5 Z" fill="{color}"/></marker>')
        return mid

    def arrow(self, p1, p2, color="transform", sw=None, label=None, label_pos=0.5, label_side="above", via=None,
              dash=None, both=False, curve=0.0, label_size=None, label_color=None, shorten=0.0):
        """Straight, elbow (`via=[(x,y),...]`) or curved (`curve` = bend fraction) arrow with optional label."""
        c = self.col(color)
        m = self._marker(c)
        pts = [p1] + (via or []) + [p2]
        if shorten:
            (ax, ay), (bx, by) = pts[-2], pts[-1]
            L = math.hypot(bx - ax, by - ay) or 1
            pts[-1] = (bx - (bx - ax) / L * shorten, by - (by - ay) / L * shorten)
        if curve and not via:
            (x1, y1), (x2, y2) = pts
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
            nx, ny = -(y2 - y1), (x2 - x1)
            cx, cy = mx + nx * curve, my + ny * curve
            d = f"M{x1:.1f},{y1:.1f} Q{cx:.1f},{cy:.1f} {x2:.1f},{y2:.1f}"
            lx, ly = 0.25 * x1 + 0.5 * cx + 0.25 * x2, 0.25 * y1 + 0.5 * cy + 0.25 * y2
        else:
            d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts)
            segs = list(zip(pts[:-1], pts[1:]))
            lens = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in segs]
            tgt, acc = sum(lens) * label_pos, 0
            lx, ly = pts[0]
            for (a, b), L in zip(segs, lens):
                if acc + L >= tgt and L:
                    t = (tgt - acc) / L
                    lx, ly = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
                    break
                acc += L
        dd = f' stroke-dasharray="{dash}"' if dash else ""
        ms = f' marker-start="url(#{m})"' if both else ""
        self.items.append(f'<path d="{d}" fill="none" stroke="{c}" stroke-width="{sw or SP["arrow"]}" '
                          f'stroke-linejoin="round" stroke-linecap="round" marker-end="url(#{m})"{ms}{dd}/>')
        if label:
            size = label_size or SZ["note"]
            off = {"above": -7, "below": size + 5, "center": size * 0.35}[label_side]
            self.text(lx, ly + off, label, size=size, color=label_color or "muted", anchor="middle", halo=True)

    # -- anchors for a bbox tuple (x, y, w, h)
    @staticmethod
    def left(b, dy=0): return (b[0], b[1] + b[3] / 2 + dy)
    @staticmethod
    def right(b, dy=0): return (b[0] + b[2], b[1] + b[3] / 2 + dy)
    @staticmethod
    def top(b, dx=0): return (b[0] + b[2] / 2 + dx, b[1])
    @staticmethod
    def bottom(b, dx=0): return (b[0] + b[2] / 2 + dx, b[1] + b[3])

    # -- composite primitives
    def box(self, x, y, w, h, title="", sub="", role="transform", icon=None, filled=False, dash=None, title_size=None,
            sub_size=None, align="middle", badge=None):
        """A pipeline stage. role colours the edge (input/transform/output/intervene/memory/...)."""
        c = self.col(role)
        fill = c if filled else self.soft(role, 0.10 if role != "transform" else 0.05)
        self.rect(x, y, w, h, fill=fill, stroke=c, sw=1.4 if role == "intervene" else SP["stroke"], dash=dash)
        tc = self.c["bg"] if filled else self.c["ink"]
        ts = title_size or SZ["label"]
        ss = sub_size or SZ["note"]
        sub_lines = [sub] if (sub and "$" in sub) else (wrap(sub, w - 16, ss) if sub else [])
        block_h = ts + (len(sub_lines) * ss * 1.3 + 4 if sub_lines else 0)
        ty = y + h / 2 - block_h / 2 + ts * 0.8
        tx = {"middle": x + w / 2, "start": x + 12}[align]
        if title:
            self.text(tx, ty, title, size=ts, weight=600, color=tc, anchor=align)
        for i, ln in enumerate(sub_lines):
            self.text(tx, ty + 4 + ss * 1.3 * (i + 1), ln, size=ss, color=self.c["bg"] if filled else "muted", anchor=align)
        if badge:
            self.pill(x + w - 8, y - 9, badge, role=role, anchor="end")
        return (x, y, w, h)

    def pill(self, x, y, s, role="intervene", anchor="start", size=None, filled=True):
        size = size or 10.5
        tw = text_width(s, size, 600) if "$" not in s else 0
        if "$" in s:
            tw = sum(t.size(size * 1.06)[0] for t in tex_batch([p[1:-1] for p in _MATH_SPLIT.split(s) if p.startswith("$")])) \
                 + text_width(re.sub(r"\$[^$]+\$", "", s), size, 600)
        w, h = tw + 14, size + 8
        x0 = x - w if anchor == "end" else x - w / 2 if anchor == "middle" else x
        c = self.col(role)
        self.rect(x0, y, w, h, fill=c if filled else self.soft(role, 0.16), stroke=None if filled else c, r=h / 2)
        self.text(x0 + w / 2, y + h / 2, s, size=size, weight=600, color=self.c["bg"] if filled else c,
                  anchor="middle", baseline="middle", check=False)
        return (x0, y, w, h)

    def panel_label(self, x, y, s, size=None):
        """(a), (b) … panel letters, CVPR style."""
        self.text(x, y, s, size=size or SZ["heading"], weight=700, color="ink")

    def heading(self, x, y, s, sub=None, size=None, width=None):
        self.text(x, y, s, size=size or SZ["heading"], weight=650 if False else 600, color="ink")
        if sub:
            return self.para(x, y + (size or SZ["heading"]) + 4, sub, width or 300, size=SZ["note"], color="muted")
        return 0

    def badge_illustrative(self, x, y, text="Illustrative — not measured", size=None):
        return self.pill(x, y, text, role="muted", filled=False, size=size or SZ["note"])

    def legend(self, x, y, items, size=None, gap=18, swatch="square"):
        """items: [(role_or_hex, label)]; swatch: square|line|dash|circle. Horizontal."""
        size = size or SZ["note"]
        cx = x
        for col, lab in items:
            c = self.col(col)
            if swatch == "line":
                self.line(cx, y - 4, cx + 18, y - 4, color=c, sw=2.4)
                cx += 24
            elif swatch == "circle":
                self.circle(cx + 5, y - 4, 5, fill=c)
                cx += 15
            else:
                self.rect(cx, y - 10, 11, 11, fill=c, r=2.5)
                cx += 17
            bb = self.text(cx, y, lab, size=size, color="muted")
            cx += bb[2] + gap
        return cx - gap - x

    # -- images
    def image(self, src, x, y, w, h, crop=None, radius=6, border="panel_edge", fit="cover", quality=86, scale=2.0,
              opacity=None, clip_id=None, fmt="JPEG"):
        """Embed a real image (path or PIL.Image), optionally cropped (x0,y0,x1,y1 in source px)."""
        from PIL import Image
        im = src if hasattr(src, "size") else Image.open(src)
        im = im.convert("RGBA" if fmt == "PNG" else "RGB")
        if crop:
            im = im.crop(tuple(int(round(v)) for v in crop))
        iw, ih = im.size
        if fit == "cover":
            s = max(w / iw, h / ih)
            cw, ch = w / s, h / s
            im = im.crop((int((iw - cw) / 2), int((ih - ch) / 2), int((iw + cw) / 2), int((ih + ch) / 2)))
        im = im.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, fmt, quality=quality) if fmt == "JPEG" else im.save(buf, fmt, optimize=True)
        uri = f"data:image/{fmt.lower()};base64," + base64.b64encode(buf.getvalue()).decode()
        cid = clip_id or "c" + hashlib.sha1(f"{x},{y},{w},{h},{len(self.items)}".encode()).hexdigest()[:8]
        self.defs.append(f'<clipPath id="{cid}"><rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{radius}"/></clipPath>')
        o = f' opacity="{opacity}"' if opacity is not None else ""
        self.items.append(f'<image href="{uri}" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" '
                          f'preserveAspectRatio="none" clip-path="url(#{cid})"{o}/>')
        if border:
            self.rect(x, y, w, h, stroke=border, sw=1, r=radius)
        return (x, y, w, h)

    def heatmap(self, M, x, y, w, h, cmap="viridis", vmin=None, vmax=None, radius=4, border="panel_edge", smooth=False):
        """Real matrix -> embedded raster (nearest-neighbour unless smooth). Returns bbox."""
        import numpy as np
        from PIL import Image
        import matplotlib
        A = np.asarray(M, dtype=float)
        lo = np.nanmin(A) if vmin is None else vmin
        hi = np.nanmax(A) if vmax is None else vmax
        N = np.clip((A - lo) / ((hi - lo) or 1), 0, 1)
        rgba = (matplotlib.colormaps[cmap](N) * 255).astype("uint8")
        im = Image.fromarray(rgba, "RGBA")
        k = max(1, int(2 * max(w / A.shape[1], h / A.shape[0])))
        im = im.resize((A.shape[1] * k, A.shape[0] * k), Image.BICUBIC if smooth else Image.NEAREST)
        return self.image(im, x, y, w, h, fit="fill", radius=radius, border=border, fmt="PNG", scale=1.0)

    # -- research primitives
    def tensor(self, x, y, w, h, depth=6, n=4, role="input", label=None, dims=None, skew=0.55, gap=None):
        """Stack of feature planes (C×H×W) drawn in oblique projection. dims e.g. '$C\\times H\\times W$'."""
        c = self.col(role)
        gap = gap if gap is not None else depth
        for i in reversed(range(n)):
            ox, oy = i * gap * skew, -i * gap * skew
            self.rect(x + ox, y + oy, w, h, fill=self.soft(role, 0.18 + 0.1 * (i == 0)), stroke=c, sw=1.1, r=2.5)
        top = y - (n - 1) * gap * skew
        if label:
            self.text(x + w / 2 + (n - 1) * gap * skew / 2, y + h + 16, label, size=SZ["note"], anchor="middle", color="ink", weight=500)
        if dims:
            self.text(x + w / 2 + (n - 1) * gap * skew / 2, y + h + (31 if label else 16), dims, size=SZ["note"], anchor="middle", color="muted")
        return (x, top, w + (n - 1) * gap * skew, h + (n - 1) * gap * skew)

    def grid(self, x, y, w, h, rows, cols, role="input", highlight=(), hl_role="intervene", sw=0.8, fill_alpha=0.06):
        """Patch / token grid; highlight = {(r, c), ...}."""
        c = self.col(role)
        cw, ch = w / cols, h / rows
        self.rect(x, y, w, h, fill=self.soft(role, fill_alpha), stroke=c, sw=1.1, r=2)
        for (r, q) in highlight:
            self.rect(x + q * cw, y + r * ch, cw, ch, fill=self.soft(hl_role, 0.55), stroke=hl_role, sw=1.1, r=0)
        for i in range(1, cols):
            self.line(x + i * cw, y, x + i * cw, y + h, color=c, sw=sw, opacity=0.45, cap="butt")
        for j in range(1, rows):
            self.line(x, y + j * ch, x + w, y + j * ch, color=c, sw=sw, opacity=0.45, cap="butt")
        return (x, y, w, h)

    def frustum(self, cx, cy, size=40, yaw_deg=0.0, fov_deg=60, role="input", label=None, fill_alpha=0.15):
        """2D camera frustum (top view): apex at (cx, cy), looking along yaw (0 = +x)."""
        a = math.radians(yaw_deg)
        hf = math.radians(fov_deg / 2)
        p1 = (cx + size * math.cos(a - hf), cy + size * math.sin(a - hf))
        p2 = (cx + size * math.cos(a + hf), cy + size * math.sin(a + hf))
        self.poly([(cx, cy), p1, p2], fill=role, fill_opacity=fill_alpha, stroke=role, sw=1.3)
        self.circle(cx, cy, 3, fill=role)
        if label:
            self.text(cx, cy + 16, label, size=SZ["note"], anchor="middle", color="muted")

    def brace(self, x1, y, x2, label=None, color="muted", depth=7, below=True):
        s = 1 if below else -1
        m = (x1 + x2) / 2
        d = (f"M{x1},{y} q0,{s * depth / 2} {depth / 2},{s * depth / 2} L{m - depth / 2},{y + s * depth / 2} "
             f"q{depth / 2},0 {depth / 2},{s * depth / 2} q0,{-s * depth / 2} {depth / 2},{-s * depth / 2} "
             f"L{x2 - depth / 2},{y + s * depth / 2} q{depth / 2},0 {depth / 2},{-s * depth / 2}")
        self.path(d, stroke=color, sw=1.1)
        if label:
            self.text(m, y + s * (depth + 14) + (0 if below else 4), label, size=SZ["note"], anchor="middle", color=color)

    def callout_num(self, x, y, n, role="intervene", r=9):
        """Numbered marker ①② to tie a figure location to caption text."""
        self.circle(x, y, r, fill=role)
        self.text(x, y, str(n), size=r * 1.15, weight=700, color=self.c["bg"], anchor="middle", baseline="middle", check=False)

    # -- output
    def svg(self) -> str:
        t = f"<title>{esc(self.title)}</title>" if self.title else ""
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}" '
                f'font-family="{esc(FONT["family"])}">{t}<defs>{"".join(self.defs)}</defs>{"".join(self.items)}</svg>')

    def save(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(self.svg())
        self._path = Path(path)
        return path

    def render(self, png=None, scale=2.0, pdf=None):
        svg_path = getattr(self, "_path", None)
        if svg_path is None:
            raise ValueError("save() first")
        return render(svg_path, png=png, scale=scale, pdf=pdf)

    def check(self, display_width=None, min_px=9.0):
        """Rendered checks in Chrome: clipped, overlapping, or illegible (< min_px at display_width) text."""
        if getattr(self, "_path", None) is None:
            raise ValueError("save() first")
        return sorted(set(check(self._path, display_width=display_width, min_px=min_px)))


# ---------------------------------------------------------------- Chrome rendering / checks
_PW = None


def _browser():
    global _PW
    if _PW is None:
        from playwright.sync_api import sync_playwright
        p = sync_playwright().start()
        _PW = (p, p.chromium.launch(args=["--font-render-hinting=none"]))
    return _PW[1]


def render(svg_path, png=None, scale=2.0, pdf=None):
    """Rasterise an SVG with headless Chrome (same engine as the hub). Returns the PNG path."""
    svg_path = Path(svg_path)
    txt = svg_path.read_text()
    w = float(re.search(r'width="([\d.]+)', txt).group(1))
    h = float(re.search(r'height="([\d.]+)', txt).group(1))
    png = Path(png or svg_path.with_suffix(".png"))
    page = _browser().new_page(viewport={"width": math.ceil(w), "height": math.ceil(h)}, device_scale_factor=scale)
    page.set_content(f"<html><body style='margin:0;background:transparent'>{txt}</body></html>")
    page.evaluate("document.fonts.ready")
    page.screenshot(path=str(png), clip={"x": 0, "y": 0, "width": w, "height": h}, omit_background=False)
    if pdf:
        page.pdf(path=str(pdf), width=f"{w}px", height=f"{h}px", print_background=True, page_ranges="1")
    page.close()
    return png


_CHECK_JS = """(o) => {
  const svg = document.querySelector('svg'); const R = svg.getBoundingClientRect();
  const out = []; const boxes = [];
  for (const g of svg.querySelectorAll('g.vc-t')) {
    const b = g.getBoundingClientRect(); const fs = parseFloat(g.dataset.fs || '16');
    const label = JSON.stringify(g.textContent.trim().slice(0, 48) || '[math]');
    if (b.width === 0) continue;
    if (b.right > R.right + 1 || b.bottom > R.bottom + 1 || b.left < R.left - 1 || b.top < R.top - 1)
      out.push('clipped text: ' + label);
    if (fs * o.scale < o.min) out.push('illegible at display width (' + (fs * o.scale).toFixed(1) + ' px): ' + label);
    if (!g.dataset.nc) boxes.push([b, label]);
  }
  for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {
    const [a, la] = boxes[i], [b, lb] = boxes[j];
    const ox = Math.min(a.right, b.right) - Math.max(a.left, b.left), oy = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
    if (ox > 1.5 && oy > Math.min(a.height, b.height) * 0.3) out.push('text overlap: ' + la + ' x ' + lb);
  }
  for (const im of svg.querySelectorAll('image')) if (!im.getAttribute('href')) out.push('image without data');
  return out; }"""


def check(svg_path, display_width=None, min_px=9.0):
    """Rendered checks: clipped text, text that is illegible when the figure is shown at display_width px."""
    txt = Path(svg_path).read_text()
    w = float(re.search(r'width="([\d.]+)', txt).group(1))
    h = float(re.search(r'height="([\d.]+)', txt).group(1))
    page = _browser().new_page(viewport={"width": math.ceil(w), "height": math.ceil(h)})
    page.set_content(f"<html><body style='margin:0'>{txt}</body></html>")
    scale = (display_width or w) / w
    res = page.evaluate(_CHECK_JS, {"scale": scale, "min": min_px})
    page.close()
    return res


# ---------------------------------------------------------------- animation
def animate(frame_fn, n_frames, out_base, fps=30, scale=2.0, gif_width=720, gif_fps=15, poster_frame=None,
            chapters=None, title="", caption="", keep_frames=False):
    """Render frame_fn(i, n) -> Fig for each frame, then encode MP4 (H.264), GIF and a self-contained HTML player.

    chapters: [(seconds, "label"), ...] shown as clickable steps in the player and listed for reduced-motion users.
    Returns dict of output paths.
    """
    out_base = Path(out_base)
    out_base.parent.mkdir(parents=True, exist_ok=True)
    fdir = Path(str(out_base) + "_frames")
    shutil.rmtree(fdir, ignore_errors=True)
    fdir.mkdir(parents=True)
    first = frame_fn(0, n_frames)
    W, H = first.w, first.h
    page = _browser().new_page(viewport={"width": W, "height": H}, device_scale_factor=scale)
    page.set_content("<html><body style='margin:0'><div id=s></div></body></html>")
    for i in range(n_frames):
        f = first if i == 0 else frame_fn(i, n_frames)
        page.evaluate("s => { document.getElementById('s').innerHTML = s; }", f.svg())
        page.screenshot(path=str(fdir / f"f{i:05d}.png"), clip={"x": 0, "y": 0, "width": W, "height": H})
    page.close()
    mp4 = out_base.with_suffix(".mp4")
    gif = out_base.with_suffix(".gif")
    poster = out_base.with_name(out_base.name + "_poster.png")
    ff = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
    subprocess.run(ff + ["-framerate", str(fps), "-i", str(fdir / "f%05d.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                         "-crf", "20", "-preset", "slow", "-movflags", "+faststart",
                         "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", str(mp4)], check=True)
    pal = fdir / "palette.png"
    subprocess.run(ff + ["-framerate", str(fps), "-i", str(fdir / "f%05d.png"), "-vf",
                         f"fps={gif_fps},scale={gif_width}:-1:flags=lanczos,palettegen=stats_mode=diff", str(pal)], check=True)
    subprocess.run(ff + ["-framerate", str(fps), "-i", str(fdir / "f%05d.png"), "-i", str(pal), "-lavfi",
                         f"fps={gif_fps},scale={gif_width}:-1:flags=lanczos[x];[x][1:v]paletteuse=dither=sierra2_4a",
                         str(gif)], check=True)
    pf = poster_frame if poster_frame is not None else n_frames - 1
    shutil.copy(fdir / f"f{pf:05d}.png", poster)
    player = out_base.with_suffix(".html")
    player.write_text(player_html(mp4, poster, title=title, caption=caption, chapters=chapters or [], w=W, h=H))
    if not keep_frames:
        shutil.rmtree(fdir, ignore_errors=True)
    return {"mp4": mp4, "gif": gif, "poster": poster, "html": player, "seconds": n_frames / fps}


def player_html(mp4, poster, title="", caption="", chapters=(), w=960, h=540, theme="dark"):
    """Self-contained HTML video player (data URIs) for the hub `artifact` block: controls, chapter steps,
    frame-accurate stepping, speed, and prefers-reduced-motion (no autoplay; shows the poster + chapter list)."""
    v64 = base64.b64encode(Path(mp4).read_bytes()).decode()
    p64 = base64.b64encode(Path(poster).read_bytes()).decode()
    c = TOKENS["themes"][theme]
    ch = "".join(f'<button data-t="{t}">{esc(lbl)}</button>' for t, lbl in chapters)
    return f"""<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>{esc(title)}</title><style>
:root{{color-scheme:dark}} body{{margin:0;background:{c['bg']};color:{c['ink']};font:14px/1.45 {FONT['family']}}}
.wrap{{max-width:{w}px;margin:0 auto;padding:12px}} video{{width:100%;aspect-ratio:{w}/{h};border-radius:8px;background:#000;display:block}}
.bar{{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px;align-items:center}}
button{{font:inherit;font-size:12.5px;color:{c['ink']};background:{c['panel']};border:1px solid {c['panel_edge']};border-radius:999px;padding:4px 11px;cursor:pointer}}
button:hover,button:focus-visible{{border-color:{c['input']};outline:none}} button.on{{background:{c['input']};color:{c['bg']}}}
.cap{{color:{c['muted']};font-size:12.5px;margin-top:8px}} .sp{{flex:1}} h1{{font-size:15px;margin:2px 0 10px;font-weight:600}}
</style><div class=wrap>{f'<h1>{esc(title)}</h1>' if title else ''}
<video id=v src="data:video/mp4;base64,{v64}" poster="data:image/png;base64,{p64}" controls playsinline muted loop preload=auto></video>
<div class=bar><button id=pp>Play</button><button id=back title="Previous frame (,)">◀︎ frame</button><button id=fwd title="Next frame (.)">frame ▶︎</button>
<button id=sp>1×</button><span class=sp></span>{ch}</div>{f'<div class=cap>{esc(caption)}</div>' if caption else ''}</div>
<script>
const v=document.getElementById('v'),pp=document.getElementById('pp'),sp=document.getElementById('sp');
const reduce=matchMedia('(prefers-reduced-motion: reduce)').matches;
if(!reduce){{v.play().catch(()=>{{}});}}
const sync=()=>pp.textContent=v.paused?'Play':'Pause'; v.addEventListener('play',sync); v.addEventListener('pause',sync); sync();
pp.onclick=()=>v.paused?v.play():v.pause();
const step=d=>{{v.pause();v.currentTime=Math.max(0,v.currentTime+d/30);}};
document.getElementById('back').onclick=()=>step(-1); document.getElementById('fwd').onclick=()=>step(1);
const speeds=[1,0.5,0.25]; let si=0; sp.onclick=()=>{{si=(si+1)%speeds.length;v.playbackRate=speeds[si];sp.textContent=speeds[si]+'×';}};
const chs=[...document.querySelectorAll('[data-t]')];
chs.forEach(b=>b.onclick=()=>{{v.currentTime=+b.dataset.t; if(reduce) v.pause();}});
v.addEventListener('timeupdate',()=>{{let cur=null; chs.forEach(b=>{{if(v.currentTime>=+b.dataset.t-0.01)cur=b;}}); chs.forEach(b=>b.classList.toggle('on',b===cur));}});
addEventListener('keydown',e=>{{if(e.key===',')step(-1); if(e.key==='.')step(1); if(e.key===' '){{e.preventDefault();pp.click();}}}});
</script></html>"""


# ---------------------------------------------------------------- easing for animations
def ease(t):
    """cubic ease-in-out, t in [0, 1]"""
    t = min(1.0, max(0.0, t))
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def phase(t, a, b):
    """Map global progress t to 0..1 within [a, b] (eased)."""
    return ease((t - a) / (b - a)) if b > a else float(t >= b)


def lerp(a, b, t):
    return a + (b - a) * t


if __name__ == "__main__":
    import sys
    if len(sys.argv) >= 3 and sys.argv[1] == "render":
        for p in sys.argv[2:]:
            print(render(p))
    elif len(sys.argv) >= 3 and sys.argv[1] == "check":
        for p in sys.argv[2:]:
            print(p, check(p) or "ok")
    else:
        print("usage: vc.py render|check FILE.svg ...")

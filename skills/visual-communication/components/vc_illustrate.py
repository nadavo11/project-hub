"""SECONDARY / LAST RESORT: use only when the primary visuals (Mermaid, figure, charts, vc.py, vc.animate)
definitely won't suffice; see SKILL.md §3a gate.

Illustration styles for research communication (raster, numpy + Pillow, CPU, seeded).

Wraps seven engines vendored from cloveric/claude-drawing-skill (MIT, see backends/illustration/NOTICE.md):
flatvector, editorial, blueprint, isometric, overlay, bauhaus, soft3d. The engines draw; this module adds what a
research figure needs on top: ProjectHub semantic palettes, an "illustrative" badge, staged GIFs and display-size
previews for the render -> inspect -> refine loop.

    import vc_illustrate as vi                      # puts the engines on sys.path
    from blueprint import Blueprint                 # then use an engine directly
    pal = vi.palette("blueprint")                   # semantic colours for this style
    ...
    vi.badge("out.png", "illustrative · geometry computed, not measured")
    vi.previews("out.png")                          # out@1100.png, out@400.png to look at
    vi.stages_gif("stages/", "out.gif")             # draw-on GIF from engine .stage() snapshots

Which style for which job, research presets and per-style failure checklists: backends/illustration/README.md.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIB = HERE.parent / "backends" / "illustration" / "lib"
if str(LIB) not in sys.path:
    sys.path.insert(0, str(LIB))

TOKENS = json.loads((HERE.parent / "design-system" / "tokens.json").read_text())
STYLES = ("flatvector", "editorial", "blueprint", "isometric", "overlay", "bauhaus", "soft3d")


def _mix(a: str, b: str, t: float) -> str:
    a, b = a.lstrip("#"), b.lstrip("#")
    ca = [int(a[i:i + 2], 16) for i in (0, 2, 4)]
    cb = [int(b[i:i + 2], 16) for i in (0, 2, 4)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(ca, cb))


def palette(style: str, theme: str = "paper") -> dict:
    """Semantic colours adapted to a style. Roles keep their meaning in every style:
    input (blue), output/truth (green), intervene/ours (orange-red, the single accent), reuse (amber),
    memory (violet), error (red), ink (text/lines), plus style-specific ground colours."""
    t = TOKENS["themes"][theme]
    roles = {k: t[k] for k in ("input", "transform", "output", "intervene", "reuse", "memory", "truth",
                               "predict", "error", "ink", "muted", "faint")}
    if style == "flatvector":      # flat hues, no outlines: grounds are tones of the ink
        roles.update(night=_mix(t["ink"], t["input"], 0.25), ground=_mix(t["output"], "#ffffff", 0.55),
                     sand=_mix(t["reuse"], "#ffffff", 0.55), cream="#f7f3ea")
    elif style == "editorial":     # 4-5 spot inks on cream; overlaps multiply
        roles.update(stock="#f6f1e7", inks=[t["input"], t["intervene"], _mix(t["reuse"], "#ffffff", 0.25),
                                            t["output"], t["ink"]])
    elif style == "blueprint":     # white lines on Prussian blue; red is the only non-print colour = intervene
        roles.update(redline=t["intervene"])
    elif style == "isometric":     # pastel albedos: tint every role toward white
        roles.update({f"{k}_soft": _mix(v, "#ffffff", 0.55) for k, v in list(roles.items())})
        roles.update(sky_top="#e8ecf6", sky_bottom="#f7f6f2", slab=_mix(t["panel"], t["input"], 0.06))
    elif style == "overlay":       # one ink per sheet = one semantic layer
        roles.update(sheets={"base": t["ink"], "input": t["input"], "output": t["output"],
                             "intervene": t["intervene"], "reuse": t["reuse"], "memory": t["memory"]})
    elif style == "bauhaus":       # primaries mapped onto roles, black type
        roles.update(red=t["intervene"], yellow="#e8b220", blue=t["input"], black=t["ink"], paper="#f3ede0")
    elif style == "soft3d":        # candy materials: soft tints, accent stays saturated
        roles.update({f"{k}_soft": _mix(v, "#ffffff", 0.45) for k, v in list(roles.items())})
        roles.update(sky_top="#e6e9f5", horizon="#f6f2ee")
    elif style not in STYLES:
        raise ValueError(f"unknown style {style!r}; choose from {STYLES}")
    return roles


def _font(size: int, weight: int = 600):
    from PIL import ImageFont
    sys.path.insert(0, str(HERE))
    import vc  # noqa: E402  (font discovery shared with the SVG library)
    names = vc._FONT_FILES.get(weight, vc._FONT_FILES[400])
    path = vc._find_font(names)
    return ImageFont.truetype(path, size) if path else ImageFont.load_default()


def badge(img_path, text="illustrative", corner="br", scale=1.0, out=None, theme="paper"):
    """Stamp a pill label (e.g. 'illustrative', 'reported: …') onto a raster so a stylised picture can never be
    mistaken for a measured result. Size is set for legibility at ~1100 px display width."""
    from PIL import Image, ImageDraw
    p = Path(img_path)
    im = Image.open(p).convert("RGB")
    W, H = im.size
    fs = max(14, int(round(W / 1100 * 15 * scale)))
    f = _font(fs, 600)
    d = ImageDraw.Draw(im)
    tw = d.textlength(text, font=f)
    pad_x, pad_y = int(fs * 0.75), int(fs * 0.45)
    w, h = int(tw + 2 * pad_x), int(fs + 2 * pad_y)
    m = int(fs * 1.2)
    x = m if "l" in corner else W - w - m
    y = m if "t" in corner else H - h - m
    t = TOKENS["themes"][theme]
    d.rounded_rectangle([x, y, x + w, y + h], radius=h // 2, fill=t["bg"], outline=t["faint"], width=max(1, fs // 10))
    d.text((x + pad_x, y + pad_y - fs * 0.08), text, font=f, fill=t["muted"])
    q = Path(out) if out else p
    im.save(q, quality=90) if q.suffix.lower() in (".jpg", ".jpeg") else im.save(q)
    return q


def previews(img_path, widths=(1100, 400)):
    """Write display-size copies (name@1100.png, name@400.png) to look at: chat width and thumbnail width.
    Fine lines, small type and grain that look fine at full size often vanish or turn to noise here."""
    from PIL import Image
    p = Path(img_path)
    im = Image.open(p).convert("RGB")
    outs = []
    for w in widths:
        q = p.with_name(f"{p.stem}@{w}.png")
        im.resize((w, round(im.height * w / im.width)), Image.LANCZOS).save(q)
        q.chmod(0o644)
        outs.append(q)
    return outs


def stages_gif(stages_dir, out_gif, width=960, hold_ms=900, final_hold_ms=2600, mp4=True):
    """Draw-on animation from an engine's stage snapshots (files sorted by name). Each stage is held, the last
    one longer. Palette is built from all frames together so the single accent colour survives quantisation.
    Also writes an MP4 next to the GIF when ffmpeg is available."""
    from PIL import Image
    frames = sorted(p for p in Path(stages_dir).iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg"))
    if not frames:
        raise FileNotFoundError(f"no stage frames in {stages_dir}")
    ims = []
    for f in frames:
        im = Image.open(f).convert("RGB")
        ims.append(im.resize((width, round(im.height * width / im.width)), Image.LANCZOS))
    strip = Image.new("RGB", (width, sum(i.height for i in ims)))
    y = 0
    for i in ims:
        strip.paste(i, (0, y)); y += i.height
    pal = strip.quantize(colors=255, method=Image.Quantize.MEDIANCUT)
    q = [i.quantize(palette=pal, dither=Image.Dither.FLOYDSTEINBERG) for i in ims]
    durations = [hold_ms] * (len(q) - 1) + [final_hold_ms]
    q[0].save(out_gif, save_all=True, append_images=q[1:], duration=durations, loop=0, optimize=True)
    out = {"gif": Path(out_gif)}
    ff = shutil.which("ffmpeg") or str(Path.home() / ".cache/projecthub-visual/bin/ffmpeg")
    if mp4 and Path(ff).exists():
        lst = Path(out_gif).with_suffix(".frames.txt")
        lines = []
        for f, d in zip(frames, durations):
            lines += [f"file '{f.resolve()}'", f"duration {d / 1000:.3f}"]
        lines.append(f"file '{frames[-1].resolve()}'")
        lst.write_text("\n".join(lines))
        mp = Path(out_gif).with_suffix(".mp4")
        subprocess.run([ff, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                        "-vf", f"scale={width}:-2,format=yuv420p", "-r", "30", "-c:v", "libx264", str(mp)],
                       check=True)
        lst.unlink()
        out["mp4"] = mp
    return out

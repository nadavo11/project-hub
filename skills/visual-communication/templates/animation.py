"""Template: chaptered mechanism animation -> MP4 + GIF + HTML player (SHOWCASE). See examples/pilot-c-refraction.

Run: ~/.cache/projecthub-visual/venv/bin/python animation.py -> animation.{mp4,gif,html}, animation_poster.png
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "components"))
from vc import Fig, animate, ease, phase  # noqa: E402

FPS, SECS = 30, 6
CH = [(0.0, "State A"), (2.0, "Transformation"), (4.0, "State B")]


def frame(i, n):
    t = i / FPS
    f = Fig(1280, 720, theme="dark")
    k = max(j for j, (s, _) in enumerate(CH) if t >= s)
    f.text(40, 50, "What this animation explains", size=26, weight=600)
    f.text(40, 80, f"{k + 1}/{len(CH)}  {CH[k][1]}", size=19, color="intervene", weight=600)
    x = 200 + 800 * ease(phase(t, 2.0, 3.5))           # one purposeful move, with holds before and after
    f.circle(x, 400, 40, fill="intervene")
    f.text(x, 480, "$x(t)$", size=22, anchor="middle")
    return f


if __name__ == "__main__":
    print(animate(frame, FPS * SECS, HERE / "animation", fps=FPS, scale=1.5, chapters=CH, title="Template",
                  caption="Replace with the mechanism; label illustrative values."))

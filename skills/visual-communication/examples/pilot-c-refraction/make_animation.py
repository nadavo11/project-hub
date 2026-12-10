"""Pilot C — why a pinhole camera model is wrong underwater (flat-port refraction).

Generic physics, not any specific paper's code: thin flat port at distance d in front of the centre of projection,
air (n=1.000) -> water (n=1.333), Snell's law n_a sin(theta_a) = n_w sin(theta_w). Every number on screen is computed.
Outputs refraction.{mp4,gif,html} + poster. Run with ~/.cache/projecthub-visual/venv/bin/python.
"""
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "components"))
from vc import Fig, animate, phase, lerp  # noqa: E402

N_A, N_W, D, Z = 1.000, 1.333, 0.10, 2.0          # indices, port distance (m), object depth (m)
FPS, SECS = 30, 13
CH = [(0.0, "Pinhole: one straight ray per pixel"), (2.5, "Flat port: the ray bends"),
      (5.5, "Same pixel, different 3-D point"), (8.5, "Error grows with field angle")]
W, H = 1280, 720
CX, AX, S = 170, 600, 250                          # camera x, optical-axis y, px per metre
TH0 = 35.0
FS = 17


def trace(th_deg):
    ta = math.radians(th_deg)
    tw = math.asin(N_A * math.sin(ta) / N_W)
    yp = D * math.tan(ta)
    return tw, yp, yp + (Z - D) * math.tan(tw), Z * math.tan(ta)   # theta_w, port hit, true y, pinhole y


def P(x, y):
    return (CX + x * S, AX - y * S)


def err_cm(th):
    _, _, yt, yn = trace(th)
    return 100 * (yn - yt)


def vc_cm(th):
    """Where the in-water ray, extended backwards, meets the optical axis (cm behind the centre)."""
    tw, yp, _, _ = trace(th)
    return -100 * (D - yp / math.tan(tw))


def frame(i, n):
    t = i / FPS
    f = Fig(W, H, theme="dark", title="flat-port refraction")
    k = max(j for j, (s, _) in enumerate(CH) if t >= s)
    f.text(40, 46, "Why a pinhole model is wrong underwater", size=26, weight=600)
    f.text(40, 76, f"{k + 1}/4  {CH[k][1]}", size=19, color="intervene", weight=600)
    f.badge_illustrative(1240 - 430, 34, "generic flat-port physics · numbers computed", size=15)

    # water region, port, housing, geometry convention
    px = P(D, 0)[0]
    zx = P(Z, 0)[0]
    f.rect(px, 110, P(Z + 0.25, 0)[0] - px, AX + 40 - 110, fill="input", opacity=0.10)
    f.text(px + 12, 136, f"water  n = {N_W:.3f}", size=FS, color="input")
    f.text(px - 12, 136, f"air  n = {N_A:.3f}", size=FS, color="muted", anchor="end")
    f.line(px, 110, px, AX + 40, color="ink", sw=3)
    f.text(px, 100, "flat port", size=FS, color="muted", anchor="middle")
    f.rect(CX - 46, AX - 26, px - CX + 46, 52, fill="none", stroke="muted", sw=1.5, r=6)
    f.circle(CX, AX, 6, fill="ink")
    f.text(CX - 54, AX + 6, "camera", size=FS, color="muted", anchor="end")
    f.line(CX, AX, P(Z + 0.25, 0)[0], AX, color="faint", sw=1.2, dash="4 5")
    f.line(zx, 110, zx, AX + 40, color="faint", sw=1, dash="2 6")
    f.text(zx, 100, "object plane", size=FS, color="muted", anchor="middle")
    # d dimension (camera centre -> port), above the housing
    dy = AX - 44
    f.line(CX, dy, px, dy, color="muted", sw=1.4)
    for xx in (CX, px):
        f.line(xx, dy - 6, xx, dy + 6, color="muted", sw=1.4)
    f.text(CX - 8, dy + 6, f"d = {100 * D:.0f} cm", size=FS, color="muted", anchor="end")
    # Z dimension (camera centre -> object plane), below the scene
    zy = AX + 58
    f.line(CX, zy, zx, zy, color="muted", sw=1.4)
    for xx in (CX, zx):
        f.line(xx, zy - 6, xx, zy + 6, color="muted", sw=1.4)
    f.text((CX + zx) / 2, zy + 28, f"Z = {Z:.1f} m, measured from the camera centre · thin port: glass thickness ignored",
           size=FS, color="muted", anchor="middle")

    sweep = phase(t, 8.7, 12.0)
    th = TH0 if t < 8.5 else lerp(TH0, 5.0, phase(t, 8.5, 8.7)) if t < 8.7 else lerp(5.0, 40.0, sweep)
    tw, yp, yt, yn = trace(th)
    ta = math.radians(th)
    # 1: straight pinhole ray
    a = phase(t, 0.2, 2.0)
    pin_end = (CX + (zx - CX) * a, AX - yn * S * a)
    pin_col = "muted" if t >= 2.5 else "ink"
    f.line(CX, AX, *pin_end, color=pin_col, sw=2.4, dash="7 6" if t >= 2.5 else None)
    if t >= 2.0:
        q = P(Z, yn)
        f.circle(*q, 7, fill="none", stroke="muted", sw=2.4)
        # label offset perpendicular to the ray, on its upper-left side (away from the refracted ray)
        f.text(q[0] - 20 * math.sin(ta) - 6, q[1] - 20 * math.cos(ta), "in-air pinhole point", size=FS,
               color="muted", anchor="end")
    # 2: refracted ray
    if t >= 2.5:
        b = phase(t, 2.6, 4.6)
        hit = P(D, yp)
        f.line(CX, AX, *hit, color="intervene", sw=3)
        end = P(D + (Z - D) * b, yp + (Z - D) * math.tan(tw) * b)
        f.line(*hit, *end, color="intervene", sw=3)
        r = 46
        f.line(hit[0] - 70, hit[1], hit[0] + 70, hit[1], color="faint", sw=1, dash="3 4")
        f.path(f"M{hit[0] - r:.1f},{hit[1]:.1f} A{r},{r} 0 0 1 {hit[0] - r * math.cos(ta):.1f},{hit[1] + r * math.sin(ta):.1f}",
               stroke="muted", sw=1.6)
        if b > 0.3:
            f.path(f"M{hit[0] + r:.1f},{hit[1]:.1f} A{r},{r} 0 0 0 {hit[0] + r * math.cos(tw):.1f},{hit[1] - r * math.sin(tw):.1f}",
                   stroke="intervene", sw=1.6)
        # Snell's law + angle read-outs pinned to the empty top-left of the water
        ex, ey = px + 22, 190
        if t >= 3.0:
            f.text(ex, ey, "$n_a \\sin\\theta_a = n_w \\sin\\theta_w$", size=22)
        f.text(ex, ey + 36, f"θa = {th:.1f}° (air)", size=FS, color="muted")
        if b > 0.3:
            f.text(ex, ey + 62, f"θw = {math.degrees(tw):.1f}° (water)", size=FS, color="intervene")
        if b >= 1:
            q = P(Z, yt)
            f.circle(*q, 8, fill="intervene")
            # below-right of the point, perpendicular to the refracted ray
            f.text(q[0] + 18 * math.sin(tw) + 8, q[1] + 18 * math.cos(tw) + 8, "true point", size=FS,
                   color="intervene", weight=600)
    # 3: error bracket, right of both point labels
    if t >= 5.5:
        c = phase(t, 5.5, 6.3)
        x = zx + 130
        y1, y2 = P(Z, yn)[1], P(Z, yt)[1]
        f.line(x, y2, x, y2 + (y1 - y2) * c, color="error", sw=3)
        f.line(x - 7, y2, x + 7, y2, color="error", sw=3)
        if c >= 1:
            f.line(x - 7, y1, x + 7, y1, color="error", sw=3)
            f.text(x + 16, (y1 + y2) / 2 + 7, f"{err_cm(th):.0f} cm", size=22, color="error", weight=700)
            if t < 8.5:
                f.para(960, 300, f"At θa = {TH0:.0f}° and Z = {Z:.0f} m, a pinhole calibrated in air misplaces the point by "
                       f"{err_cm(TH0):.0f} cm laterally: any reconstruction that assumes straight rays places points "
                       "in the wrong position.", 280, size=FS, color="ink")
    # 4: error vs field angle curve (axes bound the data: 0-40 deg, 0-60 cm)
    if t >= 8.5:
        gx, gy, gw, gh = 1000, 180, 230, 300
        AMAX, EMAX = 40.0, 60.0
        f.text(gx - 50, gy - 22, f"lateral error (cm) at Z = {Z:.0f} m", size=FS, color="muted")
        X = lambda a: gx + (a / AMAX) * gw  # noqa: E731
        Y = lambda e: gy + gh - e / EMAX * gh  # noqa: E731
        for e in (0, 20, 40, 60):
            f.line(gx, Y(e), gx + gw, Y(e), color="rule", sw=1.5 if e == 0 else 0.8, dash=None if e == 0 else "3 5")
            f.text(gx - 8, Y(e) + 6, f"{e} cm" if e else "0", size=FS, color="muted", anchor="end")
        f.line(gx, gy, gx, gy + gh, color="rule", sw=1.5)
        for a_ in (0, 10, 20, 30, 40):
            f.line(X(a_), gy + gh, X(a_), gy + gh + 5, color="rule", sw=1.5)
            f.text(X(a_), gy + gh + 24, f"{a_}°", size=FS, color="muted", anchor="middle")
        f.text(gx + gw, gy + gh + 48, "field angle θa", size=FS, color="muted", anchor="end")
        angs = [k * 0.5 for k in range(0, int(AMAX * 2) + 1)]
        pts = [(X(a_), Y(err_cm(a_))) for a_ in angs]
        f.path("M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts), stroke="faint", sw=2)
        vis = [p for p, a_ in zip(pts, angs) if a_ <= th]
        if len(vis) > 1:
            f.path("M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in vis), stroke="error", sw=3)
        f.circle(X(th), Y(err_cm(th)), 6, fill="error")
        f.para(gx - 50, gy + gh + 84, f"Recalibrating underwater is not exact either: extended water rays cross the axis "
               f"{vc_cm(1.0):.1f}–{vc_cm(40.0):.1f} cm behind the camera depending on angle, so there is no single "
               "centre of projection.", gw + 50, size=FS, color="ink")
    return f


def sweep_check(out_dir):
    """Render sweep keyframes for visual QA (not shipped)."""
    out_dir.mkdir(exist_ok=True)
    for sec in (8.0, 8.5, 9.0, 9.5, 10.0, 10.5, 11.0, 12.0):
        fr = frame(round(FPS * sec), FPS * SECS)
        fr.save(out_dir / f"t{sec:04.1f}.svg")
        fr.render(out_dir / f"t{sec:04.1f}.png", scale=1)
        print(f"sweep {sec}s:", fr.check(display_width=960) or "ok")


if __name__ == "__main__":
    if "--sweep" in sys.argv:
        sweep_check(HERE / "_sweep")
        sys.exit()
    out = animate(frame, FPS * SECS, HERE / "refraction", fps=FPS, scale=1.5, gif_width=720, gif_fps=12,
                  poster_frame=FPS * 7, chapters=CH, title="Why a pinhole model is wrong underwater",
                  caption=f"Generic thin flat port, d = {D} m, n_w = {N_W}, Z = {Z} m; all values computed.")
    print(out)
    for sec in (4, 7, 12):
        fr = frame(FPS * sec, FPS * SECS)
        fr.save(HERE / f"check_{sec}s.svg")
        fr.render(HERE / f"check_{sec}s.png", scale=1)
        print(f"check {sec}s:", fr.check(display_width=960) or "ok")


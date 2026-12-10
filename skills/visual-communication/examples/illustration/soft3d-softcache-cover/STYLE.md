# Soft 3D — SoftCache cover (`softcache_soft3d_cover`)

> ⚠ **Secondary alternative, last resort only.** Use an illustration style only when the primary visuals (Mermaid, `figure`, charts/tables, `vc.py` figures, animations) definitely won't suffice. Gate: `SKILL.md` §3a.

Engine `backends/illustration/lib/soft3d.py` (`Soft3D`, vendored unmodified from cloveric/claude-drawing-skill, MIT).
Regenerate: `TMPDIR=~/.cache/projecthub-visual/tmp ~/.cache/projecthub-visual/venv/bin/python make_softcache_soft3d_cover.py`
(`--scale 0.5 --ss 1 --no-gif` for a ~15 s preview).

## When to use it in research
- Project covers, teasers, talk title cards: one puffy title + one big schematic idea (a path, a stack, a few objects).
- Counting/ordering ideas that map onto a few large physical objects (steps on a rail, tokens in a queue, layers).
- Not for data figures: perspective, DOF and specular highlights distort lengths and colours — no axes to read off.
- Not when > ~20 meaningful objects or small labels are needed (they die at 400 px); not for measured results.

## Research preset (vs upstream `soft3d_rise.py` defaults)
- `film(bloom=0.06, vignette=0.06, grain=0.003)` (upstream 0.25 / 0.2 / 0.006; engine defaults 0.22 / 0.22 / 0.012).
- `lens(aperture=0.0012, max_blur=0.004)` (upstream 0.0085 / 0.018): title, rail and arcs all sharp.
- Sea in neutral warm greys (`#ece7e1 …`), no random accent balls, no `drop()` confetti; colour only on data.
- `sky(top=sky_top, horizon=horizon, haze=40, haze_start=10)` — haze colour = horizon (upstream lesson).
- Key `strength=1.55, size=13`, rim lavender `1.1`, softbox `0.6`; `save(ss=1.5)` supersampling.
- Set turned `YAW=-22°` about the rail (rows of the sea run diagonally — no striped wallpaper).

## API cheat-sheet (calls used)
- `Soft3D(W, H, seed, eye, target, fov, record)` — camera; `record=True` keeps `stage()` previews.
- `lens(focus, aperture, max_blur)` — set early so every stage has the same DOF.
- `floor(colour)`; `ball_field(x0, x1, z0, z1, r, gap, colours, weights)` — the sea.
- `text(s, at, size, depth, colour, mat, yaw, spacing, bob)` — puffy extruded title.
- `rbox(centre, size, radius, colour, mat, yaw)` — the sigma rail.
- `part(heap, reach, pile, pile_top)` — heroes push the sea aside; call BEFORE adding arcs.
- `ball(x, y, z, r, colour, mat)` — grid pearls, step balls, clean-sample ball.
- `torus(centre, R, r, pitch=90, yaw)` — standing ring centred on the rail top = a semicircular hop
  (lower half hidden inside the rail / under the floor).
- `sky()`, `key()`, `rim()`, `softbox()`, `film()`; `stage(name)`; `save(path, stages_dir, ss)`; `project(x,y,z)`
  for placing 2D labels at computed positions.
- `vi.palette("soft3d")`, `vi.badge()`, `vi.previews()`, `vi.stages_gif()`.

## Failure checklist (upstream table, adapted + found here)
- Straight rows of the sea read as wallpaper → turn the whole set (`YAW`), keep the camera aimed at the rail.
- Hard horizon / bleached top → fog colour = horizon colour, haze ~40.
- Jaggies on letter edges and thin arcs → `ss=1.5` final; iterate at `--scale 0.5 --ss 1`.
- Found: camera at the upstream distance left the data a thin strip (r1) → camera closer/lower, rail ≈ full width.
- Found: shallow DOF focused on the rail blurred the title (r5) → `aperture 0.0012`, focus between rail and title.
- Found: labels on the busy sea were illegible (r2) → labels on cream pills; legend on a panel.
- Integrity: toy-run counts in a legend read as results → legend shows classes only, footnote
  "one toy run of the real decide() rule · counts are not results".
- Found: badges / subtitle collided (r1, r7) → reported number as a pill under the subtitle, one corner badge.
- Candy specular shifts amber toward orange; amber vs accent stays distinct but closer than in flat styles.
- Step-ball size is bounded by the smallest sigma gap (0.021 → 0.2 world units): early fresh/cache steps are small
  at 400 px; the thumbnail carries title + hop arcs + green end ball.
- Arcs overlap the bottom of the title; acceptable (foreground), keep the title far back (z=3.7).

## Render time and seed
- Full 1920×1080, `ss=1.5`, with 6 stage previews: ≈ 205 s on 20 cores (≈ 15 s for the half-size preview).
- `Soft3D(seed=7)`; film grain uses the engine's fixed `rng(7)`. Output is deterministic.

## Data sources
- `examples/pilot-b-softcache/schedule.json`, `"soft"`: 17 steps from `softcache.method.decide()/regrid_tail()`
  (the paper's real rule, tau=0.8, beta=0.5, jf_max=8) on an ILLUSTRATIVE toy staleness signal (`simulate.py`).
  Ball positions (x ∝ 1−σ), colours and arc spans are read from it. Per-class counts are deliberately NOT printed
  (toy signal → readers take them as findings; flagged in examples/REVIEW.md); footnote says so.
  Grid pearls = its `"base"` 50-node schedule. Badge: "illustrative schedule · real decision rule, toy signal".
- "3.5–6.9× faster" is REPORTED in arXiv 2610.22369 (as quoted in `pilot-b-softcache/make_teaser.py`); not measured.

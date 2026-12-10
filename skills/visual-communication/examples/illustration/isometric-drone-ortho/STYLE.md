# Isometric 2.5D diorama — aerial cross-view localization

> ⚠ **Secondary alternative, last resort only.** Use an illustration style only when the primary visuals (Mermaid, `figure`, charts/tables, `vc.py` figures, animations) definitely won't suffice. Gate: `SKILL.md` §3a.

`make_drone_ortho_isometric.py` → `drone_ortho_isometric.png` (+ `@1100`, `@400`, `.gif`, `.mp4`).
Engine: `backends/illustration/lib/isometric.py` (`Isometric`, ray-traced analytic solids, soft sun, AO).

## When to use it in research
- A **spatial setup** with a ground plane and something above it: a camera or sensor footprint, a map tile with a query, a robot over a scene, or a sensor rig. The orthographic view keeps true proportions; in this example, height uses the same scale as the map (1 unit = 112 m).
- When a **real raster belongs on the ground**, such as an orthophoto, a heat map or a segmentation. Paint it onto the slab top with `paint(P, n, tag)` + `_tex`.
- For a cover or teaser figure that shows the problem setup at a glance.
- **Not** for results, curves or comparisons (use charts), dense pipelines (use the SVG diagram library), or scenes that need perspective. The engine has no transparency, so a frustum needs the 2D veil workaround described below.

## Research preset (vs upstream `isometric_weather_island.py`)
- Props removed: trees, houses, sea/tiles, clouds, balloon, windmill, boat, rocks and buoys (`tiles/sea/tree/...` are not called).
- `backdrop("#e8ecf6", "#f7f6f2", "#fbfcff")`: a neutral sky (`palette("isometric")` sky_top/bottom) instead of lavender `#e4def3/#f5eeee`.
- Slab top: the orthophoto, 0.66 × texture + 0.34 × `#f3f1fa` pastel wash. The footprint keeps full colour. The strata walls keep the upstream lilac layers (identity).
- `scale=74` (upstream 80), `at=(0.50, 0.56)`, `bounds=(-2,-2,-1.6, LX+2, LY+2, 4.5)`: this keeps margins and fits three cards.
- Drone, frustum, footprint, markers and cards use `cast=False, ao=False`. Shadows or AO on the photo read as map content.
- Cards face the viewer (`obox(yaw=45)`, undistorted rectangles) instead of `card(facing='+x')` (sheared). Custom textures with English sans fonts and a fit assertion, so no text can overflow.
- One accent (`intervene` #d9480f): frustum edges, 2D veil (alpha 0.17), footprint outline and query card. Map = `input` blue, estimate = `output` green.

## API cheat-sheet (calls used)
- `Isometric(W, H, seed, scale, look, at, bounds)`: camera, sun and buffers.
- `iso.backdrop(top, bottom, glow)`: sky gradient + invisible floor that catches the slab shadow.
- `iso.box(x0,y0,z0,x1,y1,z1, paint=f)`: the slab. `f(P, n, tag)` returns the texture on the top (`n_z>0.5`) and strata on the sides.
- `_tex(T, u, v)`: bilinear sample of an (h, w, C) texture. Use it for the photo on the slab and for card faces.
- `iso.prism(pts, z0, z1, paint=f)`: convex footprint plate, raised 6 mm-equivalent above the map.
- `iso.tube(p0, p1, r, colour)`: frustum edges, drone arms, leaders and the plumb line.
- `iso.obox(centre, size, yaw, pitch)`: drone body, camera (pitched to the real depression) and viewer-facing cards.
- `iso.cylinder(x, y, z0, z1, r)`: rotors and the estimate marker.
- `iso.unproject(sx, sy, z)`: places a card by its screen position.
- `iso.iso(x, y, z)`: world → screen. Used for the veil polygon.
- `iso.text / iso.rule / iso.compass`: title, accent rule and north arrow (`north=(0,-1)`, map turned 180°).
- `iso.stage(name)`, `iso.save(path, stages_dir=)`: draw-on stages slab → frustum → footprint → cards.
- `vi.badge`, `vi.previews`, `vi.stages_gif`: provenance pill, 1100/400 previews, GIF + MP4.

## Failure checklist (upstream table adapted + found here)
- Leaders cross the subject → place cards with `unproject()` beside what they label: query→camera, map→slab's left corner (short vertical leader), output card just past the back-right edge so its leader crosses the least map (~170 px). Leaders #7d74b0 so they read over the photo.
- Accent only on the query view; the title rule is `muted`.
- Card text too small or overflowing → card ≥ 5.2 × 2.55 units, title 0.31 u, value 0.78 u, note 0.25 u. `fits()` asserts the width.
- Upstream cards facing +x are sheared → a photo on them looks skewed. Use `yaw=45` so the card faces the camera.
- **No transparency**: a solid frustum hides its footprint. Use tube edges plus a 2D veil over the screen hull minus the footprint, monkeypatched into `_draw_overlays` so it applies to stages too. This is exact only while nothing stands in front of the frustum.
- **AO from floating objects darkens the photo** (round 0: dark blob under the drone). Use `ao=False` on everything above the map.
- Map orientation: only rotate (0/90/180/270°), never mirror. Choose the rotation so the nadir and the frustum don't overlap on screen. At −90° the plumb line coincided with a frustum edge (round 1), so this figure uses 180°.
- Footprint verified against the orthophoto (2D crop check, and the OrthoTrack keyframe plot): canal, Estrel tower and red-roof building match the query frame.
- At 400 px thinner frustum edges vanished (round 2). Use 0.026 and veil alpha 0.17. The estimate marker (r 0.30 white / 0.21 green) and plumb line (0.016) were enlarged after review so they read at 1100 px.

## Render time and seed
~12 s wall (1920×1080, CPU), including GIF and MP4. `Isometric(seed=7)` (only the slab strata use the RNG); everything else is deterministic.

## Data sources (`~/localization-models/data/orthotrack-official-test/`)
- `scenes/estrel/dop/2025.jpg`: DOP orthophoto, 5596 × 5138 px, GSD 0.2 m/px → 1119 × 1028 m. Flown 2025-08-12, GeoBasis-DE/LGB, dl-de/by-2-0 (`meta.json`).
- `scenes/estrel/poses.csv` frame 887 (ground-truth position + wxyz quaternion, OpenCV axes) + `intrinsics.json` → footprint corners. These are rays intersected with the ground plane at the median `dsm.npz` height inside the footprint (2.35 m), giving 7.4 ha, 289 m up and 46° below the horizon.
- `scenes/estrel/video.mp4` frame 887 (query image; a rendered OrthoTrack benchmark frame).
- `outputs/estrel/results.csv` frame 887 (accepted keyframe): estimate x, y → map pixel (4001, 2655); 2D error 0.28 m. Labelled "reported".
- Schematic only: drone icon size (badge: "drone icon not to scale").

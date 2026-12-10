# Examples: six pilots and seven illustration styles on real project material

Each pilot is a real deliverable built with this skill. Every script regenerates its outputs, and every number is
read from the named source. Set up the environment first with `tools/setup.sh`. Then run each script from its
directory with `PY=~/.cache/projecthub-visual/venv/bin/python`.

| Pilot | Mode | Before | After | Source of truth | Regenerate |
|---|---|---|---|---|---|
| A: HSA method figure | POLISHED | Mermaid pipeline in log#18 / log#21 | [hsa_method.png](pilot-a-hsa/hsa_method.png) (+ svg, pdf) | `~/describe-atlas/data/hsa/game/` | `$PY make_figure.py` |
| B: SoftCache teaser and thumbnail | SHOWCASE | [paper teaser](pilot-b-softcache/assets/teaser.png) | [softcache_teaser.png](pilot-b-softcache/softcache_teaser.png), [softcache_thumb.png](pilot-b-softcache/softcache_thumb.png) | paper assets (MIT), reported speedups; σ-schedule is **illustrative** (real `decide()` rule) | `python simulate.py` (softcache env), then `$PY make_teaser.py` |
| C: Flat-port refraction animation | SHOWCASE | text only | [refraction.gif](pilot-c-refraction/refraction.gif), [refraction.mp4](pilot-c-refraction/refraction.mp4), [player](pilot-c-refraction/refraction.html) | Snell's law, computed on screen (generic, not a specific paper) | `$PY make_animation.py` |
| D: HSA benchmark results and failures | POLISHED | result tables in log#21 | [results.png](pilot-d-benchmark/results.png), [failures.png](pilot-d-benchmark/failures.png) | `per_episode.json` (test split) | `$PY make_figures.py` |
| E: Interactive explorer | SHOWCASE | result tables in log#21 | [hsa_explorer.html](pilot-e-explorer/hsa_explorer.html) ([screenshot](pilot-e-explorer/explorer_screenshot.png)) | `per_episode.json`, `episodes_private.json`, 2025 orthophoto | `$PY build_explorer.py` |
| F: Chat answers ± visual-judgment pointer | QUICK | `protocol_before.md` | `protocol_after.md` | 5 questions × 2 agents | see [results.md](pilot-f-chat/results.md) |

The independent before/after critique, with scores and defects, is in [REVIEW.md](REVIEW.md).

## Illustration styles (`illustration/`): secondary alternatives, last resort only

> ⚠ Use only when the primary visuals above definitely won't suffice (gate: `SKILL.md` §3a).

One worked example per vendored Claude Drawing style (`backends/illustration/`), each with `make_*.py` (seeded),
PNG + `@1100`/`@400` previews, a staged GIF + MP4 and a `STYLE.md` (research preset, API, failure checklist).

| Style | Example | Subject | What is real |
|---|---|---|---|
| Blueprint | [flat_port_blueprint.png](illustration/blueprint-flat-port/flat_port_blueprint.png) | flat-port refraction, Section A-A | all dimensions and errors computed (Snell, n = 1.333); housing illustrative |
| Overlay sheets | [hsa_overlay_sheets.png](illustration/overlay-hsa-layers/hsa_overlay_sheets.png) | HSA estrel-2025 map as five sheets | real v003 polygons and counts (asserted against map stats) |
| Geometric | [householder_geometric.png](illustration/geometric-householder/householder_geometric.png) | Householder reflection of x = (3, 4) | exact geometry, to scale |
| Isometric | [drone_ortho_isometric.png](illustration/isometric-drone-ortho/drone_ortho_isometric.png) | aerial cross-view localization | real orthophoto, GT pose/footprint, frame 887; drone icon size illustrative |
| Flat vector | [agentic_localization_flat.png](illustration/flatvector-agentic-localization/agentic_localization_flat.png) | Agentic Localization cover | layout traced from the 2025 orthophoto; pin illustrative |
| Editorial | [research_radar_editorial.png](illustration/editorial-research-radar/research_radar_editorial.png) | Research Radar header | providers, 25-paper cap, 6 roles read from code; paper sheets illustrative |
| Soft 3D | [softcache_soft3d_cover.png](illustration/soft3d-softcache-cover/softcache_soft3d_cover.png) | SoftCache cover | schedule from real `decide()` rule on a toy signal; speedups reported |

## Integrity notes
- **B:** The speedups (3.5–6.9×) are values *reported* by the paper, not measured here. The step schedule comes from
  running the real decision rule on a synthetic staleness signal, and the figure carries a badge saying so.
- **C:** The animation shows the generic thin-flat-port mechanism with n = 1.000 → 1.333, d = 0.10 m and Z = 2.0 m.
  It does not reproduce any paper's model.
- **F:** n = 1 per cell. Treat the results as anecdotal.

## Delivering in a hub thread
- **Images:** use `images` / `compare`.
- **SVG figures:** use `figure` if the SVG is ≤150 KB.
- **HTML players and explorers:** use `artifact` with `{"path": ".../refraction.html", "height": 560}`. The artifact is
  a sandboxed iframe with no network, so every asset is inlined.
- **GIFs:** use `images`. There is no native video block, so wrap MP4 files in the HTML player.

### Style demos (no research content; secondary, last-resort styles, see `SKILL.md` §3a)

`examples/illustration/demo/<style>/` holds one standalone portfolio piece per style, each on a full-bleed coloured
ground (no white paper): lighthouse blueprint, island overlay map, Bauhaus jazz poster, isometric floating café,
flat-vector mountain lake, riso "Night Owls", soft-3D "PLAY". Each `make_*.py` shows how to replace the engine's
default paper/backdrop (subclassed in the script; engines untouched) — see its `NOTES.md`.

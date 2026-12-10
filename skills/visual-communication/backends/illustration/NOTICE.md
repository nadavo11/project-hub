# Illustration engines: attribution

The files in `lib/` (`core.py`, `flatvector.py`, `editorial.py`, `blueprint.py`, `isometric.py`, `overlay.py`,
`bauhaus.py`, `soft3d.py`) are copied unmodified from
[cloveric/claude-drawing-skill](https://github.com/cloveric/claude-drawing-skill) at commit
`6af36dc717b63d6ddafb54d2eaa120cacd99ab4d` (2026-12-10), © 2026 cloveric, MIT License (full text in `LICENSE`).

Only these seven of the upstream's 83 styles are vendored, as the brief asked: flat vector, editorial, blueprint,
isometric, overlay sheets, geometric (Bauhaus) and soft 3D. Painterly and nostalgic styles (watercolour, pencil,
retro, pixel art, …) are deliberately not included.

ProjectHub additions live outside `lib/`: the adapter `components/vc_illustrate.py` (semantic palettes, illustrative
badge, previews, staged GIF/MP4) and the research presets and checklists in `README.md` and `../../examples/illustration/`.
To update, re-copy the files from a newer upstream commit and re-run every `examples/illustration/*/make_*.py`.

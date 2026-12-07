# 3DAeroRelief: release and ingestion

**Source:** Nhut Le, Ehsan Karimi and Maryam Rahnemoonfar, [Scientific Data](https://doi.org/10.1038/s41597-026-07341-w) / [preprint](https://arxiv.org/html/2509.11097v1). The authors’ [GitHub repository](https://github.com/BinaLab/3DAeroRelief/tree/39c6709daa2e72a03b0a2221bc169131bc5213c7) links a Dropbox folder. This importer uses the same authors’ [Kaggle deposit, version 9](https://www.kaggle.com/datasets/nhuttranthaile/3daerorelief/versions/9), DOI [10.34740/kaggle/ds/7930989](https://doi.org/10.34740/kaggle/ds/7930989). Dataset license: **CC0**. The renderer and importer are independent implementations.

## Run

From `disaster_explorer/`, with Python 3.12:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r adapters/aero-requirements.txt
.venv/bin/python adapters/aero.py --keep-raw  # The installed representative selection
.venv/bin/python adapters/aero.py --audit-release  # Headers only, all 128 PLY files
.venv/bin/python adapters/aero.py --all --missing  # All 64 patches; resumable
.venv/bin/python -m unittest tests.aero_source_test  # Round-trip checks against retained PLYs
```

No credentials or browser automation are used. Alternatively, point `--input` at an extracted `3DAeroRelief` directory whose children are `Area_1`, …, `Area_8`. Select individual pairs with `--pairs 1:1 3:6`. With `--output`, serve that directory as `/data/aero/`. Re-running without `--missing` rebuilds selected patches. Existing unrelated patches stay in the manifest. Run only one importer against an output directory at a time.

The full release contains **188,468,940 RGB vertices** and as many label vertices, per the 128 verified headers (110 binary little-endian and 18 ASCII PLYs, **21,183,211,419 bytes**). The CLI fetches one geometry/label pair at a time and deletes only files downloaded by the current run unless `--keep-raw` is passed. Use `--all --missing` **without** `--keep-raw` for a bounded full-release browser package (~410 MB of vertex data, plus previews and any raw files you chose to retain). Full ingestion needs several GB of RAM for the largest per-patch nearest-neighbor index. Browsing never triggers ingestion.

## Installed coverage

The default set covers **all eight areas but not all 64 patches**: `1:1, 2:1, 3:6, 4:3, 5:2, 6:5, 7:3, 8:1`. They are geographically stratified examples, not a random evaluation split. Their 16 original PLY files contain **8,335,141 RGB geometry vertices**, with separate label vertices; counting both would double-count the scene. Original files under `data/aero/aero-source/` are retained in their native format. `manifest.json` records per-file property order/types, size, SHA-256 and pinned remote URL. `aero-release-v9.json` records header metadata for the release; a header audit does not imply the full geometry was imported.

Each patch packages at most **320,000 real, uniformly sampled source vertices** (2,548,229 total by default). Levels at 24k, 100k and up to 320k are disjoint chunks of a seeded random order without replacement. The viewer loads the first two progressively, and the final chunk only on request. Per-point nearest XYZ in the *full* label cloud and nearest official palette RGB follow the authors’ label-transfer method; index matching is used only if every XYZ row is identical. The manifest records maximum alignment distance and how many sampled colors required palette snapping. These are source annotations, not a model’s predictions.

`recordBytes=20` (little endian): offsets 0–11 are float32 XYZ relative to the recorded origin; 12–14 are original RGB bytes; 15 is class ID; 16–18 are native unit normals quantized to signed int8; 19 is normal validity. Normals preferentially come from the RGB PLY, otherwise from the matched label vertex. `normalSource` identifies the file, `validNormalCount` records actual coverage. IDs **0/1/2/3/4** mean background / damaged building / non-damaged building / road / tree. Semantic colors are the official colors; histograms count **packaged points**, not buildings. JPEG thumbnails are projections of the real imported samples.

## Interpretation and blockers

- The paper’s approximate metric scale comes from an assumed ≈3 m one-storey house, not surveyed control. There is no verified geodetic vertical, datum, per-patch geolocation or accuracy guarantee.
- The display plane uses PCA of the sample. Its normal sign is oriented toward the longer height tail. Plan/side views, relative height coloring and Δheight use this **estimated** direction. The color ramp saturates at the sample’s 2nd and 98th percentiles. This is a point-based height view, not a bare-earth terrain model.
- Point density divides **all source geometry vertices** by the convex hull area of **all source positions** projected onto the fitted plane. It includes holes and is not the paper’s density statistic, a surface-area density or the currently drawn point count.
- Length, angle and polygon vector area are calculated between selected sampled vertices. The polygon needs an ordered, approximately planar non-self-intersecting boundary. Box selection counts loaded, class-filtered and clipped vertices through the viewing depth, not inferred instances.
- No pre-event cloud, release images, solved camera poses, trajectories, ground-control points or building instance IDs are exposed in the release listing. The published COLMAP configurations are **settings**, not solved cameras. Linked views compare texture and labels of the same reconstruction. No destroyed-building fraction, camera altitude range or 6-DoF ground truth is inferred.

### Source recheck (25 Nov 2026)

The [final article](https://www.nature.com/articles/s41597-026-07341-w) credits
CRASAR footage collected for the Florida State Emergency Response Team during
Hurricane Ian. [Figure 3](https://www.nature.com/articles/s41597-026-07341-w/figures/3)
shows extracted-frame examples, but supplies neither a flight sequence nor
patch-to-frame identifiers. The [incident report](https://arxiv.org/abs/2308.14577)
is event-level evidence, not a patch footprint.

The author [repository](https://github.com/BinaLab/3DAeroRelief/tree/39c6709daa2e72a03b0a2221bc169131bc5213c7)
still points to the author's public Dropbox folder. Listing the eight area
directories (including offscreen file rows) returned 14, 16, 26, 8, 8, 24, 20
and 12 `.ply` files respectively: **128 PLY files only**. No file payloads were
downloaded to inspect these names. The DOI-linked Kaggle inventory lists exactly
133 v9 members (128 PLY, 3 INI, 1 Python, 1 class list; CC0). Repository
`images/1.png` is README artwork, not an original capture. The three INIs
select `RADIAL` and optimization limits, with no numerical solved camera.
The viewer's expandable evidence control links each observed setting to its
source. No patch CRS/footprint, dated map or matched raw capture was verified;
historical Florida imagery is **not** displayed as corresponding. See the
readiness panel for an unsent author request covering imagery, calibrated
cameras, splice/scale transforms, checkpoints and reuse permission.

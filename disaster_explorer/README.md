# Dataset Explorer

Open **Projects → Dataset Explorer** in Project Hub, or run
`python3 serve.py` and visit <http://127.0.0.1:8796/>. The viewer needs no
external map service, model weights or GPU inference. Opening a scene never
starts a dataset download.

Browsing is restricted to **Train and Validation** in the frozen xBD event-v1,
CRASAR multisensor-v1 and Aero area-v1 protocols. `/api/browse/{dataset}`
joins the installed manifest to its protocol before exposing any scene or asset.
Test, native holdouts and unknown membership are excluded even by direct local
HTTP asset URL. The research audit still lists split assignments for reproducibility;
an operator with filesystem access retains the original data. This is a browsing
policy, not filesystem access control and not a way to undo prior exposure.

### DisasterMovingDrone investigation

The new development collections use the same Hub entry, viewer lifecycle and
split gate as the original three. Each collection's collapsible **Localization
Readiness** assessment records evidence for sequences, calibration, poses,
metric geometry, independent truth, pre/post maps, annotations, geographic
accuracy and compatibility. A source that cannot be obtained is not counted
as an import. For request-only products the interface gives the missing assets
and the available request route; no request is sent on the user's behalf.

Keep these three kinds of evidence separate:

| Evidence | Valid use | Does not establish |
| --- | --- | --- |
| Two dated, map-projected observations over a verified common grid | Inspect the same map location across time; export epochs for appearance/landmark experiments | An unchanged object, surveyed tie point, or query camera pose |
| Camera exposures and timestamps, sometimes with GPS/attitude metadata | Inspect a trajectory or order a flight segment when the metadata permits | A calibrated camera-to-world transform with independent accuracy |
| A photogrammetric cloud, DSM, or solved camera network | Inspect local geometry, or test consistency against the reconstruction | Independent pose truth for the camera images used to construct it |

For a new development-only source, install its data under
`data/<dataset>/<scene>/`, record ownership and provenance, and freeze the
parent/event assignment in `static/splits/<dataset>-dev-v1.json`. Use WGS84
`scene.bounds` exclusively for geographic discovery. Bounding rectangles
identify *candidate* intersections, not valid shared pixels or frame matches.
Unlocated point clouds must remain unlocated. The [split audit](static/splits/index.html)
describes the consequences for pooled experiments.

The historical-map bridge can be rebuilt independently of the main gallery:

```bash
.venv/bin/python scripts/build_temporal_disaster.py zackenberg
.venv/bin/python scripts/build_temporal_disaster.py noaa
.venv/bin/python scripts/build_temporal_disaster.py crasar
.venv/bin/python scripts/build_temporal_disaster.py michael
```

**Hurricane Michael:** [the urban triplet](http://localhost:8796/#explorer/rescuenet/michael-train)
uses a different map window from the standalone Mexico Beach coastal comparison.
Eight native training exposures and masks are linked by EXIF camera centers to
USDA NAIP and NOAA Flight A pixels. Neither camera positions nor model predictions
are surveyed image-to-map correspondences. Recover the inputs in this order:

```bash
.venv/bin/python catalog.py ingest rescuenet
.venv/bin/python adapters/rescue_ground.py
.venv/bin/python adapters/link_rescue_triplet.py
.venv/bin/python scripts/build_temporal_disaster.py rescuenet
.venv/bin/python catalog.py ingest michael
```

For the fixed urban PointMatch pilot, use the instructions in
[the model export contract](adapters/movingdrone-export.md), selecting
`rescuenet-epochs`, `michael-train`, `--query rescuenet 0` and
`--maps naip-2017 noaa-2018` in a fresh output directory. The shipped
scene's `pointmatch/` holds the frozen inputs and real model outputs.
`scripts/rescue_agreement.py` joins them to original mask pixels;
`pointmatch-10780/` repeats this procedure with query index 2 and
`--pilot pointmatch-10780`. Frame 10780 was chosen because its fixed grid
contains both damaged and undamaged building labels, not using its predictions.
`adapters/rescue_sfm.py` (OpenCV, NumPy) independently explores sparse
**relative** geometry. Re-run `adapters/link_rescue_triplet.py` after
rebuilding optional outputs to refresh their links.

**A-7 highway landslide:** [the road-site viewer](http://localhost:8796/#explorer/a7/a7-landslide)
defaults to the March 11 native UAV orthophoto (after instability began but
before the main collapse), March 12 flight video, and March 12 post-collapse
orthophoto. For a baseline before instability began, select the external IGN
orthophoto verified by July 2019 flight records. Use `.venv/bin/python adapters/a7_reference.py` then
`.venv/bin/python catalog.py ingest a7` for the map/terrain/point samples
and video excerpts. Only the 2019 orthophoto is external to the Zenodo release.
`.venv/bin/python adapters/a7_originals.py` installs the six full released
MP4s and their decoded frame presentation timestamps (1.403 GB total).
`.venv/bin/python scripts/build_temporal_disaster.py a7` publishes the seven
ortho dates to Temporal Lab.

These commands publish only prepared, common-grid maps to the Temporal Lab.
For a perspective-query export see [the MovingDrone compatibility contract](adapters/movingdrone-export.md).
For the Hurricane Irma approval route and DisasterView footage rights see
[the source inventory](adapters/irma-disasterview.md). A missing pose, camera
transform or benchmark accuracy field is deliberately not filled with a GPS
position, EXIF heading, trajectory interpolation or nominal zero.

## Populate the explorer

From this directory, use Python 3.12 and `curl`. The example commands work
independently; rerunning an importer rebuilds that dataset's catalog.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python catalog.py ingest xbd sample
.venv/bin/python catalog.py ingest crasar --download
.venv/bin/python catalog.py ingest aero --keep-raw
python3 catalog.py inventory
```

On systems without `ensurepip`, create the environment with
`python3 -m venv --without-pip .venv` and use an existing pip's
`--python .venv/bin/python install -r requirements.txt` option.

Originals and browser assets are local, not vendored in Git. Dataset terms
apply separately from the Hub's code license. For provenance, follow each
scene's source identifiers and the references in the release matrix.

| Dataset | Beyond the quick start |
| --- | --- |
| xBD | `catalog.py ingest xbd ingest /path/to/split` indexes an authorized, extracted split with `images/` and `labels/`. `catalog.py ingest xbd validate` checks original-file checksums and rederives scene statistics. |
| CRASAR-U-DROIDs | `catalog.py ingest crasar --download --scene BASENAME` selects zones; `--full` selects the release. Plan storage before mirroring (approximately 219 GB of upstream assets, plus derived tiles). Use `--max-edge 0` for native-resolution pyramids. |
| 3DAeroRelief | `catalog.py ingest aero --all --missing` resumes processing all 64 pairs. `--input PATH` reads an existing extracted release; `--keep-raw` retains downloaded source PLYs. Display samples are bounded, not a claim to display every source vertex. |

The adapters write the same offline catalog format:
`data/{xbd,crasar,aero}/manifest.json` contains dataset identity, provenance,
and scene records with stable IDs and thumbnail URLs. The browser receives only
the filtered `/api/browse/{dataset}` projection of that file. The shell mounts the
selected dataset module only on inspection. Per-scene records carry native
metadata, modality availability, and links to heavier assets. `serve.py`
streams static resources with byte-range support.

For live acceptance checks, leave both Hub and the explorer running with the
populated subset. With Playwright, Pillow and Chrome installed, run
`python3 -m unittest discover -s tests -v`. To independently check native
geographic samples against displayed tiles, run
`.venv/bin/python catalog.py ingest crasar --validate --verify-sources` with
the source cache present.

## Reference datasets

The gallery also lists Leaving the City (ECCV 2026), MTGL40-5 and SpaceNet 7 as
reference entries. They have no adapter or browsable scenes yet; their text lives in
`static/evidence.json` under `reference`, and their split policies are under
`static/splits/` (`leaving-the-city.txt`, `mtgl40-5.txt`, `spacenet7.txt`,
`sn7-aoi-v1.json`). The Leaving the City split could not be verified from open sources.

## Interpretation

**Every new dataset must have a [split protocol and leakage audit](static/splits/index.html)**
before its results are described as a benchmark. Add a dataset-specific record alongside
the existing audits and link it from that page. Preserve source split labels in the
adapter; store proposed protocols separately, never as if they were native metadata.

For a frozen protocol, archive one JSON membership row per independent sample with
`split` (`train`, `val`, `test`), `unit`, and known `parent`, `digest`, `place`,
`building`, `acquisition`, `date`, `event`, `hazard`, `region`, `modality` and
`platform` IDs. Use a string or a list of canonical IDs, null for unknown. Map
native roles explicitly, normalize aliases across datasets and save the mapping.
Run `python3 split_audit.py membership.json --require unit parent place` (add
`event` for new-event evaluation). Archive its JSON report and membership SHA-256.
It reports all three pairwise comparisons and fails on shared or missing required
identities. This checks **exact IDs only**; spatial intersections, near-duplicates,
reference-map vintage, incomplete ID lists and pretraining exposure need separate evidence.

Use the **Localization Relevance** matrix to distinguish release capabilities
from the files installed on this machine. A post-event building assessment,
RGB difference, or alignment correction is not a measured localization error.
Neither an orthomosaic transform nor a freely chosen point-cloud viewpoint is
a camera pose. Independent georeferenced query images, calibration and pose
references are required to evaluate six-degree-of-freedom accuracy.

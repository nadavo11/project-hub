# CRASAR-U-DROIDs

The offline browser uses **six development survey areas**, not a downscaled copy of
the complete release. The source is the [authors’ Hugging Face
release](https://huggingface.co/datasets/CRASAR/CRASAR-U-DROIDs/tree/5b7d32ca39ec441edcf79390c04ff61a34763417)
at `5b7d32ca39ec441edcf79390c04ff61a34763417` (CC BY 4.0). The [2024
paper](https://arxiv.org/abs/2407.17673) describes the original 52 UAS
orthomosaics, **not** 265 drone flights. The expanded tree has 52 UAS,
53 crewed and 160 satellite mosaics, plus 29 DSMs. Its 936 files occupy
218,786,995,628 bytes. Every imagery product has separate building damage and
adjustment JSONs; each UAS product additionally has two road annotation files.
`statistics.csv` has four crewed entries absent from the tree; the adapter
joins only actual files and does not publish their aggregate label counts.

See the [full-release split audit](../static/splits/crasar.txt) for native
train/validation/test counts, the original paper’s different protocol, and
cross-folder building-footprint, source-acquisition and geographic comparisons.
Reproduce it with `.venv/bin/python adapters/crasar_split_audit.py --verify-tree`
from `disaster_explorer/`; this checks annotations and raster headers, not image pixels.

| Installed survey | Split | Drone / crewed / satellite | DSM | Drone building views | Building / road adjustments |
|---|---|---:|:---:|---:|---:|
| Harlem Heights, Hurricane Ian | valid | 1 / 1 / 5 | yes | 986 | 240 / 266 |
| Westpark, Hurricane Harvey | train | 1 / 1 / 2 | yes | 4 | 7 / 7 |
| Sanibel Causeway North, Hurricane Ian | train | 1 / 1 / 6 | no | 11 | 9 / 16 |
| Kelly Road, Hurricane Ian | train | 1 / 2 / 5 | yes | 173 | 82 / 82 |
| Palm Acers (survey 3), Hurricane Ian | train | 1 / 1 / 6 | no | 55 | 39 / 44 |
| McGregor / College Parkway South (survey 3), Hurricane Ian | train | 1 / 1 / 6 | yes | 223 | 49 / 49 |

Across the 43 browse-eligible captures: 10,377 labeled building **views**, 1,241 building
adjustments, 2,313 road features and 464 road adjustments. This is not 10,377
distinct physical buildings. Gallery building/destroyed statistics use the
drone capture only, including unclassified or obscured views in the denominator.
The prior installation's native-test Mussett Bayou assets are unchanged and
not served. No native-test files were added.

## Ingest or validate

Use Python 3.11+ with the project requirements and `curl`, from
`disaster_explorer/`. Opening the web UI does not fetch anything upstream.

```sh
.venv/bin/python adapters/crasar.py --inventory-only --refresh-inventory
.venv/bin/python adapters/crasar.py --download
.venv/bin/python adapters/crasar.py --validate --verify-sources
# Custom subset; repeat --scene for additional zones
.venv/bin/python adapters/crasar.py --scene 1001-Harlem-Heights --download
# Reproduce the three additional development families (3,325,927,192 bytes of sources):
.venv/bin/python adapters/crasar.py --extend --download \
  --scene 1002-Kelly-Road --scene 1002-Palm-Acers.3 --scene 1001-McGregor-College-Pkwy-South.3
.venv/bin/python adapters/crasar_epochs.py
# After the paired FDOT/NOAA development crops have been installed:
.venv/bin/python adapters/crasar_references.py
# Full release using an extracted directory that preserves the upstream tree:
.venv/bin/python adapters/crasar.py --full --local-root /path/to/CRASAR-U-DROIDs
```

`--download` fetches missing source files to `.crasar-cache/` or the specified
local root. File length and the pinned Git blob or LFS SHA-256 are checked.
`--full --download` needs space for approximately 219 GB of originals plus
derivatives; it is deliberately **not** the default. `--extend` retains existing
surveys, requires explicit frozen train/validation selections and refreshes
the development WGS84 envelopes. Without it, a successful run replaces the
manifest with the selected areas. After rebuilding, rerun the epoch and Florida
reference scripts to republish those optional assets. `--max-edge 8192` is the
default per projected pyramid; `--max-edge 0` requests native-density tiles
at higher compute/storage cost. `--validate` alone checks browser assets and
requires no original rasters. `--verify-sources` adds native-image probes.

## Geospatial interpretation

* Each capture is independently reprojected from its GeoTIFF affine/CRS into
  the survey’s local metric UTM map. Full extents are preserved; rasters are
  not stretched into another sensor’s bounding box. Color follows the tagged
  bands; single-band imagery stays grayscale. Masks are retained as alpha.
  Browser tiles are 512 px, with a 96-image cache and no external basemap.
* Same survey names identify *candidates*, not corresponding pixels.
  Pair metadata estimates joint coverage on a uniform grid over the union of
  the actual map extents using overview alpha; unflagged black pixels are not
  artificially masked. Agreement counts require unique, exact `building_id`
  matches, never nearest neighbors. `view_id` identifies a specific observation.
  Sensor, timestamp and class observability can all change together.
* Published polygons use supplied native pixel coordinates. Reprojecting
  76,351 paired lon/lat vertices across the complete installed catalog into the source pixel grids gives a maximum
  discrepancy of **1.4129 px** (integer polygon coordinates). This is internal
  consistency, not independent geodetic accuracy. Native RGB checks project
  3,375 valid sampled pixels into exported highest-zoom tiles: the worst
  per-capture median absolute RGB difference is **6.84/255 or less** with
  bilinear resampling and lossy WebP encoding.
* Arrows are the actual unadjusted→adjusted translation endpoints. The optional
  shifted Microsoft outline is **derived** using the nearest vector start to
  the ring’s mean vertex; the dashed comparison is the published footprint.
  Custom polygons remain unshifted. No inferred sensor tie points or visual
  registration estimates are added. Road line and polygon labels stay in
  their original native-pixel geometry.
* Where a DSM exists, `surface.json` is a nodata-aware average on a grid of
  at most 144 cells per side, sampled at projected cell centers. The shaded
  map, 3D surface and points use these measured samples. The mesh omits
  triangles touching missing cells. A DSM includes roofs and vegetation;
  it is not bare earth or a native photogrammetric point cloud. The installed
  DSMs do not declare vertical units/datum in the raster band metadata;
  the viewer reports numeric source values and explicitly normalizes relief.
* There are no raw query frames, camera intrinsics, flight sequence, verified
  camera poses, independent registration checkpoints or flown trajectories in
  these downloaded assets. Cross-view label disagreement is not proof of
  physical change or localization error.

## Dated maps and geographic discovery

`scene.bounds` is the WGS84 envelope of the native UAS raster, transformed from
its own affine dimensions and CRS with densified edges; not a footprint of valid
pixels. `layerBounds.preMap` uses the actual PRE raster with greatest measured
joint support against the UAS (ties break by later layer index), not a rectangle
spanning all dates. `geometry` uses the actual DSM geotags. All five Ian sites
have three source-labeled PRE satellite captures with nonzero shared mask support.
The **Dated reference** shortcut puts the earlier map on the left, drone map on
the right and fits their intersection. For the three additions, sampled
pre/drone common support is about 0.485, 0.579 and 0.695 km² respectively.

**Map time series** uses a different, explicitly common pixel grid. All native
map rasters for that survey are resampled bilinearly to north-up 1 m UTM pixels.
The centered square is selected from cells having alpha 255 in *every* warped
source mask; unflagged artifacts can remain. Epoch order comes from `statistics.csv`;
multiple observations can share a calendar date. The RGB PNG, source URL, actual
projected bounds and resolution are recorded in `scene.temporalGrid`. These are
map observations, not extracted video frames or independent truth.

Links to FDOT/NOAA are calculated separately by warping the original UAS
validity mask onto the actual Florida crop grid. Only positive jointly supported
cell counts with verified browse-eligible Florida parents are linked. At 0.25 m
per pixel, Harlem Heights' NOAA crop has 4,190,908/4,194,304 supported cells;
the 2017 crop has one fewer. At Sanibel Causeway North, all four observations
have 848,193/1,048,576 supported cells. The historical collection credits the
1968 scanned-film mosaics to FDEP/Lee County; those are not raw FDOT photographs.

The [paper](https://arxiv.org/html/2407.17673v1) explicitly directs researchers
to **contact the authors** for raw orthomosaic inputs. The public HF tree is
map products and labels. The Hurricane Irma access portal is a different event;
it does not grant Hurricane Ian footage or solved camera models. A request
draft, not a claim of access, is in the CRASAR readiness panel.

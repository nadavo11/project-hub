# Using disaster imagery with the MovingDrone tools

**Export target: PointMatch's standalone inference stages, not its MovingDrone catalog or a pose benchmark.** No fake sequence, flight video, camera matrix, depth, correspondences, scores or held-out split is generated. The files live outside the published benchmarks.

## Delivered Zackenberg cross-view pilot

Open [the measured landmark overlay](http://127.0.0.1:8796/data/zackenberg/river-2017/model-pilot/diagnostic-grid-06.jpg) or [the frozen cohort](http://127.0.0.1:8796/data/zackenberg/river-2017/model-pilot/cohort.json). Alongside them are `contact.jpg`, `images/`, `matching.json`, `native/`, `features.json` and `features/`. This is a **train/development example**, not a held-out test. Reproduce in a fresh local directory from `project-hub/disaster_explorer`:

```bash
OUT="$PWD/data/exports/my-zackenberg-pilot"
.venv/bin/python adapters/movingdrone_export.py \
  --collection zackenberg-epochs --scene river-2017 --query zackenberg 4 \
  --maps 2017-08-05 2017-08-08 --map-window 8 120 512 380 --out "$OUT"
(
  cd ../../pointmatch-atlas
  export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
  .venv/bin/python -m temporal_survival.matching --public "$OUT"
  ../pointing-atlas/.venv/bin/python -m temporal_survival.features --public "$OUT"
)
.venv/bin/python scripts/render_model_pilot.py "$OUT" --landmark grid-06
```

The frozen raw query is the August 6 DJI FC6310 photo `104MEDIA/DJI_0062.JPG` (5472×3648 → 1024×683). The August 5 and 8 orthomosaics **exclude the query survey date**. About 24% of each 768×384 prepared ortho has transparent nodata. Before inference we selected the same all-opaque pixel window `[8,120,512,380)` in both maps: 504×260 pixels at 0.25 m, EPSG:32627 bounds `[512842,8265073,512968,8265138]`. The recorded camera geotag falls inside; the photos' ground footprints and calibrated poses have not been established. Selecting the all-valid window does not register images to each other.

Both real consumers completed offline: two `512×512` RoMaV2 fields queried at 16 anchor locations (1,024 native samples per map), and 32 DINOv2 `37×37` retrieval maps. Including SIFT and the four GAGeo descriptor layers, the two indexes contain 64 and 160 rows respectively. All input/native-output hashes and all 160 descriptor map shapes were checked; both indexes bind to cohort SHA-256 `cdd9703afb34525789945d267cf288d581864b18f57d65631735e48262896228`. On `grid-06` the cyan and orange marks are the model predictions, **not** independently labeled endpoints. No accuracy metric was computed.

## Map-only control: SpaceNet 7

From `project-hub/disaster_explorer`, choose a **new** destination:

```bash
.venv/bin/python adapters/movingdrone_export.py \
  --collection spacenet7 --scene sn7-l15-0506e-1204n-2027-3374-13 \
  --maps 2018-01 2019-01 --out data/exports/my-jan-pilot
.venv/bin/python -m unittest tests.test_movingdrone_export
```

`contact.jpg` is the contact sheet; `cohort.json` identifies source URLs/archive members, original and exported RGB dimensions and digests, CRS, date precision, selection, and eligibility. `images/` contains aspect-preserving previews, capped at 1024 pixels on the longest edge. The first map is the anchor unless `--query PARENT INDEX` selects a native survey photo from the same browse-eligible `rawFrames` parent. That option checks the camera geotag against the map extent, **not** its footprint, and never places a query pixel at a world location. Query key `0` identifies a non-map anchor; it is not an acquisition date. The historical `year` key is an actual integer year when unambiguous or the full ISO epoch string for distinct surveys in the same year. Standalone model stages accept those keys; annual product selectors do not.

The exporter requires 2–24 map epochs from one `georeferenced-identical` train/val scene, source digests, distinct dates and images, consistent dimensions, valid bounds and CRS. It uses `temporal.load` for visibility and `browse.catalog` for raw queries. It does not register imagery or repair native pairs. The spatial grid is north-up per declared bounds. Integer image coordinates are pixel **centers**; the map affine acts on **corners**, so add 0.5 to both indices before applying it. Source-center → preview-center under independent horizontal/vertical scales is `(x+.5)*sx-.5, (y+.5)*sy-.5`.

The exact inference commands, run from the sibling `pointmatch-atlas/` repository:

```bash
OUT=../project-hub/disaster_explorer/data/exports/my-jan-pilot
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
.venv/bin/python -m temporal_survival.matching --public "$OUT"
../pointing-atlas/.venv/bin/python -m temporal_survival.features --public "$OUT"
```

Installed evidence: `data/exports/spacenet7-jan-2018-2019/` (inputs only) and `data/exports/spacenet7-jan-2018-2019-smoke/` (same cohort plus actual inference). The smoke cohort SHA-256 was `ae77e55e4717e702111370204eb4e7ddb829b207332a6c3d211a8e7aa68fdf08`. Both consumer indexes name that hash. `matching.json` contains 32 landmark records (RoMaV2 + SIFT, one target); `features.json` contains 80 (DINOv2 + four GAGeo layers). All 80 raw heatmaps are `37×37`. Counts prove the interfaces ran, not successful localization. See cohort for SpaceNet/Planet attribution and CC BY-SA 4.0.

## Contracts that must not be confused

| Actual consumer | Needs / returns | Why this matters |
|---|---|---|
| Disaster Explorer `temporal.py`, `TEMPORAL.md` | `data/temporal/<id>/manifest.json`, `temporal-collection/v1`, `scenes/<scene-id>/…`, explicit dates, split, grid and per-frame hash. | An orthophoto epoch is not a perspective frame; a nominal common grid is not training truth. |
| `pointmatch-atlas/temporal_survival/movingdrone_catalog.py`, `movingdrone_run.py` | Looks for official `meta.json` with `num_frames`, named `dops` with `file: dop/<product>.{jpg,png}`, integer `year`, and indexed `images/000000.jpg` etc. A run requires one frame plus 2–24 distinct and unambiguous map years. Its `freeze` labels native frames as mesh-rendered. | Do **not** install captured Greenland/US imagery there or recode survey days as years. `orthophoto_run.registration` checks imported checksums, UTM zone 33 and EPSG:25833; `agreement_trajectory` also assumes that CRS and year protocol. Those paths are not portable adapters. |
| `pointmatch-atlas/temporal_survival/matching.py`, `atlas/models/campaign.py` | Hash-checked PIL RGB pair plus frozen `{id,xy}` queries. `CampaignMatcher("roma-v2", setting="fast")` via its configuration dictionary. Native A→B normalized warp `[Hf,Wf,2]`, overlap `[Hf,Wf,1]`, precision `[Hf,Wf,2,2]`; pixel sampling uses `align_corners=False`. | We observed a `512×512` field on the pilot. Native sampling and bilinear forced landmarks are different measurements. Neither overlap nor precision is calibrated accuracy. |
| `temporal_survival/features.py` → `pointing_atlas/world3d/features.py` | RGB uint8 `[B,518,518,3]` (OpenCV bilinear resize of the whole view); model normalizes, removes nonspatial tokens. Official DINOv2 ViT-L/14 reg4 `x_norm_patchtokens` float32 `[B,1369,1024]` → `37×37` cells. | Query cell `floor((xy+.5)*518/[W,H]/14)`. Cosine / top-k / margin are retrieval diagnostics. Non-square views stretch; PCA colors are not a comparison across models. |

### Posed MovingDrone is a different loader

Inspected installed upstream `dataset/MovingDrone.py` and `utils/pose.py` under `localization-models/data/workbench/runtimes/orthotrack/sources/orthotrack`, plus workbench `drone_loc/{orthotrack_data,schema}.py`.

* Native disk layout: `splits.json` → `scenes/<sequence>/{meta.json,intrinsics.json,poses.csv,video.mp4,dop/…,dsm.npz}`. Upstream can also read `rendering/frame_NNNN.jpg`; the workbench indexer **requires** decodable video with positive FPS, exact count/dimensions, published split membership and poses for all frame indices. `meta.json` carries frame count, 3-vector `utm_offset`, DOP `year,file,bounds=[west,south,east,north],gsd`, and spatial-reference metadata. DSM archive: `height[rows,cols]`, `bounds[4]`, scalar `gsd`, metric heights with a documented datum. Modes requiring measured depth need `depth/depth_NNNN.png` + its JSON range metadata; rendered ray distance is converted to optical-Z. DEM is not image depth. LoD/LiDAR/normals are optional by mode.
* Camera: `width,height,fx,fy,cx,cy` in source pixels, optical distortion or known rectification. `poses.csv` columns consumed: `frame_id,x,y,z,qw,qx,qy,qz`. The vector is the camera **center** in native local grid meters, quaternion unit scalar-first **camera-to-world** (optical X right, Y down, Z forward). World-to-camera `[Rᵀ | −RᵀC]`, **not** `[R|C]`. Native UTM-local and true ENU are not interchangeable: workbench rotates using grid convergence, preserves native vertical datum, stores ENU center and c2w wxyz in `ground_truth/poses.parquet`, calibration and relative `timestamp_ns=round(index/fps*1e9)` in `frames.parquet`, source and transforms in `orthotrack/`, and `manifest.yaml`. This constant-FPS convention does not apply to timed still photographs.
* Upstream unaugmented sample (`H,W` default `512,512`): `query[3,H,W]`, shared `dop[3,H,W]` RGB; `intrinsics_raw[3,3]`, scaled `intrinsics[3,3]`, `extrinsics_raw[3,4]` w2c. `depth[1,H,W]` is optical-Z, `point_map[3,H,W]` is world XYZ, `dsm[3,Hd,Wd]` is world XYZ **after loading** the height raster, query/geodata validity masks `[1,H,W]`. With `return_matching`, bidirectional normalized `query_in_dop`/`dop_in_query` are `[2,H,W]` with separate masks. `L>1` prefixes frame-specific tensors with sequence length; DOP, DSM and K remain shared. Absent depth can produce zeros in the upstream implementation: shape compatibility is not validity.

### Evidence gates

1. **Appearance / temporal consistency:** the same preselected grid or frozen camera image may be probed against multiple dated maps. Report sampling interval, masks/coverage, dates, image identity, and denominator. Georegistration, unknown local orthorectification error, real scene change and sensor differences can all cause displacement. A same-survey orthomosaic can even contain the query photo. Do not treat model agreement as an independent label.
2. **3-D / pose inputs:** timestamp-linked calibrated camera, verified c2w axes and metric scale, map CRS and full affine, terrain plus vertical datum/nodata, domain-valid visibility. EXIF focal length in mm, GPS altitude and DJI gimbal/aircraft angles do not establish that contract. Structure-from-motion poses estimated from the evaluated images are not independent truth. This adapter cannot emit a posed sequence.
3. **Accuracy evaluation:** require independent surveyed checkpoints or frame-synchronized pose truth (with reference frame, uncertainty, sensor offsets and time alignment), or independently annotated correspondence pairs with visibility, on a frozen nonleaking split. Ground-truth camera centers alone do not label image correspondences. No ATE, orientation error, point accuracy or landmark survival is exported.

# Lee County historical and Hurricane Ian aerial imagery

```bash
cd /home/nadavo/project-hub/disaster_explorer
.venv/bin/python adapters/florida.py                # both datasets
.venv/bin/python adapters/florida.py --dataset fdot # historical sources only
.venv/bin/python adapters/florida.py --dataset noaa # NOAA + historical prerequisites
.venv/bin/python catalog.py ingest fdot             # alias for --dataset fdot
.venv/bin/python catalog.py ingest noaa             # alias for --dataset noaa
```

One pipeline, separate dataset IDs and scene-owned assets. Rebuilds require the two existing, browse-eligible CRASAR UAS GeoTIFFs under `.crasar-cache/{train,valid}/imagery/UAS/` and their split/scene metadata. Only native flight/GeoTIFF sources and verified small exports are fetched; never download whole flight TARs. `florida_sources.json` pins the original members, byte ranges, sizes and SHA-256. `florida_flight_index.py` is an optional bounded header/footprint discovery tool, **not** a prerequisite. Existing layers are reused offline if verified. Local source and rendered assets together are under 400 MB.

| Scene ID (in both datasets) | CRASAR UAS parent | Grid and footprint | Joint support across all 4 map epochs and UAS | NOAA archive |
|---|---|---|---|---|
| `harlem-heights` | `1001-harlem-heights`, 2022-10-01 | 2048 × 2048 px / 512 × 512 m | 4,190,907 px / 261,931.69 m² | 20220930d; two consecutive oblique frames |
| `sanibel-causeway-north` | `1002-sanibel-causeway-north`, 2022-10-02 | 1024 × 1024 px / 256 × 256 m | 848,193 px / 53,012.06 m² | 20220929a; three consecutive oblique frames |

**Map acquisitions:** 1968 (year precision; separately attributed historical reference), 2017 (Jan 9–Mar 20), 2020 (Jan 19–May 5), and Sep 29/30 2022 (NOAA flight day). Three pre/post map pairs per place, **six** in total, sharing two post-event observations. These are two places, not six independent disaster examples. Each dataset has two train-only units, parented by the same eligible Ian UAS surveys. No new validation/test units. Five oblique JPEGs and five same-name `.geom` sidecars describe **five** captures, not ten. EXIF time and filename clocks differ; the EXIF zone is untagged. Do not infer precise synchronization or altitude above ground.

**Geography:** all display rasters use a common north-up UTM 17N / EPSG:32617 grid at **0.25 metres per output pixel**. Geographic bounds are W/S/E/N in WGS84 degrees. Grid spacing is not native GSD, registration error, or accuracy. No pixel-level correspondence asserted. Map alpha is intersected with the pinned native UAS alpha, nearest sampled to the grid. The four corners of each raw NOAA photograph come from its own OSSIM ground model, not EXIF aircraft GPS. Corners are nominal ground intersections; polygon coverage fractions are rasterized at grid pixel centers. A NOAA flight can be the same source as a CRASAR CREWED crop: the paired independent platform is **UAS**, not the repackaged NOAA raster. The installed Aero AOI labels/local model coordinates do not establish a WGS84 intersection.

**Sources, use and limitations**

- [NOAA NGS Ian response](https://storms.ngs.noaa.gov/storms/ian/index.html), [InPort 67923](https://www.fisheries.noaa.gov/inport/item/67923): CC0-1.0; not for navigation, litigation or critical applications. No basemap or commercial Hx layer was imported. Original S3 GeoTIFFs remain cached privately; local browse PNGs retain alpha and use GDAL bilinear resampling. Native 14,204 × 10,652 camera JPEGs are unmodified, including EXIF. The local preview is downsampled; its pixels are not used for metric map comparison. OSSIM camera model text contains platform WGE lat/lon/height, orientation, boresight, principal point, focal length, pixel pitch and distortion terms. Not independent trajectory truth.
- [Florida DOT Aerial Photography Archive](https://www.fdot.gov/gis/aerialmain.shtm), [archive product descriptions](https://www.fdot.gov/gis/aerialproducts.shtm), [APLUS](https://aplus.fdot.gov/): archive exists, but the APLUS UI returned HTTP 403; no bypass or historical FDOT single-frame files. Verified FDOT natural-color ortho data are published by Florida DEP in its [2017](https://www.arcgis.com/home/item.html?id=6a8d6fe45fc94a308b4ae199ee81d9d6) and [2020](https://www.arcgis.com/home/item.html?id=0b1f0a12f1ae4ec2ae5a4f0900043dfd) ImageServers. Both items credit FDOT and require understanding of GIS/spatial data; no CC license stated. Each crop has its durable exact `exportImage` URL, digest, extent, and catalog items at the center. The reported native center tile `LowPS` is ~0.0975 m for both FDOT collections. Public service exports use bilinear interpolation; they are not source photographs.
- [1968 FDEP South Florida District scanned-film mosaic](https://www.arcgis.com/home/item.html?id=6cb06ac88ad549e89061572ec7556173): separately credited to Lee County, Lucy Blair and Aaron Koelker. Informational use, accuracy not guaranteed; **not** represented as FDOT-acquired or an orthorectified native film frame. Native catalog `/download` is unsupported. No archive scan EXIF, camera pose or original film negative was obtained. [Lee County's 2021 Pictometry service](https://gisimageserver.leegov.com/imageserver/rest/services/Aerials/Aerials2021/ImageServer) explicitly prohibits redistribution; excluded.

The FDOT Temporal Lab record contains only its three historical references. The NOAA record references those exact same canonical URLs plus the NOAA map, with no duplicated pre-event bytes. Raw perspective frames are not temporal-grid epochs, a DSM, or a moving-drone benchmark.

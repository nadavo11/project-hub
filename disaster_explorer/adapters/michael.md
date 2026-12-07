# Hurricane Michael • Mexico Beach

Rebuild from the explorer directory with `.venv/bin/python adapters/michael.py`
(dependencies in `requirements.txt`; internet required for ingestion only).
Run offline checks with `.venv/bin/python -m unittest discover -s tests -p test_michael.py`.

The [NOAA storm index](https://storms.ngs.noaa.gov/storms/michael/index.html)
lists Flight A on **11 October 2018**. The [event record](https://www.fisheries.noaa.gov/inport/item/57759)
credits NOAA NGS Remote Sensing Division; the RGB mosaic has a coverage
alpha band. The importer verifies the complete source object SHA-256 before
reprojection. Do not interpret the TIFF metadata time as a camera timestamp.

The independent historical baseline is from the USDA FSA Aerial Photography
Field Office, **24 October 2017**. The USDA [FGDC tile metadata](https://naipeuwest.blob.core.windows.net/naip/v002/fl/2017/fl_fgdc_2017/29085/m_2908505_ne_16_1_20171024.txt)
distinguishes ground condition from the 2018 publication date. The
[Planetary Computer STAC item](https://planetarycomputer.microsoft.com/api/stac/v1/collections/naip/items/fl_m_2908505_ne_16_1_20171024_20180123)
indexes the RGBIR COG. The importer verifies the four-band native pixel window's
SHA-256. The fourth band is near-infrared, **not alpha**. This is not a dated
copy of NOAA's interactive map background.

The 768 m × 576 m shoreline window uses the coarser NAIP grid. GeoTIFFs and
lossless PNG previews have identical RGBA values. In `scene.json`, `grid.bounds`
are pixel edges in EPSG:26916, `boundsWgs84` is their geographic envelope, and
`groundCorners` are actual projected corners as WGS84 lon/lat in UL–UR–LR–LL
order. Native layer bounds, resolution, source/terms, distinct pixel support
rules and per-layer and joint counts are recorded. Grid spacing is not
positional accuracy: USDA reports a ±6 m to-ground specification, not a
local residual. The two images span nearly a year, not solely the hurricane.
The local subset contains no camera poses, damage labels or external UAV links.

# SpaceNet 7 (MUDS) sample importer

`python3 catalog.py ingest sn7` downloads (resumable, sha256 recorded in `data/sn7-cache/download.json`) the public
`SN7_buildings_train_sample.tar.gz` (142,357,581 bytes, sha256 `3445a135…978e0`), verifies the gzip/tar stream,
extracts images, `labels_match`, `labels_match_pix` and UDM masks into `data/sn7-cache/x/`, and writes
`data/temporal/spacenet7/` (`temporal-collection/v1`). Requires `rasterio`/`numpy` (installed with
`pip install --target data/sn7-cache/pylib rasterio numpy`; the adapter adds that path itself).

- **Use**: regional / semantic recognizability benchmark, not fine correspondence. Pixels are 4.777 m in EPSG:3857
  (about 4.13 m on the ground at lat 30.2), mean building about 12 px, dates are month precision.
- **Layout**: the sample is one AOI, `L15-0506E-1204N_2027_3374_13`, 24 frames 2018-01..2019-12, 1024x1024, one grid.
  `labels/` has untracked Ids (all 0) and empty UDM geojsons; tracking ids are in `labels_match` (EPSG:3857) and
  `labels_match_pix`; the importer projects the former with the frame geotransform and requires <0.01 px agreement.
  UDM GeoTIFFs exist only for 2018-06 and 2019-11 and equal the black pixels of `images_masked`; they are kept as
  `udm_masked_fraction`, not as an overlay. Frames use the unmasked `images/` (RGB, alpha is always 255).
- **Dates**: from `global_monthly_YYYY_MM_mosaic_*`; the GeoTIFFs carry no date tags, so no metadata check is possible.
- **changes.json**: ids added/removed between consecutive months. This is annotation change, not verified
  construction/demolition; cloud-masked months (2018-06: 488 removed, back in 2018-07) drop labels under the mask.
- **Split**: role from `static/splits/sn7-aoi-v1.json`; an AOI missing there gets `split: null` and is hidden.
- Licence CC BY-SA 4.0; cite https://spacenet.ai/sn7-challenge/ and arXiv:2102.04420.

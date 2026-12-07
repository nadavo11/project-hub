# Hurricane Irma and DisasterView development collections

From `disaster_explorer/`:

```sh
python3 adapters/irma.py                      # offline; rebuilds a zero-scene manifest
.venv/bin/python adapters/irma.py --refresh-index  # optional public table only
.venv/bin/python adapters/disasterview.py     # pinned, unauthenticated; rechecks cached bytes
```

### Irma: metadata, not imagery

[CDRP’s public overview](https://cdrp.crasar.org/dataset-overview/) explicitly omits original images/video links. The searchable projection is tracked in `static/readiness/irma-sorties.csv`. Its 150 distinct mission/sortie identifiers are not 150 separate flights with imagery: 127 records precede the “No Mission Video/Images” section, 23 occur under it. The portal’s landing-page figure of 139 **missions** is not this table’s row count. Source count cells total 4,257 pictures and 73 videos; these are reported counts, not a verified archive inventory. Eleven rows flag photogrammetry. Two continuation sorties share counts with the preceding row; do not sum merged cells twice. Public flight statistics are not per-frame telemetry. No flight sequence, GeoTIFF, acquisition footprint or training scene was installed.

The search and mission-location plot are metadata previews. The separate [Goodland map thumbnail](https://www.arcgis.com/sharing/rest/content/items/4bd83bc358e74c5aa5c53c82bb9d5cf6/info/thumbnail/ago_downloaded.png) belongs to response deputy Justin Adams’s [ArcGIS item](https://www.arcgis.com/home/item.html?id=4bd83bc358e74c5aa5c53c82bb9d5cf6). No explicit reuse grant is listed. The item data returns “Subscription is disabled”; the thumbnail is linked, not mirrored or passed off as a flight image. The [approved scientific/technology-transfer uses](https://cdrp.crasar.org/about-this-data/) do not establish a right to publish imagery. See `static/readiness/irma.json` for the named-asset access draft and FSU custodian; nothing has been submitted.

### DisasterView: native RGB and labels

The [author’s repository](https://github.com/mahergzani/disasterview) links to the [ungated public release](https://huggingface.co/datasets/uav-disaster-dataset/disasterview/tree/bffc44a4cd5496b1ea1292a55a0eadcc8b62f558). The separate `mahergzani/disasterview` gated repository was not used. The selected video, `kHiF1flRmqM`, is [NWS Louisville footage](https://www.youtube.com/watch?v=kHiF1flRmqM) embedded in the [official NWS event report](https://www.weather.gov/lmk/SevereStormsofMarch14_152024). The tornado struck on March 14, 2024; the published video upload date is March 17. A precise flight time, altitude and footprint cannot be inferred from these dates or the storm track.

`nws-milton-20240314` contains all 23 ordered 1920×1080 JPEGs and their 23 YOLO text files, 13,406,783 source bytes total. 61 automated semantic polygons appear in the sampled sequence. JPEGs and label files are unmodified; the viewer creates a separate normalized-coordinate overlay. No re-encoding, synthetic mask, inferred pose or estimated timestamp. The [release license](https://huggingface.co/datasets/uav-disaster-dataset/disasterview/blob/bffc44a4cd5496b1ea1292a55a0eadcc8b62f558/LICENSE.txt) is CC BY 4.0 subject to underlying video rights; not all third-party footage is freely redistributable. This selection attributes NWS-authored imagery under the [NWS usage terms](https://www.weather.gov/disclaimer); overlay labels are not official NWS judgments. Maintainer contact: [release discussions](https://huggingface.co/datasets/uav-disaster-dataset/disasterview/discussions).

**Do not use the auto-generated ImageFolder “train” label or Roboflow frame folders as membership.** Normalizing `.info` suffixes and comparing parent IDs across hazards, 352 of 771 common videos have differing role sets in the pinned root vs `disasterview-raw/` manifests. For example, the Elan Valley wildfire video is root train but raw test and was excluded. The importer verifies the NWS source has exactly one train entry, no validation/test entry, and identical frame filenames/ordering in both manifests before fetching originals. Native split is `train`, not `unpartitioned`; no locally invented validation set. This is a training/development inspection sequence, not an independent localization test.

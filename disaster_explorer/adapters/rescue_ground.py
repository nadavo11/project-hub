"""Rebuild the common map window and verify all eight training JPEG centers against it."""
from pathlib import Path

import numpy as np
from PIL import Image
from pyproj import Geod, Transformer
import rasterio as rio
from rasterio.enums import ColorInterp, Resampling
from rasterio.io import MemoryFile
from rasterio.transform import array_bounds, from_origin
from rasterio.vrt import WarpedVRT
from rasterio.windows import from_bounds
import json

import michael as m
from rescuenet import metadata

SCENE = m.ROOT / "data/rescuenet/michael-train"
OUT = SCENE / "maps"
BASE = "/data/rescuenet/michael-train/maps/"
IDS = ("10778", "10779", "10780", "10782", "10783", "10784", "10785", "10786")
NOAA = ("https://noaa-eri-pds.s3.amazonaws.com/2018_Hurricane_Michael/"
        "20181011a_RGB/20181011aC0852700w295830n.tif")
WIDTH, HEIGHT = 384, 320


def before(t):
    item = json.loads(m.get(m.ITEM))
    if (item["assets"]["image"]["href"] != m.NAIP or item["assets"]["metadata"]["href"] != m.FGDC
            or item["properties"]["datetime"][:10] != "2017-10-24"
            or b"Calendar_Date: 20171024" not in m.get(m.FGDC)):
        raise ValueError("NAIP acquisition metadata changed")
    with rio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"), rio.open(m.NAIP) as src:
        w = from_bounds(*array_bounds(HEIGHT, WIDTH, t), src.transform)
        if src.crs != m.CRS or src.window_transform(w) != t:
            raise ValueError("Not a native NAIP window")
        data = src.read(window=w)
        digest = m.sha(data.tobytes())
        if digest != "fe0bf8351121fff02bbf293748c54438a921d08ebac7165ce21c8646c25340cf":
            raise ValueError("NAIP source window changed")
        return data[:3], np.any(data != 0, axis=0), dict(
            id="naip-2017", role="preMap", date="2017-10-24", sensor="USDA FSA · NAIP orthophoto",
            source_url=m.NAIP, metadata_url=m.FGDC, item_url=m.ITEM,
            date_source="Tile FGDC ground condition / aerial photography date, corroborated by STAC datetime.",
            sourceGrid=m.source_grid(src), sourceResolutionAtCropM=list(src.res),
            sourceWindowRGBIRSha256=digest, sourceWindow=[w.col_off, w.row_off, w.width, w.height],
            method="Native RGB window. Mask: at least one nonzero RGBIR band; band four is infrared.",
            terms="USDA-FSA Aerial Photography Field Office; tile FGDC lists no use constraints; credit requested.")


def after(t):
    data = m.get(NOAA)
    digest = m.sha(data)
    if digest != "983cf642408167e06e2fffa33df9f8ac7dfa2747597e54716fc09b615cee58f2":
        raise ValueError("NOAA source object changed")
    with MemoryFile(data) as mem, mem.open() as src:
        if src.tags().get("TIFFTAG_DATETIME", "")[:10] != "2018:10:11" or src.colorinterp[-1] != ColorInterp.alpha:
            raise ValueError("Unexpected NOAA date or coverage mask")
        with WarpedVRT(src, src_nodata=None, src_alpha=4, crs=m.CRS, transform=t, width=WIDTH, height=HEIGHT,
                       resampling=Resampling.average) as vrt:
            rgba = vrt.read()
        lon, lat = m.TO_GEO.transform(*t * (WIDTH / 2, HEIGHT / 2))
        geod = Geod(ellps="WGS84")
        res = [geod.inv(lon, lat, lon+dx, lat+dy)[2] for dx, dy in ((src.res[0], 0), (0, src.res[1]))]
        return rgba[:3], rgba[3] == 255, dict(
            id="noaa-2018", role="postMap", date="2018-10-11", sensor="NOAA NGS · Flight A orthomosaic",
            source_url=NOAA, metadata_url=m.INPORT, item_url=m.STORM,
            date_source="NOAA Flight A storm index and GeoTIFF date tag; not a per-pixel exposure time.",
            sourceGrid=m.source_grid(src), sourceResolutionAtCropM=res, sourceFileSha256=digest,
            method="Source-alpha-aware area average to NAIP grid. Mask: warped alpha equals 255.",
            terms="NOAA NGS, CC0-1.0 (InPort 57759). Modified crop; not for litigation or critical use.")


def build():
    project = Transformer.from_crs(4326, m.CRS, always_xy=True)
    xy = {}
    for stem in IDS:
        with Image.open(SCENE / (stem + ".jpg")) as im:
            exif = metadata(im)
        xy[stem] = project.transform(exif["longitude"], exif["latitude"])
    # Preserve the original verified crop and source-window pixel checksum.
    points = [xy[stem] for stem in IDS[:6]]
    cx, cy = np.round((np.min(points, axis=0) + np.max(points, axis=0)) / 2)
    t = from_origin(cx-WIDTH//2, cy+HEIGHT//2, 1, 1)
    grid = dict(bounds=list(array_bounds(HEIGHT, WIDTH, t)), crs=m.CRS, size=[WIDTH, HEIGHT],
                transform=list(t)[:6], gsd_m=1, units="metres")
    cameras, support, layers = {}, {}, []
    for stem, point in xy.items():
        col, row = ~t * point
        if min(col, row, WIDTH-col, HEIGHT-row) < 60:
            raise ValueError("Expected at least 60 m map buffer at every camera")
        cameras[stem] = [col/WIDTH, row/HEIGHT]
        support[stem] = {}
    inputs = (before(t), after(t))
    if not all(valid.shape == (HEIGHT, WIDTH) and valid.all() for _, valid, _ in inputs):
        raise ValueError("Cannot publish opaque maps: incomplete source support")
    OUT.mkdir(parents=True, exist_ok=True)
    for rgb, valid, meta in inputs:
        tif, png = (OUT / (meta["id"] + ext) for ext in (".tif", ".png"))
        with rio.Env(GDAL_TIFF_INTERNAL_MASK=True), rio.open(
                tif, "w", driver="GTiff", width=WIDTH, height=HEIGHT, count=3, dtype="uint8",
                crs=m.CRS, transform=t, compress="deflate", photometric="RGB") as dst:
            dst.write(rgb)
            dst.write_mask(valid.astype("uint8") * 255)
        Image.fromarray(rgb.transpose(1, 2, 0)).save(png)
        with rio.open(tif) as src, Image.open(png) as preview:
            if (src.transform != t or src.crs != m.CRS or not np.array_equal(src.dataset_mask(), valid * 255)
                    or preview.mode != "RGB" or not np.array_equal(src.read().transpose(1, 2, 0), preview)):
                raise ValueError("Output map pair failed round-trip verification")
            for stem, (x, y) in xy.items():
                row, col = src.index(x, y)
                support[stem][meta["id"]] = bool(valid[row, col])
        layers.append(dict(**meta, url=BASE+png.name, geotiff=BASE+tif.name, date_precision="day",
                           effectiveGsdM=1, validPixels=int(valid.sum()), geotiffSha256=m.sha(tif.read_bytes()),
                           pngSha256=m.sha(png.read_bytes())))
    m.write_json(OUT / "index.json", dict(
        grid=grid, layers=layers, cameras=cameras, cameraSupport=support, jointValidPixels=WIDTH*HEIGHT,
        cameraConvention="Native train JPEG EXIF GPS centers only; [u,v] from upper-left map edge, "
                         "right/down positive. A center is not an image footprint or a pose."))


if __name__ == "__main__":
    build()

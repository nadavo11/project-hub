"""Rebuild the Mexico Beach comparison: .venv/bin/python adapters/michael.py"""
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image
from pyproj import Geod, Transformer
import rasterio as rio
from rasterio.enums import Resampling, ColorInterp
from rasterio.io import MemoryFile
from rasterio.transform import from_origin, array_bounds
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform_bounds
from rasterio.windows import from_bounds
import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/michael/mexico-beach"
BASE = "/data/michael/mexico-beach/"
STORM = "https://storms.ngs.noaa.gov/storms/michael/index.html"
INPORT = "https://www.fisheries.noaa.gov/inport/item/57759"
NOAA = ("https://noaa-eri-pds.s3.amazonaws.com/2018_Hurricane_Michael/"
        "20181011a_RGB/20181011aC0852530w295700n.tif")
ITEM = ("https://planetarycomputer.microsoft.com/api/stac/v1/collections/naip/items/"
        "fl_m_2908505_ne_16_1_20171024_20180123")
NAIP = ("https://naipeuwest.blob.core.windows.net/naip/v002/fl/2017/"
        "fl_100cm_2017/29085/m_2908505_ne_16_1_20171024.tif")
FGDC = NAIP.replace("100cm", "fgdc").replace(".tif", ".txt")
CRS = "EPSG:26916"
WIDTH, HEIGHT = 768, 576
TRANSFORM = from_origin(652240, 3314180, 1, 1)
BOUNDS = array_bounds(HEIGHT, WIDTH, TRANSFORM)
TO_GEO = Transformer.from_crs(CRS, 4326, always_xy=True)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n")


def get(url):
    response = requests.get(url, timeout=(15, 90))
    response.raise_for_status()
    return response.content


def source_grid(src):
    return dict(crs=src.crs.to_string(), size=[src.width, src.height], bounds=list(src.bounds),
                resolution=list(src.res), units="degrees" if src.crs.is_geographic else "metres")


def before():
    item = json.loads(get(ITEM))
    if (item["assets"]["image"]["href"] != NAIP or item["assets"]["metadata"]["href"] != FGDC
            or item["properties"]["datetime"][:10] != "2017-10-24"
            or b"Calendar_Date: 20171024" not in get(FGDC)):
        raise ValueError("Unexpected NAIP asset or acquisition metadata")
    with rio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"), rio.open(NAIP) as src:
        window = from_bounds(*BOUNDS, src.transform)
        if src.crs != CRS or src.window_transform(window) != TRANSFORM:
            raise ValueError("The target is no longer a native 1 m NAIP window")
        data = src.read(window=window)
        digest = sha(data.tobytes())
        if digest != "64b48f1c615a82e491c4de8c112e616b1a70237e9c1d5ef66d563a759b0da4d3":
            raise ValueError("NAIP native RGBIR window digest changed")
        # STAC/FGDC specify RGBIR, despite TIFF's alpha interpretation of band 4.
        valid = np.any(data != 0, axis=0)
        meta = dict(id="naip-2017", role="preMap", date="2017-10-24", date_precision="day",
                    date_source="USDA tile FGDC: ground condition / aerial photography date; confirmed by STAC.",
                    sensor="USDA FSA · NAIP orthophoto", source_url=NAIP, metadata_url=FGDC, item_url=ITEM,
                    terms="USDA-FSA Aerial Photography Field Office: FGDC specifies no use constraints; credit requested.",
                    sourceGrid=source_grid(src), sourceWindowRGBIRSha256=digest,
                    method="Native RGB window, no interpolation. In-bounds, non-fill support: at least one nonzero RGBIR band. Band 4 is near-infrared, not transparency.")
        return data[:3], valid, meta


def after():
    data = get(NOAA)
    digest = sha(data)
    if digest != "e548690ab8c82d8870ef349d3f3958dfa8d15d018954e37fce5431e5fa046960":
        raise ValueError("NOAA source tile digest changed")
    with MemoryFile(data) as mem, mem.open() as src:
        if src.tags().get("TIFFTAG_DATETIME", "")[:10] != "2018:10:11" or src.colorinterp[-1] != ColorInterp.alpha:
            raise ValueError("Unrecognized NOAA tile date or coverage mask")
        with WarpedVRT(src, src_nodata=None, src_alpha=4, crs=CRS, transform=TRANSFORM,
                       width=WIDTH, height=HEIGHT, resampling=Resampling.average) as vrt:
            rgba = vrt.read()
        lon, lat = TO_GEO.transform(*TRANSFORM * (WIDTH / 2, HEIGHT / 2))
        geod = Geod(ellps="WGS84")
        native_m = [geod.inv(lon, lat, lon+src.res[0], lat)[2], geod.inv(lon, lat, lon, lat+src.res[1])[2]]
        meta = dict(id="noaa-2018", role="postMap", date="2018-10-11", date_precision="day",
                    date_source="NOAA storm viewer Flight A and GeoTIFF date tag; not a per-pixel exposure time.",
                    sensor="NOAA NGS · Flight A orthomosaic", source_url=NOAA, metadata_url=INPORT, item_url=STORM,
                    terms="NOAA NGS, CC0-1.0 (InPort 57759). Modified crop; not for litigation or critical use.",
                    sourceGrid=source_grid(src), sourceResolutionAtCropM=native_m, sourceFileSha256=digest,
                    method="NOAA source alpha; area-average reprojected to the native USDA 1 m grid. Valid where output alpha is fully opaque.")
        return rgba[:3], rgba[3] == 255, meta


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    bounds_geo = list(transform_bounds(CRS, "EPSG:4326", *BOUNDS))
    corners = [TO_GEO.transform(*TRANSFORM * xy) for xy in ((0, 0), (WIDTH, 0), (WIDTH, HEIGHT), (0, HEIGHT))]
    grid = dict(crs=CRS, bounds=list(BOUNDS), boundsWgs84=bounds_geo, size=[WIDTH, HEIGHT], gsd_m=1,
                transform=list(TRANSFORM)[:6], groundCorners=corners)
    layers, joint = [], np.ones((HEIGHT, WIDTH), dtype=bool)
    for rgb, valid, meta in (before(), after()):
        if not valid.any():
            raise ValueError(f"No valid pixels: {meta['id']}")
        joint &= valid
        rgba = np.concatenate([rgb, (valid.astype("uint8") * 255)[None]])
        stem = meta["id"]
        tif, png = OUT / (stem + ".tif"), OUT / (stem + ".png")
        with rio.open(tif, "w", driver="GTiff", width=WIDTH, height=HEIGHT, count=4, dtype="uint8",
                      crs=CRS, transform=TRANSFORM, compress="deflate", photometric="RGB") as dst:
            dst.colorinterp = (ColorInterp.red, ColorInterp.green, ColorInterp.blue, ColorInterp.alpha)
            dst.write(rgba)
        im = Image.fromarray(rgba.transpose(1, 2, 0))
        im.save(png)
        if meta["role"] == "postMap":
            im.thumbnail((480, 360))
            im.save(OUT / "thumbnail.webp", quality=84)
        layers.append(dict(**meta, url=BASE+png.name, geotiff=BASE+tif.name,
                           validPixels=int(valid.sum()), rgbaSha256=sha(rgba.tobytes())))
    pixels = int(joint.sum())
    if pixels == 0:
        raise ValueError("No joint raster support")
    write_json(OUT / "scene.json", dict(grid=grid, layers=layers, jointValidPixels=pixels))
    lon, lat = TO_GEO.transform(*TRANSFORM * (WIDTH/2, HEIGHT/2))
    scene = dict(id="mexico-beach", title="Mexico Beach · coastal neighborhood", event="Hurricane Michael",
                 region="Bay County, Florida", split="unpartitioned", parent="mexico-beach", date="2018-10-11",
                 latitude=lat, longitude=lon, bounds=bounds_geo, thumbnail=BASE+"thumbnail.webp",
                 detail=BASE+"scene.json", modalities=["Historical USDA aerial ortho", "NOAA response orthomosaic"],
                 overlapLayers=["preMap", "postMap"], layerBounds={k: bounds_geo for k in ("preMap", "postMap")},
                 layerBoundsKind={k: "map-grid" for k in ("preMap", "postMap")},
                 stats=dict(mapEpochs=2, jointAreaM2=pixels), temporalGrid=dict(**grid, frames=[
                     {k: l[k] for k in ("id","date","date_precision","date_source","url","sensor","source_url")}
                     for l in layers]))
    write_json(OUT.parent / "manifest.json", dict(id="michael", title="Hurricane Michael · Mexico Beach",
               description="Two aerial maps of the same coastal neighborhood: a 2017 USDA baseline and NOAA’s October 2018 response.",
               source=STORM, credit="USDA-FSA Aerial Photography Field Office (NAIP); NOAA National Geodetic Survey.",
               license="USDA tile: no use constraints, credit requested. NOAA tile: CC0-1.0; see source use constraints.",
               scenes=[scene]))
    print(f"Mexico Beach: {pixels:,} jointly valid 1 m pixels.")


if __name__ == "__main__":
    build()

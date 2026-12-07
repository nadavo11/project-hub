"""Recover the IGN pre-failure orthophoto on the released A-7 failure-area grid."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image
from rasterio.io import MemoryFile
from rasterio.warp import transform
import requests

OUT = Path(__file__).resolve().parents[1] / "data/a7/a7-landslide/historical"
WMS = "https://www.ign.es/wms/pnoa-historico"
FOTOTECA = "https://wms-fototeca.idee.es/fototeca"
BOUNDS = [467890, 4066840, 468050, 4066940]
SIZE = [800, 500]
CRS = "EPSG:32630"


def get(url, **params):
    r = requests.get(url, params=params, timeout=45)
    r.raise_for_status()
    return r


def build():
    base = dict(SERVICE="WMS", VERSION="1.3.0")
    caps = get(WMS, **base, REQUEST="GetCapabilities")
    root = ET.fromstring(caps.content)
    layer = next(x for x in root.findall(".//{*}Layer") if x.findtext("{*}Name") == "PNOA2019")
    attribution = layer.findtext("{*}Attribution/{*}Title")
    rights = root.findtext(".//{*}Service/{*}AccessConstraints")
    if rights != "CC BY 4.0 scne.es" or attribution != "Sistema Cartográfico Nacional":
        raise ValueError("Recheck IGN attribution before redistributing imagery")

    grid = dict(**base, CRS=CRS, BBOX=",".join(map(str, BOUNDS)), WIDTH=SIZE[0], HEIGHT=SIZE[1], STYLES="")
    ortho = get(WMS, **grid, REQUEST="GetMap", LAYERS="PNOA2019", FORMAT="image/tiff")
    with MemoryFile(ortho.content) as mem, mem.open() as src:
        if (str(src.crs) != CRS or [src.width, src.height] != SIZE
                or not np.allclose(src.bounds, BOUNDS, rtol=0, atol=1e-7)
                or not np.allclose(tuple(src.transform)[:6], [.2, 0, BOUNDS[0], 0, -.2, BOUNDS[3]], rtol=0, atol=1e-7)):
            raise ValueError("WMS GeoTIFF grid mismatch")
        rgb = src.read().transpose(1, 2, 0)
        if rgb.shape != (500, 800, 3) or rgb.dtype != np.uint8 or rgb.std() < 5:
            raise ValueError("Missing orthophoto pixels")

    info = dict(**grid, REQUEST="GetFeatureInfo", FORMAT="image/png", INFO_FORMAT="text/html", FEATURE_COUNT=100)
    ortho_info = get(WMS, **info, LAYERS="PNOA2019", QUERY_LAYERS="PNOA2019", I=400, J=250)
    if not all(f">{v}</td>" in ortho_info.text for v in ("2019", "0.25")):
        raise ValueError("Unexpected local orthophoto year or resolution")
    queries = []
    for i, j in [(400, 250), (0, 0), (799, 0), (0, 499), (799, 499)]:
        frames = get(FOTOTECA, **info, LAYERS="vuelo_pnoa_2019", QUERY_LAYERS="vuelo_pnoa_2019", I=i, J=j)
        codes = re.findall(r"<td>(P-[^<]+)</td>", frames.text)
        dates = re.findall(r"<td>(\d\d/\d\d/\d{4})</td>", frames.text)
        if not codes or len(codes) != len(dates) or set(dates) != {"18/07/2019"}:
            raise ValueError("Local flight frames do not substantiate a unique acquisition day")
        queries.append(dict(pixel=[i, j], source=frames.url, frameIds=codes, dates=sorted(set(dates))))

    img = BytesIO()
    Image.fromarray(rgb).save(img, format="PNG")
    lon, lat = transform(CRS, "EPSG:4326", [467970], [4066890])
    doc = dict(image="/data/a7/a7-landslide/historical/pnoa2019.png", date="2019-07-18",
               source=ortho.url, credit=f"PNOA 2019 · {attribution} — {rights}",
               license="https://creativecommons.org/licenses/by/4.0/", bounds=BOUNDS, size=SIZE, crs=CRS,
               sourceGsdM=0.25, gridGsdM=0.20, centerLonLat=[lon[0], lat[0]],
               site="A-7 km 354.3, Granada, Andalucía, Spain", failureDate="2021-03-11",
               eventSource="https://doi.org/10.5281/zenodo.14135593",
               study="https://doi.org/10.1007/s10346-024-02449-9",
               dateBasis="IGN annual orthophoto layer reports 2019 and 0.25 m at center. "
                         "IGN Fototeca PNOA 2019 frame footprints at center and four corners all report "
                         "18 July 2019. Flight date, not mosaic publication date; no per-pixel seamline claim.",
               processing="Unmodified GetMap GeoTIFF; lossless RGB PNG rendering on identical grid. "
                          "0.20 m display sampling does not improve the original 0.25 m ortho resolution.",
               capabilities=caps.url, orthophotoPointQuery=ortho_info.url, fototecaQueries=queries,
               geotiff="/data/a7/a7-landslide/historical/pnoa2019.tif",
               sha256={k: sha256(b).hexdigest() for k, b in
                       [("pnoa2019.tif", ortho.content), ("pnoa2019.png", img.getvalue())]})
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "pnoa2019.tif").write_bytes(ortho.content)
    (OUT / "pnoa2019.png").write_bytes(img.getvalue())
    (OUT / "reference.json").write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    build()

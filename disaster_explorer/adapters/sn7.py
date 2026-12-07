"""Import the SpaceNet 7 (MUDS) train-sample tarball as the temporal collection data/temporal/spacenet7.

Usage: python3 catalog.py ingest sn7 [--cache data/sn7-cache] [--url URL]
Needs rasterio (a --target install in data/sn7-cache/pylib is picked up automatically).
"""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys
import tarfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "data/sn7-cache/pylib"))
import numpy as np  # noqa: E402
import rasterio  # noqa: E402
from PIL import Image  # noqa: E402

URL = "https://spacenet-dataset.s3.amazonaws.com/spacenet/SN7_buildings/tarballs/SN7_buildings_train_sample.tar.gz"
PAGE = "https://spacenet.ai/sn7-challenge/"
PAPER = "https://arxiv.org/abs/2102.04420"
LICENSE = "CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/)"
CREDIT = ("SpaceNet 7 Multi-Temporal Urban Development Challenge: Van Etten et al. (2021), arXiv:2102.04420; "
          "SpaceNet / Maxar / Planet Labs; https://spacenet.ai/sn7-challenge/. Licence CC BY-SA 4.0.")
SPLITS = ROOT / "static/splits/sn7-aoi-v1.json"
OUT = ROOT / "data/temporal/spacenet7"
FRAME = re.compile(r"global_monthly_(\d{4})_(\d{2})_mosaic_(.+)\.tif")
MAX_BYTES = 1 << 30
DESCRIPTION = (
    "SpaceNet 7 (MUDS) Planet monthly mosaics, one AOI per scene (about 4 km x 4 km, 1024 x 1024 px, "
    "24 monthly frames, one pixel grid per AOI). Use it as a regional / semantic recognizability benchmark, "
    "not a fine-grained correspondence benchmark: pixels are about 4.78 m in EPSG:3857 (about 4.1 m on the "
    "ground at this latitude), the mean building is roughly 190 m2 (about 12 px), and frame dates are "
    "month-precision. Footprints carry SN7 building tracking ids; added/removed lists are derived from those ids.")


def download(url, path):
    """Resume a download with HTTP Range; returns (bytes, sha256)."""
    done = path.stat().st_size if path.is_file() else 0
    request = urllib.request.Request(url, headers={"Range": f"bytes={done}-"} if done else {})
    try:
        response = urllib.request.urlopen(request)
    except urllib.error.HTTPError as error:
        if error.code != 416:
            raise
        response = None
    if response is not None:
        total = done + int(response.headers["Content-Length"]) if response.status == 206 else int(response.headers["Content-Length"])
        if total > MAX_BYTES:
            raise ValueError(f"Refusing a {total}-byte download (cap {MAX_BYTES})")
        with path.open("ab" if response.status == 206 else "wb") as out:
            while chunk := response.read(1 << 20):
                out.write(chunk)
    digest = sha256()
    with path.open("rb") as source:
        while chunk := source.read(1 << 20):
            digest.update(chunk)
    return path.stat().st_size, digest.hexdigest()


def extract(archive, directory):
    """Verify the whole tar stream, then extract only the files the importer reads."""
    wanted = re.compile(r"sample/[^/]+/(images/.+\.tif|labels_match/.+_Buildings\.geojson|"
                        r"labels_match_pix/.+_Buildings\.geojson|UDM_masks/.+\.tif)")
    with tarfile.open(archive, "r:gz") as tar:
        for member in tar:
            if member.isfile() and wanted.fullmatch(member.name):
                target = (directory / member.name).resolve()
                if not target.is_relative_to(directory.resolve()):
                    raise ValueError(f"Unsafe tar member {member.name}")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(tar.extractfile(member).read())
            elif member.isfile():
                tar.extractfile(member).read()  # gzip CRC covers the stream; reading proves integrity


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n")


def features(path):
    return json.loads(path.read_bytes())["features"]


def to_pixels(feature, transform):
    ring = feature["geometry"]["coordinates"][0]
    return [[round(c, 2) for c in (~transform) * (x, y)] for x, y in ring]


def pix_matches(feature, pix):
    return max(abs(a - b) for p, q in zip(feature, pix) for a, b in zip(p, q))


def import_aoi(aoi_dir, roles, source_url, fetched_at):
    aoi = aoi_dir.name
    unit = f"SN7_buildings/train/{aoi}"
    role = roles.get(unit)
    scene = "sn7-" + aoi.lower().replace("_", "-")
    out = OUT / "scenes" / scene
    frames, grids, previous, ids_seen, previous_ids = [], set(), None, set(), set()
    footprints, changes, gaps, deviation = {}, {}, 0, 0.0
    tifs = sorted((aoi_dir / "images").glob("*.tif"))
    for tif in tifs:
        match = FRAME.fullmatch(tif.name)
        if not match or match[3] != aoi:
            raise ValueError(f"Unexpected frame name {tif.name}")
        year, month = match[1], match[2]
        fid = f"{year}-{month}"
        with rasterio.open(tif) as src:
            grids.add((tuple(src.bounds), src.width, src.height, src.crs.to_string(), src.transform.to_gdal()))
            data, transform, crs = src.read(), src.transform, src.crs
            tags = {k: v for k, v in {**src.tags(), **src.tags(1)}.items() if "DATE" in k.upper() or "TIME" in k.upper()}
            bounds, size, res = list(src.bounds), [src.width, src.height], src.res[0]
        if data.shape[0] != 4 or data.dtype != np.uint8 or data[3].min() != 255:
            raise ValueError(f"{tif.name}: expected opaque 8-bit RGBA")
        png = out / f"{fid}.png"
        png.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(np.moveaxis(data[:3], 0, -1)).save(png, optimize=True)
        udm = aoi_dir / "UDM_masks" / f"global_monthly_{year}_{month}_mosaic_{aoi}_UDM.tif"
        fraction = None
        if udm.is_file():
            with rasterio.open(udm) as mask:
                if tuple(mask.bounds) != tuple(bounds) or [mask.width, mask.height] != size:
                    raise ValueError(f"{udm.name}: grid differs from its frame")
                fraction = round(float((mask.read(1) == 255).mean()), 4)
        name = tif.stem
        rows = features(aoi_dir / "labels_match" / f"{name}_Buildings.geojson")
        pix = {f["properties"]["Id"]: f["geometry"]["coordinates"][0]
               for f in features(aoi_dir / "labels_match_pix" / f"{name}_Buildings.geojson")}
        polygons = []
        for f in rows:
            ring = to_pixels(f, transform)
            deviation = max(deviation, pix_matches(ring, pix[f["properties"]["Id"]]))
            polygons.append({"id": f["properties"]["Id"], "polygon": ring})
        if len(pix) != len(rows):
            raise ValueError(f"{name}: labels_match and labels_match_pix disagree")
        current = {p["id"] for p in polygons}
        changes[fid] = None if previous is None else {
            "added": sorted(current - previous_ids), "removed": sorted(previous_ids - current),
            "reappeared": sorted(current & (ids_seen - previous_ids)), "udm_masked_fraction": fraction}
        gaps += len(changes[fid]["reappeared"]) if changes[fid] else 0
        footprints[fid] = polygons
        ids_seen |= current
        previous, previous_ids = fid, current
        frames.append({
            "id": fid, "date": f"{year}-{month}", "date_precision": "month",
            "date_source": "filename global_monthly_YYYY_MM_mosaic_*; GeoTIFF carries no date tags"
                           + (f" (found: {tags})" if tags else ""),
            "url": f"scenes/{scene}/{fid}.png", "sha256": sha256(png.read_bytes()).hexdigest(),
            "sensor": "Planet monthly basemap mosaic", "gsd_m": round(res, 4),
            "udm_masked_fraction": fraction, "source_url": source_url, "fetched_at": fetched_at,
            "source_member": f"sample/{aoi}/images/{tif.name}"})
    if len(grids) != 1:
        raise ValueError(f"{aoi}: frames do not share one grid: {grids}")
    if deviation > 0.01:
        raise ValueError(f"{aoi}: labels_match disagrees with labels_match_pix by {deviation} px")
    lat = math.degrees(2 * math.atan(math.exp((bounds[1] + bounds[3]) / 2 / 6378137)) - math.pi / 2)
    lon = math.degrees((bounds[0] + bounds[2]) / 2 / 6378137)
    dump(out / "footprints.json", {
        "schema": "sn7-footprints/v1", "coordinate_space": "pixel", "size": size,
        "source": "labels_match/*_Buildings.geojson (EPSG:3857) projected with the frame geotransform; "
                  "identical to labels_match_pix within 0.01 px",
        "frames": {k: {"count": len(v), "features": v} for k, v in footprints.items()}})
    dump(out / "changes.json", {
        "schema": "sn7-changes/v1", "coordinate_space": "pixel", "size": size,
        "rule": "Compare SN7 tracking ids between consecutive months. added: id present in frame k, absent in k-1 "
                "(first appearance, or reappearance listed again in 'reappeared'). removed: present in k-1, "
                "absent in k. This is a change in the annotation, not verified construction or demolition; "
                "ids that vanish and return are label gaps. Frames with udm_masked_fraction set are cloud-masked: "
                "labels under the mask are absent, so their removals are masking, not demolition. First frame is null.",
        "frames": changes})
    return {
        "id": scene, "title": f"SpaceNet 7 {aoi}", "split": role, "category": "building-tracking",
        "region": f"AOI centre lon {lon:.4f}, lat {lat:.4f} (not geocoded)",
        "cohort_selected_by": "all AOIs in the official SN7 train sample tarball; role from static/splits/sn7-aoi-v1.json"
                              + ("" if role else " (AOI absent from the frozen file: no role, hidden)"),
        "registration": "georeferenced-identical", "crs": crs.to_string(), "bounds": bounds, "size": size,
        "gsd_m": round(res, 4), "gsd_ground_m": round(res * math.cos(math.radians(lat)), 3),
        "frames": frames,
        "overlays": [
            {"id": "footprints", "kind": "polygons", "url": f"scenes/{scene}/footprints.json",
             "frame_ids": [f["id"] for f in frames], "coordinate_space": "pixel"},
            {"id": "changes", "kind": "ids", "url": f"scenes/{scene}/changes.json",
             "frame_ids": [f["id"] for f in frames[1:]], "coordinate_space": "pixel"}],
        "stats": {"buildings_per_frame": {k: len(v) for k, v in footprints.items()}, "gap_reappearances": gaps}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=ROOT / "data/sn7-cache")
    parser.add_argument("--url", default=URL)
    args = parser.parse_args(argv)
    cache = args.cache.resolve()
    cache.mkdir(parents=True, exist_ok=True)
    archive = cache / args.url.rsplit("/", 1)[1]
    size, digest = download(args.url, archive)
    extract(archive, cache / "x")
    fetched_at = datetime.fromtimestamp(archive.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")
    dump(cache / "download.json", {"url": args.url, "bytes": size, "sha256": digest, "fetched_at": fetched_at})
    roles = {r["unit"]: r["split"] for r in json.loads(SPLITS.read_bytes())}
    scenes = [import_aoi(d, roles, args.url, fetched_at) for d in sorted((cache / "x/sample").iterdir()) if d.is_dir()]
    dump(OUT / "manifest.json", {
        "schema": "temporal-collection/v1", "id": "spacenet7", "title": "SpaceNet 7 (MUDS) monthly mosaics, sample",
        "description": DESCRIPTION, "source": args.url, "reference": [PAGE, PAPER], "license": LICENSE,
        "credit": CREDIT, "availability": "installed",
        "archive": {"bytes": size, "sha256": digest},
        "split_protocol": "static/splits/sn7-aoi-v1.json (frozen AOI roles; unit SN7_buildings/train/<AOI>)",
        "scenes": scenes})
    print(json.dumps([{"scene": s["id"], "split": s["split"], "frames": len(s["frames"])} for s in scenes]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

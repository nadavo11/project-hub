"""Verify local RescueNet camera centers against both reference rasters before publishing the triplet."""

import json
from pathlib import Path
import sys

import rasterio
from rasterio.warp import transform, transform_bounds

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from browse import catalog


def build(root=ROOT):
    root = Path(root)
    ds, sid = "rescuenet", "michael-train"
    _, allowed = catalog(root, ds)
    manifest = root / "data" / ds / "manifest.json"
    doc = json.loads(manifest.read_bytes())
    scene, = (s for s in doc["scenes"] if s["id"] == sid)
    if allowed.get(sid, {}).get("nativeSplit") != "train":
        raise ValueError("No verified native training scene")
    folder = manifest.parent / sid
    prefix = f"/data/{ds}/{sid}/maps/"
    index = json.loads((folder / "maps/index.json").read_bytes())
    grid = index["grid"]
    layers = sorted(index["layers"], key=lambda v: v["date"])
    if len(layers) != 2 or not layers[0]["date"] < "2018-10-10" < layers[1]["date"]:
        raise ValueError("Expected one dated reference on each side of Hurricane Michael")
    raw = []
    for frame in scene["frames"]:
        meta, src = frame["metadata"], frame["sourceMembers"]["image"]
        raw.append(dict(id=frame["id"], member=src["member"], url=frame["image"], sha256=src["sha256"],
                        lon=meta["longitude"], lat=meta["latitude"], dateTime=meta["dateTimeOriginal"],
                        date=meta["dateTimeOriginal"][:10].replace(":", "-"), date_precision="day",
                        date_source="Original JPEG EXIF DateTimeOriginal, camera clock; not independently surveyed.",
                        sensor=meta["cameraModel"], source_url=doc["source"]))
    for layer in layers:
        for field in ("geotiff", "url"):
            if (Path(layer[field]).parent.as_posix() != prefix.rstrip("/")
                    or (root / layer[field].lstrip("/")).resolve().parent != folder / "maps"):
                raise ValueError("Expected local map within the same training scene")
        with rasterio.open(root / layer["geotiff"].lstrip("/")) as raster:
            if (raster.crs.to_string() != grid["crs"] or list(raster.bounds) != grid["bounds"]
                    or [raster.width, raster.height] != grid["size"]):
                raise ValueError("Registered map and declared grid disagree")
            for frame in raw:
                xs, ys = transform("EPSG:4326", raster.crs, [frame["lon"]], [frame["lat"]])
                x, y = ~raster.transform * (xs[0], ys[0])
                u, v = index["cameras"][frame["id"]]
                if not (0 <= x < raster.width and 0 <= y < raster.height and
                        abs(u*raster.width-x) < 1 and abs(v*raster.height-y) < 1 and
                        raster.dataset_mask(window=((int(y), int(y)+1), (int(x), int(x)+1)))[0, 0]):
                    raise ValueError(f"{frame['id']}: outside valid map data or projected marker disagrees")
    geo = list(transform_bounds(grid["crs"], "EPSG:4326", *grid["bounds"]))
    scene.update(rawFrames=raw, mapIndex=prefix+"index.json", temporalGrid={**grid, "frames": layers},
                 geoBounds=geo, overlapLayers=["preMap", "postMap", "original", "labels"])
    scene["layerBounds"].update(preMap=geo, postMap=geo, labels=scene["layerBounds"]["original"])
    scene["layerBoundsKind"].update(all="scene-extent", preMap="map-grid", postMap="map-grid")
    scene["geographicEvidence"] = ("EXIF camera positions checked against valid pixels in two common-grid maps. "
                                   "Camera positions are not image footprints or landmark correspondences.")
    for label in ("External pre-event orthophoto", "External post-event orthomosaic"):
        if label not in scene["modalities"]:
            scene["modalities"].append(label)
    for key, name in (("pointmatchCohort", "pointmatch/cohort.json"), ("sfmReport", "sfm/report.json"),
                      ("agreement", "pointmatch/agreement.json"),
                      ("damageAgreement", "pointmatch-10780/agreement.json")):
        if (folder / name).is_file():
            scene[key] = f"/data/{ds}/{sid}/{name}"
    tmp = manifest.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
    tmp.replace(manifest)
    return len(raw), grid["crs"], grid["size"]


if __name__ == "__main__":
    print(build())

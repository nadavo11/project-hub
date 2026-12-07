"""Freeze a visible temporal scene for the standalone PointMatch model consumers."""

import argparse
from datetime import date
import hashlib
import io
import json
import math
from pathlib import Path
import re
import shutil
import sys
from uuid import uuid4

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import temporal
from browse import catalog, permits


def digest(data):
    return hashlib.sha256(data).hexdigest()


def epoch(row):
    value, precision = row["date"], row["date_precision"]
    widths = {"day": 10, "month": 7, "year": 4}
    if not isinstance(value, str) or widths.get(precision) != len(value):
        raise ValueError("An observed ISO date at the declared precision is required")
    padded = value + {"day": "", "month": "-01", "year": "-01-01"}[precision]
    if date.fromisoformat(padded).isoformat() != padded or not row.get("date_source"):
        raise ValueError("Missing or invalid date provenance")
    return value


def freeze_image(stage, path, row, key, expected_size=None, window=None):
    if path.resolve() != path or not path.is_file() or not row.get("source_url"):
        raise ValueError("Missing scene-owned image or source provenance")
    data = path.read_bytes()
    if digest(data) != row["sha256"]:
        raise ValueError(f"Source checksum mismatch: {path.name}")
    with Image.open(io.BytesIO(data)) as image:
        if (image.getexif().get(274, 1) != 1 or
                (expected_size is not None and list(image.size) != expected_size)):
            raise ValueError(f"Expected an upright RGB image on the declared grid: {path.name}")
        width, height = image.size
        if window is not None:
            image = image.crop(window)
        if image.mode == "RGBA" and image.getextrema()[3] == (255, 255):
            image = image.convert("RGB")
        if image.mode != "RGB":
            raise ValueError("Expected opaque RGB data; select a wholly valid --map-window")
        cw, ch = image.size
        image.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
        # No embedded source EXIF, paths or private metadata in the preview.
        preview = Image.frombytes("RGB", image.size, image.tobytes())
    pw, ph = preview.size
    url = f"images/{key}.png"
    preview.save(stage / url)
    sx, sy = pw / cw, ph / ch
    x0, y0 = window[:2] if window else (0, 0)
    return dict(year=key, url=url, width=pw, height=ph, sha256=digest((stage / url).read_bytes()),
                source_size=[width, height],
                source_center_to_preview_center=[sx, 0, (sx-1)/2-x0*sx, 0, sy, (sy-1)/2-y0*sy],
                **({"source_window_xyxy": window} if window else {}),
                source_sha256=row["sha256"], source_asset=row["url"], source_id=row["id"],
                **{k: row[k] for k in ("date", "dateTime", "date_source", "date_precision", "sensor", "source_url",
                                       "source_member") if k in row})


def raw_query(root, scene, dataset, index):
    sid = scene["id"]
    if [dataset, sid] not in scene.get("browse_parents", []):
        raise ValueError("Query must come from the same visible parent survey")
    _, visible = catalog(root, dataset)
    parent = visible.get(sid)
    if not parent or parent["browseSplit"] != scene["split"]:
        raise ValueError("Query parent is not visible in the same split")
    frames = parent.get("rawFrames", [])
    if not 0 <= index < len(frames):
        raise ValueError("Unknown raw frame index")
    raw = frames[index]
    parts = Path(raw["url"]).parts
    if (parts[:4] != ("/", "data", dataset, sid) or ".." in parts or
            not permits(dataset, parts[3:], visible)):
        raise ValueError("Query image outside parent scene")
    lon, lat = raw.get("lon"), raw.get("lat")
    if not all(isinstance(v, (float, int)) and math.isfinite(v) for v in (lon, lat)):
        raise ValueError("Missing query geotag; map proximity not verified")
    from pyproj import Transformer
    x, y = Transformer.from_crs("EPSG:4326", scene["crs"], always_xy=True).transform(lon, lat)
    west, south, east, north = scene["bounds"]
    if not (west <= x <= east and south <= y <= north):
        raise ValueError("Query camera geotag outside map bounds; footprint not established")
    row = {**raw, "id": raw.get("id", f"rawFrames[{index}]"), "source_member": raw["member"]}
    return root.joinpath(*parts[1:]), row, dict(index=index, camera_lonlat=[lon, lat], map_crs_xy=[x, y],
                                                check="Camera geotag inside map extent; footprint is unverified.")


def export(collection, sid, frame_ids, dest, *, root=ROOT, query=None, window=None):
    root, dest = Path(root).resolve(), Path(dest).absolute()
    manifest, scenes = temporal.load(root, collection)
    scene = scenes.get(sid)
    if not scene or not re.fullmatch(r"[A-Za-z0-9_-]+", sid):
        raise ValueError("Scene is not visible")
    if scene["registration"] != "georeferenced-identical":
        raise ValueError("Not a declared common-grid map scene")
    left, bottom, right, top = scene["bounds"]
    size = scene["size"]
    if (not all(math.isfinite(v) for v in scene["bounds"]) or left >= right or bottom >= top or
            not scene["crs"] or len(size) != 2 or any(type(n) is not int or n < 1 for n in size)):
        raise ValueError("Invalid map extent, CRS or dimensions")
    by_id = {f["id"]: f for f in scene["frames"]}
    if (len(by_id) != len(scene["frames"]) or not 2 <= len(frame_ids) <= 24 or
            not set(frame_ids) <= by_id.keys()):
        raise ValueError("Select 2–24 known map epochs with unambiguous IDs")
    rows = [by_id[i] for i in frame_ids]
    keys = [epoch(r) for r in rows]
    if (any(a.startswith(b) or b.startswith(a) for i, a in enumerate(keys) for b in keys[i+1:]) or
            len({r["sha256"] for r in rows}) != len(rows)):
        raise ValueError("Overlapping map date precision or duplicate source files")
    # Existing inference stages use 'year' as the dictionary key. Do not turn
    # same-year surveys into fictitious distinct years.
    if len({k[:4] for k in keys}) == len(keys):
        keys = [int(k[:4]) for k in keys]
    folder = root / "data/temporal" / collection
    assets = []
    native_affine = [(right-left)/size[0], 0, left, 0, (bottom-top)/size[1], top]
    if window is not None:
        x0, y0, x1, y1 = window
        if (any(type(k) is not int for k in window) or not 0 <= x0 < x1 <= size[0]
                or not 0 <= y0 < y1 <= size[1]):
            raise ValueError("Invalid map pixel window")
        left, bottom, right, top = (left+x0*native_affine[0], top+y1*native_affine[4],
                                    left+x1*native_affine[0], top+y0*native_affine[4])
    for key, row in zip(keys, rows, strict=True):
        for grid_key, expected in (("bounds", scene["bounds"]), ("size", size), ("crs", scene["crs"]),
                                   ("pixel_corner_to_crs", native_affine)):
            if any(grid_key in r and r[grid_key] != expected for r in (scene, row)):
                raise ValueError(f"Contradictory common-grid {grid_key}")
        parts = Path(row["url"]).parts
        if parts[:2] != ("scenes", sid) or ".." in parts or not temporal.permits(parts, scenes):
            raise ValueError("Map asset outside scene")
        assets.append((folder / row["url"], row, key, size, window))
    if query is not None:
        path, row, query_check = raw_query(root, {**scene, "bounds": [left, bottom, right, top]}, *query)
        assets.insert(0, (path, row, 0, None))
    if dest.exists():
        raise ValueError(f"Refusing to overwrite {dest}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    stage = dest.parent / f".{dest.name}-{uuid4().hex}"
    stage.mkdir()
    try:
        (stage / "images").mkdir()
        images = [freeze_image(stage, *args) for args in assets]
        if len({r["sha256"] for r in images}) != len(images):
            raise ValueError("Distinct observations cannot reuse the same preview")
        anchor = images[0]
        w, h = anchor["width"], anchor["height"]
        grid_w, grid_h = images[-1]["width"], images[-1]["height"]
        affine = [(right-left)/grid_w, 0, left, 0, (bottom-top)/grid_h, top]
        landmarks = []
        for j in range(4):
            for i in range(4):
                x, y = (i+.5)*w/4-.5, (j+.5)*h/4-.5
                point = dict(id=f"grid-{4*j+i+1:02}", kind="grid", xy=[x, y])
                if query is None:
                    point["world_xy"] = [left+(x+.5)*affine[0], top+(y+.5)*affine[4]]
                landmarks.append(point)
        cohort = dict(schema="temporal-survival/cohort-v1", scene=sid, anchor_year=anchor["year"],
                      anchor_label=anchor["source_id"], view_geometry="cross-view" if query else "same-view",
                      images=images, landmarks=landmarks, independent_ground_truth=False,
                      selection={"source": "4x4 anchor grid cell centers, fixed before matching."},
                      provenance=dict(dataset=collection, split=scene["split"], split_protocol=manifest["split_protocol"],
                                      manifest_sha256=digest((folder / "manifest.json").read_bytes())),
                      attribution=manifest["credit"], license=manifest["license"],
                      pixel_convention="Integer xy are preview pixel centers; add 0.5 for corner affines.",
                      map_grid=dict(crs=scene["crs"], width=grid_w, height=grid_h, bounds_crs=[left, bottom, right, top],
                                    pixel_corner_to_crs=affine, registration_accuracy="not independently verified"),
                      eligibility=dict(temporal_image_diagnostics=True, absolute_pose_scoring=False,
                                       point_accuracy_scoring=False, official_movingdrone_import=False),
                      caveats=["Common map bounds are declared, not surveyed landmark correspondences.",
                               "No verified independent camera poses. No inference or scores in this export."])
        if query is None:
            cohort["grid"] = cohort["map_grid"]
        else:
            cohort["query_proximity"] = query_check
            cohort["caveats"].append("A survey photo may have contributed to that survey's map; "
                                     "a same-acquisition map is not independent validation.")
        sheet = Image.new("RGB", (240 * len(images), 196), "white")
        draw = ImageDraw.Draw(sheet)
        for i, row in enumerate(images):
            with Image.open(stage / row["url"]) as image:
                image.thumbnail((238, 166))
                sheet.paste(image, (240*i, 0))
            draw.text((240*i+4, 172), row.get("date") or "query", fill="black")
        sheet.save(stage / "contact.jpg")
        (stage / "cohort.json").write_text(json.dumps(cohort, indent=2, allow_nan=False) + "\n")
        stage.rename(dest)
        return dest
    finally:
        if stage.exists():
            shutil.rmtree(stage)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--collection", required=True)
    cli.add_argument("--scene", required=True)
    cli.add_argument("--maps", nargs="+", required=True, help="Frame IDs; first anchors a maps-only cohort")
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--query", metavar=("PARENT", "INDEX"), nargs=2,
                     help="Optional native rawFrames index from the same visible parent survey")
    cli.add_argument("--map-window", metavar=("LEFT", "TOP", "RIGHT", "BOTTOM"), nargs=4, type=int,
                     help="Same half-open source pixel window for all maps (e.g., to exclude transparent nodata)")
    args = cli.parse_args()
    try:
        query = (args.query[0], int(args.query[1])) if args.query else None
        print(export(args.collection, args.scene, args.maps, args.out, query=query, window=args.map_window))
    except (ValueError, KeyError, OSError, TypeError) as exc:
        cli.exit(1, f"Cannot freeze cohort: {exc}\n")

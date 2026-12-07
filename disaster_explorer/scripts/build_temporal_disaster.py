"""Publish verified same-grid disaster map epochs to the existing Temporal Lab format."""

import argparse
import hashlib
import json
import math
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from browse import catalog, permits


def build(dataset, root=ROOT):
    root = Path(root).resolve()
    manifest, visible = catalog(root, dataset)
    name = dataset + "-epochs"
    out = root / "data/temporal" / name
    result = []
    for sid, scene in visible.items():
        grid = scene.get("temporalGrid")
        if not grid:
            continue
        west, south, east, north = grid["bounds"]
        if not (all(math.isfinite(v) for v in grid["bounds"]) and west < east and south < north and grid["crs"]):
            raise ValueError(f"{sid}: invalid map grid")
        frames, parents = [], {(dataset, sid)}
        for frame in grid["frames"]:
            fid = frame["id"]
            if not re.fullmatch(r"[A-Za-z0-9_-]+", fid) or any(f["id"] == fid for f in frames):
                raise ValueError(f"{sid}: duplicate or unsafe frame ID")
            url = urlsplit(frame["url"])
            parts = unquote(url.path).split("/")
            if (url.netloc or url.scheme or parts[:2] != ["", "data"] or len(parts) < 5
                    or any(p in ("", ".", "..") for p in parts[2:])):
                raise ValueError(f"{sid}/{fid}: not a scene-owned local asset")
            ds, parent = parts[2:4]
            _, eligible = catalog(root, ds)
            if not permits(ds, parts[3:], eligible) or eligible[parent]["browseSplit"] != scene["browseSplit"]:
                raise ValueError(f"{sid}/{fid}: inconsistent source membership")
            parents.add((ds, parent))
            asset = root.joinpath(*parts[1:])
            if asset.resolve() != asset or not frame["source_url"] or not frame["date_source"]:
                raise ValueError(f"{sid}/{fid}: missing asset provenance")
            with Image.open(asset) as image:
                if list(image.size) != grid["size"]:
                    raise ValueError(f"{sid}/{fid}: inconsistent pixel grid")
            relative = f"scenes/{sid}/{fid}{asset.suffix}"
            dest = out / relative
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(asset, dest)
            frames.append({**frame, "url": relative, "source_asset": frame["url"],
                           "gsd_m": grid.get("gsd_m"), "sha256": hashlib.sha256(dest.read_bytes()).hexdigest()})
        frames.sort(key=lambda f: f["date"])
        if len(set(f["date"] for f in frames)) < 2:
            raise ValueError(f"{sid}: at least two distinct dated observations required")
        result.append({"id": sid, "title": scene["title"], "event": scene.get("event"),
                       "region": scene.get("region"), "split": scene["browseSplit"], "frames": frames,
                       "registration": "georeferenced-identical", "anchor_frame": frames[0]["id"],
                       "cohort_selected_by": "Browse-eligible surveys with prepared common-grid map products",
                       "browse_parents": sorted(parents), "overlays": [],
                       **{k: grid[k] for k in ("bounds", "size", "crs", "gsd_m") if k in grid}})
    if not result:
        raise ValueError(f"{dataset}: no eligible prepared epoch grids")
    doc = {"id": name, "schema": "temporal-collection/v1", "title": manifest["title"] + " · map epochs",
           "source": manifest["source"], "credit": manifest.get("credit"),
           "license": manifest.get("license"), "availability": "installed",
           "description": "Map products sampled on one geographic grid. Shared pixels are map locations, "
                          "not surveyed point matches or perspective camera poses.",
           "split_protocol": manifest["browseProtocol"], "scenes": result}
    tmp = out / "manifest.json.tmp"
    tmp.write_text(json.dumps(doc, indent=2))
    tmp.replace(out / "manifest.json")
    return [(s["id"], len(s["frames"])) for s in result]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dataset", choices=["zackenberg", "noaa", "crasar", "michael", "rescuenet", "a7"])
    print(build(p.parse_args().dataset))

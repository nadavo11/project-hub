"""Index xBD release-format PNG/JSON pairs for noncommercial local inspection."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import shutil
import zipfile

from PIL import Image

if __package__:
    from . import xbd_split_audit as archive
else:
    import xbd_split_audit as archive


OUT = Path(__file__).resolve().parents[1] / "data/xbd"
BASE = "/data/xbd/"
PUBLISHER = "https://xview2.org/dataset"
PAPER = "https://arxiv.org/abs/1911.09296"
LICENSE = "https://creativecommons.org/licenses/by-nc-sa/4.0/"
CREDIT = "xBD / xView2: Gupta et al. (2019), DIU / CMU SEI. Imagery: Maxar Open Data Program."
DEV_SOURCE = archive.ZIP.replace("/resolve/", "/blob/")
CLASSES = ("no-damage", "minor-damage", "major-damage", "destroyed", "un-classified")
# SHA-256 of the concatenated binary SHA-256 digests in files() order.
DEV = {
    "palu-tsunami_00000118": "abf5c7571b64edb68e087fa173894544619bfae43547f042c2c9283bd26309c2",
    "mexico-earthquake_00000105": "5d93311aaf1d2073ba90d9db667bd76bb63cd627395777d03019af73ef702fbc",
    "guatemala-volcano_00000008": "a2c91ec6e5d9da7f6e6689fbb0c85cb19cbd1db699469527d58d3db1c6058dca",
    "moore-tornado_00000045": "8986ef80415b8169747d480d2b2b33ef45f5c012d89359e2afa41cd97ab83146",
    "santa-rosa-wildfire_00000036": "4dd5a79368df34cd7ccf19f654a3700092132ec6c2a945da214c6aed3ddd1783",
    "nepal-flooding_00000198": "a5c8e581ba8e312bc8a11f18e11589f2ddba5c3d36ebb7c088bdd30f20ade8fe",
}
# Regions refer only to these curated chips, not every tile in the event.
SAMPLES = {
    "palu-tsunami_00000118": "Central Sulawesi, Indonesia",
    "mexico-earthquake_00000105": "Mexico City, Mexico",
    "guatemala-volcano_00000008": "Guatemala",
    "moore-tornado_00000045": "Oklahoma, United States",
    "santa-rosa-wildfire_00000036": "California, United States",
    "nepal-flooding_00000198": "South Asia",
    "santa-rosa-wildfire_00000012": "California, United States",
    "palu-tsunami_00000008": "Central Sulawesi, Indonesia",
    "hurricane-matthew_00000010": "Haiti",
    "midwest-flooding_00000008": "Arkansas, United States",
    "hurricane-michael_00000018": "Florida, United States",
    "guatemala-volcano_00000003": "Guatemala",
    "hurricane-harvey_00000011": "Texas, United States",
    "mexico-earthquake_00000005": "Mexico City, Mexico",
    "hurricane-florence_00000004": "South Carolina, United States",
    "socal-fire_00000000": "Southern California, United States",
}


def dump(path, value):
    data = json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    pending = path.with_suffix(".pending")
    pending.write_text(data + "\n")
    pending.replace(path)


def files(scene):
    return [f"{folder}/{scene}_{epoch}_disaster.{ext}"
            for epoch in ("pre", "post") for folder, ext in (("images", "png"), ("labels", "json"))]


def development_members():
    path = OUT.parents[1] / "static/splits/xbd-event-v1.json"
    rows = {r["unit"]: r for r in json.loads(path.read_bytes()) if r["unit"] in DEV}
    if set(rows) != set(DEV) or any(r["split"] not in ("train", "val") or
                                    r["native_split"] not in ("train", "tier3") for r in rows.values()):
        raise ValueError("Curated sample disagrees with frozen development membership")
    return rows


def pair_digest(blobs):
    return sha256(b"".join(sha256(blob).digest() for blob in blobs)).hexdigest()


def fetch_sample(root, members):
    missing = []
    for sid in DEV:
        paths = [root / members[sid]["native_split"] / rel for rel in files(sid)]
        if not all(p.is_file() for p in paths) or pair_digest(p.read_bytes() for p in paths) != DEV[sid]:
            missing.append(sid)
    if not missing:
        return
    directory = archive.byte_range(archive.CENTRAL, archive.SIZE)
    with zipfile.ZipFile(archive.Window(directory, archive.CENTRAL)) as z:
        entries = sorted(z.infolist(), key=lambda i: i.header_offset)
        ends = dict(zip([i.filename for i in entries], [i.header_offset for i in entries[1:]] + [archive.CENTRAL]))
        for sid in missing:
            native = members[sid]["native_split"]
            package = "tier1" if native == "train" else native
            blobs = []
            for rel in files(sid):
                info = z.getinfo(f"xbd/{package}/{rel}")
                start, end = info.header_offset, ends[info.filename]
                if not (0 < end-start <= 4_000_000 and 0 < info.file_size <= 8_000_000):
                    raise ValueError(f"Unexpected xBD member size: {info.filename}")
                z.fp = archive.Window(archive.byte_range(start, end), start)
                blobs.append(z.read(info))  # Checks local member name and ZIP CRC before SHA-256.
            if pair_digest(blobs) != DEV[sid]:
                raise ValueError(f"Pinned source digest mismatch: {sid}")
            for rel, blob in zip(files(sid), blobs):
                path = root / native / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(blob)


def rings(wkt):
    if not re.match(r"^\s*(?:MULTI)?POLYGON\s*\(", wkt, re.I):
        raise ValueError(f"Unsupported footprint type: {wkt[:30]}")
    result = []
    for ring in re.findall(r"\(([^()]+)\)", wkt):
        points = [[float(t) for t in point.split()] for point in ring.split(",")]
        if len(points) < 4 or points[0] != points[-1] or not all(
                len(p) == 2 and all(math.isfinite(v) for v in p) for p in points):
            raise ValueError("Invalid polygon ring")
        result.append(points)
    if not result:
        raise ValueError("Empty polygon")
    return result


def rasterize(rows, polygon, size=1024):
    """OR one even-odd polygon into scanline bitsets at half-integer pixel centers."""
    edges = [(a, b) for ring in polygon for a, b in zip(ring, ring[1:]) if a[1] != b[1]]
    if not edges:
        return
    ys = [p[1] for r in polygon for p in r]
    for y in range(max(0, math.ceil(min(ys)-.5)), min(size, math.ceil(max(ys)-.5))):
        cy = y + .5
        crossings = sorted(ax + (cy-ay)*(bx-ax)/(by-ay)
                           for (ax, ay), (bx, by) in edges if (ay <= cy < by or by <= cy < ay))
        for left, right in zip(crossings[::2], crossings[1::2]):
            lo, hi = max(0, math.ceil(left-.5)), min(size, math.ceil(right-.5))
            if hi > lo:
                rows[y] |= ((1 << (hi-lo)) - 1) << lo


def coverage(masks, size=1024, cell=128):
    n = size // cell
    # Each cell records exclusive stable, damaged, unclassified and cross-group conflict pixels.
    grid = [[0, 0, 0, 0] for _ in range(n*n)]
    for y, (stable, minor, major, destroyed, unknown) in enumerate(zip(*(masks[c] for c in CLASSES))):
        damaged = minor | major | destroyed
        conflict = (stable & damaged) | (stable & unknown) | (damaged & unknown)
        for k, mask in enumerate([stable & ~conflict, damaged & ~conflict, unknown & ~conflict, conflict]):
            for col in range(n):
                grid[y//cell*n + col][k] += (mask & ((1 << cell)-1)).bit_count()
                mask >>= cell
    totals = dict(zip(("noDamage","damaged","unclassified","conflict"), map(sum, zip(*grid))))
    totals["unlabeled"] = size*size-sum(totals.values())
    return {"chipPixels": size*size, "cellSize": cell, "cellsPerSide": n, "exclusivePixels": totals,
            "classUnionPixels": {c: sum(row.bit_count() for row in rows) for c, rows in masks.items()},
            "cellFields": ["noDamage","damaged","unclassified","conflict"], "cells": grid}


def scene_index(split, sid, out, source, output_assets):
    if not re.fullmatch(r"[a-z0-9-]+_\d+", sid):
        raise ValueError(f"Invalid release scene ID: {sid}")
    assets = {}
    meta, features, by_class = {}, {}, Counter()
    masks = {c: [0]*1024 for c in CLASSES}
    asset_dir = out / "original" / split.name
    for rel in files(sid):
        path = split / rel
        dest = asset_dir / rel
        if output_assets and dest.resolve() != path.resolve():
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, dest)
        epoch = "pre" if "_pre_disaster." in rel else "post"
        assets[rel] = {"sha256": sha256(path.read_bytes()).hexdigest(), "url": BASE + dest.relative_to(out).as_posix()}
        if path.suffix == ".png":
            with Image.open(path) as im:
                im.load()
                if im.format != "PNG" or im.size != (1024, 1024):
                    raise ValueError(f"Expected original xBD 1024 × 1024 PNG: {path}")
                if epoch == "post" and output_assets:
                    im.thumbnail((320, 320), Image.Resampling.LANCZOS)
                    im.convert("RGB").save(out / f"{sid}.jpg", quality=85)
            continue
        annotation = json.loads(path.read_bytes())
        m = annotation["metadata"]
        if m["img_name"] != path.with_suffix(".png").name or (m["width"], m["height"]) != (1024, 1024):
            raise ValueError(f"Annotation/image mismatch: {path}")
        meta[epoch], features[epoch] = m, {}
        for f in annotation["features"]["xy"]:
            props = f["properties"]
            if props["feature_type"] != "building":
                continue
            uid = props["uid"]
            if uid in features[epoch]:
                raise ValueError(f"Repeated building ID in {path}: {uid}")
            polygon = rings(f["wkt"])
            features[epoch][uid] = {"rings": [[[round(x, 3), round(y, 3)] for x, y in r] for r in polygon]}
            if epoch == "post":
                c = props["subtype"]
                if c not in CLASSES:
                    raise ValueError(f"Unsupported post-event damage class: {c}")
                by_class[c] += 1
                rasterize(masks[c], polygon)
                features[epoch][uid]["damage"] = c
    event = meta["post"]["disaster"]
    if event != meta["pre"]["disaster"] or not sid.startswith(event + "_"):
        raise ValueError(f"Event mismatch: {sid}")
    total = sum(by_class.values())
    classified = total - by_class["un-classified"]
    damaged = classified - by_class["no-damage"]
    counts = {c: by_class[c] for c in CLASSES}
    area = coverage(masks)
    detail = {"id": sid, "split": split.name, "metadata": meta, "features": features, "assets": assets, "coverage": area,
              "source": source, "license": LICENSE, "credit": CREDIT}
    item = {"id": sid, "title": event.replace("-", " ").title() + " · " + sid.split("_")[-1],
            "event": event, "region": SAMPLES.get(sid, "Not indexed"), "disasterType": meta["post"]["disaster_type"],
            "thumbnail": BASE + sid + ".jpg", "detail": BASE + sid + ".json", "split": split.name,
            "counts": counts, "stats": {"buildingCount": total, "classifiedCount": classified,
                                        "damagedCount": damaged, "stableCount": by_class["no-damage"],
                                        "stableFootprintPct": 100 * area["exclusivePixels"]["noDamage"]/area["chipPixels"],
                                        "damagedFootprintPct": 100 * area["exclusivePixels"]["damaged"]/area["chipPixels"]},
            "modalities": ["Paired satellite RGB", "Building footprints", "Damage labels"],
            "tags": [c for c in CLASSES if by_class[c]], "quality": "Original release annotations"}
    if classified:
        item["stats"]["destroyedFraction"] = by_class["destroyed"] / classified
        item["stats"]["damagedFraction"] = damaged / classified
    return detail, item


def ingest(pairs, out, source, retained=(), members=None):
    out.mkdir(parents=True, exist_ok=True)
    if not pairs:
        raise ValueError("No pre-event release JSONs found")
    scenes = []
    for split, sid in dict.fromkeys(pairs):
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", split.name):
            raise ValueError("Use the split directory containing images/ and labels/ (e.g. train/)")
        detail, scene = scene_index(split, sid, out, source, True)
        if members is not None:
            check_member(detail, members[sid])
        dump(out / (sid + ".json"), detail)
        scenes.append(scene)
    manifest = {"id": "xbd", "title": "xBD", "source": PUBLISHER, "paper": PAPER,
         "license": LICENSE, "credit": CREDIT,
         "description": "Paired satellite imagery and expert building damage labels. A selected subset, not the full release.",
         "capabilities": {"beforeAfter": True, "damage": True, "polygons": True, "difference": True, "damageDensity": True,
                          "localizationGroundTruth": False}, "scenes": scenes + list(retained)}
    if not retained:
        manifest["distribution"] = source
    dump(out / "manifest.json", manifest)
    return len(scenes)


def check_member(detail, row):
    meta = detail["metadata"]
    if (row["native_split"] != detail["split"] or row["event"] != meta["post"]["disaster"] or
            any(row["hazard"] != meta[e]["disaster_type"] for e in ("pre", "post")) or
            row["parent"] != [meta[e]["catalog_id"] for e in ("pre", "post")]):
        raise ValueError(f"Native labels disagree with frozen membership: {detail['id']}")
    fingerprint = sha256(b"".join(bytes.fromhex(detail["assets"][p]["sha256"])
                                  for p in files(detail["id"]))).hexdigest()
    if fingerprint != DEV[detail["id"]]:
        raise ValueError(f"Original sample bytes disagree with pinned source: {detail['id']}")


def validate(out):
    manifest = json.loads((out / "manifest.json").read_bytes())
    members = development_members() if any(s["id"] in DEV for s in manifest["scenes"]) else {}
    for item in manifest["scenes"]:
        sid = item["id"]
        saved = json.loads((out / f"{sid}.json").read_bytes())
        source = manifest.get("distribution", saved["source"])
        detail, scene = scene_index(out / "original" / item["split"], sid, out, source, False)
        if sid in DEV:
            check_member(detail, members[sid])
        if detail != saved or item != scene:
            raise ValueError(f"Raw annotations, digests or derived evidence disagree: {sid}")
        with Image.open(out / f"{sid}.jpg") as im:
            im.verify()
    return len(manifest["scenes"])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=OUT)
    commands = p.add_subparsers(dest="command", required=True)
    commands.add_parser("sample", help="Fetch six pinned development pairs; preserve previously cataloged test/hold pairs")
    add = commands.add_parser("ingest", help="Index one authorized, unpacked release split; replaces the scene catalog")
    add.add_argument("split", type=Path, help="Directory containing images/ and labels/")
    add.add_argument("--scene", action="append", help="Release ID, repeatable; default: every pair in the split")
    add.add_argument("--source", default=PUBLISHER, help="Public attribution/source URL (never a credential or signed URL)")
    commands.add_parser("validate", help="Rebuild derived evidence in memory and verify raw file checksums")
    a = p.parse_args()
    if a.command == "sample":
        root = a.output / "original"
        members = development_members()
        fetch_sample(root, members)
        path = a.output / "manifest.json"
        previous = json.loads(path.read_bytes())["scenes"] if path.exists() else []
        retained = [s for s in previous if s["split"] in ("test", "hold")]
        if any(s["id"] in DEV for s in retained):
            raise ValueError("Native evaluation catalog conflicts with frozen development IDs")
        n = ingest([(root / members[s]["native_split"], s) for s in DEV], a.output, DEV_SOURCE, retained, members)
    elif a.command == "ingest":
        ids = a.scene or sorted(f.name.removesuffix("_pre_disaster.json") for f in (a.split / "labels").glob("*_pre_disaster.json"))
        n = ingest([(a.split, s) for s in ids], a.output, a.source)
    else:
        n = validate(a.output)
    print(f"{a.command}: {n} xBD scene pairs")


if __name__ == "__main__":
    main()

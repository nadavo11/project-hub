"""Build data/temporal/xbd-pairs from the installed xBD train/val scenes (browse policy only).

Usage: python3 scripts/build_temporal_xbd.py   (idempotent; test/hold scenes are never copied)
"""

import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from browse import catalog  # noqa: E402

ID = "xbd-pairs"
NUM = r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?"


def rings(wkt):
    body = re.fullmatch(r"\s*POLYGON\s*\((.*)\)\s*", wkt, re.S)
    if not body:
        raise ValueError("unsupported geometry: " + wkt[:40])
    out = []
    for ring in re.findall(r"\(([^()]*)\)", body[1]):
        out.append([[float(x), float(y)] for x, y in (p.split() for p in ring.split(","))])
    return out


def polygons(label):
    return [{"uid": f["properties"].get("uid"), "class": f["properties"].get("subtype", "un-classified"),
             "rings": rings(f["wkt"])}
            for f in label["features"]["xy"] if f["properties"].get("feature_type") == "building"]


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(root=ROOT):
    root = Path(root)
    _, visible = catalog(root, "xbd")
    out = root / "data" / "temporal" / ID
    scenes = []
    for sid, rec in sorted(visible.items()):
        src = root / "data/xbd/original" / rec["nativeSplit"]
        dest = out / "scenes" / sid
        dest.mkdir(parents=True, exist_ok=True)
        frames, overlays = [], []
        for phase in ("pre", "post"):
            image = src / "images" / f"{sid}_{phase}_disaster.png"
            label = json.loads((src / "labels" / f"{sid}_{phase}_disaster.json").read_bytes())
            meta = label["metadata"]
            shutil.copyfile(image, dest / f"{phase}.png")
            (dest / f"footprints-{phase}.json").write_text(json.dumps(
                {"schema": "temporal-polygons/v1", "coordinate_space": "pixel", "polygons": polygons(label)},
                separators=(",", ":")))
            captured = meta.get("capture_date")
            frames.append({
                "id": phase, "date": captured[:10] if captured else None,
                "date_precision": "day" if captured else "unknown", "captured_at": captured,
                "date_source": "xBD label metadata.capture_date", "url": f"scenes/{sid}/{phase}.png",
                "sha256": sha256(dest / f"{phase}.png"), "sensor": meta.get("sensor"), "gsd_m": meta.get("gsd"),
                "off_nadir_deg": meta.get("off_nadir_angle"), "catalog_id": meta.get("catalog_id"),
                "source_url": f"file:data/xbd/original/{rec['nativeSplit']}/images/{image.name}",
                "fetched_at": None})
            overlays.append({"id": f"footprints-{phase}", "kind": "polygons", "title": f"Buildings ({phase})",
                             "url": f"scenes/{sid}/footprints-{phase}.json", "frame_ids": [phase],
                             "coordinate_space": "pixel", "color_by": "damage" if phase == "post" else "none"})
        frames.sort(key=lambda f: (f["captured_at"] or "9999"))
        first = frames[0]["id"]
        scenes.append({
            "id": sid, "title": rec.get("title", sid), "split": rec["browseSplit"], "category": rec.get("disasterType"),
            "event": rec.get("event"), "region": rec.get("region"),
            "cohort_selected_by": "xbd-event-v1 frozen membership (train/val only)",
            "registration": "native-pair", "crs": None, "bounds": None, "size": [1024, 1024],
            "anchor_frame": first, "frames": frames, "overlays": overlays})
    manifest = {
        "schema": "temporal-collection/v1", "id": ID, "title": "xBD pre/post pairs",
        "description": "Pre- and post-disaster xBD frames at native resolution with building footprints. "
                       "Pairs are native xBD tiles, not pixel-registered, and have two dates each.",
        "source": "https://xview2.org", "license": "CC BY-NC-SA 4.0 (xBD)", "credit": "xView2 / xBD",
        "availability": "installed", "split_protocol": "static/splits/xbd-event-v1.json (train/val only)",
        "scenes": scenes}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1))
    return manifest


if __name__ == "__main__":
    m = build()
    print(f"{ID}: {len(m['scenes'])} scenes")

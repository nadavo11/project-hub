"""The single development-only catalog and asset policy used by the explorer."""

from functools import lru_cache
import json
from pathlib import Path
import re


DEVELOPMENT_COLLECTIONS = ("zackenberg", "noaa", "fdot", "irma", "disasterview",
                           "rescuenet", "michael", "a7")
PROTOCOLS = {"xbd": "xbd-event-v1", "crasar": "crasar-multisensor-v1", "aero": "aero-area-v1",
             **{name: f"{name}-dev-v1" for name in DEVELOPMENT_COLLECTIONS}}


def scene_id(dataset, unit):
    if dataset == "crasar":
        return re.sub(r"[^a-z0-9]+", "-", unit.lower()).strip("-")
    if dataset == "aero":
        match = re.fullmatch(r"3DAeroRelief/Area_(\d+)/pp(\d+)", unit)
        if not match:
            raise ValueError("Unrecognized 3DAeroRelief patch")
        return "aero-{}-{}".format(*match.groups())
    return unit


@lru_cache(maxsize=16)
def _load(dataset, protocol_path, manifest_path, versions):
    roles = json.loads(protocol_path.read_bytes())
    if isinstance(roles, dict):
        roles = [row for role in ("train", "val", "test") for row in roles["splits"][role]
                 if row["split"] == role]
    by_id = {}
    for row in roles:
        key = scene_id(dataset, row["unit"])
        if key in by_id:
            raise ValueError("Ambiguous scene identity in frozen membership")
        by_id[key] = row
    manifest = json.loads(manifest_path.read_bytes())
    if manifest.get("id", dataset) != dataset:
        raise ValueError("Manifest does not match collection")
    visible = []
    for scene in manifest["scenes"]:
        row = by_id.get(scene["id"])
        if not row or row["split"] not in ("train", "val"):
            continue
        if str(row["native_split"]).lower() in ("test", "hold", "holdout") or (
            dataset != "aero" and scene.get("split") != row["native_split"]
        ):
            continue
        record = {**scene, "browseSplit": row["split"], "nativeSplit": row["native_split"]}
        record.pop("releaseHeaders", None)
        visible.append(record)
    public = {k: v for k, v in manifest.items() if k not in ("inventory", "releaseHeaders")}
    if dataset == "xbd":
        # In mixed local imports the manifest-level distribution can point to test-only data.
        public.pop("distribution", None)
    public.update(scenes=visible, browseProtocol=PROTOCOLS[dataset])
    return public, {s["id"]: s for s in visible}


def catalog(root: Path, dataset):
    membership = root / "static/splits" / (PROTOCOLS[dataset] + ".json")
    manifest = root / "data" / dataset / "manifest.json"
    versions = tuple(p.stat().st_mtime_ns for p in (membership, manifest))
    return _load(dataset, membership, manifest, versions)


def permits(dataset, parts, scenes):
    """Only scene-owned assets; inventories and unrecognized namespaces stay private."""
    if dataset == "crasar" or dataset in DEVELOPMENT_COLLECTIONS:
        return len(parts) >= 2 and parts[0] in scenes
    path = "/".join(parts)
    if dataset == "aero":
        m = re.fullmatch(r"(aero-\d+-\d+)(?:\.jpg|-\d+\.bin)", path)
        if m:
            return m[1] in scenes
        m = re.fullmatch(r"aero-source/3DAeroRelief/Area_(\d+)/(?:segment)?pp(\d+)\.ply", path)
        return bool(m and f"aero-{m[1]}-{m[2]}" in scenes)
    m = re.fullmatch(r"([^/]+)\.(?:jpg|json)", path)
    if m:
        return m[1] in scenes
    m = re.fullmatch(r"original/([^/]+)/(images|labels)/([^/]+)_(?:pre|post)_disaster\.(png|json)", path)
    return bool(m and m[3] in scenes and scenes[m[3]]["nativeSplit"] == m[1]
                and (m[2], m[4]) in {("images", "png"), ("labels", "json")})

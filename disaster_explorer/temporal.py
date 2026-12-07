"""Generic temporal collections: data/temporal/<id>/manifest.json (schema temporal-collection/v1).

Scenes whose split is test/hold or unknown are never exposed, matching the explorer browse policy.
"""

import json
import re
from pathlib import Path

from browse import catalog

SCHEMA = "temporal-collection/v1"
ID = re.compile(r"[a-z0-9][a-z0-9-]*")
VISIBLE = ("train", "val")


def ids(root: Path):
    base = root / "data" / "temporal"
    return sorted(p.name for p in base.iterdir() if ID.fullmatch(p.name) and (p / "manifest.json").is_file()) \
        if base.is_dir() else []


def load(root: Path, collection):
    if not ID.fullmatch(collection):
        raise ValueError("bad collection id")
    manifest = json.loads((root / "data" / "temporal" / collection / "manifest.json").read_bytes())
    if manifest.get("schema") != SCHEMA or manifest.get("id") != collection:
        raise ValueError("manifest schema or id mismatch")
    scenes = [s for s in manifest["scenes"] if s.get("split") in VISIBLE]
    if collection in ("zackenberg-epochs", "noaa-epochs", "crasar-epochs", "michael-epochs",
                      "rescuenet-epochs", "a7-epochs"):
        scenes = [s for s in scenes if s.get("browse_parents") and all(
            catalog(root, ds)[1].get(parent, {}).get("browseSplit") == s["split"]
            for ds, parent in s["browse_parents"])]
    public = {k: v for k, v in manifest.items() if k != "scenes"}
    public["scenes"] = scenes
    public["hiddenScenes"] = len(manifest["scenes"]) - len(scenes)
    return public, {s["id"]: s for s in scenes}


def summaries(root: Path):
    out = []
    for c in ids(root):
        try:
            m, _ = load(root, c)
        except (OSError, ValueError, KeyError, TypeError):
            continue
        out.append({"id": c, "title": m.get("title", c), "scenes": len(m["scenes"]),
                    "description": m.get("description", ""), "availability": m.get("availability", "installed")})
    return out


def permits(parts, scenes):
    """Assets live under scenes/<scene-id>/... or probes/<scene-id>/...; anything else stays private."""
    return len(parts) >= 3 and parts[0] in ("scenes", "probes") and parts[1] in scenes

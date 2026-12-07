"""Inspect installed scene catalogs or run a dataset's native ingestion adapter."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

from serve import DATASETS, ROOT

TEMPORAL_ADAPTERS = ("pdok",)


def inventory(dataset, root=ROOT):
    directory = root / "data" / dataset
    path = directory / "manifest.json"
    if not path.is_file():
        return {"dataset": dataset, "state": "not installed"}
    manifest = json.loads(path.read_text())
    if manifest.get("id") != dataset or not isinstance(manifest.get("scenes"), list):
        raise ValueError(f"{path}: expected matching dataset id and a scenes list")
    ids = set()
    thumbnails = 0
    for scene in manifest["scenes"]:
        key = scene.get("id")
        if not isinstance(key, str) or not key or key in ids:
            raise ValueError(f"{path}: missing or duplicate scene id: {key}")
        ids.add(key)
        url = scene.get("thumbnail")
        if not url:
            continue
        link = urlsplit(url)
        if link.netloc or link.scheme or not link.path.startswith(f"/data/{dataset}/"):
            raise ValueError(f"{key}: thumbnail must refer to an installed dataset asset")
        file = (root / unquote(link.path).lstrip("/")).resolve()
        if not file.is_relative_to(directory.resolve()) or not file.is_file():
            raise ValueError(f"{key}: missing or out-of-catalog thumbnail {url}")
        thumbnails += 1
    state = "installed" if ids else "blocked" if manifest.get("blocker") else "empty"
    return {"dataset": dataset, "state": state, "scenes": len(ids),
            "scenes_with_thumbnails": thumbnails, "source": manifest.get("source")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("inventory", help="Check installed manifests and thumbnails")
    ingest = commands.add_parser("ingest", help="Forward arguments to the selected adapter")
    ingest.add_argument("dataset", choices=(*DATASETS, "sn7", *TEMPORAL_ADAPTERS))
    ingest.add_argument("arguments", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.command == "inventory":
        print(json.dumps([inventory(dataset) for dataset in DATASETS], indent=2))
        return 0
    adapter = "florida" if args.dataset in ("noaa", "fdot") else args.dataset
    selection = ["--dataset", args.dataset] if adapter == "florida" else []
    return subprocess.call([sys.executable, str(ROOT / "adapters" / f"{adapter}.py"), *selection,
                            *args.arguments], cwd=ROOT)


if __name__ == "__main__":
    raise SystemExit(main())

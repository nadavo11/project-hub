"""Import one attributable NWS video from the author-linked public DisasterView release."""
import argparse
import csv
import hashlib
import io
import json
import math
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
REPO = "uav-disaster-dataset/disasterview"
REV = "bffc44a4cd5496b1ea1292a55a0eadcc8b62f558"
SOURCE = f"https://huggingface.co/datasets/{REPO}"
BASE = f"{SOURCE}/resolve/{REV}/"
VIDEO = "kHiF1flRmqM"
SCENE = "nws-milton-20240314"
EVENT = "Hanover–Milton EF2 tornado · 14 March 2024"
OUT = ROOT / "data/disasterview"
LIMIT = 64 * 1024**2


def get(url):
    r = requests.get(url, timeout=60)
    r.raise_for_status()
    return r.content


def frame_names(manifest, raw):
    key = "tornado/" + VIDEO + ("" if raw else ".info")
    def same_video(k):
        return k.rsplit("/", 1)[-1].removesuffix(".info") == VIDEO
    matches = [(role, k) for role, keys in manifest["splits"].items() for k in keys if same_video(k)]
    entries = [k for k in manifest["videos"] if same_video(k)]
    if matches != [("train", key)] or entries != [key] or manifest["videos"][key]["split"] != "train":
        raise ValueError("Inconsistent or held-out source video; refusing import")
    return [f.replace(".info_f", "_f") for f in manifest["videos"][key]["frames"]]


def fetch_asset(entry, dest):
    size = entry["size"]
    def valid(data):
        if len(data) != size:
            return False
        if "lfs" in entry:
            return hashlib.sha256(data).hexdigest() == entry["lfs"]["oid"]
        return hashlib.sha1(f"blob {size}\0".encode() + data).hexdigest() == entry["oid"]
    data = dest.read_bytes() if dest.is_file() else b""
    if not valid(data):
        data = get(BASE + entry["path"])
        if not valid(data):
            raise ValueError(f"Release checksum mismatch: {dest.name}")
        dest.write_bytes(data)
    return data


def build():
    names = frame_names(json.loads(get(BASE + "disasterview-raw/split_manifest.json")), True)
    root_names = frame_names(json.loads(get(BASE + "split_manifest.json")), False)
    if names != root_names or len(names) != 23 or len(set(names)) != len(names):
        raise ValueError("Frame manifests disagree")
    rows = csv.DictReader(io.StringIO(get(BASE + "video_provenance.csv").decode("utf-8-sig")))
    provenance = next(x for x in rows if x["video_id"] == VIDEO + ".info")
    if provenance["uploader"] != "NWSLouisville" or provenance["disaster_type"] != "tornado":
        raise ValueError("Selected video no longer matches NWS release provenance")
    classes = get(BASE + "disasterview-raw/classes.txt").decode().splitlines()
    inventory = {}
    for kind in ["images", "labels"]:
        path = f"disasterview-raw/{kind}/tornado/{VIDEO}"
        for entry in json.loads(get(f"https://huggingface.co/api/datasets/{REPO}/tree/{REV}/{path}")):
            inventory[Path(entry["path"]).name] = entry
    assets = [n for jpg in names for n in [jpg, jpg.replace(".jpg", ".txt")]]
    if sum(inventory[n]["size"] for n in assets) > LIMIT:
        raise ValueError("Selected assets exceed 64 MiB")
    dest = OUT / SCENE
    dest.mkdir(parents=True, exist_ok=True)
    prefix = f"/data/disasterview/{SCENE}/"

    def pair(jpg):
        txt = jpg.replace(".jpg", ".txt")
        image = fetch_asset(inventory[jpg], dest / jpg)
        label = fetch_asset(inventory[txt], dest / txt)
        with Image.open(io.BytesIO(image)) as rgb:
            rgb.load()
            width, height = rgb.size
            if rgb.format != "JPEG" or rgb.mode != "RGB":
                raise ValueError(f"Not an RGB JPEG: {jpg}")
        polygons = []
        for line in label.decode().splitlines():
            first, *coords = line.split()
            cls, xy = int(first), list(map(float, coords))
            if not (0 <= cls < len(classes) and len(xy) >= 6 and len(xy) % 2 == 0
                    and all(math.isfinite(n) and 0 <= n <= 1 for n in xy)):
                raise ValueError(f"Invalid segmentation polygon: {txt}")
            polygons.append({"classId": cls, "xy": xy})
        return dict(index=int(jpg.split("_f")[-1][:-4]), image=prefix + jpg, label=prefix + txt,
                    sha256=hashlib.sha256(image).hexdigest(), labelSha256=hashlib.sha256(label).hexdigest(),
                    width=width, height=height, polygons=polygons)

    with ThreadPoolExecutor(max_workers=4) as pool:
        frames = list(pool.map(pair, names))
    scene = dict(id=SCENE, title="Milton tornado · NWS drone damage survey", event=EVENT, region="Milton, Kentucky, USA",
                 split="train", parent=VIDEO, thumbnail=frames[1]["image"], overlapLayers=["original", "labels"],
                 modalities=["Ordered drone RGB keyframes", "Automated semantic polygons"], frames=frames,
                 stats={"frameCount": len(frames)}, classes=classes, uploader=provenance["uploader"],
                 video=f"https://www.youtube.com/watch?v={VIDEO}", uploadDate=provenance["upload_date"],
                 sourceTitle=provenance["title"], revision=REV)
    manifest = dict(id="disasterview", title="DisasterView", source=SOURCE,
                    description="One NWS Louisville tornado survey video, as released in DisasterView: native keyframes with automated polygon labels.",
                    credit="RGB: NOAA/National Weather Service Louisville. Dataset: DisasterView; see release license and provenance.",
                    license="DisasterView CC BY 4.0; underlying footage retains its source rights. The selected NWS footage is identified in the official NWS event report.",
                    scenes=[scene])
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Imported {len(frames)} RGB/label pairs; {sum(inventory[n]['size'] for n in assets):,} source bytes.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true", help="Import the pinned development subset (default).")
    parser.parse_args()
    build()

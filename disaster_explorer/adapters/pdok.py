"""Build the pdok-nl temporal collection: identical RD crops of PDOK Luchtfoto RGB (Open) across years.

Steps (each cached on disk; reruns are offline once the cache is warm):
  layers    WMS capabilities + ISO metadata (CSW) -> source/layers.json
  resolve   cohort.json: nominated points -> EPSG:28992 crop bounds (64 m grid)
  context   one 2025 context view per location for the pre-fetch review
  fetch     WMS GetMap per scene and year at identical bounds -> scenes/<id>/<year>.png
  overlays  BAG building footprints (CC0/PDM) clipped to the crop, pixel coordinates
  manifest  split assignment, static/splits/pdok-pilot-v1.json and manifest.json
  all       layers resolve fetch overlays manifest
"""
import argparse
import hashlib
import io
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from xml.etree import ElementTree as ET

import numpy as np
import requests
from PIL import Image, ImageDraw
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "temporal" / "pdok-nl"
CACHE = OUT / "cache"
COHORT = OUT / "cohort.json"
SPLITS = ROOT / "static" / "splits" / "pdok-pilot-v1.json"
WMS = "https://service.pdok.nl/hwh/luchtfotorgb/wms/v1_0"
CSW = "https://nationaalgeoregister.nl/geonetwork/srv/dut/csw"
BAG = "https://api.pdok.nl/kadaster/bag/ogc/v2/collections/pand/items"
RD = "http://www.opengis.net/def/crs/EPSG/0/28992"
AGENT = "project-hub-disaster-explorer/0.1 (research pilot importer; low-rate, cached)"
GSD = 0.25
SIZE_M = 384
GRID_M = 64
PREFERENCE = ("ortho25", "orthoHR", "quickortho25")
SALT = "pdok-pilot-v1"
LICENSE = ("PDOK metadata: 'Geen beperkingen' (use limitation); 'Naamsvermelding verplicht, Beeldmateriaal.nl' "
           "(attribution required); 'Er zijn geen condities voor toegang en gebruik'; service Fees/AccessConstraints: none; "
           "WMTS keywords: 'open data cc-by'. BAG footprints: Public Domain Mark 1.0 "
           "(https://creativecommons.org/publicdomain/mark/1.0/deed.nl)")
CREDIT = "Luchtfoto: Beeldmateriaal Nederland / Kadaster / PDOK (Luchtfoto RGB open). BAG: Kadaster / PDOK."
NS = {"gmd": "http://www.isotc211.org/2005/gmd", "gml": "http://www.opengis.net/gml",
      "gco": "http://www.isotc211.org/2005/gco", "wms": "http://www.opengis.net/wms"}

session = requests.Session()
session.headers["User-Agent"] = AGENT
last_call = [0.0]


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get(url, pause=0.7):
    """Cached GET. Live requests are serialised, spaced and retried with backoff."""
    key = hashlib.sha256(url.encode()).hexdigest()[:40]
    body, meta = CACHE / "http" / f"{key}.bin", CACHE / "http" / f"{key}.json"
    if body.is_file() and meta.is_file():
        return body.read_bytes(), json.loads(meta.read_text())
    body.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(6):
        time.sleep(max(0, last_call[0] + pause - time.time()))
        try:
            res = session.get(url, timeout=(20, 180))
            last_call[0] = time.time()
            if res.status_code == 200:
                info = {"url": url, "fetched_at": now(), "content_type": res.headers.get("content-type", "")}
                body.write_bytes(res.content)
                meta.write_text(json.dumps(info))
                return res.content, info
            if res.status_code not in (429, 500, 502, 503, 504):
                res.raise_for_status()
            wait = int(res.headers.get("Retry-After", 0) or 0)
        except (requests.ConnectionError, requests.Timeout):
            last_call[0] = time.time()
            wait = 0
        time.sleep(max(wait, 2 ** (attempt + 1)))
    raise RuntimeError(f"giving up on {url}")


def wms_url(layer, bounds, px):
    return WMS + "?" + urlencode([
        ("service", "WMS"), ("version", "1.3.0"), ("request", "GetMap"), ("layers", layer), ("styles", ""),
        ("crs", "EPSG:28992"), ("bbox", ",".join(f"{v:g}" for v in bounds)), ("width", px), ("height", px),
        ("format", "image/jpeg")])


def layers():
    xml, _ = get(WMS + "?service=WMS&request=GetCapabilities")
    root = ET.fromstring(xml)
    found = {}
    for el in root.iter("{http://www.opengis.net/wms}Layer"):
        name = el.findtext("wms:Name", namespaces=NS)
        link = el.find("wms:MetadataURL/wms:OnlineResource", NS)
        if not name or link is None:
            continue
        href = link.get("{http://www.w3.org/1999/xlink}href", "")
        uuid = re.search(r"uuid=([0-9a-f-]{36})", href)
        match = re.fullmatch(r"(\d{4})_(ortho25|orthoHR|quickortho25)", name)
        if match and uuid:
            found[name] = {"year": int(match[1]), "kind": match[2], "title": el.findtext("wms:Title", namespaces=NS),
                           "uuid": uuid[1]}
    for name, item in sorted(found.items()):
        url = f"{CSW}?service=CSW&version=2.0.2&request=GetRecordById&id={item['uuid']}" \
              "&elementsetname=full&outputSchema=http://www.isotc211.org/2005/gmd"
        rec = ET.fromstring(get(url, pause=1.5)[0])
        item["metadata_url"] = url
        item["temporal_extent"] = [rec.findtext(".//gml:beginPosition", namespaces=NS),
                                   rec.findtext(".//gml:endPosition", namespaces=NS)]
        item["native_resolution_m"] = float("".join(rec.find(".//gmd:distance", NS).itertext()).strip())
        item["constraints"] = sorted({" ".join("".join(e.itertext()).split())
                                      for e in rec.iterfind(".//gmd:resourceConstraints", NS)})
    OUT.joinpath("source").mkdir(exist_ok=True)
    doc = {"capabilities_url": WMS + "?service=WMS&request=GetCapabilities", "retrieved": now(),
           "wms_max_width": 2500, "layers": found}
    (OUT / "source" / "layers.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False))
    print(f"{len(found)} year layers -> source/layers.json")


def cohort():
    return json.loads(COHORT.read_text())


def resolve():
    data = cohort()
    to_rd = Transformer.from_crs(4326, 28992, always_xy=True)
    for loc in data["locations"]:
        nom = loc["nominated"]
        x, y = to_rd.transform(nom["wgs84"][1], nom["wgs84"][0]) if "wgs84" in nom else nom["rd"]
        dx, dy = loc.get("review", {}).get("shift_m", [0, 0])
        cx, cy = (round((x + dx) / GRID_M) * GRID_M, round((y + dy) / GRID_M) * GRID_M)
        h = SIZE_M / 2
        loc["center_rd"] = [cx, cy]
        loc["bounds"] = [cx - h, cy - h, cx + h, cy + h]
    COHORT.write_text(json.dumps(data, indent=1, ensure_ascii=False))
    print(f"resolved {len(data['locations'])} locations")


def context():
    out = CACHE / "context"
    out.mkdir(parents=True, exist_ok=True)
    for loc in cohort()["locations"]:
        cx, cy = loc["center_rd"]
        box = [cx - 1000, cy - 1000, cx + 1000, cy + 1000]
        raw, _ = get(wms_url("2025_ortho25", box, 1000))
        img = Image.open(io.BytesIO(raw)).convert("RGB")
        d = ImageDraw.Draw(img)
        a, b = 500 - SIZE_M / 4, 500 + SIZE_M / 4
        d.rectangle([a, a, b, b], outline=(255, 0, 0), width=2)
        d.text((6, 6), loc["id"], fill=(255, 255, 0))
        img.save(out / f"{loc['id']}.png")
    print(f"context views in {out}")


def blank(img):
    a = np.asarray(img.convert("RGB")).reshape(-1, 3)
    _, counts = np.unique(a, axis=0, return_counts=True)
    return counts.max() / len(a) > 0.98


def frame_for(layer_info, year, bounds, px):
    """First preferred layer of this year with real (non-blank) data, else None."""
    skipped = []
    for kind in PREFERENCE:
        name = f"{year}_{kind}"
        if name not in layer_info:
            continue
        url = wms_url(name, bounds, px)
        raw, meta = get(url)
        img = Image.open(io.BytesIO(raw))
        if img.size != (px, px):
            raise RuntimeError(f"{url}: got {img.size}")
        if blank(img):
            skipped.append(name)
            continue
        return name, url, meta, img.convert("RGB"), skipped
    return None, None, None, None, skipped


def fetch():
    info = json.loads((OUT / "source" / "layers.json").read_text())["layers"]
    years = sorted({v["year"] for v in info.values()})
    px = round(SIZE_M / GSD)
    data = cohort()
    for loc in data["locations"]:
        scene = OUT / "scenes" / loc["id"]
        scene.mkdir(parents=True, exist_ok=True)
        frames, availability, grays = [], {}, {}
        for year in years:
            name, url, meta, img, skipped = frame_for(info, year, loc["bounds"], px)
            availability[str(year)] = {"layer": name, "blank_layers": skipped}
            if img is None:
                continue
            path = scene / f"{year}.png"
            img.save(path, optimize=False, compress_level=6)
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
            meta_l = info[name]
            begin, end = meta_l["temporal_extent"]
            frames.append({
                "id": str(year), "date": str(year), "date_precision": "year",
                "date_source": f"{meta_l['metadata_url']} (ISO 19115 temporal extent {begin}/{end} of layer {name}; "
                               "exact flight dates are not exposed by the PDOK services)",
                "url": f"scenes/{loc['id']}/{year}.png", "sha256": sha,
                "sensor": f"{meta_l['title']} (layer {name}); aerial orthophoto mosaic, native "
                          f"{meta_l['native_resolution_m']} m, rendered by WMS at {GSD} m/px, source JPEG",
                "gsd_m": GSD, "source_url": url, "fetched_at": meta["fetched_at"]})
            grays[year] = np.asarray(img.convert("L").resize((px // 4, px // 4), Image.BOX), float)
        loc["frames"] = frames
        loc["frame_availability"] = availability
        if len(grays) >= 2:
            ys = sorted(grays)
            loc["first_last_mean_abs_diff"] = {"years": [ys[0], ys[-1]],
                                               "gray_0_255": round(float(np.abs(grays[ys[0]] - grays[ys[-1]]).mean()), 2)}
        print(loc["id"], [f["id"] for f in frames])
    COHORT.write_text(json.dumps(data, indent=1, ensure_ascii=False))


def clip(ring, b):
    """Sutherland-Hodgman clip of a ring to an axis-aligned box."""
    def inside(p, edge):
        k, v, keep_ge = edge
        return p[k] >= v if keep_ge else p[k] <= v

    def cut(p, q, edge):
        k, v, _ = edge
        t = (v - p[k]) / (q[k] - p[k])
        r = [p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])]
        r[k] = v
        return r
    pts = ring[:-1] if ring[0] == ring[-1] else ring
    for edge in ((0, b[0], True), (0, b[2], False), (1, b[1], True), (1, b[3], False)):
        out = []
        for i, p in enumerate(pts):
            q = pts[i - 1]
            if inside(p, edge):
                if not inside(q, edge):
                    out.append(cut(q, p, edge))
                out.append(p)
            elif inside(q, edge):
                out.append(cut(q, p, edge))
        pts = out
        if not pts:
            return []
    return pts


def overlays():
    data = cohort()
    for loc in data["locations"]:
        if not loc.get("frames"):
            continue
        b = loc["bounds"]
        url = BAG + "?" + urlencode([("f", "json"), ("limit", 1000), ("bbox", ",".join(f"{v:g}" for v in b)),
                                     ("bbox-crs", RD), ("crs", RD)])
        feats, fetched = [], None
        while url:
            raw, meta = get(url, pause=0.5)
            fetched = fetched or meta["fetched_at"]
            page = json.loads(raw)
            feats += page["features"]
            url = next((l["href"] for l in page["links"] if l.get("rel") == "next"), None)
        out = []
        for f in feats:
            geom = f["geometry"]
            polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
            for rings in polys:
                outer = clip([[x, y] for x, y in rings[0]], b)
                if len(outer) < 3:
                    continue
                pixel = [[round((x - b[0]) / GSD, 1), round((b[3] - y) / GSD, 1)] for x, y in outer]
                p = f["properties"]
                out.append({"id": p["identificatie"], "bouwjaar": p.get("bouwjaar"), "status": p.get("status"),
                            "polygon": pixel})
        doc = {"schema": "pdok-bag-footprints/v1", "coordinate_space": "pixel", "origin": "top-left of the frames",
               "size": [round(SIZE_M / GSD)] * 2, "bounds": b, "crs": "EPSG:28992", "fetched_at": fetched,
               "source": "https://api.pdok.nl/kadaster/bag/ogc/v2/collections/pand/items",
               "note": "BAG as of fetched_at (incl. demolished buildings, status 'Pand gesloopt'); bouwjaar is the "
                       "registered construction year, not an image-derived label",
               "features": out}
        (OUT / "scenes" / loc["id"] / "footprints.json").write_text(json.dumps(doc, separators=(",", ":")))
        loc["bag_features"] = len(out)
        print(loc["id"], len(out), "footprints")
    COHORT.write_text(json.dumps(data, indent=1, ensure_ascii=False))


def assign(groups):
    ranked = sorted(groups, key=lambda g: hashlib.sha256(f"{SALT}:{g}".encode()).hexdigest())
    n = round(0.2 * len(ranked))
    return {g: "test" if i < n else "val" if i < 2 * n else "train" for i, g in enumerate(ranked)}


def manifest():
    data = cohort()
    locs = [l for l in data["locations"] if len(l.get("frames", [])) >= 2]
    split = assign(sorted({l["group"] for l in locs}))
    scenes, rows = [], []
    for l in locs:
        s = split[l["group"]]
        l["split"] = s
        category = l.get("category_final", l["category"])
        scene = {"id": l["id"], "title": l["title"], "split": s, "category": category, "region": l["region"],
                 "cohort_selected_by": "cohort.json rule (pdok-pilot-cohort/v1): a-priori nominated site, fixed before multi-year fetch",
                 "registration": "georeferenced-identical", "crs": "EPSG:28992", "bounds": l["bounds"],
                 "size": [round(SIZE_M / GSD)] * 2, "gsd_m": GSD, "frames": l["frames"], "overlays": []}
        if (OUT / "scenes" / l["id"] / "footprints.json").is_file():
            scene["overlays"].append({"id": "bag-footprints", "kind": "polygons",
                                      "url": f"scenes/{l['id']}/footprints.json",
                                      "frame_ids": [f["id"] for f in l["frames"]], "coordinate_space": "pixel"})
        scenes.append(scene)
        rows.append({"unit": l["id"], "parent": l["group"], "native_split": None, "split": s, "place": l["group"],
                     "acquisition": None, "hazard": None, "region": l["region"],
                     "modality": "aerial orthophoto RGB, 25 cm (PDOK Luchtfoto, yearly)", "platform": "aircraft",
                     "release_revision": "https://service.pdok.nl/hwh/luchtfotorgb/wms/v1_0"})
    SPLITS.write_text(json.dumps(rows, indent=1))
    doc = {"schema": "temporal-collection/v1", "id": "pdok-nl",
           "title": "PDOK Luchtfoto NL: identical crops, 2016-2026 (pilot)",
           "description": "Pilot of 384 m x 384 m crops (1536 px at 0.25 m) at identical EPSG:28992 bounds for every available "
                          "yearly PDOK Luchtfoto RGB (Open) orthophoto mosaic. Dates are years only (source windows in date_source).",
           "source": "https://www.pdok.nl/ogc-webservices/-/article/pdok-luchtfoto-rgb-open-",
           "license": LICENSE, "credit": CREDIT, "availability": "installed",
           "split_protocol": "static/splits/pdok-pilot-v1.json (grouped sha256 ranking, salt pdok-pilot-v1; see static/splits/pdok-pilot-v1.txt)",
           "scenes": scenes}
    (OUT / "manifest.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False))
    COHORT.write_text(json.dumps(data, indent=1, ensure_ascii=False))
    counts = {r: sum(s["split"] == r for s in scenes) for r in ("train", "val", "test")}
    print("manifest:", len(scenes), "scenes", counts)


def main(argv=None):
    steps = {"layers": layers, "resolve": resolve, "context": context, "fetch": fetch,
             "overlays": overlays, "manifest": manifest}
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("step", choices=[*steps, "all"])
    args = p.parse_args(argv)
    for name in (["layers", "resolve", "fetch", "overlays", "manifest"] if args.step == "all" else [args.step]):
        steps[name]()
    return 0


if __name__ == "__main__":
    sys.exit(main())

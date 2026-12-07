"""Reproduce static/splits/crasar.txt. Run from disaster_explorer with its venv."""
import argparse
import csv
import hashlib
import itertools
import json
import re
from collections import Counter, defaultdict
from urllib.parse import quote

import numpy as np
import requests
from rasterio.warp import transform_bounds
from scipy.spatial import cKDTree

from crasar_geotags import CACHE, HF, REV, ROOT, load_tags

SPLITS = ("train", "valid", "test")
DATE = "Date (mm/dd/yyy)"
PROVIDER = "Platform / Provider"
INV = ROOT / "data/crasar/inventory.json"


def verified(entry):
    path = entry["path"]
    f = CACHE / path
    if not f.exists():
        response = requests.get(f"{HF}/resolve/{REV}/{quote(path)}", timeout=90)
        response.raise_for_status()
        data = response.content
    else:
        data = f.read_bytes()
    expected = entry.get("lfs", entry)["oid"]
    digest = (hashlib.sha256(data) if "lfs" in entry else
              hashlib.sha1(b"blob %d\0" % len(data) + data)).hexdigest()
    if expected != digest or len(data) != entry["size"]:
        raise ValueError(f"Content mismatch: {path}")
    if not f.exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
    return data


def check_tree(files):
    response = requests.get(f"https://huggingface.co/api/datasets/CRASAR/CRASAR-U-DROIDs/tree/{REV}",
                            params={"recursive": "true", "limit": 1000}, timeout=60)
    rows = []
    while True:
        response.raise_for_status()
        rows.extend({k: v for k, v in r.items() if k in ("path", "size", "oid", "lfs")}
                    for r in response.json() if r["type"] == "file")
        if "next" not in response.links:
            break
        response = requests.get(response.links["next"]["url"], timeout=60)
    assert {r["path"]: r for r in rows} == files


def ring(vertices):
    # Compare ordered rings at source precision, ignoring closure, start and direction.
    ps = tuple((v["lon"], v["lat"]) for v in vertices)
    if ps[-1] == ps[0]:
        ps = ps[:-1]
    return min(seq[i:] + seq[:i] for seq in (ps, ps[::-1]) for i in range(len(seq))
               if seq[i] == min(ps))


def bounds(t):
    keys = t["34735"]
    geo = {keys[i]: keys[i+3] for i in range(4, len(keys), 4) if keys[i+1] == 0}
    assert geo[1025] == 1 and "34264" not in t  # north-up, pixel is area
    crs = geo.get(3072, geo.get(2048))
    w, h = t["256"][0], t["257"][0]
    x, y, _, left, top, _ = t["33922"]
    dx, dy, _ = t["33550"]
    left, top = left-x*dx, top+y*dy
    box = (left, top-h*dy, left+w*dx, top)
    return crs, box, transform_bounds(crs, 4326, *box, densify_pts=21)


def intersects(a, b):
    return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])


def sites(space):
    # Representative point, NOT minimum distance between polygon edges.
    keys = sorted(space)
    xy = np.radians(np.array([np.mean(k, axis=0) for k in keys]))
    lon, lat = xy.T
    return keys, np.column_stack((np.cos(lat)*np.cos(lon), np.cos(lat)*np.sin(lon), np.sin(lat)))


def audit(verify_tree):
    entries = json.loads(INV.read_text())
    files = {e["path"]: e for e in entries}
    if verify_tree:
        check_tree(files)
    stats = list(csv.DictReader(verified(files["statistics.csv"]).decode().splitlines()))
    rows = {r["Orthomosaic"]: r for r in stats}
    assert len(rows) == len(stats)
    image = [e for e in entries if "/imagery/" in e["path"]]
    tags = load_tags(image)
    sensors = defaultdict(Counter)
    sets = defaultdict(lambda: defaultdict(set))
    rings = defaultdict(dict)
    scene_rings = defaultdict(lambda: defaultdict(set))
    acquisition_rings = defaultdict(lambda: defaultdict(set))
    clip_names = defaultdict(lambda: defaultdict(list))
    geo = defaultdict(dict)
    views = Counter()
    all_names = set()
    for e in image:
        path = e["path"]
        s, _, sensor, name = path.split("/")
        scene, suffix = (name.split(".geo.tif", 1))
        sensors[s][sensor] += 1
        if tags[path]:
            geo[s][sensor, name] = bounds(tags[path])
        assert f"{s}/imagery/UAS/{scene}.geo.tif" in files
        if sensor == "UAS_DSM":
            continue
        all_names.add(name)
        r = rows[name]
        assert {"Train": "train", "Validation": "valid", "Test": "test"}[r["Train/Test"]] == s
        d = sets[s]
        d["source type"].add(sensor)
        acq = (sensor, suffix.lstrip("_")) if suffix else None
        if acq:
            assert re.fullmatch(r"[A-F0-9]{16}(?:-visual)?\.tif\.geo\.tif" if sensor == "SATELLITE"
                                else r"\d{8}[a-z]?_RGB\.geo\.tif", acq[1])
            d[sensor].add(acq[1])
            clip_names[s][acq].append(name)
        for key, value in (("event", rows[scene+".geo.tif"]["Event"]), ("scene", scene),
                           ("basename", name), ("digest", e["lfs"]["oid"]), ("provider", r[PROVIDER]),
                           ("date", r[DATE]), ("provider/day", r[PROVIDER]+" @ "+r[DATE])):
            d[key].add(value)
        if tags[path] and "306" in tags[path]:
            d["TIFF DateTime"].add(tags[path]["306"])
        for item in json.loads(verified(files[f"{s}/annotations/{sensor}/building_damage_assessment/{name}.json"])):
            k = ring(item["EPSG:4326"])
            bid, vid = item["building_id"], item["view_id"]
            d["building ID"].add(bid)
            d["view ID"].add(vid)
            d["polygon source"].add(item["source"])
            rings[s].setdefault(k, (name, bid, vid))
            scene_rings[s][scene].add(k)
            if acq:
                acquisition_rings[s][acq].add(k)
            views[s] += 1

    print("CRASAR-U-DROIDs | What is held out?\n")
    print("Decision: keep the native folders for benchmark comparisons. Test holds out four disasters;"
          "\nvalidation is not independent geography. Different survey names and building IDs conceal"
          "\nidentical annotated footprints, including some observed in the same vendor acquisition.\n")
    print("Published protocol: Manzini, Perali, Karnik & Murphy, arXiv:2407.17673v2,"
          "\nDataset Composition / Train & Test Split; Tables VI–VII: https://arxiv.org/abs/2407.17673v2"
          "\nThe authors deliberately chose whole disasters, balancing disaster type and mosaic count,"
          "\nnot a chronological or tile-random split: 40 train / 12 test UAS mosaics, no validation."
          "\nPaper-reproduction HF revision (Papers.md): ae3e394cf0377e6e2ccd8fcef64dbdaffd766434.")
    print(f"\nExpanded release, authors' README, Papers.md, statistics.csv, imagery and BDA JSONs:"
          f"\n{HF}/tree/{REV}")
    print("The release card identifies four validation surveys carved from the original train disasters,"
          "\nalong with their other sensors and DSMs; selection is not stated to be random or spatially buffered.")
    print(f"Verified full inventory: {len(files)} files, {sum(e['size'] for e in entries):,} bytes; not the four-area demo."
          f"\nLocal inventory SHA256: {hashlib.sha256(INV.read_bytes()).hexdigest()}"
          f"\nstatistics.csv Git blob: {files['statistics.csv']['oid']}.")
    print(f"\nSplit   survey/UAS  crewed  satellite  image products  DSM  BDA rows  unique building IDs")
    for s in SPLITS:
        c = sensors[s]
        print(f"{s:6} {c['UAS']:11} {c['CREWED']:7} {c['SATELLITE']:10} "
              f"{sum(c.values())-c['UAS_DSM']:15} {c['UAS_DSM']:4} {views[s]:9} {len(sets[s]['building ID']):20}")
    for s in SPLITS:
        ev = Counter(rows[n+".geo.tif"]["Event"] for n in sets[s]["scene"])
        print(s+" UAS by event: "+", ".join(f"{k} ({v})" for k,v in sorted(ev.items())))
        ann = Counter(p.split("/")[3] for p in files if p.startswith(s+"/annotations/"))
        print("  Annotation files: "+", ".join(f"{k}: {v}" for k,v in sorted(ann.items())))
    print("valid survey IDs: "+", ".join(sorted(sets["valid"]["scene"])))
    print("A survey ID is the complete UAS basename before .geo.tif; other platforms are clips, not"
          "\nindependent survey places. DSM is a derivative, not another labeled capture. BDA counts"
          "\nare observations, not unique structures. Platforms are types/models, not airframe serials.")
    print("Georeferencing headers accepted: "+", ".join(f"{s}: {len(geo[s])}/{sum(sensors[s].values())}"
                                                        for s in SPLITS))
    for path, data in tags.items():
        if data is None:
            print("  Unknown raster extent (range unavailable or inconsistent with pinned size): "+path)
    print(f"\nCSV reconciliation: {len(stats)} rows; {len(all_names)} basenames match imagery; exclude these CSV-only rows:")
    for n in sorted(rows.keys()-all_names):
        print("  "+rows[n]["Train/Test"]+" / "+n)
    print("Event uses the parent UAS row: the 0827-B-02 NOAA 20200829b clip is labeled Harvey in"
          "\nthe CSV while the survey and release card imply Laura. Its UAS date says 9/3/2017;"
          "\nCSV dates are as published, not independently verified acquisition timestamps.")

    print("\nPairwise tests. Filename/digest = complete delivered imagery products (excluding DSM);"
          "\nNOAA token = dated product/batch, not a flight/frame ID; Maxar token = catalog scene ID."
          "\nExact WGS84 polygon = same published ordered building ring, at stored precision, modulo"
          "\nstart vertex, winding and closure. Match is a shared annotated ground footprint; it does"
          "\nnot require equal survey-scoped building_id, prove RGB equality, or guarantee visibility.")
    for a,b in itertools.combinations(SPLITS, 2):
        print(f"\n{a.upper()} × {b.upper()}")
        for key in ("event", "scene", "basename", "digest", "building ID", "view ID", "source type", "provider",
                    "polygon source", "date", "provider/day", "TIFF DateTime", "CREWED", "SATELLITE"):
            shared = sorted(sets[a][key] & sets[b][key])
            print(f"  Shared {key}: {len(shared)}" + (" — "+", ".join(shared) if shared and key!="view ID" else ""))
        common = rings[a].keys() & rings[b].keys()
        print(f"  Identical ground polygons: {len(common)} distinct.")
        for i,j in itertools.product(sorted(scene_rings[a]), sorted(scene_rings[b])):
            both = scene_rings[a][i] & scene_rings[b][j]
            if both:
                print(f"    {i} / {j}: {len(both)}")
        if common:
            k = min(common)
            print(f"    Example ring vertex lon/lat {k[0]}; (capture, building_id, view_id):"
                  f"\n      {rings[a][k]}\n      {rings[b][k]}")
        for acq in sorted(acquisition_rings[a].keys() & acquisition_rings[b].keys()):
            print(f"    Same {acq[1]}, identical ground polygons: "
                  f"{len(acquisition_rings[a][acq] & acquisition_rings[b][acq])}")
        for sensor in ("SATELLITE", "CREWED"):
            shared = sorted(sets[a][sensor] & sets[b][sensor])
            if shared:
                k = (sensor, shared[-1])
                print("    Example parent product across distinct clips:"
                      f"\n      {min(clip_names[a][k])}\n      {min(clip_names[b][k])}")
        same_crs = envelopes = total = 0
        for (ca, ba, ea), (cb, bb, eb) in itertools.product(geo[a].values(), geo[b].values()):
            total += 1
            envelopes += intersects(ea, eb)
            same_crs += ca == cb and intersects(ba, bb)
        print(f"  Positive-area WGS84 raster-envelope intersections: {envelopes}/{total} file pairs incl. DSM;"
              f"\n  {same_crs} positive-area native rectangular grid intersections in a common CRS.")
        ka, xyz = sites(rings[a])
        kb, other = sites(rings[b])
        dist, idx = cKDTree(other).query(xyz)
        n = dist.argmin()
        km = 2*6371.0088*np.arcsin(min(1., dist[n]/2))
        print(f"  Nearest labeled polygon representative points: {km:.3f} km (spherical distance)."
              f"\n    {rings[a][ka[n]][0]} @ {ka[n][0]} / {rings[b][kb[idx[n]]][0]} @ {kb[idx[n]][0]}"
              "\n    Coordinates shown are witness ring vertices, not point-to-point distance inputs.")

    print("\nInterpretation: at state scale, all three contain Florida (e.g. Ft Myers Beach, Harlem"
          "\nHeights, Mexico Beach respectively); different disasters do not mean a new state. At"
          "\nsurvey scale, names are disjoint; at ground scale, the five pairs above share polygons."
          "\nAlthough the release card describes view_id as a unique view, here the same ID recurs"
          "\nacross files and splits. Neither that field nor building_id alone is a spatial split key."
          "\nNOAA and Maxar occur even across held-out disasters; provider alone is not"
          "\nleakage. The train/valid LA-DIV-01 name stem occurs on 20210902 vs 20210831, but names"
          "\nalone do not establish overlap. Ft Myers Beach and Kilauea overlaps above are measured."
          "\nA shared TIFF DateTime is a file timestamp, not necessarily exposure time. Raw drone frames,"
          "\nflight identifiers, aircraft serials, exact acquisition times and pixel-mask coincidence were"
          "\nnot established. GeoTIFF grid boundaries include nodata; envelopes use 21-point-per-edge"
          "\ndensification in EPSG:4326, not sensor swaths. Closest points are unweighted means of"
          "\nnon-closure ring vertices, compared on the unit sphere, not polygon edge separations."
          "\nMissing matches do not certify absence of unseen, differently surveyed or unlabeled assets."
          "\n\nRecommendation: use native train/valid/test and label validation as same-disaster for tuning;"
          "\nreport test per disaster/platform and use disaster-level uncertainty, not independent tiles."
          "\nFor new-disaster tuning, group validation by whole training disasters; leave native test untouched."
          "\nFor a separate novel-place protocol, join co-located/overlapping surveys and repeated"
          "\nbuilding footprints with a predeclared spatial buffer; group all dates, clips, labels, tiles"
          "\nand DSMs. Group parent acquisitions too when claiming new-acquisition independence. Check"
          "\ncomponents before splitting, document lost coverage, and compare as a separate protocol."
          "\nNo records reassigned; no model trained."
          "\n\nReproduce from disaster_explorer/ (requirements.txt):"
          "\n  .venv/bin/python adapters/crasar_split_audit.py --verify-tree"
          "\nRequires data/crasar/inventory.json. Missing pinned BDA JSONs/statistics are fetched and"
          "\ncontent-verified. Raster metadata uses bounded HTTP 206 ranges, cached under .crasar-cache;"
          "\nno new raster files, image tiles or pixel arrays are downloaded.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--verify-tree", action="store_true", help="also compare the full pinned HF API tree")
    audit(p.parse_args().verify_tree)

"""Read pinned xBD archive listings, geotransforms, and optionally JSON labels; never fetch images."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
import io
from itertools import combinations, groupby
import json
import math
from pathlib import Path
import re
from urllib.request import Request, urlopen
import zipfile


ZIP = ("https://huggingface.co/datasets/farwew/xview2-dataset/resolve/"
       "2cdd8bba72a12921f7abd30226a9a2b0ac636fc8/xbd-dataset.zip")
SIZE, CENTRAL = 33360687769, 33350484126  # Pinned ZIP64 end record and directory offset.
GEO = ("https://raw.githubusercontent.com/ServiceNow/geo-bench/"
       "17cac9b7bd0d506866d8356f5817b88d173d2891/make_benchmark/dataset_converters/xview2-geotransforms.json")
CSV = ("https://raw.githubusercontent.com/DIUx-xView/xView2_third_place/"
       "e12ba7ea8dcae1306b145cfe657331b8b19b7374/train.csv")
ROLES = ("train", "test", "hold", "tier3")
VAL = {"hurricane-matthew", "moore-tornado", "nepal-flooding", "santa-rosa-wildfire"}
TEST = {"hurricane-michael", "joplin-tornado", "midwest-flooding", "lower-puna-volcano"}


def byte_range(start, stop):
    req = Request(ZIP + f"?audit_start={start}", headers={"Range": f"bytes={start}-{stop-1}"})
    with urlopen(req, timeout=120) as r:
        if r.status != 206 or r.headers["Content-Range"] != f"bytes {start}-{stop-1}/{SIZE}":
            raise ValueError("Server did not honor exact byte range; aborting without reading body")
        b = r.read()
    assert len(b) == stop-start
    return b


class Window(io.BytesIO):
    """Let zipfile seek to absolute archive offsets inside an in-memory range."""
    def __init__(self, data, start):
        super().__init__(data)
        self.start = start

    def tell(self):
        return super().tell() + self.start

    def seek(self, offset, whence=0):
        return super().seek(offset-self.start if whence == 0 else offset, whence) + self.start


def identity(name):
    _, role, _, filename = name.split("/")
    pair, epoch, _ = filename.rsplit("_", 2)
    assert re.fullmatch(r"[a-z-]+_\d{8}", pair) and epoch in ("pre", "post")
    return ("train" if role == "tier1" else role), pair, epoch


def inventories(z):
    members = defaultdict(dict)
    for i in z.infolist():
        if "/labels/" in i.filename or "/images/" in i.filename and "/train/" not in i.filename:
            key = identity(i.filename)
            kind = i.filename.split("/")[2]
            assert kind not in members[key]
            members[key][kind] = i
    assert all(set(v) == {"labels", "images"} for v in members.values())
    with urlopen(CSV, timeout=60) as response:
        rows = csv.DictReader(io.TextIOWrapper(response, encoding="utf-8"))
        csv_ids = [(r["folder"], r["image_id"].rsplit("_", 2)[0], r["event_type"]) for r in rows]
    assert len(csv_ids) == len(set(csv_ids))
    assert set(csv_ids) == {k for k in members if k[0] in ("train", "tier3")}
    roles = {s: {p for t, p, e in members if t == s and e == "pre"} for s in ROLES}
    assert all(ids == {p for t, p, e in members if t == s and e == "post"} for s, ids in roles.items())
    # CRC32 plus uncompressed byte length is a filename-independent fingerprint,
    # not a collision-proof proof of identity or a perceptual similarity measure.
    fingerprints = {(s, p): tuple((members[s, p, e]["images"].CRC, members[s, p, e]["images"].file_size)
                                   for e in ("pre", "post")) for s in roles for p in roles[s]}
    for a, b in combinations(roles, 2):
        fa = Counter(fingerprints[a, p] for p in roles[a])
        fb = Counter(fingerprints[b, p] for p in roles[b])
        single_a = {v for fp in fa for v in fp}
        single_b = {v for fp in fb for v in fp}
        print(a, b, "matching ordered PNG fingerprint pair combinations", sum(fa[k]*fb[k] for k in fa.keys() & fb.keys()),
              "distinct matching individual PNG fingerprints", len(single_a & single_b))
        shared = single_a & single_b
        for s in (a, b):
            matches = sorted((p, epoch) for p in roles[s] for epoch, key in zip(("pre", "post"), fingerprints[s, p]) if key in shared)
            if matches:
                print("  ", s, "matched images", Counter((p.split("_")[0], epoch) for p, epoch in matches),
                      "first", matches[0], fingerprints[s, matches[0][0]][("pre", "post").index(matches[0][1])])
    return roles


def label_blocks(z):
    entries = sorted(z.infolist(), key=lambda i: i.header_offset)
    segments = list(zip(entries, [i.header_offset for i in entries[1:]] + [CENTRAL]))
    for is_label, run in groupby(segments, lambda v: "/labels/" in v[0].filename):
        if not is_label:
            continue
        batch = []
        for info, end in run:
            batch.append(info)
            if end - batch[0].header_offset >= 7_000_000:
                yield batch, end
                batch = []
        if batch:
            yield batch, end


def metadata(z, directory):
    def extract(block):
        items, end = block
        start = items[0].header_offset
        # Each block contains exclusively adjacent label members. Reuse the verified central
        # directory to let ZipFile check local headers, decompression sizes and CRCs.
        subset = zipfile.ZipFile(Window(directory, CENTRAL))
        subset.fp = Window(byte_range(start, end), start)
        result = []
        for item in items:
            role, pair, epoch = identity(item.filename)
            m = json.loads(subset.read(item.filename))["metadata"]
            assert m["img_name"] == f"{pair}_{epoch}_disaster.png"
            assert m["disaster"] == pair.split("_")[0]
            result.append((role, pair, epoch, m["catalog_id"], m["disaster_type"]))
        subset.close()
        return result

    with ThreadPoolExecutor(4) as pool:
        return [r for chunk in pool.map(extract, label_blocks(z)) for r in chunk]


def bounds(roles):
    with urlopen(GEO, timeout=60) as r:
        geo = json.load(r)
    boxes = {}
    for ids in roles.values():
        for p in ids:
            boxes[p] = []
            for epoch in ("pre", "post"):
                (x, dx, rx, y, ry, dy), crs = geo.pop(f"{p}_{epoch}_disaster.png")
                assert rx == ry == 0 and dx > 0 > dy and crs.endswith('AUTHORITY["EPSG","4326"]]')
                boxes[p].append((x, y+1024*dy, x+1024*dx, y))
    assert not geo
    return boxes


def geographic(left, right, boxes):
    # Grid is a candidate index only; intersect full rectangles for all epoch combinations.
    def cells(b):
        return ((x, y) for x in range(math.floor(b[0]*100), math.floor(b[2]*100)+1)
                for y in range(math.floor(b[1]*100), math.floor(b[3]*100)+1))
    grid = defaultdict(list)
    for p in right:
        for b in boxes[p]:
            for c in cells(b):
                grid[c].append((p, b))
    pairs, material = set(), set()
    for p in left:
        for b in boxes[p]:
            for c in cells(b):
                for q, d in grid[c]:
                    w, h = min(b[2], d[2])-max(b[0], d[0]), min(b[3], d[3])-max(b[1], d[1])
                    if w > 0 and h > 0:
                        pairs.add((p, q))
                        if w*h > .01*min((b[2]-b[0])*(b[3]-b[1]), (d[2]-d[0])*(d[3]-d[1])):
                            material.add((p, q))
    across = Counter((p.split("_")[0], q.split("_")[0]) for p, q in pairs if p.split("_")[0] != q.split("_")[0])
    return len(pairs), len(material), min(material, default=None), dict(across)


def report(roles, boxes, rows):
    def event(p):
        return p.split("_")[0]
    events = sorted({event(p) for ids in roles.values() for p in ids})
    print("pair counts:", {s: len(ids) for s, ids in roles.items()})
    for e in events:
        print(e, *(sum(event(p) == e for p in ids) for ids in roles.values()),
              sorted({h for _, p, _, _, h in rows if event(p) == e}))
    cats = {s: {c for _, p, _, c, _ in rows if p in ids} for s, ids in roles.items()}
    types = {s: {h for _, p, _, _, h in rows if p in ids} for s, ids in roles.items()}
    for s, ids in roles.items():
        if rows:
            print(s, "unique catalog IDs", len(cats[s]), "hazards", sorted(types[s]))
    for a, b in combinations(roles, 2):
        print(a, b, "shared pairs", len(roles[a] & roles[b]), "events",
              sorted({event(p) for p in roles[a]} & {event(p) for p in roles[b]}),
              "footprint comparisons (any, >1%, example)", geographic(roles[a], roles[b], boxes))
        if rows:
            print("  shared catalog IDs", *sorted(cats[a] & cats[b]), "hazards", sorted(types[a] & types[b]))


def freeze(path, roles, custom, rows):
    chips = defaultdict(dict)
    for native, p, epoch, cat, hazard in rows:
        if native in ("train", "tier3"):
            assert re.fullmatch(r"[0-9A-F]{16}", cat) and epoch not in chips[p]
            chips[p][epoch] = (native, cat, hazard)
    assigned = {p: role for role, ids in custom.items() for p in ids}
    assert set(chips) == set(assigned) == roles["train"] | roles["tier3"]
    assert len(chips) == sum(map(len, custom.values())) == 9168
    records = []
    for p, epochs in sorted(chips.items()):
        native, pre, hazard = epochs["pre"]
        native_post, post, hazard_post = epochs["post"]
        assert p in roles[native] and (native, hazard) == (native_post, hazard_post)
        split = assigned[p]
        records.append({"unit": p, "split": split, "native_split": native, "parent": [pre, post],
                        "event": p.split("_")[0], "hazard": hazard, "modality": "paired satellite RGB",
                        "native_tuning_role": "val" if split == "val" else "train"})
    # One record per line enables a streaming diff while remaining a normal JSON array.
    path.write_bytes(("[\n" + ",\n".join(json.dumps(r, separators=(",", ":")) for r in records) + "\n]\n").encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels", action="store_true", help="Read ~280 MB compressed, exclusively JSON labels")
    parser.add_argument("--crasar-inventory", help="Optional CRASAR inventory.json for catalog ID comparison")
    parser.add_argument("--write-membership", type=Path, help="Write the training-pool-only custom identity manifest")
    args = parser.parse_args()
    if (args.write_membership or args.crasar_inventory) and not args.labels:
        parser.error("membership and CRASAR checks require --labels")
    DIRECTORY = byte_range(CENTRAL, SIZE)
    with zipfile.ZipFile(Window(DIRECTORY, CENTRAL)) as archive:
        roles = inventories(archive)
        boxes = bounds(roles)
        rows = metadata(archive, DIRECTORY) if args.labels else []
    report(roles, boxes, rows)
    pool = roles["train"] | roles["tier3"]
    custom = {s: {p for p in pool if p.split("_")[0] in es} for s, es in [("val", VAL), ("test", TEST)]}
    custom = {"train": pool-custom["val"]-custom["test"], **custom}
    print("\nNoncanonical research proposal (training pool only)")
    report(custom, boxes, rows)
    if args.write_membership:
        freeze(args.write_membership, roles, custom, rows)
    if args.crasar_inventory:
        with open(args.crasar_inventory) as src:
            paths = [d["path"] for d in json.load(src) if "/imagery/SATELLITE/" in d["path"]]
        ids = {c.upper() for name in paths for c in re.findall(r"(?<![0-9a-fA-F])[0-9a-fA-F]{16}(?![0-9a-fA-F])", name)}
        all_cats = {c.upper() for _, _, _, c, _ in rows}
        print("xBD catalogs", len(all_cats), "CRASAR paths", len(paths), "CRASAR IDs", len(ids),
              "shared", sorted(all_cats & ids))
        for c in sorted(all_cats & ids):
            print(c, "xBD annotation counts by split/event/epoch", sorted(Counter(
                (s, p.split("_")[0], e) for s, p, e, cat, _ in rows if cat.upper() == c).items()))
            print("CRASAR paths:", *(p for p in paths if c in p.upper()), sep="\n")

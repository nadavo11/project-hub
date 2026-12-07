"""Build 3DAeroRelief browser samples from the authors' CC0 Kaggle v9 deposit."""
import argparse
import hashlib
import io
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import quote, urlencode

import numpy as np
import requests
from PIL import Image
from scipy.spatial import ConvexHull, cKDTree


ROOT = Path(__file__).resolve().parents[1]
RELEASE = "https://www.kaggle.com/datasets/nhuttranthaile/3daerorelief/versions/9"
API = "https://www.kaggle.com/api/v1/datasets/"
SLUG = "nhuttranthaile/3daerorelief"
REPO = "https://github.com/BinaLab/3DAeroRelief/tree/39c6709daa2e72a03b0a2221bc169131bc5213c7"
PAPER = "https://arxiv.org/abs/2509.11097"
PALETTE = [[0, 0, 0], [230, 25, 75], [70, 240, 240], [255, 255, 25], [0, 128, 0]]
NAMES = ["Background", "Building-Damage", "Building-No-Damage", "Road", "Tree"]
SELECTED = [(1, 1), (2, 1), (3, 6), (4, 3), (5, 2), (6, 5), (7, 3), (8, 1)]
COUNTS = [7, 8, 13, 4, 4, 12, 10, 6]
SIZES = [24000, 100000, 320000]


def member(area, stem):
    return f"3DAeroRelief/Area_{area}/{stem}.ply"


def url(name):
    return API + "download/" + SLUG + "?" + urlencode({"datasetVersionNumber": 9, "filename": name})


def get(name, headers=None):
    routes = [url(name), API+"download/"+SLUG+"/"+quote(name,safe="")+"?datasetVersionNumber=9", url(name)]
    for i in range(3):
        try:
            res = requests.get(routes[i], stream=True, headers=headers, timeout=(20,120))
            if res.status_code not in (404,429,500,502,503,504) or i == 2:
                res.raise_for_status()
                return res
            if res.status_code == 429:
                time.sleep(int(res.headers.get("Retry-After", 30)))
            res.close()
        except (requests.ConnectionError, requests.Timeout):
            if i == 2:
                raise
        time.sleep(2**i)


def fetch(name, cache):
    path = cache / name
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    try:
        with get(name) as res:
            if res.status_code != 200:
                raise ValueError(f"Incomplete response: {res.status_code}")
            with part.open("wb") as dst:
                for chunk in res.iter_content(1024 * 1024):
                    dst.write(chunk)
        read_header(part)
        part.replace(path)
    finally:
        part.unlink(missing_ok=True)
    return path


def read_header(path):
    with path.open("rb") as f:
        return parse_header(f, path)


def parse_header(f, path):
    if f.readline().strip() != b"ply":
        raise ValueError(f"Not a PLY: {path}")
    props, count, fmt = [], None, None
    for _ in range(100):
        line = f.readline(2048).decode("ascii").strip().split()
        if line[:1] == ["format"]:
            fmt = line[1]
        elif line[:1] == ["element"]:
            if line[1] != "vertex":
                raise ValueError(f"Unexpected element: {line}")
            count = int(line[2])
        elif line[:1] == ["property"]:
            props.append((line[2], line[1]))
        elif line == ["end_header"]:
            if not count or not {"x", "y", "z", "red", "green", "blue"} <= {k for k, _ in props}:
                break
            return fmt, count, props, f.tell()
    raise ValueError(f"Invalid PLY header: {path}")


def audit(output):
    names = sorted(member(i,f"{prefix}pp{j}") for i,n in enumerate(COUNTS,1)
                   for j in range(1,n+1) for prefix in ("","segment"))
    def one(name):
        with get(name, {"Range":"bytes=0-1023"}) as res:
            if res.status_code != 206:
                raise ValueError(f"Expected a range response for {name}")
            fmt,n,props,_ = parse_header(io.BytesIO(next(res.iter_content(1024))),name)
            return {"name":name, "bytes":int(res.headers["Content-Range"].split("/")[-1]),
                    "format":"format "+fmt+" 1.0", "vertices":n, "properties":[[t,k] for k,t in props]}
    output.mkdir(parents=True, exist_ok=True)
    checkpoint = output/"aero-audit.part"
    found = json.loads(checkpoint.read_text()) if checkpoint.exists() else {}
    errors = []
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = {pool.submit(one,name):name for name in names if name not in found}
        for job in as_completed(jobs):
            try:
                found[jobs[job]] = job.result()
            except requests.RequestException as exc:
                errors.append(str(exc))
    if errors:
        checkpoint.write_text(json.dumps(found))
        raise RuntimeError(f"{len(errors)} header(s) unavailable. Re-run --audit-release to resume: {errors[0]}")
    files = [found[n] for n in names]
    (output/"aero-release-v9.json").write_text(json.dumps({"version":9,
        "scope":"Official HTTP Range reads of every PLY header; no inferred coordinates or labels.",
        "files":files}, indent=2)+"\n")
    checkpoint.unlink(missing_ok=True)
    print(f"Verified {len(files)} PLY headers ({sum(f['bytes'] for f in files):,} bytes in full files).")


def read(path):
    fmt, n, props, offset = read_header(path)
    dt = np.dtype([(k, {"double": "<f8", "float": "<f4", "uchar": "u1"}[t]) for k, t in props])
    if fmt == "binary_little_endian":
        if path.stat().st_size != offset + n * dt.itemsize:
            raise ValueError(f"Unexpected PLY size: {path}")
        arr = np.memmap(path, dtype=dt, mode="r", offset=offset, shape=(n,))
    elif fmt == "ascii":
        with path.open("rb") as f:
            f.seek(offset)
            arr = np.loadtxt(f, dtype=dt, ndmin=1)
        if len(arr) != n:
            raise ValueError(f"Vertex count mismatch: {path}")
    else:
        raise ValueError(f"Unsupported PLY encoding: {fmt}")
    with path.open("rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    return arr, {"file": path.name, "encoding": fmt, "vertices": n, "properties": props,
                 "bytes": path.stat().st_size, "sha256": sha}


def columns(arr, keys):
    return np.column_stack([arr[k] for k in keys])


def basis(xyz):
    """Estimate display-only local plane, with positive tail above its surface."""
    center = xyz.mean(axis=0)
    _, vecs = np.linalg.eigh(np.cov((xyz - center).T))
    up = vecs[:, 0]
    h = (xyz - center) @ up
    if np.quantile(h, .995) - np.median(h) < np.median(h) - np.quantile(h, .005):
        up = -up
    right = vecs[:, -1]
    if right[np.abs(right).argmax()] < 0:
        right = -right
    return np.stack([right, np.cross(up, right), up])


def project_preview(xyz, rgb, axes, path):
    q = xyz @ axes.T
    screen = np.column_stack([q[:, 0], -.79 * q[:, 1] - .61 * q[:, 2]])
    d = -.61 * q[:, 1] + .79 * q[:, 2]
    lo, hi = np.min(screen, axis=0), np.max(screen, axis=0)
    px = ((screen - (lo + hi) / 2) * min(590 / max(hi[0]-lo[0], 1), 350 / max(hi[1]-lo[1], 1))
          + [320, 192]).round().astype(int)
    order = np.argsort(d)
    buf = np.empty((384, 640, 3), dtype=np.uint8)
    buf[:] = [16, 23, 30]
    for dx, dy in [(0, 0), (1, 0), (0, 1), (1, 1)]:
        buf[px[order, 1]+dy, px[order, 0]+dx] = rgb[order]
    Image.fromarray(buf).save(path, quality=87)


def process(area, patch, paths, output):
    g, gm = read(paths[0])
    s, sm = read(paths[1])
    for meta in (gm, sm):
        meta["url"] = url(member(area, meta["file"][:-4]))
    seed = 1000 * area + patch
    idx = np.random.default_rng(seed).choice(len(g), size=min(len(g), SIZES[-1]), replace=False)
    geo = g[idx]
    xyz, rgb = columns(geo, "xyz"), columns(geo, ("red", "green", "blue"))
    if not np.isfinite(xyz).all():
        raise ValueError("Non-finite samples")
    if len(g) == len(s) and all(np.array_equal(g[k], s[k]) for k in "xyz"):
        si, method, maxdist = idx, "Identical XYZ row order, verified across both files", 0.
    else:
        dist, si = cKDTree(columns(s, "xyz")).query(xyz, k=1, workers=2)
        method, maxdist = "Nearest source label vertex in XYZ (k=1)", float(dist.max())
    label_rgb = columns(s[si], ("red", "green", "blue")).astype(np.int32)
    delta = label_rgb[:, None, :] - np.array(PALETTE, dtype=np.int32)
    label = (delta ** 2).sum(axis=2).argmin(axis=1).astype("u1")
    lo = np.array([float(g[k].min()) for k in "xyz"])
    hi = np.array([float(g[k].max()) for k in "xyz"])
    origin = (lo + hi) / 2
    local = xyz - origin
    axes = basis(local)
    heights = local @ axes[2]
    hull = np.empty((0, 2))
    for j in range(0, len(g), 200000):
        projected = (columns(g[j:j+200000], "xyz") - origin) @ axes[:2].T
        points = np.vstack([hull, projected])
        hull = points[ConvexHull(points).vertices]
    footprint = float(ConvexHull(hull).volume)
    id_ = f"aero-{area}-{patch}"
    output.mkdir(parents=True, exist_ok=True)
    base = "/data/aero/" + id_
    project_preview(local, rgb, axes, output / (id_+".jpg"))
    packed = np.zeros(len(idx), dtype=[("xyz","<f4",3),("rgb","u1",3),("label","u1"),("normal","i1",3),("valid","u1")])
    packed["xyz"], packed["rgb"], packed["label"] = local, rgb, label
    normal_source = None
    for samples, meta in [(geo, gm), (s[si], sm)]:
        if all(k in samples.dtype.names for k in ("nx","ny","nz")):
            n = columns(samples, ("nx","ny","nz"))
            lengths = np.linalg.norm(n, axis=1)
            valid = np.isfinite(lengths) & (lengths > 1e-8)
            packed["normal"][valid] = np.rint(n[valid] / lengths[valid,None] * 127).astype("i1")
            packed["valid"][valid] = 1
            normal_source = meta["file"]
            break
    levels, start = [], 0
    for end in SIZES:
        end = min(end, len(idx))
        if end > start:
            suffix = f"-{end}.bin"
            packed[start:end].tofile(output / (id_+suffix))
            levels.append({"url": base+suffix, "points": end-start, "total": end})
        start = end
    return {"id": id_, "title": f"Area {area} · Patch {patch}", "event": "Hurricane Ian (2022)",
            "region": "Florida, USA", "thumbnail": base+".jpg", "stats": {"pointCount": len(g), "pointDensity":len(g)/footprint},
            "modalities": ["RGB point cloud", "3D semantic annotations"], "tags": ["post-disaster", "UAV", "SfM/MVS"],
            "quality": "Approximate scale; sampled geometry", "source": RELEASE, "area": area, "patch": patch,
            "levels": levels, "origin": origin.tolist(), "bounds": [lo.tolist(), hi.tolist()],
            "displayBasis": axes.tolist(), "sampleClassCounts": np.bincount(label, minlength=5).tolist(),
            "raw": [gm, sm], "labelJoin": method, "maxSampleJoinDistance": maxdist,
            "offPaletteSampleColors": int(np.count_nonzero((label_rgb != np.array(PALETTE)[label]).any(axis=1))),
            "sampleSeed": seed, "recordBytes":20, "projectedFootprintM2":footprint,
            "fitBounds":[(local @ axes.T).min(axis=0).tolist(),(local @ axes.T).max(axis=0).tolist()],
            "heightLimits": np.quantile(heights,[.02,.98]).tolist(),
            "normalSource":normal_source, "validNormalCount":int(packed["valid"].sum())}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--all", action="store_true", help="Process all 64 release pairs (one pair on disk at a time)")
    p.add_argument("--missing", action="store_true", help="Skip previously packaged patches whose chunks and preview exist")
    p.add_argument("--audit-release", action="store_true", help="Inspect v9 headers for all 128 PLYs without downloading their contents")
    p.add_argument("--pairs", nargs="+", metavar="AREA:PATCH", help="Explicit patches, e.g. 1:1 8:1")
    p.add_argument("--input", type=Path, help="Read an extracted local release containing Area_*/ instead of downloading")
    p.add_argument("--cache", type=Path, default=ROOT / "data" / "aero" / "aero-source")
    p.add_argument("--keep-raw", action="store_true", help="Retain downloaded PLYs (21.2GB for --all)")
    p.add_argument("--output", type=Path, default=ROOT / "data" / "aero")
    args = p.parse_args()
    if args.audit_release:
        audit(args.output)
        return
    pairs = [(i, j) for i, count in enumerate(COUNTS, 1) for j in range(1, count+1)] if args.all else SELECTED
    if args.pairs:
        pairs = [tuple(map(int, x.split(":"))) for x in args.pairs]
    if any(len(x) != 2 or not 1 <= x[0] <= 8 or not 1 <= x[1] <= COUNTS[x[0]-1] for x in pairs):
        p.error("Unknown release area/patch")
    mf = args.output / "manifest.json"
    scenes = {s["id"]:s for s in json.loads(mf.read_text())["scenes"]} if mf.exists() else {}
    audit_file = args.output / "aero-release-v9.json"
    audit_meta = {}
    if audit_file.is_file():
        files = json.loads(audit_file.read_text())["files"]
        audit_meta = {"releaseHeaders":"/data/aero/aero-release-v9.json",
                      "releaseGeometryPointCount":sum(f["vertices"] for f in files if "/pp" in f["name"]),
                      "releasePlyBytes":sum(f["bytes"] for f in files)}
    for area, patch in pairs:
        previous = scenes.get(f"aero-{area}-{patch}")
        if args.missing and previous and previous.get("recordBytes") == 20:
            assets = [args.output / Path(x["url"]).name for x in previous["levels"]]
            if all(a.is_file() and a.stat().st_size == x["points"]*20 for a,x in zip(assets,previous["levels"])) and (args.output / Path(previous["thumbnail"]).name).is_file():
                continue
        paths, fetched = [], []
        for stem in [f"pp{patch}", f"segmentpp{patch}"]:
            if args.input:
                path = args.input / f"Area_{area}" / f"{stem}.ply"
            else:
                name = member(area, stem)
                existed = (args.cache / name).exists()
                path = fetch(name, args.cache)
                if not existed:
                    fetched.append(path)
            paths.append(path)
        scene = process(area, patch, paths, args.output)
        if audit_meta:
            scene["releaseHeaders"] = audit_meta["releaseHeaders"]
        for file, data in zip(paths, scene["raw"]):
            if (args.keep_raw or file not in fetched) and file.resolve().is_relative_to(args.output.resolve()):
                data["localUrl"] = "/data/aero/" + file.resolve().relative_to(args.output.resolve()).as_posix()
        scenes[scene["id"]] = scene
        manifest = {"id":"aero", "title":"3DAeroRelief", "source": RELEASE, "repository": REPO, "paper": PAPER,
                    "description":"Florida after Hurricane Ian: UAV photogrammetry and projected, manually refined semantic annotations.",
                    "license":"CC0 (dataset)", "credit":"Nhut Le, Ehsan Karimi & Maryam Rahnemoonfar",
                    "releaseScenes":sum(COUNTS), "releaseAreas":8, "releaseVersion":9,
                    "classes":[dict(id=i, name=n, rgb=c) for i,(n,c) in enumerate(zip(NAMES,PALETTE))],
                    **audit_meta, "capabilities":{"rgb":True,"pointCloud":True,"semanticLabels":True,"measurements":True,
                                    "clipping":True,"cameraSync":True,"savedViewpoints":True,"relativeHeight":True,
                                    "regionSelection":True,"nativeNormals":any(s["validNormalCount"] for s in scenes.values()),
                                    "prePost":False,"cameraPoses":False},
                    "scenes": sorted(scenes.values(), key=lambda s:(s["area"],s["patch"]))}
        temp = mf.with_suffix(".part")
        temp.write_text(json.dumps(manifest, indent=2, allow_nan=False)+"\n")
        temp.replace(mf)
        if not args.keep_raw and not args.input:
            for path in fetched:
                path.unlink()
        print(f'{scene["title"]}: {scene["stats"]["pointCount"]:,} source points; {scene["levels"][-1]["total"]:,} packaged',flush=True)


if __name__ == "__main__":
    main()

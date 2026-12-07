"""Install the six original A-7 flight videos: .venv/bin/python adapters/a7_originals.py

Sequential bounded HTTP ranges, with existing range caches reused. No copy of
the ZIP or new range cache is needed. Only complete, verified members are served.
"""
import hashlib
import json
import os
import subprocess
import time
import zlib
from datetime import date

import requests

from a7 import BASE, CACHE, DIR, HTTP, SIZE, SOURCE, URL, index, probe

OUT = DIR / "originals"
WORK = CACHE / "originals-stage"
BLOCK = 32_000_000
PREFIX = BASE + "originals/"


def transfer(start, end, fp):
    length = end - start + 1
    target = fp.tell()
    for attempt in range(3):
        delay = 4 * 2**attempt
        try:
            with HTTP.get(URL, params={"a7range": f"{start}-{end}"},
                          headers={"Range": f"bytes={start}-{end}", "Accept-Encoding": "identity"},
                          timeout=(12, 60), stream=True) as response:
                retry = response.headers.get("Retry-After", "")
                if retry.isdigit():
                    delay = max(delay, int(retry))
                response.raise_for_status()
                if (response.status_code != 206 or
                        response.headers.get("Content-Range") != f"bytes {start}-{end}/{SIZE}"):
                    raise ValueError("Archive server did not honor byte range")
                for chunk in response.iter_content(1024 * 1024):
                    if fp.tell() + len(chunk) > target + length:
                        raise ValueError("Oversized range response")
                    fp.write(chunk)
                if fp.tell() != target + length:
                    raise IOError("Short range response")
                return
        except (requests.RequestException, IOError):
            fp.seek(target)
            fp.truncate()
            if attempt == 2 or delay > 60:
                raise
            time.sleep(delay)


def fetch(f, dest):
    start, end = f["start"], f["start"] + f["size"]
    ranges = []
    for p in CACHE.glob("*-*.bytes"):
        lo, hi = map(int, p.stem.split("-"))
        if start <= hi and lo < end and p.stat().st_size == hi-lo+1:
            ranges.append((lo, hi+1, p))
    with dest.open("wb") as fp:
        pos = start
        while pos < end:
            cached = [(hi, p, lo) for lo, hi, p in ranges if lo <= pos < hi]
            if cached:
                hi, p, lo = max(cached)
                stop = min(end, hi, pos+BLOCK)
                with p.open("rb") as src:
                    src.seek(pos-lo)
                    data = src.read(stop-pos)
                    if len(data) != stop-pos:
                        raise IOError("Short cached range")
                    fp.write(data)
            else:
                stop = min([end, pos+BLOCK] + [lo for lo, _, _ in ranges if lo > pos])
                transfer(pos, stop-1, fp)
            pos = stop


def publish_json(name, data, indent=None):
    stage = WORK / name
    stage.write_text(json.dumps(data, ensure_ascii=False, indent=indent) + "\n")
    os.replace(stage, OUT/name)


def verify(name, f, path):
    crc, sha = 0, hashlib.sha256()
    with path.open("rb") as fp:
        for block in iter(lambda: fp.read(1024*1024), b""):
            crc = zlib.crc32(block, crc)
            sha.update(block)
    if path.stat().st_size != f["size"] or f"{crc:08x}" != f["crc"]:
        raise ValueError(f"{name}: ZIP member size or CRC mismatch")
    meta = probe(path)
    stream = next(s for s in meta["streams"] if s["codec_type"] == "video")
    result = subprocess.run(["ffprobe", "-v", "error", "-threads", "2", "-select_streams", "v:0",
                             "-show_frames", "-show_entries", "frame=best_effort_timestamp_time",
                             "-of", "json", str(path)], capture_output=True, check=True)
    if result.stderr:
        raise ValueError(result.stderr.decode()[:500])
    raw = [float(row["best_effort_timestamp_time"]) for row in json.loads(result.stdout)["frames"]]
    pts = [round(t-raw[0], 6) for t in raw]
    if not pts or len(pts) != int(stream["nb_frames"]) or any(a >= b for a,b in zip(pts, pts[1:])):
        raise ValueError(f"{name}: inconsistent frame timestamps")
    filename = name.split("/")[-1]
    ptsfile = filename.replace(".mp4", "-pts.json")
    meta["format"]["filename"] = filename
    row = dict(date=date.fromisoformat(filename[3:11]).isoformat(), name=filename, member=name,
               url=PREFIX+filename, originalUrl=URL, sourceStart=0, frames=len(pts), pts=PREFIX+ptsfile,
               fps=stream["avg_frame_rate"], size=f["size"], duration=float(stream["duration"]),
               evidence=dict(zipCRC32=f["crc"], sha256=sha.hexdigest(), archiveByteStart=f["start"],
                             archiveByteEnd=f["start"]+f["size"]-1, ffprobe=meta))
    publish_json(ptsfile, pts)
    return row


def main():
    OUT.mkdir(exist_ok=True, parents=True)
    WORK.mkdir(exist_ok=True, parents=True)
    entries = {n:f for n,f in index().items() if n.startswith("Videos/") and n.endswith(".mp4")}
    if len(entries) != 6:
        raise ValueError("Unexpected source inventory")
    manifest = OUT/"index.json"
    videos = json.loads(manifest.read_text())["videos"] if manifest.exists() else []
    videos = [v for v in videos if (OUT/v["name"]).is_file() and
              (OUT/v["name"]).stat().st_size == v["size"] and (OUT/v["pts"].split("/")[-1]).is_file()]

    def save(reason):
        missing = [dict(member=n, size=f["size"], reason=reason) for n,f in entries.items()
                   if not any(v["member"] == n for v in videos)]
        publish_json("index.json", dict(source=SOURCE, archiveUrl=URL,
                     attribution="Jorge P. Galve, Jose Luis Perez-Garcia, José Miguel Gómez-López, Patricia Ruano",
                     license="https://creativecommons.org/licenses/by/4.0/", videos=sorted(videos, key=lambda v:v["date"]),
                     notInstalled=missing), 2)

    save("Not installed")
    for name in sorted(entries, key=lambda n: ("20210312" not in n, entries[n]["size"])):
        if any(v["member"] == name for v in videos):
            continue
        dest = OUT/name.split("/")[-1]
        stage = WORK/(dest.name+".part")
        try:
            if not dest.exists():
                fetch(entries[name], stage)
            row = verify(name, entries[name], dest if dest.exists() else stage)
            if not dest.exists():
                os.replace(stage, dest)
            videos.append(row)
            save("Not installed")
            print("Verified", name, flush=True)
        except Exception as exc:
            save(f"Installation stopped at {name}: {exc}")
            raise
        finally:
            stage.unlink(missing_ok=True)


if __name__ == "__main__":
    main()

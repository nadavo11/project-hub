"""Discover NOAA .geom footprints without downloading multi-GB uncompressed flight TARs.

Optional discovery tool. The importer pins selected member ranges, so ordinary
rebuilds don't need to repeat this crawl. Cache is private (not served).
"""
import argparse
import json
from pathlib import Path
import tarfile

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


BASE = "https://noaa-eri-pds.s3.amazonaws.com/2022_Hurricane_Ian/downloads/"
ROOT = Path(__file__).resolve().parents[1]


def walk(flight, limit):
    dest = ROOT / ".florida-cache" / f"{flight}-index.jsonl"
    dest.parent.mkdir(exist_ok=True)
    rows = [json.loads(x) for x in dest.read_text().splitlines()] if dest.exists() else []
    pos = rows[-1]["next"] if rows else 0
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=Retry(total=4, backoff_factor=1,
                                                            status_forcelist=[429, 500, 502, 503, 504])))
    url = BASE + flight + "_jpgs.tar"
    with dest.open("a", buffering=1) as out:
        while len(rows) < limit:
            end = pos + 16383
            r = session.get(url, headers={"Range": f"bytes={pos}-{end}"}, timeout=20, stream=True)
            if r.status_code != 206 or not r.headers["Content-Range"].startswith(f"bytes {pos}-"):
                r.close()
                raise ValueError("Archive did not serve requested offset")
            buf = r.content
            start = pos
            while pos - start + 512 <= len(buf):
                i = pos - start
                if not buf[i:i+512].strip(b"\0"):
                    return
                info = tarfile.TarInfo.frombuf(buf[i:i+512], "utf8", "strict")
                row = dict(name=info.name, offset=pos+512, size=info.size)
                if info.name.endswith(".geom"):
                    if i+512+info.size > len(buf):
                        break
                    text = buf[i+512:i+512+info.size].decode()
                    vals = dict(ln.split(": ", 1) for ln in text.splitlines() if ": " in ln)
                    row["corners"] = [[float(vals[c+"_lon"]), float(vals[c+"_lat"])]
                                      for c in ("ul", "ur", "lr", "ll")]
                    row["center"] = [float(vals["ref_point_lon"]), float(vals["ref_point_lat"])]
                pos += 512 + (info.size+511)//512*512
                row["next"] = pos
                out.write(json.dumps(row)+"\n")
                rows.append(row)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("flight", choices=["20220930d", "20220929a"])
    p.add_argument("--limit", type=int, default=7000)
    args = p.parse_args()
    walk(args.flight, args.limit)

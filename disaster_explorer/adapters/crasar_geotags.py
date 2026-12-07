"""Read raster extent metadata, never image payloads, from the pinned CRASAR tree."""
import json
import struct
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

import requests

ROOT = Path(__file__).resolve().parents[1]
REV = "5b7d32ca39ec441edcf79390c04ff61a34763417"
HF = "https://huggingface.co/datasets/CRASAR/CRASAR-U-DROIDs"
CACHE = ROOT / ".crasar-cache"


def tags(entry):
    """Read the first image directory and only its georeferencing/size fields."""
    path, size = entry["path"], entry["size"]
    local = CACHE / path
    if local.exists() and local.stat().st_size != size:
        raise ValueError(f"{local}: size differs from pinned tree")
    dest = CACHE / "split-audit" / REV / (path + ".json")
    if dest.exists():
        return json.loads(dest.read_text())
    chunks = {}

    def read(start, length):
        for pos, buf in chunks.items():
            if pos <= start and start + length <= pos + len(buf):
                return buf[start-pos:start-pos+length]
        assert 0 <= start < size and 0 < length <= 16384
        n = min(size - start, max(length, 4096))
        if local.exists():
            with local.open("rb") as f:
                f.seek(start)
                data = f.read(n)
        else:
            last = start+n-1
            # A cache keyed by URL alone must not serve another offset.
            url = f"{HF}/resolve/{REV}/{quote(path)}?range={start}-{last}"
            with requests.get(url, headers={"Range": f"bytes={start}-{last}"},
                              stream=True, timeout=60) as response:
                response.raise_for_status()
                if (response.status_code != 206 or response.headers.get("Content-Range")
                        != f"bytes {start}-{last}/{size}"):
                    raise OSError(f"{path}: refused unbounded or incorrect range")
                data = response.raw.read(n)
        assert len(data) == n
        chunks[start] = data
        return data[:length]

    head = read(0, 16)
    order = {b"II": "<", b"MM": ">"}[head[:2]]
    def unpack(fmt, buf):
        return struct.unpack(order + fmt, buf)
    version, = unpack("H", head[2:4])
    assert version in (42, 43)
    big = version == 43
    offset, = unpack("Q" if big else "I", head[8:16] if big else head[4:8])
    n_count, step = (8, 20) if big else (2, 12)
    count, = unpack("Q" if big else "H", read(offset, n_count))
    directory = read(offset+n_count, count*step)
    out = {}
    for i in range(count):
        tag, typ, n, field = unpack("HHQ8s" if big else "HHI4s", directory[step*i:step*(i+1)])
        if tag not in (256, 257, 306, 33550, 33922, 34264, 34735):
            continue
        fmt = {2: "s", 3: "H", 4: "I", 12: "d", 16: "Q"}[typ]
        length = struct.calcsize(order+fmt)*n
        value = field[:length] if length <= len(field) else read(unpack("Q" if big else "I", field)[0], length)
        out[str(tag)] = (value.rstrip(b"\0").decode() if typ == 2 else list(unpack(str(n)+fmt, value)))
    dest.parent.mkdir(exist_ok=True, parents=True)
    dest.write_text(json.dumps(out))
    return out


def load_tags(entries):
    def safe_tags(entry):
        try:
            return tags(entry)
        except (OSError, requests.RequestException):
            # Missing/unverifiable bounds must not be counted as disjoint.
            return None
    with ThreadPoolExecutor(6) as pool:
        return dict(zip((e["path"] for e in entries), pool.map(safe_tags, entries), strict=True))

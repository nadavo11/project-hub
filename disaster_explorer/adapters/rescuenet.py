"""Import original RGB/mask members of the authors' Figshare v1 training ZIP by range."""
import argparse
from datetime import datetime
import hashlib
import io
import json
import math
from pathlib import Path
import re
import zlib
from xml.etree import ElementTree
import zipfile

import requests
from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/rescuenet"
SCENE = "michael-train"
ARTICLE = "https://api.figshare.com/v2/articles/22825511/versions/1"
DOI = "https://doi.org/10.6084/m9.figshare.22825511.v1"
NOTE = "https://doi.org/10.6084/m9.figshare.22826606.v1"
PAPER = "https://doi.org/10.1038/s41597-023-02799-4"
REPO = "https://github.com/BinaLab/RescueNet-A-High-Resolution-Post-Disaster-UAV-Dataset-for-Semantic-Segmentation"
SIZE = 18699171789
MD5 = "7ab79503e940de6301098a01a035a62f"
URL = "https://ndownloader.figshare.com/files/40581458"
CLASSES = ["Background", "Water", "Building: no damage", "Building: minor damage",
           "Building: major damage", "Building: total destruction", "Vehicle",
           "Road: clear", "Road: blocked", "Tree", "Pool"]


class RangeFile(io.RawIOBase):
    """Seekable, strictly bounded range reader. Never accepts a full-archive response."""

    def __init__(self):
        self.pos = 0
        self.session = requests.Session()

    def close(self):
        self.session.close()
        super().close()

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        pos = [0, self.pos, SIZE][whence] + offset
        if not 0 <= pos <= SIZE:
            raise OSError("Seek outside archive")
        self.pos = pos
        return pos

    def read(self, size=-1):
        size = min(SIZE - self.pos, size if size >= 0 else SIZE)
        if not size:
            return b""
        if size > 16 * 1024**2:
            raise ValueError("Oversized archive range")
        end = self.pos + size - 1
        with self.session.get(URL, params={"range": f"{self.pos}-{end}"},
                              headers={"Range": f"bytes={self.pos}-{end}", "Accept-Encoding": "identity"},
                              stream=True, timeout=45) as r:
            if (r.status_code != 206 or r.headers.get("Content-Range") != f"bytes {self.pos}-{end}/{SIZE}"
                    or int(r.headers.get("Content-Length", -1)) != size):
                raise ValueError("Server refused exact train archive range")
            data = r.raw.read(size)
        if len(data) != size:
            raise IOError("Incomplete archive range")
        self.pos += size
        return data


def train_members(entries):
    pairs = {}
    for info in entries:
        if info.is_dir():
            continue
        rgb = re.fullmatch(r"train-org-img/(\d+)\.jpg", info.filename)
        mask = re.fullmatch(r"train-label-img/(\d+)_lab\.png", info.filename)
        if not (rgb or mask):
            raise ValueError("Unexpected member outside official train namespaces")
        key, kind = (rgb or mask)[1], "image" if rgb else "mask"
        pair = pairs.setdefault(key, {})
        if kind in pair or info.file_size > 16 * 1024**2:
            raise ValueError("Duplicate or oversized member")
        pair[kind] = info
    if len(pairs) != 3595 or not all(set(v) == {"image", "mask"} for v in pairs.values()):
        raise ValueError("Native train RGB/mask inventory does not match descriptor")
    return pairs


def dms(value, ref, axis):
    if value is None or ref not in (("N", "S") if axis == "lat" else ("E", "W")):
        return None
    d, m, s = map(float, value)
    n = d + m / 60 + s / 3600
    if not (0 <= m < 60 and 0 <= s < 60 and d >= 0 and n <= (90 if axis == "lat" else 180)):
        raise ValueError("Invalid EXIF coordinate")
    return round(-n if ref in ("S", "W") else n, 9)


def metadata(image):
    exif = image.getexif()
    gps, cam = exif.get_ifd(34853), exif.get_ifd(34665)
    lat, lon = dms(gps.get(2), gps.get(1), "lat"), dms(gps.get(4), gps.get(3), "lon")
    xmp = {}
    packet = image.info.get("xmp")
    if not packet:
        packet = next((v.split(b"\0", 1)[1] for kind, v in image.applist
                       if kind == "APP1" and v.startswith(b"http://ns.adobe.com/xap/1.0/\0")), None)
    if packet:
        fields = {"AbsoluteAltitude", "RelativeAltitude", "GimbalRollDegree", "GimbalYawDegree",
                  "GimbalPitchDegree", "FlightRollDegree", "FlightYawDegree", "FlightPitchDegree",
                  "CalibratedFocalLength", "CalibratedOpticalCenterX", "CalibratedOpticalCenterY",
                  "GpsLatitude", "GpsLongitude", "GpsLongtitude", "GPSLatitude", "GPSLongitude"}
        for el in ElementTree.fromstring(packet.rstrip(b"\0")).iter():
            for key, value in el.attrib.items():
                tag = key.split("}")[-1]
                if key == "{http://www.dji.com/drone-dji/1.0/}" + tag and tag in fields:
                    n = float(value)
                    if not math.isfinite(n):
                        raise ValueError("Nonfinite XMP field")
                    xmp[tag] = n
                elif key in ("{http://ns.adobe.com/xap/1.0/}CreateDate", "{http://ns.adobe.com/xap/1.0/}ModifyDate"):
                    xmp[tag] = value
    stamp = cam.get(36867)
    if stamp:
        datetime.strptime(stamp, "%Y:%m:%d %H:%M:%S")
    return dict(cameraModel=str(exif.get(272, "")).strip("\0 "), dateTimeOriginal=stamp,
                offsetTimeOriginal=cam.get(36881), latitude=lat, longitude=lon,
                gpsAltitudeM=(float(gps[6]) * (-1 if gps.get(5) in (1, b"\x01") else 1)
                              if 6 in gps and gps.get(5) in (0, 1, b"\0", b"\x01") else None),
                focalLengthMm=float(cam[37386]) if 37386 in cam else None, xmp=xmp)


def checked_member(archive, info, dest):
    b = dest.read_bytes() if dest.is_file() else b""
    if len(b) != info.file_size or zlib.crc32(b) != info.CRC:
        b = archive.read(info)
    return b


def build():
    for url in (ARTICLE, ARTICLE.removesuffix("/versions/1")):
        try:
            r = requests.get(url, timeout=15)
            r.raise_for_status()
            break
        except requests.RequestException:
            if url != ARTICLE:
                raise
    article = r.json()
    [src] = article["files"]
    if (article["version"], article["title"], src["download_url"], src["size"], src["computed_md5"]) != (
            1, "RescueNet Semantic Segmentation Train Set", URL, SIZE, MD5):
        raise ValueError("Official training release identity changed")
    frames = []
    dest = OUT / SCENE
    dest.mkdir(parents=True, exist_ok=True)
    with RangeFile() as remote, zipfile.ZipFile(remote) as archive:
        pairs = train_members(archive.infolist())
        for key in sorted(pairs, key=int)[:8]:
            row = {"id": key}
            assets = {}
            for kind in ("image", "mask"):
                info = pairs[key][kind]
                file = dest / Path(info.filename).name
                b = checked_member(archive, info, file)
                with Image.open(io.BytesIO(b)) as im:
                    im.load()
                    if kind == "image":
                        if im.format not in ("JPEG", "MPO") or im.mode != "RGB" or im.getexif().get(274, 1) != 1:
                            raise ValueError("Unexpected JPEG encoding or EXIF rotation")
                        row.update(width=im.width, height=im.height, container=im.format, metadata=metadata(im))
                    else:
                        if (im.format != "PNG" or im.mode not in ("L", "P")
                                or im.size != (row["width"], row["height"])):
                            raise ValueError("Unexpected native mask geometry or encoding")
                        if im.mode != "L":
                            raise ValueError("Viewer expects greyscale class IDs, not palette colors")
                        counts = im.histogram()
                        if any(counts[len(CLASSES):]):
                            raise ValueError("Unknown native class ID")
                        row["classPixels"] = counts[:len(CLASSES)]
                row[kind] = f"/data/rescuenet/{SCENE}/{file.name}"
                assets[kind] = dict(member=info.filename, bytes=len(b), crc32=f"{info.CRC:08x}",
                                    sha256=hashlib.sha256(b).hexdigest())
                if not file.is_file() or file.read_bytes() != b:
                    file.write_bytes(b)
            frames.append({**row, "sourceMembers": assets})
    frames.sort(key=lambda f: (f["metadata"]["dateTimeOriginal"] or "Z", int(f["id"])))
    points = [(m["longitude"], m["latitude"]) for f in frames if (m := f["metadata"])["latitude"] is not None
              and m["longitude"] is not None]
    bounds = [min(x for x, y in points), min(y for x, y in points),
              max(x for x, y in points), max(y for x, y in points)] if points else None
    scene = dict(id=SCENE, split="train", title="Hurricane Michael · native damage masks",
                 region="Florida Panhandle, USA", event="Hurricane Michael · October 2018",
                 parent="figshare-22825511-v1", thumbnail=frames[0]["image"],
                 modalities=["UAV RGB stills", "Pixel-level semantic masks", "Embedded camera metadata"],
                 overlapLayers=["original", "labels"], stats={"frameCount": len(frames)},
                 frames=frames, classes=CLASSES, geoBounds=bounds,
                 layerBounds={"original": bounds}, layerBoundsKind={"all": "camera-centers", "original": "camera-centers",
                                                                     "labels": "camera-centers"},
                 geographicEvidence="Bounds enclose embedded EXIF camera centers only. PNG masks have image coordinates, not ground coordinates. No image footprints or registered reference.",
                 selection="Eight smallest numeric IDs among 3,595 one-to-one train pairs; no validation or test archive opened.",
                 order="EXIF DateTimeOriginal (camera clock); numeric ID breaks ties. No flight, continuity or temporal alignment is inferred.")
    manifest = dict(id="rescuenet", title="RescueNet", source=DOI, scenes=[scene],
                    description="Original training JPEGs and single-channel semantic class-ID PNGs.",
                    credit="Maryam Rahnemoonfar, Tashnim Chowdhury and Robin Murphy (2023).",
                    license="Figshare train record: CC0; authors’ repository: CC BY-NC-ND 4.0. Preserve originals; confirm terms before commercial or derivative redistribution.",
                    inventory=dict(train=DOI, validation="https://doi.org/10.6084/m9.figshare.22826369.v1",
                                   test="https://doi.org/10.6084/m9.figshare.22826459.v1", descriptor=NOTE,
                                   publishedCounts={"train":3595, "validation":449, "test":450},
                                   trainArchive={"url":URL, "bytes":SIZE, "publisherMd5":MD5,
                                                 "verification":"Exact HTTP ranges; central directory and selected members’ ZIP CRC32 checked. Full archive MD5 not recomputed."},
                                   paper=PAPER, repository=REPO,
                                   paperContext="Authors report 80 flights at Mexico Beach and other impacted areas, October 11–14, 2018. Not per-image flight assignments."))
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    print(f"{len(frames)} verified train pairs → {OUT / 'manifest.json'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true", help="Fetch bounded ranges from the official training archive.")
    parser.parse_args()
    build()

"""Recreate the bounded A-7 native release sample. From disaster_explorer:

    .venv/bin/pip install 'laspy[lazrs]'
    .venv/bin/python adapters/a7.py

Uses ffmpeg/ffprobe and the standard ingestion dependencies. A disk-backed
cache stores selected ZIP member ranges, never the whole 3.41 GB archive.
The limits below apply even if the server ignores Range. See the generated
scene's inventory for file identities, sampled data and camera caveats.
"""
import io
import json
import struct
import subprocess
import time
import zipfile
import zlib
from pathlib import Path

import laspy
import lazrs
import numpy as np
import rasterio
import requests
from PIL import Image
from pyproj import CRS as Projection, Transformer
from rasterio.transform import from_bounds
from rasterio.warp import reproject, Resampling

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".a7-work"
DIR = ROOT / "data/a7/a7-landslide"
URL = "https://zenodo.org/api/records/14135593/files/A7Failure.zip/content"
SOURCE = "https://zenodo.org/records/14135593"
SIZE = 3409982536
B = (467890, 4066840, 468050, 4066940)
PHASES = {"2020":"IGN LiDAR baseline","2021-03-11":"destabilization · before main collapse",
          "2021-03-12":"first post-collapse survey","2021-03-16":"excavation","2021-03-24":"excavation",
          "2021-03-31":"excavation","2021-04-07":"recovery video only","2021-11-04":"completed slope works"}
W, H = 800, 500
CRS = "EPSG:32630"
TRANSFORM = from_bounds(*B, W, H)
BASE = "/data/a7/a7-landslide/"
HTTP = requests.Session()
total = 0


def dump(path, obj):
    stage=path.with_name(path.name+".partial")
    stage.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")
    stage.replace(path)


def get(start, end):
    """Read an inclusive byte interval; hard cap on retries and aggregate transfer."""
    global total
    length = end - start + 1
    assert 0 <= start <= end < SIZE and length <= 80_000_000
    file = CACHE / f"{start}-{end}.bytes"
    if file.exists() and file.stat().st_size == length:
        return file.read_bytes()
    block = 8_000_000
    if length > 32_000_000:
        return b"".join(get(i,min(i+block-1,end)) for i in range(start,end+1,block))
    for attempt in range(4):
        total += length
        if total > 1_200_000_000:
            raise ValueError("1.2 GB session transfer budget reached")
        try:
            with HTTP.get(URL, params={"a7range": f"{start}-{end}"}, headers={"Range": f"bytes={start}-{end}"}, timeout=(12, 90), stream=True) as r:
                r.raise_for_status()
                if r.status_code != 206 or r.headers["Content-Range"] != f"bytes {start}-{end}/{SIZE}":
                    raise ValueError("Server did not honor bounded range")
                data = r.raw.read(length)
                if len(data) != length:
                    raise IOError("short range")
            file.write_bytes(data)
            return data
        except (requests.RequestException, IOError):
            if attempt == 3:
                raise
            time.sleep(4 * (attempt + 1))


def index():
    tail = 65536
    with zipfile.ZipFile(io.BytesIO(get(SIZE-tail, SIZE-1))) as z:
        entries = {}
        for row in z.infolist():
            if row.is_dir():
                continue
            assert row.compress_type == zipfile.ZIP_STORED and row.flag_bits == 0
            # This specific archive uses no local extra field (validated below).
            name = row.filename.removeprefix("A7Failure/")
            head = row.header_offset + SIZE-tail
            entries[name] = dict(size=row.file_size, crc=f"{row.CRC:08x}",
                                 head=head, start=head + 30 + len(row.filename.encode("ascii")))
        return entries


def member(name, entries):
    f = entries[name]
    data = get(f["head"], f["start"]+f["size"]-1)
    assert data[:4] == b"PK\x03\x04" and data[28:30] == b"\x00\x00"
    data = data[f["start"]-f["head"]:]
    assert zlib.crc32(data) == int(f["crc"], 16)
    return data


def geographic(bounds=B):
    t = Transformer.from_crs(CRS, "EPSG:4326", always_xy=True)
    return list(t.transform_bounds(*bounds))


def raster(name, entries, dem=False):
    raw = member(name, entries)
    with rasterio.io.MemoryFile(raw) as mem, mem.open() as ds:
        assert ds.crs is not None
        dst = np.full((H, W), np.nan, np.float32) if dem else np.zeros((3,H,W), np.uint8)
        if dem:
            reproject(rasterio.band(ds,1), dst, dst_crs=CRS, dst_transform=TRANSFORM,
                      dst_nodata=np.nan, resampling=Resampling.bilinear)
            valid = np.isfinite(dst)
            # Preserve actual sampled elevation, independent of display colors.
            nameout = Path(name).stem
            dst.astype("<f4").tofile(DIR / (nameout+".f32"))
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                dy, dx = np.gradient(dst, .2)
                # Equal horizontal/vertical metres; fixed NW light, 45° elevation.
                incidence=(.5*dx+.5*dy+2**-.5)/np.sqrt(1+dx*dx+dy*dy)
                gray=np.nan_to_num(255*(.15+.85*np.clip(incidence,0,1))).astype(np.uint8)
            Image.fromarray(np.stack([gray,gray,gray,(valid*255).astype(np.uint8)],-1)).save(DIR/(nameout+".png"))
        else:
            reproject(rasterio.band(ds,[1,2,3]), dst, dst_crs=CRS, dst_transform=TRANSFORM, resampling=Resampling.bilinear)
            nameout = Path(name).stem
            Image.fromarray(dst.transpose(1,2,0)).save(DIR/(nameout+".webp"), quality=91)
        source_copy={}
        if not name.startswith("FailureVolumes/"):
            crop=nameout+"-crop.tif"
            with rasterio.open(DIR/crop,"w",driver="GTiff",width=W,height=H,count=1 if dem else 3,
                               dtype=dst.dtype,crs=CRS,transform=TRANSFORM,compress="deflate",
                               predictor=3 if dem else 2,nodata=np.nan if dem else None) as out:
                out.write(dst[None] if dem else dst)
            source_copy["geotiff"]=BASE+crop
        return dict(member=name, srcCRS=str(ds.crs), nativeBounds=list(ds.bounds), nativeSize=[ds.width,ds.height],
                    pixelSize=list(ds.res), image=BASE+nameout+(".png" if dem else ".webp"),
                    **source_copy,
                    **(dict(values=BASE+nameout+".f32", validPixels=int(valid.sum()),
                            elevationRange=[float(np.nanmin(dst)),float(np.nanmax(dst))]) if dem else {}))


def areas(entries):
    features = []
    for name in entries:
        if not name.endswith(".shp"):
            continue
        assert Projection.from_wkt(member(name[:-4]+".prj",entries).decode()).to_epsg()==32630
        data = member(name, entries)
        pos = 100
        while pos < len(data):
            _, words = struct.unpack_from(">II", data, pos)
            p = pos+8
            typ = struct.unpack_from("<i", data,p)[0]
            assert typ == 5
            parts, count = struct.unpack_from("<ii", data,p+36)
            starts = [*struct.unpack_from(f"<{parts}i",data,p+44),count]
            points = np.frombuffer(data, "<f8", count=count*2, offset=p+44+4*parts).reshape(-1,2)
            features.append(dict(name=Path(name).stem.replace("_area",""), member=name,
                                 rings=[points[a:b].round(3).tolist() for a,b in zip(starts,starts[1:])]))
            pos += 8+words*2
    return features


def cloud(name, entries):
    """Sample distributed actual LAZ chunks; no synthesized points or full-cloud download."""
    f = entries[name]
    offset, size = f["start"], f["size"]
    head = get(offset,offset+16383)
    hdr = laspy.LasHeader.read_from(io.BytesIO(head))
    po = hdr.offset_to_point_data
    tablepos = struct.unpack_from("<q",head,po)[0]
    vlr = lazrs.LazVlr(hdr.vlrs.get("LasZipVlr")[0].record_data)
    table = lazrs.read_chunk_table_only(io.BytesIO(get(offset+tablepos,offset+size-1)), vlr)
    boundaries = np.r_[po+8,po+8+np.cumsum([r[1] for r in table])]
    assert boundaries[-1] == tablepos
    samples = []
    # Pick short groups throughout the file rather than biasing to its prefix.
    indices = np.linspace(0,len(table)-2,12,dtype=int)
    for i in indices:
        a,b = map(int,boundaries[i:i+2])
        data = get(offset+a,offset+b-1)
        count = min(vlr.chunk_size(), hdr.point_count-int(i)*vlr.chunk_size())
        buf = bytearray(count*hdr.point_format.size)
        lazrs.decompress_points_with_chunk_table(data,vlr.record_data(),buf,[(count,len(data))])
        arr = np.frombuffer(buf,dtype=hdr.point_format.dtype())
        xyz = np.stack([arr[k] for k in ("X","Y","Z")],-1)*hdr.scales+hdr.offsets
        m = (xyz[:,0]>=B[0])&(xyz[:,0]<B[2])&(xyz[:,1]>=B[1])&(xyz[:,1]<B[3])
        xyz = xyz[m][::max(1,int(m.sum()/300))]
        samples.extend(xyz.round(2).tolist())
    if not samples:
        raise ValueError("Sample misses site")
    out = Path(name).stem+"-xyz.json"
    (DIR/out).write_text(json.dumps(samples,separators=(",",":")))
    parsed = hdr.parse_crs()
    return dict(member=name, nativePoints=int(hdr.point_count), points=len(samples), url=BASE+out,
                nativeCRS=str(parsed) if parsed else None, nativeBounds=[*hdr.mins,*hdr.maxs],
                sampleMethod="Twelve evenly spaced LAZ chunks, clipped to the map grid, stride-sampled per chunk.")


def probe(path):
    return json.loads(subprocess.check_output(["ffprobe","-v","error","-show_format","-show_streams","-of","json",str(path)]))


def video(name, entries):
    """Read container metadata and a bounded prefix of original video packets."""
    f = entries[name]
    offset, size = f["start"], f["size"]
    out = Path(name).stem
    path = CACHE/(out+".mp4")
    with path.open("wb") as fp:
        fp.truncate(size)
        # MP4 from an editor may put the moov/index *after* its payload.
        head = get(offset,offset+1_048_575)
        fp.write(head)
        k = 0
        while k+8 <= size:
            box = head[k:k+16] if k+16 <= len(head) else get(offset+k,offset+min(k+15,size-1))
            n,tag = struct.unpack(">I4s",box[:8])
            if n == 1:
                n = struct.unpack(">Q",box[8:16])[0]
            elif n == 0:
                n = size-k
            if n < 8 or k+n > size:
                raise ValueError("Invalid MP4 box")
            if tag == b"moov" and k+n > len(head):
                assert n < 16_000_000
                fp.seek(k); fp.write(get(offset+k,offset+k+n-1))
            k += n
    meta = probe(path)
    stream = next(s for s in meta["streams"] if s["codec_type"]=="video")
    fps = stream["avg_frame_rate"]
    duration = float(stream["duration"])
    # Decode a small interval following the opening; cap bytes, not just seconds.
    prefix = min(size, max(8_000_000, int(float(meta["format"]["bit_rate"])/8*15)), 42_000_000)
    with path.open("r+b") as fp:
        fp.write(get(offset,offset+prefix-1))
    start = min(3.0,duration/5)
    args=["ffmpeg","-nostdin","-v","error","-xerror","-y","-threads","2","-ss",str(start),"-i",str(path),"-map","0:v:0","-an","-t","6","-vf","scale='min(960,iw)':-2","-threads","2","-c:v","libx264","-crf","21","-pix_fmt","yuv420p","-movflags","+faststart"]
    dest = DIR/(out+"-clip.mp4")
    subprocess.run(args+[str(dest)],check=True)
    web = probe(dest)["streams"][0]
    subprocess.run(["ffmpeg","-nostdin","-v","error","-y","-i",str(dest),"-frames:v","1","-q:v","3",str(DIR/(out+".jpg"))],check=True)
    path.unlink()
    return dict(member=name,url=BASE+dest.name,poster=BASE+out+".jpg",sourceStart=start,
                clipDuration=float(web["duration"]),clipFrames=int(web["nb_frames"]),fps=web["avg_frame_rate"],
                nativeFPS=fps,nativeFrames=int(stream["nb_frames"]),nativeDuration=duration,
                nativeSize=[stream["width"],stream["height"]],streamTypes=[s["codec_type"] for s in meta["streams"]],
                tags=meta["format"].get("tags",{}), streamTags=[s.get("tags",{}) for s in meta["streams"]])


def main():
    CACHE.mkdir(exist_ok=True); DIR.mkdir(parents=True,exist_ok=True)
    entries = index()
    native = {}
    for name in entries:
        fn = (raster if name.startswith("Orthoimages/") and name.endswith(".tif") else
              (lambda n,e:raster(n,e,True)) if name.startswith("DEMs/") and name.endswith(".tif") else
              cloud if name.endswith(".laz") else video if name.endswith(".mp4") else None)
        if not fn:
            continue
        print(name,flush=True)
        cache = CACHE/(Path(name).name+".record.json")
        row=json.loads(cache.read_bytes()) if cache.exists() else {}
        local_urls=[v for v in row.values() if isinstance(v,str) and v.startswith(BASE)]
        if not row or (name.endswith(".tif") and "geotiff" not in row) or not all((ROOT/u.lstrip("/")).is_file() for u in local_urls):
            dump(cache,fn(name,entries))
        native[name] = json.loads(cache.read_bytes())
    document(entries,native)


def document(entries,native):
    release=dict(source=SOURCE,archive="A7Failure.zip",archiveBytes=SIZE,files=entries,
                 counts=dict(files=len(entries), videos=6, orthophotos=6, DEMs=7, LAZ=6, areaShapefiles=3, volumeSurfaces=4),
                 readme=member("readme.md",entries).decode("utf-8-sig"))
    dump(DIR/"release.json",release)
    s=dict(id="a7-landslide",title="A-7 highway · cut-slope failure",region="Granada, southern Spain",
           event="A-7 highway landslide · 11 March 2021",split="unpartitioned",source=SOURCE,
           credit="Galve, Perez-Garcia, Gómez-López & Ruano · CC BY 4.0. Resampled maps, clipped videos and sampled points.",
           grid=dict(crs=CRS,bounds=B,size=[W,H]),bounds=geographic(),epochs=[],areas=areas(entries),
           inventory=BASE+"release.json",referenceContract=BASE+"historical/reference.json",
           modalities=["Drone video","Orthomosaics","DEMs","LAZ point clouds","Failure-area polygons"],
           overlapLayers=["preMap","postMap","geometry","labels"], layerBounds={k:geographic() for k in ["preMap","postMap","geometry"]},
           phaseSource="https://zenodo.org/records/17337810")
    s["originalsIndex"]=BASE+"originals/index.json"
    s["volumeSurfaces"]=[]
    for letter in "ABCD":
        name=f"FailureVolumes/Surface_{letter}.tif"
        (DIR/Path(name).name).write_bytes(member(name,entries))
        surface=raster(name,entries,True)
        s["volumeSurfaces"].append(dict(**surface,letter=letter,url=BASE+Path(name).name))
    for date in ["2020","20210311","20210312","20210316","20210324","20210331","20210407","20211104"]:
        e=dict(date=date if len(date)==4 else f"{date[:4]}-{date[4:6]}-{date[6:]}")
        e["phase"]=PHASES[e["date"]]
        for typ,key in [("Orthoimages/ORTHO_{}.tif","ortho"),("DEMs/MDE_{}.tif","dem"),("PointClouds/{}.laz","cloud"),("Videos/UAV{}.mp4","video")]:
            name=typ.format(date+"_IGN" if date=="2020" and key=="dem" else date)
            if name in native:
                e[key]=native[name]
                if key=="cloud" and e[key].get("nativeCRS")=="None":
                    e[key]["nativeCRS"]=None
        if "cloud" in e and "dem" in e:
            points=np.asarray(json.loads((ROOT/e["cloud"]["url"].lstrip("/")).read_bytes()))
            col=np.floor((points[:,0]-B[0])*W/(B[2]-B[0])).astype(int).clip(0,W-1)
            row=np.floor((B[3]-points[:,1])*H/(B[3]-B[1])).astype(int).clip(0,H-1)
            elevation=np.fromfile(ROOT/e["dem"]["values"].lstrip("/"),"<f4").reshape(H,W)
            dz=np.abs(points[:,2]-elevation[row,col])
            e["cloud"]["demCheck"]=dict(compared=int(np.isfinite(dz).sum()),medianAbsoluteM=float(np.nanmedian(dz)),
                p90AbsoluteM=float(np.nanpercentile(dz,90)))
        s["epochs"].append(e)
    area_xy=np.concatenate([np.asarray(r) for a in s["areas"] for r in a["rings"]])
    s["layerBounds"]["labels"]=geographic([*area_xy.min(0),*area_xy.max(0)])
    contract=DIR/"historical/reference.json"
    frames=[]
    if contract.exists():
        ref=json.loads(contract.read_bytes())
        asset=(ROOT/ref["image"].lstrip("/")).resolve()
        if (asset.is_relative_to(DIR/"historical") and asset.is_file() and
                ref["crs"]==CRS and ref["bounds"]==list(B) and ref["size"]==[W,H]):
            frames.append(dict(id="pnoa-2019",date=ref["date"],date_precision="day",date_source=ref["dateBasis"],
                          url=ref["image"],sensor="PNOA · aerial orthophoto",source_url=ref["source"],credit=ref["credit"]))
    for e in s["epochs"]:
        if "ortho" in e:
            frames.append(dict(id=e["date"],date=e["date"],date_precision="day",date_source="Date in released UAV orthophoto member name",
                               url=e["ortho"]["image"],sensor="UAV orthophoto",source_url=SOURCE,member=e["ortho"]["member"],phase=e["phase"]))
    s["temporalGrid"]=dict(**s["grid"],gsd_m=.2,frames=frames)
    s["stats"]=dict(clipFrames=sum(e["video"]["clipFrames"] for e in s["epochs"] if "video" in e),
                    frameCount=sum(e["video"]["nativeFrames"] for e in s["epochs"] if "video" in e),
                    pointCount=sum(e["cloud"]["nativePoints"] for e in s["epochs"] if "cloud" in e),
                    samplePoints=sum(e["cloud"]["points"] for e in s["epochs"] if "cloud" in e))
    s["thumbnail"]=s["epochs"][2]["ortho"]["image"]
    dump(ROOT/"data/a7/manifest.json",dict(id="a7", title="A-7 highway landslide", source=SOURCE,
         description="Follow a documented cut-slope failure through response footage, repeated terrain surveys and an independent pre-event aerial map.",
         license="CC BY 4.0",credit=s["credit"]+" External pre-event imagery: PNOA 2019 · Sistema Cartográfico Nacional — CC BY 4.0 scne.es.", scenes=[s]))


if __name__=="__main__":
    main()

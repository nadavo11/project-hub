"""Rebuild the CC BY 4.0 Zackenberg river development scene from Zenodo.

Run from disaster_explorer: .venv/bin/python adapters/zackenberg.py
Requires requests, Pillow, numpy, rasterio, pyproj, pyshp and tifffile. Large ZIPs
are accessed by HTTP ranges; .cache contains reusable private source extracts.
"""
import argparse
import concurrent.futures as cf
import hashlib
import io
import json
import math
from pathlib import Path
import random
import re
import struct
import time
import zipfile
import zlib

import requests
from PIL import Image, ExifTags
import numpy as np
import rasterio
from rasterio.io import MemoryFile
from rasterio.transform import from_bounds
from rasterio.warp import reproject, Resampling, transform_bounds
from rasterio.windows import Window
import tifffile
import shapefile
from pyproj import CRS as Projection, Transformer
from rasterio.features import rasterize

ROOT = Path(__file__).resolve().parents[1]
ID = "river-2017"
BASE = ROOT / "data/zackenberg"
OUT = BASE / ID
CACHE = BASE / ".cache"
PREFIX = f"/data/zackenberg/{ID}/"
PAPER = "https://essd.copernicus.org/articles/13/5293/2021/"
RAW, PRODUCTS = "4495282", "4498296"
# North-up window around the published 2017_bridge.shp, metres in WGS84 / UTM 27N.
BOUNDS = (512840,8265072,513032,8265168)
WIDTH, HEIGHT, CRS = 768, 384, "EPSG:32627"
TRANSFORM = from_bounds(*BOUNDS,WIDTH,HEIGHT)


def save(path, obj):
    pending=path.with_suffix(path.suffix+".part")
    pending.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n")
    pending.replace(path)


def endpoint(record, key):
    return f"https://zenodo.org/records/{record}/files/{key}"


def fetch(url, start=None, stop=None):
    for attempt in range(5):
        try:
            headers = {} if start is None else {"Range": f"bytes={start}-{stop-1}"}
            with requests.get(url, headers=headers, stream=True, timeout=(15, 100)) as r:
                r.raise_for_status()
                if start is not None and (r.status_code != 206 or
                        not r.headers.get("Content-Range", "").startswith(f"bytes {start}-{stop-1}/")):
                    raise ValueError(f"Incorrect byte range for {url}: {r.headers}")
                data = r.content
                if start is not None and len(data) != stop-start:
                    raise ValueError("Truncated range")
                return data
        except (requests.RequestException, ValueError):
            if attempt == 4:
                raise
            time.sleep(2**attempt)


class RemoteZip(io.RawIOBase):
    """ZIP64 central directory in one read. Individual member bytes on demand."""
    def __init__(self, record, meta):
        self.url = endpoint(record, meta["key"])
        self.size = meta["size"]
        self.pos = 0
        tail = CACHE / (meta["key"] + ".tail")
        if not tail.exists():
            tail.write_bytes(fetch(self.url, max(0, self.size-1048576), self.size))
        self.tail = tail.read_bytes()
        self.archive = zipfile.ZipFile(self)

    def seek(self, offset, whence=0):
        self.pos = max(0, (0, self.pos, self.size)[whence] + offset)
        return self.pos

    def tell(self):
        return self.pos

    def read(self, n=-1):
        pos = self.pos
        self.pos = min(self.size, self.size if n < 0 else pos+n)
        if self.pos <= pos:
            return b""
        if pos >= self.size-len(self.tail):
            return self.tail[pos-self.size+len(self.tail):self.pos-self.size+len(self.tail)]
        return fetch(self.url, pos, self.pos)

    def entry(self, info):
        offset = info.header_offset
        head = fetch(self.url, offset, min(offset+512, self.size))
        assert head[:4] == b"PK\x03\x04"
        nf, ne = struct.unpack_from("<HH", head, 26)
        return offset + 30 + nf + ne

    def member(self, info):
        offset = info.header_offset
        block = fetch(self.url, offset, min(self.size, offset+info.compress_size+4096))
        assert block[:4] == b"PK\x03\x04"
        nf, ne = struct.unpack_from("<HH", block, 26)
        data = block[30+nf+ne:30+nf+ne+info.compress_size]
        if info.compress_type == 8:
            data = zlib.decompress(data, -15)
        elif info.compress_type != 0:
            raise ValueError(info.compress_type)
        if zlib.crc32(data) != info.CRC or len(data) != info.file_size:
            raise ValueError(f"Member checksum mismatch: {info.filename}")
        return data


def index():
    OUT.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(exist_ok=True)
    archives = {}
    jobs = []
    for record in [RAW, PRODUCTS]:
        path = OUT / f"record-{record}.json"
        if not path.exists():
            path.write_bytes(fetch(f"https://zenodo.org/api/records/{record}"))
        meta = json.loads(path.read_text())
        assert meta["metadata"]["license"]["id"] == "cc-by-4.0"
        jobs.extend((record, f) for f in meta["files"])

    def load(job):
        record, f = job
        if f["size"] < 200_000_000:
            path = CACHE / f["key"]
            if not path.exists():
                path.write_bytes(fetch(endpoint(record, f["key"])))
            assert "md5:" + hashlib.md5(path.read_bytes()).hexdigest() == f["checksum"]
            z = zipfile.ZipFile(path)
        else:
            z = RemoteZip(record, f)
        archive = z.archive if isinstance(z, RemoteZip) else z
        info = archive.infolist()
        print(f["key"], len(info), "archive directory entries", flush=True)
        return f["key"], z

    with cf.ThreadPoolExecutor(max_workers=6) as ex:
        archives.update(ex.map(load, jobs))
    return archives


def raw_photos(key, archive):
    infos = [i for i in archive.archive.infolist() if i.filename.lower().endswith(".jpg")]
    day = key[:10].replace("_", "-")
    def one(i):
        name = f"{day}-{Path(i.filename).parent.name}-{Path(i.filename).name.lower()}"
        path = OUT / name
        if not path.exists():
            path.write_bytes(archive.member(i))
        buf = path.read_bytes()
        assert zlib.crc32(buf) == i.CRC
        with Image.open(path) as im:
            exif = im.getexif()
            photo = exif.get_ifd(ExifTags.IFD.Exif)
            gps = exif.get_ifd(ExifTags.IFD.GPSInfo)
            def coord(ref, tag):
                a, b, c = map(float, gps[tag])
                return (a+b/60+c/3600) * (-1 if gps[ref] in ["S","W"] else 1)
            tags = {k.decode():v.decode() for k,v in re.findall(rb'drone-dji:([\w]+)="([^"]+)"',buf[:100000])}
            row = dict(id=path.stem,date=day,dateTime=photo.get(36867),url=PREFIX+name,
                       sha256=hashlib.sha256(buf).hexdigest(), member=i.filename,
                       source_url=archive.url,width=im.width,height=im.height,model=exif.get(272).strip("\0"),
                       focal_mm=float(photo[37386]),lon=coord(3,4),lat=coord(1,2),
                       gpsAltitudeM=float(gps[6])*(-1 if gps.get(5) in [b"\1",1] else 1),dji=tags)
            thumb = path.stem+"-preview.jpg"
            im.thumbnail((1024,768)); im.convert("RGB").save(OUT/thumb, quality=86)
            row["thumbnail"] = PREFIX+thumb
            return row
    # Contiguous archive block, not a fabricated video or uniformly timed flight.
    start = len(infos)//2
    selected = infos[start:start+4]
    if day=="2017-08-06":
        # Four early-survey frames near the bridge (found by surveying native GNSS headers).
        selected += [i for i in infos if Path(i.filename).name in
                     {f"DJI_{k:04}.JPG" for k in range(62,66)}]
    with cf.ThreadPoolExecutor(max_workers=4) as ex:
        rows = sorted(ex.map(one,selected), key=lambda r:r["dateTime"])
    return {"date":day,"count":len(infos),"frames":rows}


def tile_stop(header):
    """Use the intact *first* source IFD (the publisher appended another at EOF).

    Do not treat undownloaded TIFF blocks as zero. Inflate every source tile up
    through the last tile in the window, including a two-tile safety margin.
    """
    b = bytearray(header)
    n = 8 if b[:4] == b"II+\0" else 4
    b[n:2*n]=(2*n).to_bytes(n,"little")
    with MemoryFile(bytes(b)) as m, m.open() as ds:
        assert ds.crs.to_string()==CRS and ds.transform.a>0 and ds.transform.e<0
        p=tifffile.TiffFile(io.BytesIO(b)).pages[0]
        assert p.is_tiled and p.planarconfig == 1 and p.tilelength==128
        assert len(p.dataoffsets)==math.ceil(ds.width/128)*math.ceil(ds.height/128)
        r, _ = ds.index(BOUNDS[2],BOUNDS[1])
        count = min(len(p.dataoffsets), (r//128+3)*math.ceil(ds.width/128))
        end = max(a+b for a,b in zip(p.dataoffsets[:count],p.databytecounts[:count]))
    return end,n


def warp(ds, bands):
    assert ds.crs.to_string() == CRS
    out = np.full((len(bands),HEIGHT,WIDTH),np.nan,dtype="float32")
    window = ds.window(*BOUNDS)
    # Explicit finite source ROI ensures GDAL cannot read beyond downloaded TIFF data.
    x0=max(0,math.floor(window.col_off)-3); y0=max(0,math.floor(window.row_off)-3)
    x1=min(ds.width,math.ceil(window.col_off+window.width)+3)
    y1=min(ds.height,math.ceil(window.row_off+window.height)+3)
    w=Window(x0,y0,x1-x0,y1-y0)
    for j,k in enumerate(bands):
        reproject(ds.read(k,window=w),out[j],src_transform=ds.window_transform(w),
                  src_crs=ds.crs,src_nodata=ds.nodata,dst_crs=CRS,
                  dst_transform=TRANSFORM,dst_nodata=np.nan,resampling=Resampling.nearest)
    return out


def native_crop(archive, info):
    stem=Path(info.filename).stem
    out=CACHE/(stem+".npz")
    if out.exists():
        with np.load(out) as prior:
            if "_ortho_" not in stem or prior["data"].shape[0]==json.loads(str(prior["metadata"]))["nativeBands"]:
                return
    # Stream the outer DEFLATE just once. Retain only the TIFF prefix needed to
    # make the requested window; the temporary TIFF never contains artificial tiles.
    off=info.header_offset
    path=CACHE/(stem+".part")
    for attempt in range(4):
        try:
            with requests.get(archive.url,headers={"Range":f"bytes={off}-{off+info.compress_size+511}"},
                              stream=True,timeout=(20,120)) as r:
                r.raise_for_status()
                assert r.status_code==206 and r.headers["Content-Range"].startswith(f"bytes {off}-")
                dec=zlib.decompressobj(-15); stop=None
                with path.open("w+b") as f:
                    for block in r.iter_content(512<<10):
                        if not f.tell():
                            assert block[:4]==b"PK\x03\x04"
                            nf,ne=struct.unpack_from("<HH",block,26)
                            block=block[30+nf+ne:]
                        f.write(dec.decompress(block))
                        if stop is None and f.tell()>=6<<20:
                            pos=f.tell(); f.seek(0);stop,n=tile_stop(f.read(6<<20))
                            f.seek(n);f.write((2*n).to_bytes(n,"little"));f.seek(pos)
                        if stop and f.tell()>=stop:break
                    assert stop and f.tell()>=stop
            with rasterio.open(path) as ds:
                bands = list(range(1,ds.count+1)) if "_ortho_" in stem else [1]
                a=warp(ds,bands)
                meta=dict(member=info.filename,archive=archive.url,crs=ds.crs.to_string(),
                          nativeBounds=list(ds.bounds),nativeSize=[ds.width,ds.height],nativeGSD=ds.res[0],
                          nativeBands=ds.count,nodata=ds.nodata,dtype=ds.dtypes[0],
                          windowExtraction="intact first TIFF IFD and complete native tiles; nearest neighbour")
                assert np.isfinite(a).mean()>.2
                np.savez_compressed(out,data=a,metadata=json.dumps(meta))
                print(stem,np.nanpercentile(a,[0,50,98,100]),flush=True)
            return
        except (requests.RequestException,OSError):
            if attempt==3:raise
        finally:
            path.unlink(missing_ok=True)


def source():
    archives=index()
    archive=archives["sfm_products.zip"]
    infos=[i for i in archive.archive.infolist() if i.filename.endswith(".tif")]
    with cf.ThreadPoolExecutor(max_workers=4) as ex:
        list(ex.map(lambda i:native_crop(archive,i),infos))
    save(OUT/"raw-index.json", sorted([raw_photos(k,a) for k,a in archives.items()
                                      if "UAV_images" in k],key=lambda x:x['date']))
    worldfiles={i.filename:list(map(float,archive.member(i).split()))
                for i in archive.archive.infolist() if i.filename.endswith(".tfw")}
    save(OUT/"source-worldfiles.json",worldfiles)


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def stats(a):
    x=a[np.isfinite(a)]
    return dict(valid=int(x.size),min=float(x.min()),median=float(np.median(x)),max=float(x.max()))


MAPPING = {"water":"#1964ae","debris fall":"#ff9052","debris flow":"#de454d",
           "slump":"#d76dd0","rockfall":"#925de2","scarp":"#e4bb43",
           "runoff trace":"#4ca89d","track":"#e7e1b1","bridge":"#ffffff","cracks":"#745a5c"}


def gis(z,day):
    from PIL import ImageColor
    land=None; layers=[]; members=[]
    for name in z.namelist():
        if not name.endswith(".shp"):continue
        if day.replace("-","_") not in name and not name.startswith("general/"):continue
        assert Projection.from_wkt(z.read(name[:-3]+"prj").decode()).to_2d().to_epsg()==32627
        reader=shapefile.Reader(shp=io.BytesIO(z.read(name)),dbf=io.BytesIO(z.read(name[:-3]+"dbf")))
        groups=[("land_mask","land"),("river_mask","water"),("debris_fall","debris fall"),
                ("debris_flow","debris flow"),("mm_slump","slump"),("rockfall","rockfall"),
                ("movement_lines","scarp"),("runoff","runoff trace"),("4x4","track"),
                ("bridge","bridge"),("cracks","cracks")]
        lab=next((v for k,v in groups if k in name),None)
        if lab is None:continue
        shapes=[s.__geo_interface__ for s in reader.shapes() if s.bbox[0]<=BOUNDS[2]
                and s.bbox[2]>=BOUNDS[0] and s.bbox[1]<=BOUNDS[3] and s.bbox[3]>=BOUNDS[1]]
        if not shapes:continue
        a=rasterize(shapes,(HEIGHT,WIDTH),transform=TRANSFORM,default_value=1,
                    all_touched=lab not in ("land","water"),dtype="uint8").astype(bool)
        if np.any(a):members.append(name)
        if lab=="land":land=a
        elif np.any(a):layers.append((lab,a))
    assert land is not None
    g=np.zeros((HEIGHT,WIDTH,4),"uint8")
    for lab,mask in sorted(layers,key=lambda v:list(MAPPING).index(v[0])):
        g[mask]=[*ImageColor.getrgb(MAPPING[lab]),145 if lab=="water" else 235]
    name=f"{day}-mapping.png";Image.fromarray(g).save(OUT/name)
    return land, dict(url=PREFIX+name,members=members,legend={k:MAPPING[k] for k,_ in layers})


def geomorph(z,day):
    from PIL import ImageColor
    name=next((n for n in z.namelist() if day.replace("-","_") in n and n.endswith("morphology_polygons.shp")),None)
    if not name:return None
    reader=shapefile.Reader(shp=io.BytesIO(z.read(name)),dbf=io.BytesIO(z.read(name[:-3]+"dbf")))
    colors={"Fluvial features":"#e6ae51","Hydrological features":"#3687bd",
            "River bank slope types":"#db8872","Other features":"#9eb07c"}
    field=np.zeros((HEIGHT,WIDTH,4),"uint8");used={}
    for group,col in colors.items():
        shapes=[r.shape.__geo_interface__ for r in reader.iterShapeRecords(bbox=BOUNDS) if r.record["Group"]==group]
        if not shapes:continue
        mask=rasterize(shapes,(HEIGHT,WIDTH),transform=TRANSFORM,dtype="uint8")
        if mask.any():
            field[mask>0]=[*ImageColor.getrgb(col),172];used[group]=col
    assert used
    fn=day+"-morphology.png"
    return dict(url=png(fn,field),legend=used,member=name)


def older_water(z,day):
    # This is a 2014 mapping derivative, NOT a locally installed 2014 orthophoto.
    names=["river_extent/2014_river_mask.shp",
           next(n for n in z.namelist() if day.replace("-","_") in n and n.endswith("river_mask.shp"))]
    masks=[]
    for name in names:
        src=shapefile.Reader(shp=io.BytesIO(z.read(name)))
        masks.append(rasterize([s.__geo_interface__ for s in src.shapes()],(HEIGHT,WIDTH),
                               transform=TRANSFORM,dtype="uint8").astype(bool))
    a,b=masks;field=np.zeros((HEIGHT,WIDTH,4),"uint8")
    field[a & ~b]=[206,119,52,210];field[b & ~a]=[48,153,204,210];field[a & b]=[114,123,168,155]
    return dict(url=png(day+"-river-history.png",field),members=names,
                legend={"2014 only":"#ce7734",f"{day} only":"#3099cc","Both extents":"#727ba8"})


def points(z,name):
    # Seeded reservoir of real tie-point records within the displayed map, not DSM samples.
    rng=random.Random(2017);rows=[];count=0;total=0
    with z.open(name) as stream:
        cols=stream.readline().decode().strip().split("\t")
        assert len(cols)==12 and cols[3:6]==["sX(mm)","sY(mm)","sZ(mm)"]
        for line in stream:
            total+=1
            sx,sy,_=line.split(b"\t",2);x,y=float(sx),float(sy)
            if not (BOUNDS[0]<=x<BOUNDS[2] and BOUNDS[1]<y<=BOUNDS[3]):continue
            count+=1
            pick=count-1 if count<=1400 else rng.randrange(count)
            if pick>=1400:continue
            row=list(map(float,line.split()))
            if count<=1400:rows.append(row)
            else:rows[pick]=row
    assert rows
    # Verify the native standard deviations match the covariance diagonal in m².
    arr=np.array(rows)
    assert np.max(abs(arr[:,[6,9,11]] - (arr[:,3:6]/1000)**2)) < 1e-6
    fn=Path(name).stem+".json";save(OUT/fn,dict(columns=cols,rows=rows))
    return dict(url=PREFIX+fn,member=name,sourceRows=total,inside=count,shown=len(rows))


def png(name,data):
    Image.fromarray(data).save(OUT/name)
    return PREFIX+name


def render_numeric(a,limits,palette):
    valid=np.isfinite(a)
    t=np.clip(np.nan_to_num((a-limits[0])/(limits[1]-limits[0]),nan=0),0,1)
    rgb=[np.interp(t,np.linspace(0,1,len(palette)),[p[i] for p in palette]) for i in range(3)]
    return np.stack([*rgb,valid*255],axis=-1).astype("uint8")


def tif(name,arrs,labels):
    with rasterio.open(OUT/name,"w",driver="GTiff",width=WIDTH,height=HEIGHT,count=len(arrs),
                       dtype="float32",crs=CRS,transform=TRANSFORM,nodata=np.nan,
                       compress="deflate",predictor=3) as dst:
        for k,(a,label) in enumerate(zip(arrs,labels),1):
            dst.write(a.astype("float32"),k);dst.set_band_description(k,label)
    return PREFIX+name


DATES=["2017-08-05","2017-08-06","2017-08-08"]
PHASES=["Before flood","During flood","After flood"]
SOURCE = "https://zenodo.org/records/"
EVENT = "Zackenberg glacier lake outburst flood · August 2017"


def publish():
    worlds=json.loads((OUT/"source-worldfiles.json").read_text())
    raws=json.loads((OUT/"raw-index.json").read_text());frames=[];epochs=[];dems=[];land=[]
    geo=list(transform_bounds(CRS,"EPSG:4326",*BOUNDS,densify_pts=21))
    elev=[(40,54,105),(46,142,126),(237,203,125)]
    precision=[(23,50,75),(36,144,162),(249,213,95)]
    diff=[(132,54,35),(238,233,216),(27,103,156)]
    q=zipfile.ZipFile(CACHE/"uncertainty_assessment.zip");maps=zipfile.ZipFile(CACHE/"mapping.zip")
    for k,day in enumerate(DATES):
        tag=day.replace("-","_")
        arr={}; metas={}
        for kind in ("ortho","dem","hs"):
            with np.load(next(CACHE.glob(f"{tag}_{kind}_*.npz"))) as d:
                arr[kind]=d["data"];meta=json.loads(str(d["metadata"]))
            wf=worlds[meta["member"].replace(".tif",".tfw")]
            xl,_,_,yt=meta["nativeBounds"];res=meta["nativeGSD"]
            assert np.allclose(wf,[res,0,0,-res,xl+res/2,yt-res/2],rtol=0,atol=5e-5)
            metas[kind]=meta
        for axis in "XYZ":
            name=next(i for i in q.namelist() if tag in i and i.endswith(f"{axis}_precision.tif"))
            with MemoryFile(q.read(name)) as m,m.open() as ds:
                arr[axis]=warp(ds,[1])[0]
                metas[axis]=dict(member=name,nativeGSD=ds.res[0],nativeSize=[ds.width,ds.height],
                                 crs=ds.crs.to_string(),nativeBounds=list(ds.bounds),
                                 archive=endpoint(PRODUCTS,"uncertainty_assessment.zip"))
        rgb=np.moveaxis(arr["ortho"][:3],0,-1); good=np.isfinite(rgb).all(axis=-1)
        assert np.nanmax(rgb)<=255 and np.nanpercentile(rgb,95)>30
        photo=np.dstack((np.nan_to_num(rgb).astype("uint8"),good*255)).astype("uint8")
        fn=f"{day}-ortho.png";uri=png(fn,photo)
        ortho_tif=f"{day}-ortho.tif"
        with rasterio.open(OUT/ortho_tif,"w",driver="GTiff",width=WIDTH,height=HEIGHT,
                count=4,dtype="uint8",photometric="RGB",crs=CRS,transform=TRANSFORM,
                compress="deflate",alpha="YES") as dst:
            dst.write(np.moveaxis(photo,-1,0))
        frames.append(dict(id=day,date=day,date_precision="day",date_source="Zenodo archive member and ESSD survey log",
                           url=uri,sensor="DJI Phantom 4 Pro · FC6310",source_url=metas["ortho"]["archive"],
                           member=metas["ortho"]["member"],sha256=digest(OUT/fn),gsd_m=.25))
        dems.append(arr["dem"][0])
        mask,mapping=gis(maps,day);land.append(mask)
        pt=points(q,next(i for i in q.namelist() if tag in i and i.endswith("points_precision.txt")))
        morphology=geomorph(maps,day);history=older_water(maps,day)
        images={"ortho":uri,"gis":mapping["url"],"history":history["url"]}
        if morphology:images["morph"]=morphology["url"]
        for name,a,lim,pal in [("dem",dems[-1],[24,35],elev),("hs",arr["hs"][0],[0,254],[(0,0,0),(255,255,255)])]+[
                (axis,arr[axis],[0,30],precision) for axis in "XYZ"]:
            images[name]=png(f"{day}-{name}.png",render_numeric(a,lim,pal))
        measurements=[dems[-1],arr["hs"][0],*(arr[i] for i in "XYZ")]
        if arr["ortho"].shape[0]>3:
            extra=arr["ortho"][3]
            images["band4"]=png(day+"-band4.png",render_numeric(extra,[0,255],[(0,0,0),(255,255,255)]))
            metas["ortho"]["fourthBand"]=stats(extra)
            tif(day+"-band4.tif",[extra],["source ortho band 4 (DN; role not declared)"])
            metas["ortho"]["fourthBand"]["raster"]=PREFIX+day+"-band4.tif"
        gt=tif(day+"-metrics.tif",measurements,["surface elevation (m)","native hillshade (DN)",
               "tie point X precision (mm)","tie point Y precision (mm)","tie point Z precision (mm)"])
        binary=day+"-metrics.f32";np.stack(measurements,axis=-1).astype("<f4").tofile(OUT/binary)
        epochs.append(dict(date=day,phase=PHASES[k],images=images,metrics=gt,probe=PREFIX+binary,orthoTif=PREFIX+ortho_tif,
                           statistics={n:stats(a) for n,a in zip(["dem","hs","X","Y","Z"],measurements)},
                           mapping=mapping,morphology=morphology,history=history,points=pt,sources=metas,releasePhotos=raws[k]["count"],
                           report=dict(sfmPhotos=[1972,887,1929][k],tieReprojectionRMSEpx=[.29,.44,.28][k],
                           controlCount=[61,57,61][k],checkpointCount=[39,21,22][k],
                           controlRMSEcm=[13.88,12.04,10.77][k],checkpointRMSEcm=[15.33,12.16,13.30][k])))
    changes=[]
    for i,j in [(0,1),(1,2),(0,2)]:
        # No elevation change over moving water: use released land AND river masks.
        # The land mask itself may include the river. Subtract its official water polygon directly.
        def dry(k):
            name=next(n for n in maps.namelist() if DATES[k].replace("-","_") in n and n.endswith("river_mask.shp"))
            src=shapefile.Reader(shp=io.BytesIO(maps.read(name)))
            river=rasterize([s.__geo_interface__ for s in src.shapes()],(HEIGHT,WIDTH),transform=TRANSFORM,dtype="uint8")
            return land[k] & ~river.astype(bool)
        delta=np.where(dry(i)&dry(j),dems[j]-dems[i],np.nan)
        name=f"delta-{DATES[j]}-minus-{DATES[i]}"
        delta.astype("<f4").tofile(OUT/(name+".f32"))
        changes.append(dict(before=DATES[i],after=DATES[j],statistics=stats(delta),
                       url=png(name+".png",render_numeric(delta,[-2,2],diff)),
                       probe=PREFIX+name+".f32",
                       raster=tif(name+".tif",[delta],["surface elevation difference (m), later minus earlier; shared land"])))
    t=Transformer.from_crs("EPSG:4326",CRS,always_xy=True)
    pics=[r for g in raws for r in g["frames"]]
    for r in pics:
        r["model"]=r["model"].strip("\0");r["utm"]=list(t.transform(r["lon"],r["lat"]))
    scene=dict(id=ID,title="Zackenberg River · pedestrian bridge",event=EVENT,
               split="unpartitioned",region="Northeast Greenland",source=SOURCE+PRODUCTS,
               thumbnail=frames[-1]["url"],bounds=geo,overlapLayers=["preMap","postMap","geometry","labels"],
               layerBounds={k:geo for k in ("preMap","postMap","geometry","labels")},
               modalities=["UAV still photographs","GNSS and gimbal telemetry","Orthomosaics","Surface elevation",
               "Hillshade","DEM differences","XYZ precision rasters","Sparse tie points and covariance","Mapped river and landforms"],
               temporalGrid=dict(crs=CRS,bounds=list(BOUNDS),size=[WIDTH,HEIGHT],gsd_m=.25,frames=frames),
               epochs=epochs,rawFrames=pics,changes=changes,stats={"frameCount":len(pics)},
               splitPolicy="One site/event, all dates together; local development only. No official split.",
               attribution="Aleksandra M. Tomczyk & Marek W. Ewertowski (2021), CC BY 4.0. Cropped, regridded and visualized here.")
    pilot=OUT/"model-pilot"
    published=["diagnostic-grid-06.jpg","contact.jpg","cohort.json","matching.json","features.json"]
    if all((pilot/n).is_file() for n in published):
        scene["modelPilot"]={n:PREFIX+"model-pilot/"+n for n in published}
    save(BASE/"manifest.json",dict(id="zackenberg",title="Zackenberg River flood",source=SOURCE+PRODUCTS,
         paper=PAPER,license="CC BY 4.0",credit=scene["attribution"],
         description="Three UAV surveys before, during and after the August 2017 glacier lake outburst flood.",
         scenes=[scene]))
    save(ROOT/"static/splits/zackenberg-dev-v1.json",[dict(unit=ID,native_split="unpartitioned",split="train",parent="Zackenberg River",event=EVENT)])
    (ROOT/"static/readiness").mkdir(exist_ok=True)
    available,missing="officially available","feasible but missing"
    save(ROOT/"static/readiness/zackenberg.json",dict(items={
        "sequence":[available,f"{len(pics)} unaltered JPEGs from 5,475 released, ordered by camera clock within each date; not video."],
        "intrinsics":[missing,"Native FC6310 sensor model, 8.8 mm nominal focal length, EXIF resolution; no released verified optimized K/distortion in indexed archives."],
        "poses":[missing,"Per-image EXIF GNSS plus gimbal and aircraft Euler angles are officially available as DJI telemetry. Calibrated per-frame extrinsics, camera-to-body transforms and independently validated 6-DoF poses are not released."],
        "geometry":[available,"Three native DEMs, hillshades, sparse tie-point XYZ, per-axis precision and full symmetric 3×3 position covariance."],
        "groundTruth":["unavailable","No independent per-camera position/orientation or landmark truth. Published checkpoints transferred from 2014 aerial mapping test survey geometry, not camera poses."],
        "preMap":[available,"5 August 2017 georeferenced orthomosaic and DEM, before flood."],
        "postMap":[available,"8 August orthomosaic and DEM; additional during-flood coverage on 6 August."],
        "damage":["unavailable","River extents, geomorphological units and mass movements are mapped; no building damage/damage severity annotation."],
        "georef":[available,"GeoTIFF source and worldfiles: WGS 84 / UTM zone 27N; photographs have WGS 84 GNSS centers, not measured footprints."],
        "movingDrone":["reconstructed","Three real aligned map epochs plus sampled original queries with telemetry. Image/map development only; no official split, calibrated camera transforms or pose scoring."]
    },sources=[PAPER,SOURCE+RAW,SOURCE+PRODUCTS]))


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--publish",action="store_true",help="rebuild assets using already fetched native crops")
    if not p.parse_args().publish:source()
    publish()

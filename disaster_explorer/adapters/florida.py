"""Import authenticated NOAA Ian flight members and FDOT historical orthophoto exports.

Run from the explorer: .venv/bin/python adapters/florida.py [--dataset both|noaa|fdot]
NOAA comparisons require the FDOT reference crops; no NOAA bytes are copied into FDOT.
"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import rasterio as rio
import requests
from PIL import Image
from pyproj import Transformer
from rasterio.features import geometry_mask
from rasterio.transform import from_bounds
from rasterio.vrt import WarpedVRT
from rasterio.warp import Resampling, transform_bounds
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".florida-cache"
S3 = "https://noaa-eri-pds.s3.amazonaws.com/2022_Hurricane_Ian/"
INPORT = "https://www.fisheries.noaa.gov/inport/item/67923"
STORMS = "https://storms.ngs.noaa.gov/storms/ian/index.html"
FDOT = "https://www.fdot.gov/gis/aerialmain.shtm"
APLUS = "https://aplus.fdot.gov/"
DEP = "https://ca.dep.state.fl.us/image/rest/services/"
PORTAL = "https://www.arcgis.com/home/item.html?id="
YEARS = {
    "1968": ("WMD_Historic_Imagery/SFD_1968_Lee_County", "6cb06ac88ad549e89061572ec7556173",
             "FDEP · Lee County scanned film", "Lee County, Lucy Blair, Aaron Koelker; FDEP South Florida District"),
    "2017": ("FDOT_Yearly_Aerials/Aerial_Imagery_2017", "6a8d6fe45fc94a308b4ae199ee81d9d6",
             "FDOT · RGB orthophoto", "Florida Department of Transportation via Florida DEP"),
    "2020": ("FDOT_Yearly_Aerials/Aerial_Imagery_2020", "0b1f0a12f1ae4ec2ae5a4f0900043dfd",
             "FDOT · RGB orthophoto", "Florida Department of Transportation via Florida DEP"),
}
PLACES = {
    "harlem-heights": ("Harlem Heights", "1001-harlem-heights", 406221, 2931988, 512,
                      "20220930dC0815700w263044n.tif", "bad93fee9aedb3bff5b6ef00c1ddb9cda231a53a617a9612772b1c2b3a45898f"),
    "sanibel-causeway-north": ("Sanibel Causeway North", "1002-sanibel-causeway-north", 399308, 2929859, 256,
                             "20220929aC0820045w262915n.tif", "ec4a48a1397d065e1a6c8b298c33c2a744e2932da28fdd134225b11f72de2385"),
}
CRS, GSD = "EPSG:32617", 0.25
TO_UTM = Transformer.from_crs(4326, CRS, always_xy=True)
FRAMES = json.loads(Path(__file__).with_name("florida_sources.json").read_text())
SESSION = requests.Session()
SESSION.mount("https://", HTTPAdapter(max_retries=Retry(total=3, backoff_factor=1, status_forcelist=[429,502,503,504])))
NOAA_LICENSE = "NOAA NGS; CC0-1.0 per InPort 67923. Not for navigation, litigation or critical applications."
FDOT_LICENSE = ("FDOT via FDEP: use requires understanding of GIS; no CC license stated in catalog. "
                "1968 FDEP/Lee County scans are informational only; accuracy not guaranteed. See source item terms.")


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, allow_nan=False)+"\n")


def digest(p):
    with p.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def url(p):
    return "/"+p.relative_to(ROOT).as_posix()


def http_url(base, params):
    return requests.Request("GET", base, params=params).prepare().url


def load_json(uri):
    r = SESSION.get(uri, timeout=60)
    r.raise_for_status()
    obj = r.json()
    if "error" in obj:
        raise ValueError(f"{uri}: {obj['error']}")
    return obj


def download(uri, dest, limit, member=None, sha=None):
    if dest.is_file() and (not sha or digest(dest) == sha):
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    start = member["offset"] if member else 0
    span = f"{start}-{start+limit-1}"
    headers = {"Range": "bytes="+span} if member else {}
    part = dest.with_suffix(dest.suffix+".part")
    try:
        with SESSION.get(uri, headers=headers, stream=True, timeout=(20, 90)) as r:
            r.raise_for_status()
            if member and (r.status_code != 206 or not r.headers.get("Content-Range", "").startswith("bytes "+span+"/")):
                raise ValueError("Refusing to download the entire archive in place of a verified member")
            if int(r.headers.get("Content-Length", 0)) > limit:
                raise ValueError("Source asset exceeds bound")
            with part.open("wb") as out:
                for chunk in r.iter_content(1 << 20):
                    if out.tell()+len(chunk) > limit:
                        raise ValueError("Source stream exceeds bound")
                    out.write(chunk)
        if (member and part.stat().st_size != limit) or (sha and digest(part) != sha):
            raise ValueError(f"Unverified bytes: {dest.name}")
        part.replace(dest)
    finally:
        part.unlink(missing_ok=True)


def stats(path, n):
    with Image.open(path) as im:
        if im.size != (n,n):
            raise ValueError(f"Wrong grid size: {path}")
        rgba = np.array(im.convert("RGBA"))
        mask = rgba[:,:,3] > 0
        if not mask.any() or rgba[:,:,:3][mask].std() < 2:
            raise ValueError(f"Missing or blank source imagery: {path}")
    return {"sha256":digest(path), "bytes":path.stat().st_size, "validPixels":int(mask.sum()),
            "validAreaM2":round(float(mask.sum())*GSD**2, 3)}, mask


def fdot_layers(out, bounds, n):
    result = []
    for year, (service, item, sensor, credit) in YEARS.items():
        endpoint = DEP+service+"/ImageServer"
        p = {"bbox":",".join(map(str,bounds)), "bboxSR":32617, "imageSR":32617,
             "size":f"{n},{n}", "format":"png32", "interpolation":"RSP_BilinearInterpolation"}
        if year != "1968":
            p["bandIds"] = "0,1,2"
        img, meta = out/(year+".png"), out/(year+"-source.json")
        if not (img.exists() and meta.exists()):
            identify = http_url(endpoint+"/identify", {
                "f":"json", "geometryType":"esriGeometryPoint","returnGeometry":"false","returnCatalogItems":"true",
                "geometry":json.dumps({"x":(bounds[0]+bounds[2])/2, "y":(bounds[1]+bounds[3])/2,
                                       "spatialReference":{"wkid":32617}},separators=(",",":"))})
            features = load_json(identify)["catalogItems"]["features"]
            records = [f["attributes"] for f in features if f["attributes"]["Category"] == 1]
            if not records or (year!="1968" and not all(r["Name"].startswith("LEE"+year) for r in records)):
                raise ValueError(f"Not a verified Lee County source: {service}")
            description = load_json(endpoint+"?f=json")
            export = load_json(http_url(endpoint+"/exportImage", {**p,"f":"json"}))
            extent = export["extent"]
            if ([extent[k] for k in ("xmin","ymin","xmax","ymax")] != bounds or
                extent["spatialReference"]["wkid"] != 32617 or (export["width"],export["height"]) != (n,n)):
                raise ValueError("ImageServer changed the requested grid")
            download(export["href"], img, 32_000_000)
            stats(img,n)
            write(meta, {"source_url":http_url(endpoint+"/exportImage", {**p,"f":"image"}),
                         "item":PORTAL+item,"catalogAtCropCenter":records,"identify":identify,"extent":extent,
                         "sourceServiceCRS":description["spatialReference"],"sha256":digest(img)})
        provenance = json.loads(meta.read_text())
        qa, _ = stats(img,n)
        if qa["sha256"] != provenance["sha256"]:
            raise ValueError("Cached export digest changed")
        records = provenance["catalogAtCropCenter"]
        date_src = ("FDEP scanned-film mosaic collection year; individual flight day unknown" if year=="1968"
                    else f"Lee County catalog acquisition window {records[0]['START_DATE']}–{records[0]['END_DATE']}; exact flight day unknown")
        result.append(dict(id="fdep-1968" if year=="1968" else "fdot-"+year, date=year, date_precision="year",
                           date_source=date_src, sensor=sensor, source_url=provenance["source_url"], url=url(img),
                           phase="pre", credit=credit, kind="georeferenced scan mosaic" if year=="1968" else "orthophoto mosaic",
                           method="ArcGIS ImageServer north-up export, bilinear resampling; output pixel spacing is not native resolution.",
                           provenance=url(meta), terms=PORTAL+item, **qa))
    return result


def noaa_layer(out, tile, sha, bounds, n):
    flight = tile.split("C")[0]
    src = CACHE/tile
    uri = S3+flight+"_RGB/"+tile
    download(uri, src, 180_000_000, sha=sha)
    image = out/(flight+".png")
    with rio.open(src) as ds, WarpedVRT(ds, crs=CRS, transform=from_bounds(*bounds,n,n),
                                      width=n,height=n,resampling=Resampling.bilinear) as vrt:
        data = vrt.read([1,2,3,4])
        Image.fromarray(data.transpose(1,2,0)).save(image)
        native = dict(crs=ds.crs.to_string(), bounds=list(ds.bounds), size=[ds.width,ds.height],
                      pixelSpacingDegrees=[ds.transform.a,-ds.transform.e],sha256=sha,
                      bytes=src.stat().st_size,datetimeTag=ds.tags().get("TIFFTAG_DATETIME"))
    date = f"{flight[:4]}-{flight[4:6]}-{flight[6:8]}"
    qa, _ = stats(image,n)
    return dict(id="noaa-"+flight,date=date,date_precision="day",date_source="NOAA flight identifier and GeoTIFF date; not a per-pixel timestamp",
                url=url(image),sensor="NOAA NGS · RGB ortho",source_url=uri,phase="post",kind="orthorectified mosaic",
                credit="NOAA National Geodetic Survey / Remote Sensing Division",terms=INPORT,native=native,
                method="GDAL bilinear warp of native WGS84 RGBA GeoTIFF; original alpha retained.", **qa)


def geo_mask(corners, bounds, n):
    poly = [TO_UTM.transform(*v) for v in corners]
    return geometry_mask([dict(type="Polygon",coordinates=[poly+[poly[0]]])], (n,n),
                         from_bounds(*bounds,n,n), invert=True)


def photo(out, spec, flight, bounds, n):
    uri = S3+"downloads/"+flight+"_jpgs.tar"
    paths = {}
    for kind, member in spec.items():
        p = out/Path(member["name"]).name
        download(uri,p,member["size"],member,member["sha256"])
        paths[kind] = p
    p, geom = paths["jpg"], paths["geom"]
    vals = dict(line.split(":",1) for line in geom.read_text().splitlines() if ":" in line)
    if vals["image_id"].strip() != p.stem:
        raise ValueError("Camera geometry does not identify its frame")
    corners = [[float(vals[k+"_lon"]),float(vals[k+"_lat"])] for k in ("ul","ur","lr","ll")]
    frac = geo_mask(corners,bounds,n).mean()
    if frac <= 0:
        raise ValueError("Camera footprint misses grid")
    prev = out/(p.stem+"-preview.jpg")
    # These official 151 MP JPEGs are bounded, digest-checked before opening.
    with Image.open(p) as im:
        size = im.size
        exif = im.getexif()
        native = exif.get_ifd(34665)
        gps = exif.get_ifd(34853)
        def dms(v):
            return sum(float(x)/k for x,k in zip(v,(1,60,3600)))
        position = [dms(gps[4])*(-1 if gps[3]=="W" else 1), dms(gps[2])*(-1 if gps[1]=="S" else 1)]
        metadata = {"camera":f"{exif[271]} {exif[272]}","timestamp":native[36867],"timezone":"not recorded in DateTimeOriginal",
                    "focalLengthMm":float(native[37386]),"lens":native[42036],"positionLonLat":position,
                    "gpsAltitudeM":float(gps[6]),"altitudeRef":str(gps.get(5,"not tagged")),
                    "ISO":native[34855],"exposureSeconds":float(native[33434]),"fNumber":float(native[33437])}
        if not prev.exists():
            im.draft("RGB",(2400,2400))
            im.thumbnail((2400,2400),Image.Resampling.LANCZOS)
            im.save(prev,quality=88)
    return dict(id=p.stem,url=url(p),preview=url(prev),geometry=url(geom),source_url=uri,
                sha256=spec["jpg"]["sha256"],bytes=spec["jpg"]["size"],members=spec,exif=metadata,size=list(size),
                groundCorners=corners,cornerOrder="UL, UR, LR, LL; WGS84 longitude, latitude (degrees)",
                cropCoverageFraction=float(frac),kind="oblique perspective photo",sensorModel=vals["type"].strip(),
                anglesDeg={k:float(vals[k]) for k in ("omega","phi","kappa")},
                calibratedFocalMm=float(vals["focal_length"]),pixelPitchMm=[float(x) for x in vals["pixel_size"].split()],
                principalPointMm=[float(x) for x in vals["principal_point"].split()],
                nativeModelNote="Published OSSIM model, not a validated OpenCV camera transform; no independent pose checks.")


def survey_support(parent, bounds, n, masks):
    import sys
    sys.path.insert(0,str(ROOT))
    from browse import catalog
    scene = catalog(ROOT,"crasar")[1][parent]
    if scene["browseSplit"]!="train" or scene["event"]!="Hurricane Ian":
        raise ValueError("Parent is not in the verified Ian development cohort")
    detail = json.loads((ROOT/scene["detail"].lstrip("/")).read_text())
    layer = detail["layers"][0]
    p = ROOT/".crasar-cache"/scene["nativeSplit"]/"imagery"/"UAS"/layer["filename"]
    with rio.open(p) as ds, WarpedVRT(ds,crs=CRS,transform=from_bounds(*bounds,n,n),width=n,height=n,
                                    resampling=Resampling.nearest) as vrt:
        uas = vrt.dataset_mask()>0
        to_geo = Transformer.from_crs(ds.crs,4326,always_xy=True)
        corners = [to_geo.transform(*(ds.transform*xy)) for xy in [(0,0),(ds.width,0),(ds.width,ds.height),(0,ds.height)]]
    joint = np.logical_and.reduce([uas,*masks])
    if not joint.any():
        raise ValueError("Crop lacks jointly valid imagery over parent UAS")
    return {"parent":parent,"nativeUasSource":layer["source"],"nativeSplit":scene["nativeSplit"],
            "browseSplit":scene["browseSplit"],"uasDate":layer["date"],"pixelTest":"native UAS alpha nearest onto shared grid ∩ every displayed map alpha > 0",
            "uasCorners":corners,"jointPixels":int(joint.sum()),"gridPixels":int(joint.size),"jointAreaM2":float(joint.sum())*GSD**2}


def make(ds, place, prior):
    title,parent,x,y,width,tile,sha = PLACES[place]
    n = int(width/GSD)
    bounds = [x-width//2,y-width//2,x+width//2,y+width//2]
    geo = list(transform_bounds(CRS,"EPSG:4326",*bounds))
    to_geo=Transformer.from_crs(CRS,4326,always_xy=True)
    grid = dict(crs=CRS,bounds=bounds,size=[n,n],gsd_m=GSD,
                groundCorners=[to_geo.transform(e,k) for e,k in [(bounds[0],bounds[3]),(bounds[2],bounds[3]),
                                                                (bounds[2],bounds[1]),(bounds[0],bounds[1])]])
    out=ROOT/"data"/ds/place
    out.mkdir(parents=True,exist_ok=True)
    caps=[]
    if ds == "fdot":
        layers = fdot_layers(out,bounds,n)
    else:
        layers = [*prior,noaa_layer(out,tile,sha,bounds,n)]
        caps = [photo(out,p,tile.split("C")[0],bounds,n) for p in FRAMES[place]]
    masks=[stats(ROOT/l["url"].lstrip("/"),n)[1] for l in layers]
    overlap = survey_support(parent,bounds,n,masks)
    own = layers if ds=="fdot" else layers[-1:]
    thumb = out/"thumbnail.webp"
    with Image.open(ROOT/own[-1]["url"].lstrip("/")) as im:
        im.thumbnail((512,512)); im.save(thumb,quality=84)
    detail = out/"scene.json"
    write(detail,dict(grid=grid,layers=layers,captures=caps,overlap=overlap))
    tag="preMap" if ds=="fdot" else "postMap"
    tags=[tag];l_bounds={tag:geo}; kinds={tag:"map-grid"}; footprints=[]
    if caps:
        tags.append("original")
        footprints=[c["groundCorners"] for c in caps]
        xs,ys=zip(*(xy for poly in footprints for xy in poly))
        l_bounds["original"]=[min(xs),min(ys),max(xs),max(ys)]
        kinds["original"]="ground-footprints"
    scene = dict(id=place,title=title,event="Hurricane Ian",region="Lee County, Florida",split="unpartitioned",
                 date=own[-1]["date"],parent=parent,latitude=(geo[1]+geo[3])/2,longitude=(geo[0]+geo[2])/2,
                 bounds=geo,modalities=(["archival georeferenced film","crewed orthophotos"] if ds=="fdot" else
                                       ["crewed orthophoto","original oblique photos","EXIF","OSSIM camera model"]),
                 thumbnail=url(thumb),detail=url(detail),overlapLayers=tags,layerBounds=l_bounds,layerBoundsKind=kinds,
                 originalFootprints=footprints,stats=dict(mapEpochs=len(own),originalFrames=len(caps),jointAreaM2=overlap["jointAreaM2"]),
                 temporalGrid={**grid,"frames":[{k:l[k] for k in ("id","date","date_precision","date_source","url","sensor","source_url")} for l in layers]})
    return scene, layers


def registry(ds, scenes):
    is_noaa = ds=="noaa"
    source=STORMS if is_noaa else FDOT
    title="NOAA · Hurricane Ian" if is_noaa else "Florida historical aerials · FDOT & FDEP"
    desc=("Two Ian flight mosaics and five original oblique crewed-aircraft frames with source camera models. Historical reference layers are linked, not duplicated." if is_noaa else
          "Pre-Ian natural-color FDOT orthophotos (2017, 2020), distributed by FDEP. The 1968 scanned-film reference is a separate Lee County/FDEP source, not FDOT camera imagery.")
    write(ROOT/"data"/ds/"manifest.json",dict(id=ds,title=title,source=source,description=desc,
                                               license=NOAA_LICENSE if is_noaa else FDOT_LICENSE,scenes=scenes))
    write(ROOT/"static/splits"/(ds+"-dev-v1.json"),
          [dict(unit=s["id"],native_split="unpartitioned",split="train",parent="crasar/"+s["parent"],event="Hurricane Ian") for s in scenes])
    yes,missing,no="officially available","feasible but missing","unavailable"
    items={
        "sequence":[yes,"Five consecutive-in-run original JPEGs across two crewed flights (two and three frames); not UAV or uninterrupted video."] if is_noaa else [missing,"Public map exports are mosaics. Raw FDOT flight strips, original archive scans and timestamps were not accessible."],
        "intrinsics":[yes,"Per-frame NOAA OSSIM camera sidecars supply focal length, principal point, pixel pitch and distortion coefficients. Original EXIF retained."] if is_noaa else [no,"No frame calibration in orthophoto exports."],
        "poses":[yes,"Source OSSIM Applanix UTM models specify platform position, omega/phi/kappa, boresight and ground corners. Not an independently validated pose trajectory."] if is_noaa else [no,"A map affine is not a camera pose."],
        "geometry":[no,"No local native depth, DSM, point cloud or mesh. Flight ground quadrilaterals are not 3D geometry."],
        "groundTruth":[no,"No independently surveyed control, camera reference or validated point correspondence in this import."],
        "preMap":["externally sourced" if is_noaa else yes,"Three georeferenced historical epochs, 1968 Lee County/FDEP scanned film and 2017/2020 FDOT orthophotos." + (" Linked from FDOT, not NOAA-owned observations." if is_noaa else "")],
        "postMap":[yes,"Verified nonempty September 2022 RGBA ortho crops from NOAA NGS Ian flight GeoTIFFs."] if is_noaa else ["externally sourced","No post-Ian FDOT acquisition installed. The overlapping, browse-eligible NOAA record owns the paired post image on this grid."],
        "damage":[no,"No damage labels; visible change is not ground truth. Related CRASAR surveys carry their own annotations."],
        "georef":[yes,"Both footprints have 0.25 m north-up UTM 17N grids, WGS84 degree bounds and measured valid overlap with the parent UAS survey. Output spacing is not accuracy."],
        "movingDrone":[missing,"Crewed views only. Could study aerial map registration, but no raw UAV sequence or independent 6-DoF reference/evaluation split."] if is_noaa else [no,"Ortho/scan mosaics only. No moving camera sequence or independent trajectory."]
    }
    sources=([STORMS,INPORT,STORMS.replace("index.html","services/index.json")]+[S3+"downloads/"+t[5].split("C")[0]+"_jpgs.tar" for t in PLACES.values()]
             if is_noaa else [FDOT,APLUS,"https://www.fdot.gov/gis/aerialproducts.shtm"]+[PORTAL+v[1] for v in YEARS.values()]+[DEP+v[0]+"/ImageServer" for v in YEARS.values()])
    blocker=("No independent 3D/pose truth or raw UAV sequence." if is_noaa else
             "APLUS returned HTTP 403; no FDOT historic film originals retrieved. FDEP's separately credited 1968 mosaic serves georeferenced scans, not native photo downloads (download operation unsupported). Lee County 2021 Pictometry redistribution is explicitly forbidden; not imported.")
    write(ROOT/"static/readiness"/(ds+".json"),dict(items=items,sources=sources,blocker=blocker))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset",choices=["both","noaa","fdot"],default="both")
    args=p.parse_args()
    rows={"noaa":[],"fdot":[]}
    for place in PLACES:
        fdot,layers=make("fdot",place,None)
        rows["fdot"].append(fdot)
        if args.dataset!="fdot":
            scene,_=make("noaa",place,layers)
            rows["noaa"].append(scene)
    for ds,scenes in rows.items():
        if scenes:
            registry(ds,scenes)
            print(ds,[(s["id"],s["stats"]) for s in scenes])


if __name__=="__main__":
    main()

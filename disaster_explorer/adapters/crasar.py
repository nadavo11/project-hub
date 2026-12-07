"""Build the CRASAR browser products from a pinned HF tree or a local mirror."""
import argparse
import csv
import hashlib
import json
import math
import re
import subprocess
from collections import Counter
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen

import numpy as np
import rasterio as rio
from affine import Affine
from PIL import Image
from pyproj import Transformer
from rasterio.enums import ColorInterp, Resampling
from rasterio.vrt import WarpedVRT
from rasterio.transform import array_bounds
from rasterio.warp import calculate_default_transform, transform_bounds
from rasterio.windows import Window

ROOT = Path(__file__).resolve().parents[1]
REV = '5b7d32ca39ec441edcf79390c04ff61a34763417'
HF = 'https://huggingface.co/datasets/CRASAR/CRASAR-U-DROIDs'
OUT = ROOT / 'data/crasar'
PUBLIC = '/data/crasar/'
TILE = 512
DEMO = ['1001-Harlem-Heights', '090401-DMS-Assessment-Westpark', '1002-Sanibel-Causeway-North',
        '1002-Kelly-Road', '1002-Palm-Acers.3', '1001-McGregor-College-Pkwy-South.3']
NAMES = {
    DEMO[0]: ('Harlem Heights', 'Lee County, Florida'),
    DEMO[1]: ('Westpark', 'Fort Bend County, Texas'),
    '05-08-2020-MussettBayouFire-NorthOf98': ('Mussett Bayou · North of 98', 'Walton County, Florida'),
    DEMO[2]: ('Sanibel Causeway North', 'Lee County, Florida'),
    DEMO[3]: ('Kelly Road', 'Lee County, Florida'),
    DEMO[4]: ('Palm Acers · survey 3', 'Lee County, Florida'),
    DEMO[5]: ('McGregor / College Parkway South · survey 3', 'Lee County, Florida'),
}


def dump(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    part = p.with_suffix(p.suffix + '.part')
    part.write_text(json.dumps(obj, separators=(',', ':'), allow_nan=False))
    part.replace(p)


def source(path):
    return f'{HF}/resolve/{REV}/{quote(path)}'


def inventory(refresh):
    dest = OUT / 'inventory.json'
    if refresh or not dest.exists():
        url = f'https://huggingface.co/api/datasets/CRASAR/CRASAR-U-DROIDs/tree/{REV}?recursive=true&limit=1000'
        files = []
        while url:
            with urlopen(url, timeout=60) as r:
                files.extend({k: v for k, v in e.items() if k in ('oid', 'size', 'path', 'lfs')}
                             for e in json.load(r) if e['type'] == 'file')
                match = re.search(r'<([^>]+)>;\s*rel="next"', r.headers.get('Link', ''))
                url = match[1] if match else None
        dump(dest, files)
    return {e['path']: e for e in json.loads(dest.read_text())}


def local(path, entries, args):
    dest = args.local_root / path
    record = entries[path]
    if not dest.exists() and args.download:
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_suffix(dest.suffix + '.part')
        subprocess.run(['curl', '-fsSL', '--retry', '3', '-o', str(part),
                        source(path) + '?download=true'], check=True)
        if part.stat().st_size != record['size']:
            raise ValueError(f'Incomplete download: {path}')
        part.replace(dest)
    if not dest.exists():
        raise FileNotFoundError(f'{dest}: supply --download or a complete --local-root mirror')
    if dest.stat().st_size != record['size']:
        raise ValueError(f'Size mismatch: {path}')
    with dest.open('rb') as f:
        if 'lfs' in record:
            digest = hashlib.file_digest(f, 'sha256').hexdigest()
            expected = record['lfs']['oid']
        else:
            digest = hashlib.sha1(f"blob {record['size']}\0".encode() + f.read()).hexdigest()
            expected = record['oid']
    if digest != expected:
        raise ValueError(f'Content mismatch: {path}')
    return dest


def scale_shape(h, w, edge):
    factor = min(1., edge / max(w, h)) if edge else 1.
    return max(1, round(h * factor)), max(1, round(w * factor))


def read_rgba(src, window, h, w, limits):
    ci = list(src.colorinterp)
    idx = ([ci.index(c) + 1 for c in (ColorInterp.red, ColorInterp.green, ColorInterp.blue)]
           if all(c in ci for c in (ColorInterp.red, ColorInterp.green, ColorInterp.blue)) else [1])
    bands = src.read(idx, window=window, out_shape=(len(idx), h, w), resampling=Resampling.bilinear)
    if bands.dtype != np.uint8:
        lo, hi = limits
        bands = np.uint8(np.clip((bands.astype(float) - lo) * 255 / max(hi - lo, 1e-9), 0, 255))
    mask = src.dataset_mask(window=window, out_shape=(h, w), resampling=Resampling.nearest)
    return Image.fromarray(np.dstack([*(bands if len(idx) == 3 else [bands[0]] * 3), mask]))


def pyramid(src, folder, edge):
    h, w = scale_shape(src.height, src.width, edge)
    highest = max(0, math.ceil(math.log2(max(h, w) / TILE)))
    limits = None
    if src.dtypes[0] != 'uint8':
        sample = src.read(1, out_shape=(128, 128), masked=True).compressed()
        limits = np.percentile(sample, [2, 98]).tolist() if len(sample) else [0, 1]
    for z in range(highest, -1, -1):
        step = 2 ** (highest - z)
        zh, zw = math.ceil(h / step), math.ceil(w / step)
        layer = folder / str(z)
        layer.mkdir(parents=True, exist_ok=True)
        for row in range(math.ceil(zh / TILE)):
            for col in range(math.ceil(zw / TILE)):
                tw, th = min(TILE, zw - col * TILE), min(TILE, zh - row * TILE)
                if z == highest:
                    window = Window(col*TILE*src.width/w, row*TILE*src.height/h,
                                    tw*src.width/w, th*src.height/h)
                    image = read_rgba(src, window, th, tw, limits)
                else:
                    image = Image.new('RGBA', (tw*2, th*2))
                    for dy in (0, 1):
                        for dx in (0, 1):
                            child = folder / str(z+1) / f'{col*2+dx}-{row*2+dy}.webp'
                            if col*2+dx < math.ceil(w/(step/2)/TILE) and row*2+dy < math.ceil(h/(step/2)/TILE):
                                with Image.open(child) as im:
                                    image.paste(im, (dx*TILE, dy*TILE))
                    image = image.resize((tw, th), Image.Resampling.LANCZOS)
                image.save(layer / f'{col}-{row}.webp', quality=86, method=1)
    return {'width': w, 'height': h, 'maxZoom': highest, 'tileSize': TILE, 'displayStretch': limits}


def annotations(src, projected, ox, oy, kinds):
    fwd = Transformer.from_crs(src.crs, projected, always_xy=True)
    native = Transformer.from_crs(4326, src.crs, always_xy=True)
    errors = []

    def xy(p):
        e, n = fwd.transform(*(src.transform * tuple(p)))
        return [round(e-ox, 4), round(oy-n, 4)]

    def geometry(item):
        pts = np.array([[v['x'], v['y']] for v in item['pixels']])
        for p, ll in zip(pts, item.get('EPSG:4326', []), strict=True):
            native_pixel = ~src.transform * native.transform(ll['lon'], ll['lat'])
            errors.append(float(np.linalg.norm(p - native_pixel)))
        return pts

    rawvec = kinds.get('building_alignment_adjustments', [])
    roadvec = kinds.get('road_alignment_adjustments', [])
    roads = kinds.get('road_damage_assessment', {})
    result = {'buildings': [], 'roads': [], 'vectors': [[xy(p) for p in v] for v in rawvec],
              'roadVectors': [[xy(p) for p in v] for v in roadvec]}
    starts = np.array([v[0] for v in rawvec])
    for item in kinds.get('building_damage_assessment', []):
        pts = geometry(item)
        if not len(pts):
            continue
        b = {'id': item.get('building_id'), 'view': item.get('view_id', item.get('id')),
             'label': item['label'], 'source': item.get('source'), 'p': [xy(p) for p in pts]}
        if len(starts) and item.get('source', '').lower() == 'microsoft':
            vertices = pts[:-1] if len(pts) > 1 and np.array_equal(pts[0], pts[-1]) else pts
            i = int(np.argmin(((starts - vertices.mean(0))**2).sum(1)))
            delta = np.subtract(*rawvec[i][::-1])
            b.update(aligned=[xy(p+delta) for p in pts], vector=i)
        result['buildings'].append(b)
    for key in ('road_lines', 'polygons'):
        for item in roads.get(key, []):
            result['roads'].append({'kind': key, 'label': item.get('label'), 'id': item.get('id'),
                                    'source': item.get('source'), 'p': [xy(p) for p in geometry(item)]})
    return result, {'vertices': len(errors), 'medianPx': round(float(np.median(errors)), 4) if errors else None,
                    'maxPx': round(max(errors), 4) if errors else None}


def grid(src, crs, edge):
    if src.crs == crs and src.transform.b == src.transform.d == 0 and src.transform.a > 0 and src.transform.e < 0:
        t, w, h = src.transform, src.width, src.height
    else:
        t, w, h = calculate_default_transform(src.crs, crs, src.width, src.height, *src.bounds)
    hh, ww = scale_shape(h, w, edge)
    return t * Affine.scale(w/ww, h/hh), ww, hh


def terrain(src, crs, ox, oy, folder, url):
    t, w, h = grid(src, crs, 144)
    with WarpedVRT(src, crs=crs, transform=t, width=w, height=h,
                   resampling=Resampling.average) as vrt:
        a = vrt.read(1, masked=True).astype(float).filled(np.nan)
    valid = np.isfinite(a)
    if not valid.any():
        raise ValueError(f'DSM has no valid cells: {src.name}')
    values = [round(float(v), 3) if np.isfinite(v) else None for v in a.flat]
    model = {'w': w, 'h': h, 'x': t.c-ox+t.a/2, 'y': oy-t.f-t.e/2, 'dx': t.a, 'dy': -t.e,
             'values': values, 'range': [float(np.nanmin(a)), float(np.nanmax(a))],
             'unit': src.units[0], 'nodata': src.nodata, 'sourceShape': [src.height, src.width],
             'sourceCRS': str(src.crs), 'sourceTransform': list(src.transform)[:6]}
    dump(folder / 'surface.json', model)
    return url + 'surface.json'


def compare_captures(layers, folder):
    """Compare declared map support and explicit feature IDs, never image similarity."""
    masks, features = [], []
    for i, layer in enumerate(layers):
        with Image.open(folder / str(i) / '0/0-0.webp') as im:
            masks.append(np.asarray(im.convert('RGBA'))[:, :, 3] >= 128)
        buildings = json.loads((folder / str(i) / 'labels.json').read_bytes())['buildings']
        counts = Counter(b['id'] for b in buildings)
        features.append({b['id']: b['label'] for b in buildings if b['id'] and counts[b['id']] == 1})
    pairs = {}
    for i, first in enumerate(layers):
        for j in range(i+1, len(layers)):
            aa, bb = np.array(first['bounds']), np.array(layers[j]['bounds'])
            x, y = np.minimum(aa[:2], bb[:2])
            right, bottom = np.maximum(aa[2:], bb[2:])
            step = max(right-x, bottom-y)/384
            xx = np.arange(x+step/2, right, step)[None, :]
            yy = np.arange(y+step/2, bottom, step)[:, None]

            def support(box, mask):
                px = np.floor((xx-box[0])/(box[2]-box[0])*mask.shape[1]).astype(int)
                py = np.floor((yy-box[1])/(box[3]-box[1])*mask.shape[0]).astype(int)
                return ((px >= 0) & (py >= 0) & (px < mask.shape[1]) & (py < mask.shape[0])
                        & mask[py.clip(0, mask.shape[0]-1), px.clip(0, mask.shape[1]-1)])

            sa, sb = support(aa, masks[i]), support(bb, masks[j])
            common = int((sa & sb).sum())
            shared = features[i].keys() & features[j].keys()
            pairs[f'{i}:{j}'] = dict(commonSupportM2=round(common*step**2, 1), sampleStepM=round(step, 4),
                  sharedIDs=len(shared), differingLabels=sum(features[i][k] != features[j][k] for k in shared))
    return pairs


def scene_geography(detail, folder):
    def envelope(crs, shape, transform):
        return list(transform_bounds(crs, 'EPSG:4326', *array_bounds(*shape, Affine(*transform)),
                                     densify_pts=21))
    layers = detail['layers']
    def extent(layer):
        return envelope(layer['nativeCRS'], layer['nativeShape'], layer['nativeTransform'])
    anchor = extent(layers[0])
    bounds = {'labels': anchor}
    if layers[0]['phase'] == 'POST':
        bounds['postMap'] = anchor
    # One representative pre-event footprint: the capture with the most observed
    # joint support with the UAS overview. Do not span gaps by unioning envelopes.
    pre = [(detail['pairs'][f'0:{i}']['commonSupportM2'], i) for i, l in enumerate(layers)
           if i and l['phase'] == 'PRE']
    if pre and max(pre)[0] > 0:
        bounds['preMap'] = extent(layers[max(pre)[1]])
    if detail['terrain']:
        dsm = json.loads((folder/'surface.json').read_bytes())
        bounds['geometry'] = envelope(dsm['sourceCRS'], dsm['sourceShape'], dsm['sourceTransform'])
    return dict(bounds=anchor, layerBounds=bounds, overlapLayers=list(bounds))


def scene(name, entries, rows, args):
    base = name + '.geo.tif'
    split, _, _, _ = next(p for p in entries if p.endswith('/imagery/UAS/' + base)).split('/')
    slug = re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')
    url, folder = PUBLIC+slug+'/', OUT/slug
    captures = [p for p in entries if '/imagery/' in p and '/UAS_DSM/' not in p
                and (Path(p).name == base or Path(p).name.startswith(base + '_'))]
    captures.sort(key=lambda p: (('/UAS/' not in p), p))
    with rio.open(local(captures[0], entries, args)) as anchor:
        ll = Transformer.from_crs(anchor.crs, 4326, always_xy=True)
        lon, lat = ll.transform(*anchor.xy(anchor.height//2, anchor.width//2))
        crs = rio.CRS.from_epsg((32600 if lat >= 0 else 32700) + min(60, int((lon+180)//6)+1))
        t, _, _ = grid(anchor, crs, 0)
        ox, oy = t.c, t.f
    layers = []
    for i, path in enumerate(captures):
        part, _, kind, filename = path.split('/')
        print(f'  {path}', flush=True)
        row = rows[filename]
        prefix = f'{part}/annotations/{kind}/'
        labelpaths = [p for p in entries if p.startswith(prefix) and p.endswith('/'+filename+'.json')]
        kinds = {p.split('/')[3]: json.loads(local(p, entries, args).read_bytes()) for p in labelpaths}
        with rio.open(local(path, entries, args)) as src:
            t, w, h = grid(src, crs, args.max_edge)
            with WarpedVRT(src, crs=crs, transform=t, width=w, height=h,
                           add_alpha=ColorInterp.alpha not in src.colorinterp,
                           resampling=Resampling.bilinear, warp_mem_limit=64) as vrt:
                p = pyramid(vrt, folder / str(i), 0)
            labels, residual = annotations(src, crs, ox, oy, kinds)
            hist = Counter(b['label'] for b in labels['buildings'])
            dump(folder/str(i)/'labels.json', labels)
            layers.append(dict(p, sensor=kind, filename=filename, date=row['Date (mm/dd/yyy)'],
                               phase=row['Pre/Post Event'], provider=row['Platform / Provider'],
                               gsd=float(row['GSD (m/px)']) if row['GSD (m/px)'] not in ('','N/A') else None,
                               source=source(path), labelSources={p.split('/')[3]: source(p) for p in labelpaths},
                               bounds=[t.c-ox, oy-t.f, t.c-ox+t.a*w, oy-t.f-t.e*h],
                               tiles=url+str(i)+'/', labels=url+str(i)+'/labels.json', hist=dict(hist),
                               annotationCount=sum(hist.values()), vectors=len(labels['vectors']),
                               roads=len(labels['roads']), roadVectors=len(labels['roadVectors']),
                               pixelCheck=residual, nativeCRS=str(src.crs), nativeTransform=list(src.transform)[:6],
                               nativeShape=[src.height, src.width], bands=[b.name for b in src.colorinterp]))
    dsm = f'{split}/imagery/UAS_DSM/{base}'
    dem = None
    if dsm in entries:
        with rio.open(local(dsm, entries, args)) as src:
            dem = terrain(src, crs, ox, oy, folder, url)
    info = {'layers': layers, 'pairs': compare_captures(layers, folder), 'crs': str(crs), 'origin': [ox, oy], 'terrain': dem,
            'terrainSource': source(dsm) if dem else None, 'revision': REV}
    dump(folder/'scene.json', info)
    layer = layers[0]
    stats = {'buildingCount': layer['annotationCount'], 'adjustmentCount': layer['vectors']}
    if stats['buildingCount']:
        stats['destroyedFraction'] = layer['hist'].get('destroyed', 0) / stats['buildingCount']
    title, region = NAMES.get(name, (name, 'United States'))
    return dict(id=slug, title=title, event=rows[base]['Event'], region=region, thumbnail=url+'0/0/0-0.webp',
                detail=url+'scene.json', split=split, stats=stats, date=layer['date'],
                modalities=list(dict.fromkeys([l['sensor'] for l in layers] + (['DSM'] if dem else []))),
                tags=[split, 'building damage', 'orthomosaic'], latitude=lat, longitude=lon,
                **scene_geography(info, folder))


def validate(entries, args):
    """Read all installed products. Optionally independently project native RGB probes into the tiles."""
    def asset(url):
        if not url.startswith(PUBLIC):
            raise ValueError(f'Invalid asset URL: {url}')
        return OUT / url.removeprefix(PUBLIC)

    def manifest(url):
        return json.loads(asset(url).read_bytes())

    result = Counter()
    residuals, probe_maes = [], []
    for s in manifest(PUBLIC+'manifest.json')['scenes']:
        d = manifest(s['detail'])
        assert asset(s['thumbnail']).is_file()
        if d['terrain']:
            dem = manifest(d['terrain'])
            assert len(dem['values']) == dem['w']*dem['h'] and max(dem['w'], dem['h']) <= 144
            assert dem['dx'] > 0 and dem['dy'] > 0
            finite = [v for v in dem['values'] if v is not None]
            assert np.allclose([min(finite), max(finite)], dem['range'], atol=.001)
            result['surfaces'] += 1
        for layer in d['layers']:
            W, H, T, Z = (layer[k] for k in ('width', 'height', 'tileSize', 'maxZoom'))
            for z in range(Z+1):
                w, h = math.ceil(W/2**(Z-z)), math.ceil(H/2**(Z-z))
                for y in range(math.ceil(h/T)):
                    for x in range(math.ceil(w/T)):
                        with Image.open(asset(layer['tiles']+f'{z}/{x}-{y}.webp')) as im:
                            assert im.size == (min(T,w-x*T), min(T,h-y*T))
                            im.load()
                        result['tiles'] += 1
            a = manifest(layer['labels'])
            assert Counter(b['label'] for b in a['buildings']) == layer['hist']
            assert len(a['buildings']) == layer['annotationCount']
            assert len(a['vectors']) == layer['vectors']
            result.update(captures=1, buildingViews=len(a['buildings']), buildingVectors=len(a['vectors']),
                          roadFeatures=len(a['roads']), roadVectors=len(a['roadVectors']))
            result['checkedVertices'] += layer['pixelCheck']['vertices']
            if layer['pixelCheck']['maxPx'] is not None:
                residuals.append(layer['pixelCheck']['maxPx'])
            if not args.verify_sources:
                continue
            path = next(p for p in entries if p.endswith('/imagery/'+layer['sensor']+'/'+layer['filename']))
            with rio.open(local(path, entries, args)) as src:
                to_map = Transformer.from_crs(src.crs, d['crs'], always_xy=True)
                lx, ly, rx, ry = layer['bounds']
                errors = []
                for fy in np.linspace(.06, .94, 9):
                    for fx in np.linspace(.06, .94, 9):
                        col, row = int(src.width*fx), int(src.height*fy)
                        e, n = to_map.transform(*src.xy(row,col))
                        u, v = (e-d['origin'][0]-lx)*W/(rx-lx), (d['origin'][1]-n-ly)*H/(ry-ly)
                        if not (0 <= u < W and 0 <= v < H):
                            continue
                        win = Window(col, row, 1, 1)
                        if not src.dataset_mask(window=win)[0,0]:
                            continue
                        idx = [src.colorinterp.index(c)+1 for c in (ColorInterp.red, ColorInterp.green, ColorInterp.blue)
                               if c in src.colorinterp] or [1]*3
                        rgb = src.read(idx, window=win).astype(float).ravel()
                        if layer['displayStretch']:
                            lo, hi = layer['displayStretch']
                            rgb = np.clip((rgb-lo)*255/max(hi-lo,1e-9),0,255)
                        with Image.open(asset(layer['tiles']+f'{Z}/{int(u)//T}-{int(v)//T}.webp')) as tile:
                            rgba = tile.convert('RGBA').getpixel((int(u)%T,int(v)%T))
                        if rgba[3] > 200:
                            errors.append(float(np.mean(np.abs(rgb-np.array(rgba[:3])))))
                if errors:
                    mae = float(np.median(errors))
                    if mae > 40:
                        raise ValueError(f'Projected native RGB probes disagree with display (>40/255 median): {path}')
                    probe_maes.append(mae)
                    result['rgbProbes'] += len(errors)
    print(json.dumps(dict(result, largestWGS84ResidualPx=max(residuals, default=None),
                          worstCaptureMedianRGBAbsError=max(probe_maes, default=None)), indent=2))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--local-root', type=Path, default=ROOT/'.crasar-cache')
    p.add_argument('--download', action='store_true', help='fetch missing pinned sources; full mirror ~219 GB')
    p.add_argument('--refresh-inventory', action='store_true')
    p.add_argument('--inventory-only', action='store_true')
    p.add_argument('--validate', action='store_true', help='decode and check the installed products without rebuilding')
    p.add_argument('--verify-sources', action='store_true', help='with --validate, independently project native RGB probes into the display tiles')
    sel = p.add_mutually_exclusive_group()
    sel.add_argument('--full', action='store_true', help='ingest all 52 zones rather than the development sample')
    sel.add_argument('--scene', action='append', help='exact UAS basename, without .geo.tif; repeatable')
    p.add_argument('--extend', action='store_true', help='merge development survey imports into the existing manifest')
    p.add_argument('--max-edge', type=int, default=8192, help='maximum projected pyramid edge; 0 = native resolution')
    args = p.parse_args()
    if args.max_edge < 0:
        p.error('--max-edge must be >=0')
    entries = inventory(args.refresh_inventory)
    print(dict(Counter(k.split('/')[2] for k in entries if '/imagery/' in k)), flush=True)
    if args.inventory_only:
        return
    if args.validate:
        validate(entries, args)
        return
    if args.verify_sources:
        p.error('--verify-sources needs --validate')
    if args.extend and (args.full or not args.scene):
        p.error('--extend needs explicit --scene development selections')
    if args.extend:
        protocol = json.loads((ROOT/'static/splits/crasar-multisensor-v1.json').read_bytes())['splits']
        allowed = {r['unit'] for role in ('train','val') for r in protocol[role]
                   if r['split'] == role and r['native_split'] in ('train','valid')}
        if not set(args.scene) <= allowed:
            p.error('--extend accepts only frozen development surveys')
    with local('statistics.csv', entries, args).open() as f:
        rows = {r['Orthomosaic']: r for r in csv.DictReader(f)}
    names = sorted(Path(k).name.removesuffix('.geo.tif') for k in entries if '/imagery/UAS/' in k)
    scenes = []
    for name in names if args.full else args.scene or DEMO:
        if name not in names:
            p.error(f'Unknown UAS basename: {name}')
        if args.extend and not any(f'{p}/imagery/UAS/{name}.geo.tif' in entries for p in ('train','valid')):
            p.error(f'Not a native development survey: {name}')
        with rio.Env(GDAL_CACHEMAX=96*1024*1024):
            scenes.append(scene(name, entries, rows, args))
    if args.extend:
        old = json.loads((OUT/'manifest.json').read_bytes())['scenes']
        for s in old:
            if s['split'] in ('train', 'valid'):
                folder = OUT / s['id']
                s.update(scene_geography(json.loads((folder/'scene.json').read_bytes()), folder))
        scenes = list(({s['id']: s for s in old} | {s['id']: s for s in scenes}).values())
    dump(OUT/'manifest.json', dict(id='crasar', title='CRASAR-U-DROIDs', source=HF, revision=REV,
         description='Disaster orthomosaics with human building and road annotations. Local coverage: '
                     f'{len(scenes)} of {len(names)} UAS survey areas.', license='CC BY 4.0',
         paper='https://arxiv.org/abs/2407.17673', inventory=PUBLIC+'inventory.json',
         capabilities={'tiledImagery': True, 'alignmentVectors': True, 'buildingDamage': True,
                       'sensorComparison': True, 'roads': True, 'terrain': True}, scenes=scenes))


if __name__ == '__main__':
    main()

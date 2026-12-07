"""Export a shared, mask-supported UTM map crop per eligible PRE/POST survey."""
import argparse
from datetime import datetime
import json
import math
from pathlib import Path
import re
from urllib.parse import unquote

from affine import Affine
import numpy as np
import rasterio as rio
from rasterio.enums import ColorInterp, Resampling
from rasterio.vrt import WarpedVRT
from rasterio.windows import Window

from crasar import OUT, ROOT, REV, HF, PUBLIC, dump, read_rgba


def crop_box(mask):
    """Choose the most central square with every output cell supported in every epoch."""
    height, width = mask.shape
    sums = np.pad(mask.astype(np.int32).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    for edge in (384, 256, 192, 128, 96, 64):
        if min(height, width) < edge:
            continue
        counts = sums[edge:, edge:] - sums[:-edge, edge:] - sums[edge:, :-edge] + sums[:-edge, :-edge]
        ys, xs = np.nonzero(counts == edge**2)
        if len(ys):
            near = ((ys-(height-edge)/2)**2 + (xs-(width-edge)/2)**2).argmin()
            return int(xs[near]), int(ys[near]), edge
    raise ValueError('No shared 64 m square with valid source masks across all epochs')


def export(scene, cache):
    folder = OUT / scene['id']
    detail = json.loads((folder/'scene.json').read_bytes())
    layers = detail['layers']
    if not {'PRE', 'POST'} <= {l['phase'] for l in layers}:
        return None
    xmin, ymin, xmax, ymax = layers[0]['bounds']
    ox, oy = detail['origin']
    west, north = math.floor(ox+xmin), math.ceil(oy-ymin)
    width, height = math.ceil(ox+xmax)-west, north-math.floor(oy-ymax)
    crs = detail['crs']
    transform = Affine(1, 0, west, 0, -1, north)

    def image(layer, window=None):
        prefix = HF + '/resolve/' + REV + '/'
        if not layer['source'].startswith(prefix):
            raise ValueError('Unexpected raster source')
        path = unquote(layer['source'][len(prefix):])
        if path.split('/')[0] != scene['split']:
            raise ValueError(f'{path}: wrong parent split')
        with rio.open(cache/path) as src, WarpedVRT(
                src, crs=crs, transform=transform, width=width, height=height,
                add_alpha=ColorInterp.alpha not in src.colorinterp,
                resampling=Resampling.bilinear, warp_mem_limit=64) as vrt:
            if window is None:
                return vrt.dataset_mask() == 255
            edge = int(window.width)
            return read_rgba(vrt, window, edge, edge, layer['displayStretch'])

    common = np.ones((height, width), dtype=bool)
    for layer in layers:
        common &= image(layer)
    col, row, edge = crop_box(common)
    window = Window(col, row, edge, edge)
    frames = []
    target = folder/'epochs'
    target.mkdir(exist_ok=True)
    for i, layer in enumerate(layers):
        stamp = datetime.strptime(layer['date'], '%m/%d/%Y').date().isoformat()
        fid = f"{stamp}-{layer['sensor'].lower()}-{i}"
        rgba = image(layer, window)
        if rgba.getchannel('A').getextrema() != (255, 255):
            raise ValueError(f'{fid}: common crop contains masked pixels')
        filename = fid+'.png'
        rgba.convert('RGB').save(target/filename)
        frames.append(dict(id=fid, date=stamp, date_precision='day',
                           date_source=HF+'/blob/'+REV+'/statistics.csv', url=PUBLIC+scene['id']+'/epochs/'+filename,
                           sensor=layer['sensor'], source_url=layer['source'], phase=layer['phase'],
                           layerIndex=i, nativeGsdM=layer['gsd']))
    x, y = transform * (col, row)
    return dict(crs=crs, bounds=[x, y-edge, x+edge, y], size=[edge, edge], gsd_m=1,
                frames=sorted(frames, key=lambda f: f['date']),
                method='North-up 1 m UTM grid, bilinear RGB. Every output cell passes all source valid-data masks; unflagged artifacts may remain. No image registration or independent tie points.')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--local-root', type=Path, default=ROOT/'.crasar-cache')
    args = p.parse_args()
    manifest = json.loads((OUT/'manifest.json').read_bytes())
    groups = json.loads((ROOT/'static/splits/crasar-multisensor-v1.json').read_bytes())['splits']
    allowed = {(re.sub(r'[^a-z0-9]+', '-', r['unit'].lower()).strip('-'), r['native_split'])
               for role in ('train', 'val') for r in groups[role]
               if r['split'] == role and r['native_split'] in ('train','valid')}
    with rio.Env(GDAL_CACHEMAX=96*1024*1024):
        for scene in manifest['scenes']:
            if (scene['id'], scene['split']) in allowed:
                grid = export(scene, args.local_root)
                if grid:
                    scene['temporalGrid'] = grid
                    print(scene['id'], grid['size'], len(grid['frames']), flush=True)
    dump(OUT/'manifest.json', manifest)


if __name__ == '__main__':
    main()

"""Link actual development map crops to overlapping CRASAR UAS pixels, offline."""
import argparse
import json
from pathlib import Path
import sys
from urllib.parse import unquote, urlsplit

import numpy as np
from PIL import Image
import rasterio as rio
from rasterio.enums import ColorInterp, Resampling
from rasterio.transform import from_bounds
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform_bounds

from crasar import HF, OUT, REV, ROOT, dump
sys.path.insert(0, str(ROOT))
from browse import catalog, permits


def link(cache):
    eligible = {ds: catalog(ROOT, ds)[1] for ds in ('crasar', 'fdot', 'noaa')}
    doc = json.loads((OUT/'manifest.json').read_bytes())
    for scene in doc['scenes']:
        if scene['id'] not in eligible['crasar']:
            continue
        refs = {}
        d = json.loads((OUT/scene['id']/'scene.json').read_bytes())
        layer = d['layers'][0]
        prefix = f'{HF}/resolve/{REV}/{scene["split"]}/imagery/UAS/'
        if not layer['source'].startswith(prefix):
            raise ValueError(f'{scene["id"]}: unexpected source')
        native = cache/scene['split']/'imagery/UAS'/unquote(layer['source'][len(prefix):])
        with rio.open(native) as src:
            for other in eligible['noaa'].values():
                grid = other.get('temporalGrid')
                if not grid:
                    continue
                w, s, e, n = transform_bounds(src.crs, grid['crs'], *src.bounds)
                west, south, east, north = grid['bounds']
                if max(w, west) >= min(e, east) or max(s, south) >= min(n, north):
                    continue
                width, height = grid['size']
                t = from_bounds(west, south, east, north, width, height)
                with WarpedVRT(src, crs=grid['crs'], transform=t, width=width, height=height,
                               add_alpha=ColorInterp.alpha not in src.colorinterp,
                               resampling=Resampling.nearest) as vrt:
                    uas = vrt.dataset_mask() == 255
                for frame in grid['frames']:
                    url = urlsplit(frame['url'])
                    parts = unquote(url.path).split('/')
                    if (url.netloc or url.scheme or parts[:2] != ['', 'data'] or len(parts) < 5
                            or any(p in ('', '.', '..') for p in parts[2:])):
                        raise ValueError(f'{frame["url"]}: unsafe map asset')
                    ds, sid = parts[2:4]
                    if ds not in ('fdot', 'noaa') or not permits(ds, parts[3:], eligible[ds]):
                        raise ValueError(f'{frame["url"]}: not an eligible Florida reference')
                    with Image.open(ROOT.joinpath(*parts[1:])) as im:
                        if im.size != (width, height):
                            raise ValueError('Map asset size disagrees with declared grid')
                        pixels = int(np.count_nonzero(uas & (np.asarray(im.convert('RGBA'))[:, :, 3] == 255)))
                    if not pixels:
                        continue
                    key = (ds, sid)
                    if key not in refs:
                        refs[key] = dict(dataset=ds, id=sid, title=eligible[ds][sid]['title'], observations=[])
                    refs[key]['observations'].append(dict(date=frame['date'], jointPixels=pixels,
                              gridPixels=width*height, gsdM=grid['gsd_m']))
        if refs:
            scene['externalReferences'] = list(refs.values())
            print(scene['id'], [(k, r['observations']) for k,r in refs.items()])
        else:
            scene.pop('externalReferences', None)
    dump(OUT/'manifest.json', doc)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--local-root', type=Path, default=ROOT/'.crasar-cache')
    link(parser.parse_args().local_root)

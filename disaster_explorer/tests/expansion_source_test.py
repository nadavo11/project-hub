"""Numeric GIS acceptance with importer dependencies.

.venv/bin/python -m unittest discover -s tests -p expansion_source_test.py -v
"""
import json
from pathlib import Path
import unittest
from zipfile import ZipFile

import numpy as np
import rasterio
from PIL import Image
from rasterio.transform import from_bounds
from rasterio.vrt import WarpedVRT


ROOT = Path(__file__).resolve().parents[1]


class ReleaseGeometry(unittest.TestCase):
    def test_florida_valid_map_support_and_camera_sidecars(self):
        crasar = {s["id"]: s for s in json.loads((ROOT / "data/crasar/manifest.json").read_bytes())["scenes"]}
        for dataset in ("fdot", "noaa"):
            scenes = json.loads((ROOT / f"data/{dataset}/manifest.json").read_bytes())["scenes"]
            for scene in scenes:
                with self.subTest(dataset=dataset, scene=scene["id"]):
                    detail = json.loads((ROOT / scene["detail"][1:]).read_bytes())
                    grid = detail["grid"]
                    width, height = grid["size"]
                    parent = crasar[scene["parent"]]
                    layer = json.loads((ROOT / parent["detail"][1:]).read_bytes())["layers"][0]
                    src = ROOT / ".crasar-cache" / parent["split"] / "imagery/UAS" / layer["filename"]
                    with rasterio.open(src) as ds, WarpedVRT(ds, crs=grid["crs"], width=width, height=height,
                             transform=from_bounds(*grid["bounds"], width, height)) as vrt:
                        joint = vrt.dataset_mask() > 0
                    for layer in detail["layers"]:
                        with Image.open(ROOT / layer["url"][1:]) as im:
                            self.assertEqual(im.size, (width, height))
                            mask = np.asarray(im.convert("RGBA"))[:, :, 3] > 0
                            self.assertEqual(mask.sum(), layer["validPixels"])
                            joint &= mask
                    self.assertGreater(joint.sum(), 0)
                    self.assertEqual(joint.sum(), detail["overlap"]["jointPixels"])
                    self.assertAlmostEqual(joint.sum() * grid["gsd_m"] ** 2, detail["overlap"]["jointAreaM2"])
                    for capture in detail["captures"]:
                        source = dict(s.split(":", 1) for s in (ROOT / capture["geometry"][1:]).read_text().splitlines() if ":" in s)
                        corners = [[float(source[f"{k}_lon"]), float(source[f"{k}_lat"])] for k in ("ul", "ur", "lr", "ll")]
                        self.assertEqual(corners, capture["groundCorners"])
                        self.assertEqual(capture["anglesDeg"], {k: float(source[k]) for k in ("omega", "phi", "kappa")})
                        with Image.open(ROOT / capture["url"][1:]) as im:
                            self.assertEqual(list(im.size), capture["size"])
                            self.assertEqual(im.getexif().get_ifd(34665)[36867], capture["exif"]["timestamp"])

    def test_zackenberg_differences_and_native_tie_covariance(self):
        scene, = json.loads((ROOT / "data/zackenberg/manifest.json").read_bytes())["scenes"]
        grid = scene["temporalGrid"]
        dems = {}
        with ZipFile(ROOT / "data/zackenberg/.cache/uncertainty_assessment.zip") as release:
            for epoch in scene["epochs"]:
                with rasterio.open(ROOT / epoch["metrics"][1:]) as ds:
                    self.assertEqual(ds.crs.to_string(), grid["crs"])
                    np.testing.assert_allclose(ds.bounds, grid["bounds"], rtol=0, atol=1e-6)
                    self.assertEqual((ds.width, ds.height), tuple(grid["size"]))
                    dems[epoch["date"]] = ds.read(1)
                p = epoch["points"]
                points = json.loads((ROOT / p["url"][1:]).read_bytes())
                sampled = np.array(points["rows"])
                west, south, east, north = grid["bounds"]
                self.assertTrue(np.all((west <= sampled[:, 0]) & (sampled[:, 0] < east)
                                       & (south < sampled[:, 1]) & (sampled[:, 1] <= north)))
                np.testing.assert_allclose(sampled[:, [6, 9, 11]], (sampled[:, 3:6] / 1000) ** 2, atol=1e-6)
                wanted = {tuple(row) for row in sampled[[0, len(sampled) // 2, -1]]}
                with release.open(p["member"]) as source:
                    self.assertEqual(source.readline().decode().strip().split("\t"), points["columns"])
                    for line in source:
                        wanted.discard(tuple(map(float, line.split())))
                        if not wanted:
                            break
                self.assertFalse(wanted, "Displayed points not in published covariance file")
        for change in scene["changes"]:
            with rasterio.open(ROOT / change["raster"][1:]) as ds:
                delta = ds.read(1)
            mask = np.isfinite(delta)
            self.assertEqual(mask.sum(), change["statistics"]["valid"])
            self.assertTrue(0 < mask.sum() < mask.size)
            expected = dems[change["after"]] - dems[change["before"]]
            np.testing.assert_allclose(delta[mask], expected[mask], atol=1e-5)

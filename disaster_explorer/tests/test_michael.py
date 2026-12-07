"""Verify the published comparison using the GeoTIFF headers and actual pixels."""
import hashlib
import json
from pathlib import Path
import unittest

import numpy as np
from PIL import Image
import rasterio
from rasterio.enums import ColorInterp
from rasterio.warp import transform_bounds


ROOT = Path(__file__).resolve().parents[1]


class MichaelPair(unittest.TestCase):
    def test_raster_support_matches_previews_and_catalog(self):
        scene, = json.loads((ROOT / "data/michael/manifest.json").read_text())["scenes"]
        detail = json.loads((ROOT / scene["detail"].lstrip("/")).read_text())
        grid = detail["grid"]
        joint = None
        for layer in detail["layers"]:
            with rasterio.open(ROOT / layer["geotiff"].lstrip("/")) as src:
                self.assertEqual(src.crs.to_string(), grid["crs"])
                self.assertEqual(list(src.bounds), grid["bounds"])
                self.assertEqual([src.width, src.height], grid["size"])
                self.assertEqual(src.res, (grid["gsd_m"], grid["gsd_m"]))
                np.testing.assert_allclose(transform_bounds(src.crs, 4326, *src.bounds), scene["bounds"])
                self.assertEqual(src.colorinterp[-1], ColorInterp.alpha)
                rgba = src.read()
                valid = src.dataset_mask() > 0
            with Image.open(ROOT / layer["url"].lstrip("/")) as image:
                np.testing.assert_array_equal(np.asarray(image).transpose(2, 0, 1), rgba)
            self.assertEqual(hashlib.sha256(rgba.tobytes()).hexdigest(), layer["rgbaSha256"])
            self.assertEqual(valid.sum(), layer["validPixels"])
            self.assertGreater(np.std(rgba[:3, valid]), 10)
            joint = valid if joint is None else joint & valid
        self.assertEqual(joint.sum(), detail["jointValidPixels"])
        self.assertEqual(joint.sum() * grid["gsd_m"]**2, scene["stats"]["jointAreaM2"])

    def test_orthophotos_not_mislabeled_as_contemporaneous(self):
        scene, = json.loads((ROOT / "data/michael/manifest.json").read_text())["scenes"]
        pre, post = scene["temporalGrid"]["frames"]
        self.assertEqual((pre["date"], post["date"]), ("2017-10-24", "2018-10-11"))
        self.assertIn("USDA", pre["sensor"])
        self.assertIn("NOAA", post["sensor"])
        self.assertEqual(scene["split"], "unpartitioned")
        self.assertEqual(set(scene["overlapLayers"]), {"preMap", "postMap"})
        self.assertNotIn("originalFootprints", scene)

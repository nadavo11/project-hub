"""Offline checks against the installed, original RescueNet training members."""
import hashlib
import json
from pathlib import Path
import unittest
from zipfile import ZipInfo

from PIL import Image

from adapters.rescuenet import dms, train_members


ROOT = Path(__file__).resolve().parents[1]


class RescueNetTrainingSubset(unittest.TestCase):
    def test_nontrain_members_rejected(self):
        with self.assertRaisesRegex(ValueError, "train namespaces"):
            train_members([ZipInfo("test-org-img/10778.jpg")])
        self.assertIsNone(dms((29, 57, 10), None, "lat"))
        with self.assertRaisesRegex(ValueError, "coordinate"):
            dms((180, 0, 5), "W", "lon")

    def test_original_pairs_native_clock_camera_bounds_and_pixels(self):
        manifest = json.loads((ROOT / "data/rescuenet/manifest.json").read_text())
        scene, = manifest["scenes"]
        self.assertEqual(scene["split"], "train")
        self.assertEqual(len(scene["frames"]), 8)
        self.assertEqual(len(set(f["id"] for f in scene["frames"])), 8)
        lons, lats, times = [], [], []
        for f in scene["frames"]:
            key = f["id"]
            for kind, member in (("image", f"train-org-img/{key}.jpg"), ("mask", f"train-label-img/{key}_lab.png")):
                self.assertEqual(f["sourceMembers"][kind]["member"], member)
                path = ROOT / f[kind].lstrip("/")
                self.assertEqual(path.parent, ROOT / "data/rescuenet/michael-train")
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), f["sourceMembers"][kind]["sha256"])
                with Image.open(path) as im:
                    self.assertEqual(im.size, (f["width"], f["height"]))
                    if kind == "mask":
                        hist = im.histogram()
                        self.assertEqual(f["classPixels"], hist[:11])
                        self.assertEqual(sum(hist[11:]), 0)
                        continue
                    gps = im.getexif().get_ifd(34853)
                    for dest, tag, sign, name in ((lons, 4, "W", "longitude"), (lats, 2, "S", "latitude")):
                        deg, minutes, seconds = map(float, gps[tag])
                        value = (deg + minutes/60 + seconds/3600) * (-1 if gps[tag-1] == sign else 1)
                        self.assertAlmostEqual(f["metadata"][name], value)
                        dest.append(f["metadata"][name])
                    stamp = im.getexif().get_ifd(34665)[36867]
                    self.assertEqual(f["metadata"]["dateTimeOriginal"], stamp)
                    times.append(stamp)
        self.assertEqual(times, sorted(times))
        self.assertEqual(scene["layerBounds"]["original"], [min(lons), min(lats), max(lons), max(lats)])
        self.assertEqual(scene["layerBoundsKind"]["original"], "camera-centers")
        self.assertNotIn("originalFootprints", scene)

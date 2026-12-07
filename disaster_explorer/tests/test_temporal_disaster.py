import json
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.build_temporal_disaster import build
from temporal import load


class TemporalBridge(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        data = self.root / "data/noaa"
        (data / "coast").mkdir(parents=True)
        (self.root / "static/splits").mkdir(parents=True)
        self.protocol = self.root / "static/splits/noaa-dev-v1.json"
        self.role("train")
        frames = []
        for year in ("2019", "2022"):
            Image.new("RGB", (2, 2)).save(data / "coast" / f"{year}.png")
            frames.append(dict(id=year, date=year, date_precision="year", date_source="test fixture",
                               url=f"/data/noaa/coast/{year}.png", source_url="https://example.org/fixture"))
        self.path = data / "manifest.json"
        self.doc = dict(id="noaa", title="Test fixture", source="https://example.org",
                        scenes=[dict(id="coast", title="Coast", split="unpartitioned",
                                     temporalGrid=dict(bounds=[0, 0, 2, 2], size=[2, 2], crs="EPSG:32617",
                                                       gsd_m=1, frames=frames))])
        self.path.write_text(json.dumps(self.doc))

    def role(self, role):
        self.protocol.write_text(json.dumps([dict(unit="coast", split=role, native_split="unpartitioned")]))

    def test_derivatives_follow_current_source_membership(self):
        self.assertEqual(build("noaa", self.root), [("coast", 2)])
        self.assertIn("coast", load(self.root, "noaa-epochs")[1])
        self.role("test")
        self.assertFalse(load(self.root, "noaa-epochs")[1])

    def test_rejects_mismatched_dimensions(self):
        self.doc["scenes"][0]["temporalGrid"]["size"] = [3, 2]
        self.path.write_text(json.dumps(self.doc))
        with self.assertRaisesRegex(ValueError, "inconsistent pixel grid"):
            build("noaa", self.root)

"""xbd-pairs builder and temporal asset policy; run: python3 -m unittest discover -s tests -v"""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import temporal  # noqa: E402
from browse import catalog  # noqa: E402
from build_temporal_xbd import polygons, rings  # noqa: E402


class XbdPairs(unittest.TestCase):
    def test_wkt_rings(self):
        self.assertEqual(rings("POLYGON ((0 0, 4 0, 4 3, 0 0))"), [[[0, 0], [4, 0], [4, 3], [0, 0]]])
        self.assertEqual(polygons({"features": {"xy": [
            {"properties": {"feature_type": "building", "subtype": "destroyed", "uid": "u"},
             "wkt": "POLYGON ((0 0, 1 0, 1 1, 0 0))"},
            {"properties": {"feature_type": "road"}, "wkt": "POLYGON ((0 0, 1 0, 1 1, 0 0))"}]}})[0]["class"], "destroyed")

    def test_manifest_matches_browse_policy_and_labels(self):
        base = ROOT / "data/temporal/xbd-pairs"
        public, scenes = temporal.load(ROOT, "xbd-pairs")
        _, visible = catalog(ROOT, "xbd")
        self.assertEqual(public["hiddenScenes"], 0)
        self.assertEqual(set(scenes), set(visible))
        for sid, scene in scenes.items():
            self.assertIn(scene["split"], ("train", "val"))
            self.assertEqual(scene["registration"], "native-pair")
            label = json.loads((ROOT / "data/xbd/original" / visible[sid]["nativeSplit"] / "labels"
                                / f"{sid}_pre_disaster.json").read_bytes())
            pre = next(f for f in scene["frames"] if f["id"] == "pre")
            self.assertEqual(pre["date"], label["metadata"]["capture_date"][:10])
            self.assertEqual([f["id"] for f in scene["frames"]], ["pre", "post"])
            for f in scene["frames"]:
                self.assertTrue(temporal.permits(Path(f["url"]).parts, scenes))
                self.assertTrue((base / f["url"]).is_file())
            for o in scene["overlays"]:
                self.assertTrue((base / o["url"]).is_file())

    def test_unlisted_scene_assets_are_not_permitted(self):
        _, scenes = temporal.load(ROOT, "xbd-pairs")
        self.assertFalse(temporal.permits(["scenes", "hurricane-matthew_00000010", "post.png"], scenes))
        self.assertFalse(temporal.permits(["manifest.json"], scenes))
        self.assertFalse((ROOT / "data/temporal/xbd-pairs/scenes/hurricane-matthew_00000010").exists())


if __name__ == "__main__":
    unittest.main()

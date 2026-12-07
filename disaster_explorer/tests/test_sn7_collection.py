from hashlib import sha256
import json
from pathlib import Path
import re
import unittest

from PIL import Image

import temporal

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "data/temporal/spacenet7"
MANIFEST = json.loads((BASE / "manifest.json").read_bytes())
ROLES = {r["unit"]: r["split"] for r in json.loads((ROOT / "static/splits/sn7-aoi-v1.json").read_bytes())}


class Spacenet7Collection(unittest.TestCase):
    def test_contract_and_split(self):
        self.assertEqual((MANIFEST["schema"], MANIFEST["id"]), (temporal.SCHEMA, "spacenet7"))
        self.assertIn("recognizability", MANIFEST["description"])
        self.assertIn("CC BY-SA 4.0", MANIFEST["license"])
        for scene in MANIFEST["scenes"]:
            unit = "SN7_buildings/train/" + scene["title"].split()[-1]
            self.assertEqual(scene["split"], ROLES.get(unit))
        public, scenes = temporal.load(ROOT, "spacenet7")
        self.assertTrue(scenes)
        self.assertTrue(all(s["split"] in ("train", "val") for s in public["scenes"]))
        self.assertEqual(public["hiddenScenes"], len(MANIFEST["scenes"]) - len(scenes))

    def test_frames_share_grid_and_match_hashes(self):
        for scene in MANIFEST["scenes"]:
            self.assertEqual(scene["registration"], "georeferenced-identical")
            dates = [f["date"] for f in scene["frames"]]
            self.assertEqual(dates, sorted(dates))
            self.assertEqual([f["id"] for f in scene["frames"]], dates)
            for frame in scene["frames"]:
                self.assertRegex(frame["date"], r"\d{4}-\d{2}")
                self.assertEqual(frame["date_precision"], "month")
                path = BASE / frame["url"]
                self.assertEqual(sha256(path.read_bytes()).hexdigest(), frame["sha256"])
                with Image.open(path) as image:
                    self.assertEqual(list(image.size), scene["size"])
                self.assertRegex(frame["source_member"], rf"global_monthly_{frame['date'].replace('-', '_')}_mosaic_")

    def test_overlays_parse_and_stay_in_frame(self):
        for scene in MANIFEST["scenes"]:
            ids = {f["id"] for f in scene["frames"]}
            w, h = scene["size"]
            for overlay in scene["overlays"]:
                self.assertEqual(overlay["coordinate_space"], "pixel")
                self.assertLessEqual(set(overlay["frame_ids"]), ids)
                data = json.loads((BASE / overlay["url"]).read_bytes())
                self.assertEqual(data["size"], scene["size"])
                self.assertEqual(set(data["frames"]), set(overlay["frame_ids"]) | ({scene["frames"][0]["id"]} if overlay["id"] == "changes" else set()))
            footprints = json.loads((BASE / f"scenes/{scene['id']}/footprints.json").read_bytes())["frames"]
            for fid, frame in footprints.items():
                self.assertEqual(frame["count"], len(frame["features"]))
                for f in frame["features"][:200]:
                    self.assertTrue(all(-5 <= x <= w + 5 and -5 <= y <= h + 5 for x, y in f["polygon"]))
            changes = json.loads((BASE / f"scenes/{scene['id']}/changes.json").read_bytes())["frames"]
            order = [f["id"] for f in scene["frames"]]
            for prev, fid in zip(order, order[1:]):
                a = {f["id"] for f in footprints[prev]["features"]}
                b = {f["id"] for f in footprints[fid]["features"]}
                self.assertEqual(set(changes[fid]["added"]), b - a)
                self.assertEqual(set(changes[fid]["removed"]), a - b)


if __name__ == "__main__":
    unittest.main()

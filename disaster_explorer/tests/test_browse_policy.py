import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from browse import DEVELOPMENT_COLLECTIONS, PROTOCOLS, catalog, permits


class DevelopmentCatalog(unittest.TestCase):
    def test_new_scene_directories_require_development_membership(self):
        with TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            root = Path(tmp)
            (root / "static/splits").mkdir(parents=True)
            roles = [("eligible", "train", "unpartitioned"), ("protocol-test", "test", "train"),
                     ("native-test", "train", "test"), ("native-holdout", "val", "holdout"),
                     ("disagrees", "val", "val")]
            for dataset in DEVELOPMENT_COLLECTIONS:
                with self.subTest(dataset=dataset):
                    base = root / "data" / dataset
                    base.mkdir(parents=True)
                    (base / "manifest.json").write_text(json.dumps({"id": dataset, "scenes": [
                        {"id": key, "split": "test" if key == "disagrees" else native}
                        for key, _, native in roles] + [{"id": "unknown", "split": "train"}]}))
                    (root / "static/splits" / (PROTOCOLS[dataset] + ".json")).write_text(json.dumps([
                        {"unit": key, "split": role, "native_split": native} for key, role, native in roles]))
                    _, visible = catalog(root, dataset)
                    self.assertEqual(set(visible), {"eligible"})
                    for key in [r[0] for r in roles] + ["unknown"]:
                        self.assertEqual(permits(dataset, [key, "original", "frame.jpg"], visible), key == "eligible")

    def test_requires_frozen_and_native_membership(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "static/splits").mkdir(parents=True)
            (root / "data/xbd").mkdir(parents=True)
            memberships = [
                {"unit": "a", "split": "train", "native_split": "tier3"},
                {"unit": "b", "split": "test", "native_split": "tier3"},
                {"unit": "c", "split": "val", "native_split": "train"},
                {"unit": "d", "split": "train", "native_split": "hold"},
            ]
            (root / "static/splits/xbd-event-v1.json").write_text(json.dumps(memberships))
            (root / "data/xbd/manifest.json").write_text(json.dumps({"scenes": [
                {"id": k, "split": role} for k, role in
                [("a", "tier3"), ("b", "tier3"), ("c", "test"), ("d", "hold"), ("unknown", "train")]
            ]}))
            result, scenes = catalog(root, "xbd")
            self.assertEqual([(s["id"], s["browseSplit"]) for s in result["scenes"]], [("a", "train")])
            self.assertTrue(permits("xbd", ["original", "tier3", "images", "a_post_disaster.png"], scenes))
            self.assertFalse(permits("xbd", ["original", "test", "images", "a_post_disaster.png"], scenes))
            self.assertFalse(permits("xbd", ["b.json"], scenes))

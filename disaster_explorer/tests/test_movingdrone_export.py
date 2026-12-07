import json
from importlib.util import find_spec
from pathlib import Path
import shutil
import unittest
from uuid import uuid4

from PIL import Image

from adapters.movingdrone_export import digest, export


class CohortExport(unittest.TestCase):
    def setUp(self):
        self.root = (Path.cwd() / (".cohort-test-" + uuid4().hex))
        self.folder = self.root / "data/temporal/sample"
        (self.folder / "scenes/river").mkdir(parents=True)
        self.addCleanup(shutil.rmtree, self.root)
        self.rows = []
        for i, day in enumerate(["2017-08-05", "2017-08-06"]):
            name = f"scenes/river/map-{i}.png"
            Image.new("RGB", (20, 12), (60*i, 100, 30)).save(self.folder / name)
            self.rows.append(dict(id=str(i), date=day, date_precision="day", date_source="survey",
                                  source_url="survey:map", url=name, sha256=digest((self.folder/name).read_bytes())))
        self.scene = dict(id="river", split="train", frames=self.rows, registration="georeferenced-identical",
                          size=[20, 12], bounds=[500, 600, 540, 624], crs="EPSG:32627")
        self.out = self.root / "out"

    def freeze(self, **opts):
        m = dict(schema="temporal-collection/v1", id="sample", credit="tests", license="test",
                 split_protocol="test fixture", scenes=[self.scene])
        (self.folder / "manifest.json").write_text(json.dumps(m))
        export("sample", "river", ["0", "1"], self.out, root=self.root, **opts)
        return json.loads((self.out / "cohort.json").read_bytes())

    def test_two_days_keep_real_keys_not_fictitious_years(self):
        result = self.freeze()
        self.assertEqual([r["year"] for r in result["images"]], ["2017-08-05", "2017-08-06"])
        self.assertEqual(result["grid"]["pixel_corner_to_crs"], [2, 0, 500, 0, -2, 624])
        self.assertEqual(result["landmarks"][0]["world_xy"], [505, 621])
        self.assertFalse(result["eligibility"]["absolute_pose_scoring"])
        self.assertFalse(result["independent_ground_truth"])
        for r in result["images"]:
            self.assertEqual(r["sha256"], digest((self.out / r["url"]).read_bytes()))
        with self.assertRaisesRegex(ValueError, "overwrite"):
            self.freeze()

    def test_refuses_wrong_hash_or_hidden_scene(self):
        self.rows[-1]["sha256"] = "a"*64
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.freeze()
        self.assertFalse(self.out.exists())
        self.scene["split"] = "test"
        with self.assertRaisesRegex(ValueError, "visible"):
            self.freeze()

    def test_opaque_shared_window_preserves_source_coordinates(self):
        path = self.folder / self.rows[0]["url"]
        with Image.open(path) as rgb:
            rgba = rgb.convert("RGBA")
        rgba.putpixel((0, 0), (0, 0, 0, 0))
        rgba.save(path)
        self.rows[0]["sha256"] = digest(path.read_bytes())
        with self.assertRaisesRegex(ValueError, "opaque"):
            self.freeze()
        result = self.freeze(window=[2, 3, 18, 11])
        self.assertEqual(result["grid"]["bounds_crs"], [504, 602, 536, 618])
        self.assertEqual(result["images"][0]["source_center_to_preview_center"], [1, 0, -2, 0, 1, -3])
        self.assertEqual(result["landmarks"][0]["world_xy"], [508, 616])

    def test_refuses_grid_mismatch_unregistered_and_outside_scene(self):
        self.scene["size"] = [12, 20]
        with self.assertRaisesRegex(ValueError, "declared grid"):
            self.freeze()
        self.scene["registration"] = "native-pair"
        with self.assertRaisesRegex(ValueError, "common-grid"):
            self.freeze()
        self.scene["registration"] = "georeferenced-identical"
        self.rows[0]["url"] = "scenes/river/../other/map.png"
        with self.assertRaisesRegex(ValueError, "outside scene"):
            self.freeze()

    @unittest.skipUnless(find_spec("pyproj"), "raw-frame proximity checks need the ingestion venv")
    def test_cross_view_has_no_query_world_coordinates(self):
        parent = self.root / "data/zackenberg"
        (parent / "river").mkdir(parents=True)
        name = parent / "river/raw.jpg"
        Image.new("RGB", (31, 20), "green").save(name)
        row = dict(url="/data/zackenberg/river/raw.jpg", sha256=digest(name.read_bytes()),
                   source_url="survey:archive", member="raw.jpg", lon=-20, lat=74.5)
        (parent / "manifest.json").write_text(json.dumps(dict(id="zackenberg", scenes=[
            dict(id="river", split="development", rawFrames=[row])])))
        splits = self.root / "static/splits"
        splits.mkdir(parents=True)
        (splits / "zackenberg-dev-v1.json").write_text(json.dumps([
            dict(unit="river", native_split="development", split="train")]))
        with self.assertRaisesRegex(ValueError, "same visible parent"):
            self.freeze(query=("zackenberg", 0))
        self.scene["browse_parents"] = [["zackenberg", "river"]]
        with self.assertRaisesRegex(ValueError, "geotag outside"):
            self.freeze(query=("zackenberg", 0))
        self.scene.update(crs="EPSG:4326", bounds=[-21, 74, -19, 75])
        result = self.freeze(query=("zackenberg", 0))
        self.assertEqual(result["view_geometry"], "cross-view")
        self.assertEqual(result["anchor_year"], 0)
        self.assertNotIn("grid", result)
        self.assertNotIn("world_xy", result["landmarks"][0])
        self.assertEqual(result["images"][0]["source_member"], "raw.jpg")
        self.assertFalse(result["eligibility"]["point_accuracy_scoring"])


if __name__ == "__main__":
    unittest.main()

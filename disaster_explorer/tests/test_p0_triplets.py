"""Check installed triplets against source pixels, original camera clocks and release members."""
from datetime import datetime
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from PIL import Image
from pyproj import Transformer
import rasterio


ROOT = Path(__file__).resolve().parents[1]


def local(url):
    return ROOT / url.lstrip("/")


def load(url):
    return json.loads(local(url).read_bytes())


def coordinate(gps, tag):
    degrees, minutes, seconds = map(float, gps[tag])
    return (degrees + minutes/60 + seconds/3600) * (-1 if gps[tag-1] in ("W", "S") else 1)


class RescueTriplet(unittest.TestCase):
    def test_geotiff_support_at_original_camera_centers(self):
        scene, = load("data/rescuenet/manifest.json")["scenes"]
        index = load(scene["mapIndex"])
        raw = {r["id"]: r for r in scene["rawFrames"]}
        self.assertEqual(set(raw), set(index["cameras"]))
        stamps = []
        centers = {}
        for frame in scene["frames"]:
            key = frame["id"]
            with Image.open(local(frame["image"])) as jpeg:
                gps = jpeg.getexif().get_ifd(34853)
                lon, lat = coordinate(gps, 4), coordinate(gps, 2)
                stamp = jpeg.getexif().get_ifd(34665)[36867]
                self.assertIn(b'xmp:CreateDate="2014-10-13', jpeg.info["xmp"])
            centers[key] = (lon, lat)
            self.assertEqual(stamp, raw[key]["dateTime"])
            self.assertEqual(raw[key]["date"], stamp[:10].replace(":", "-"))
            stamps.append(datetime.strptime(stamp, "%Y:%m:%d %H:%M:%S"))
        self.assertEqual(len(centers), 8)
        self.assertEqual(set(centers), set(raw))
        self.assertEqual(stamps, sorted(set(stamps)))
        self.assertEqual({s.date().isoformat() for s in stamps}, {"2018-10-13"})
        self.assertEqual([l["date"] for l in index["layers"]], ["2017-10-24", "2018-10-11"])
        for layer in index["layers"]:
            with rasterio.open(local(layer["geotiff"])) as tif, Image.open(local(layer["url"])) as png:
                np.testing.assert_array_equal(tif.read().transpose(1, 2, 0), np.asarray(png))
                valid = tif.dataset_mask()
                project = Transformer.from_crs(4326, tif.crs, always_xy=True)
                for key, xy in centers.items():
                    col, row = ~tif.transform * project.transform(*xy)
                    self.assertTrue(0 <= row < tif.height and 0 <= col < tif.width, key)
                    self.assertEqual(valid[int(row), int(col)], 255, key)
                    np.testing.assert_allclose(index["cameras"][key], [col/tif.width, row/tif.height],
                                               rtol=0, atol=1e-6, err_msg=key)
        # The separately browsable Mexico Beach pair is nearby, not the camera crop.
        for layer in load("data/michael/mexico-beach/scene.json")["layers"]:
            with rasterio.open(local(layer["geotiff"])) as tif:
                project = Transformer.from_crs(4326, tif.crs, always_xy=True)
                for xy in centers.values():
                    row, col = tif.index(*project.transform(*xy))
                    self.assertFalse(0 <= row < tif.height and 0 <= col < tif.width)


class A7Triplet(unittest.TestCase):
    def test_historical_pixels_and_flight_date_evidence(self):
        ref = load("data/a7/a7-landslide/historical/reference.json")
        with rasterio.open(local(ref["geotiff"])) as tif, Image.open(local(ref["image"])) as png:
            self.assertEqual(str(tif.crs), ref["crs"])
            np.testing.assert_allclose(tif.bounds, ref["bounds"], atol=1e-6, rtol=0)
            np.testing.assert_array_equal(tif.read().transpose(1, 2, 0), np.asarray(png))
            self.assertGreater(ref["sourceGsdM"], tif.res[0])
        for path in map(local, (ref["geotiff"], ref["image"])):
            self.assertEqual(sha256(path.read_bytes()).hexdigest(), ref["sha256"][path.name])
        self.assertEqual({tuple(q["pixel"]) for q in ref["fototecaQueries"]},
                         {(0, 0), (0, 499), (799, 0), (799, 499), (400, 250)})
        for q in ref["fototecaQueries"]:
            self.assertTrue(q["frameIds"])
            self.assertEqual(q["dates"], [datetime.fromisoformat(ref["date"]).strftime("%d/%m/%Y")])
        self.assertLess(ref["date"], ref["failureDate"])

    def test_epoch_members_and_decodable_video_lengths(self):
        scene, = load("data/a7/manifest.json")["scenes"]
        release = load(scene["inventory"])["files"]
        epochs = scene["epochs"]
        self.assertEqual([e["date"] for e in epochs], sorted({e["date"] for e in epochs}))
        reference = load(scene["referenceContract"])
        expected_maps = [(reference["date"], reference["image"])] + [
            (e["date"], e["ortho"]["image"]) for e in epochs if "ortho" in e]
        self.assertEqual([(f["date"], f["url"]) for f in scene["temporalGrid"]["frames"]], expected_maps)
        for typ, folder, ext in (("video", "Videos", ".mp4"), ("ortho", "Orthoimages", ".tif"),
                                 ("dem", "DEMs", ".tif"), ("cloud", "PointClouds", ".laz")):
            self.assertEqual({e[typ]["member"] for e in epochs if typ in e},
                             {p for p in release if p.startswith(folder+"/") and p.endswith(ext)})
        for epoch in epochs:
            for typ in ("video", "ortho", "dem", "cloud"):
                if typ in epoch:
                    self.assertIn(epoch["date"].replace("-", ""), Path(epoch[typ]["member"]).stem)
            if "video" in epoch:
                v = epoch["video"]
                info = subprocess.check_output(["ffprobe", "-v", "error", "-count_frames",
                                                "-show_streams", "-of", "json", str(local(v["url"]))])
                stream, = json.loads(info)["streams"]
                self.assertEqual(stream["codec_type"], "video")
                self.assertEqual(int(stream["nb_read_frames"]), v["clipFrames"])
                self.assertAlmostEqual(float(stream["duration"]), v["clipDuration"], places=3)
                self.assertLess(v["sourceStart"] + v["clipDuration"], v["nativeDuration"])

    def test_full_video_index_matches_packet_timestamps(self):
        scene, = load("data/a7/manifest.json")["scenes"]
        videos = load(scene["originalsIndex"])["videos"]
        self.assertTrue(videos, "No full original available for source-frame inspection")
        for v in videos:
            path = local(v["url"])
            self.assertEqual(path.stat().st_size, v["size"])
            with path.open("rb") as source:
                self.assertEqual(file_digest(source, "sha256").hexdigest(), v["evidence"]["sha256"])
            info = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
                                            "-show_entries", "packet=pts_time", "-of", "json", str(path)])
            pts = sorted(float(p["pts_time"]) for p in json.loads(info)["packets"])
            self.assertEqual(len(pts), v["frames"])
            np.testing.assert_allclose(pts, load(v["pts"]), atol=1e-6, rtol=0)


@unittest.skipUnless(os.getenv("P0_LIVE"), "Set P0_LIVE to exercise the integrated browser on :8796")
class LiveTriplets(unittest.TestCase):
    def test_temporal_maps_match_browse_scene_and_split(self):
        from urllib.request import urlopen

        base = "http://localhost:8796"
        for collection in ("a7", "rescuenet", "michael"):
            with self.subTest(collection=collection):
                with urlopen(f"{base}/api/browse/{collection}", timeout=10) as r:
                    parent, = json.load(r)["scenes"]
                with urlopen(f"{base}/api/temporal/{collection}-epochs", timeout=10) as r:
                    scene, = json.load(r)["scenes"]
                self.assertEqual(scene["browse_parents"], [[collection, parent["id"]]])
                self.assertEqual(scene["split"], parent["browseSplit"])
                self.assertEqual([f["date"] for f in scene["frames"]],
                                 [f["date"] for f in parent["temporalGrid"]["frames"]])
                for f in scene["frames"]:
                    with urlopen(f"{base}/data/temporal/{collection}-epochs/{f['url']}", timeout=10) as r:
                        self.assertEqual(sha256(r.read()).hexdigest(), f["sha256"])

    def test_rescue_and_a7_interactions(self):
        from playwright.sync_api import expect, sync_playwright
        from unittest.mock import patch

        base = "http://localhost:8796"
        markers = load("data/rescuenet/michael-train/maps/index.json")["cameras"]
        with TemporaryDirectory(dir=ROOT) as disk, patch.dict(os.environ, TMPDIR=disk), sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("HUB_TEST_CHROME", "/usr/bin/google-chrome"))
            for width in (1280, 390):
                with self.subTest(width=width):
                    page = browser.new_page(viewport={"width": width, "height": 920},
                                            has_touch=width == 390, is_mobile=width == 390)
                    try:
                        page.goto(base + "/#explorer/rescuenet/michael-train")
                        group = page.locator(".rescue-triplet")
                        select = page.get_by_label("Capture", exact=True)
                        for i, key in enumerate(markers):
                            select.select_option(str(i))
                            expect(group.locator("figcaption").first).to_contain_text("Source "+key)
                            for pin in group.locator(".rescue-pin").all():
                                expect(pin).to_have_attribute("title", "GPS position of camera "+key)
                        expect(group.locator(".rescue-pin")).to_have_count(2)
                        page.get_by_role("button", name="Damaged buildings only", exact=True).click()
                        self.assertEqual(page.locator("[data-legend] input:checked").count(), 3)
                        page.get_by_text("Inspect sparse 3D reconstruction", exact=True).click()
                        expect(page.locator("[data-result] canvas")).to_be_visible()
                        self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                        page.goto(base + "/#explorer/a7/a7-landslide")
                        stage = page.locator("[data-k=epoch]")
                        video = page.locator(".a7 video")
                        # Galve et al. Fig. 7: destabilization precedes the evening collapse.
                        expect(stage).to_have_value("2021-03-12")
                        expect(page.locator(".a7-map img").first).to_have_attribute(
                            "src", "/data/a7/a7-landslide/ORTHO_20210311.webp")
                        expect(page.locator(".a7-map img").last).to_have_attribute(
                            "src", "/data/a7/a7-landslide/ORTHO_20210312.webp")
                        stage.select_option("2021-03-11")
                        page.wait_for_function("document.querySelector('.a7 video')?.readyState >= 1")
                        page.get_by_role("button", name="Next video frame").click()
                        expect(page.locator("[data-k=clock]")).to_contain_text("Frame 2 /")
                        page.wait_for_function("document.querySelector('.a7 video').currentTime > 0")
                        stage.select_option("2021-04-07")
                        expect(video).to_be_visible()
                        expect(page.locator(".a7-map").last).to_contain_text("No mapped product")
                        stage.select_option("2021-11-04")
                        expect(video).to_be_hidden()
                        expect(page.locator(".a7-map").last.locator("img")).to_be_visible()
                        self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                    finally:
                        page.close()
            browser.close()

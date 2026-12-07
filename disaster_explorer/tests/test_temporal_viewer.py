"""Playwright checks of the temporal viewer against a private server on a spare port.

Set EXPLORER_SCREENSHOTS=dir to keep screenshots; HUB_TEST_CHROME overrides Chrome.
"""

import json
import os
import socket
import subprocess
import sys
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SHOTS = os.getenv("EXPLORER_SCREENSHOTS")


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class TemporalViewer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = free_port()
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.server = subprocess.Popen([sys.executable, "serve.py", "--port", str(cls.port)], cwd=ROOT,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(50):
            try:
                urlopen(cls.base + "/api/health", timeout=1)
                break
            except OSError:
                time.sleep(.1)
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(
            executable_path=os.getenv("HUB_TEST_CHROME", "/usr/bin/google-chrome"))
        cls.manifest = json.loads((ROOT / "data/temporal/xbd-pairs/manifest.json").read_text())

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()
        cls.server.terminate()
        cls.server.wait(5)

    def open(self, hash_="#temporal/xbd-pairs/palu-tsunami_00000118", width=1360, height=1000):
        page = self.browser.new_page(viewport={"width": width, "height": height})
        self.errors = []
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.goto(self.base + "/" + hash_)
        page.wait_for_selector(".tv-vp img")
        page.wait_for_function("[...document.querySelectorAll('.tv-vp img')].every(i=>i.complete&&i.naturalWidth>0)")
        self.addCleanup(page.close)
        return page

    def shot(self, page, name):
        if SHOTS:
            Path(SHOTS).mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(Path(SHOTS) / f"{name}.png"), full_page=True)

    def test_collection_timeline_and_metadata(self):
        page = self.open()
        scene = next(s for s in self.manifest["scenes"] if s["id"] == "palu-tsunami_00000118")
        self.assertEqual(page.locator("#temporal-root select[data-bind=scene] option").count(), len(self.manifest["scenes"]))
        dates = [t.strip() for t in page.locator(".tv-tick-label b").all_inner_texts()]
        self.assertEqual(dates, [f["date"] for f in sorted(scene["frames"], key=lambda f: f["captured_at"])])
        self.assertIn("Not pixel-registered", page.locator(".tv-warn").inner_text())
        meta = page.locator(".tv-meta").inner_text()
        self.assertIn(scene["frames"][0]["sha256"][:16], meta)
        self.assertIn("day", meta)
        page.wait_for_selector("[data-ov] path", state="attached")
        page.locator("input[data-bind=spaced]").check()
        self.shot(page, "viewer-compare")
        self.assertEqual(self.errors, [])

    def test_probe_results_render_from_files_and_empty_state(self):
        scene = "palu-tsunami_00000118"
        page = self.open()
        page.wait_for_selector(".sv-plot")
        probes = ROOT / "data/temporal/xbd-pairs/probes" / scene
        doc = json.loads((probes / "roma-v2.json").read_text())
        post = next(f for f in doc["frames"] if f["frame"] == "post")
        tol = doc["primary_tolerance_px"]
        n = sum(1 for r in post["predictions"] if r["survived_at"][str(tol)])
        self.assertIn(f"{n}/{len(doc['landmarks'])} survived", page.locator(".tv-probe-body").inner_text())
        self.assertGreater(page.locator(".sv-line").count(), 0)
        self.shot(page, "viewer-probe")
        empty = self.browser.new_page(viewport={"width": 1200, "height": 900})
        self.addCleanup(empty.close)
        empty.route("**/probes/**", lambda route: route.fulfill(status=404, body="{}"))
        empty.goto(self.base + "/#temporal/xbd-pairs/" + scene)
        empty.wait_for_selector(".tv-probe-body .empty")
        self.assertIn("No probe results yet", empty.locator(".tv-probe-body").inner_text())
        self.assertEqual(empty.locator(".sv-plot").count(), 0)

    def test_swipe_flicker_timelapse_change_state(self):
        page = self.open()
        stage = page.locator(".tv-stage")
        page.get_by_role("button", name="Swipe").click()
        page.locator("input[data-bind=swipe]").fill("20")
        self.assertEqual(stage.get_attribute("data-swipe"), "20")
        self.assertEqual(page.eval_on_selector(".tv-clip", "e=>getComputedStyle(e).clipPath"), "inset(0px 80% 0px 0px)")
        self.shot(page, "viewer-swipe")
        page.get_by_role("button", name="Flicker").click()
        before = stage.get_attribute("data-showing")
        page.get_by_role("button", name="Start flicker").click()
        page.wait_for_function("b=>document.querySelector('.tv-stage').dataset.showing!==b", arg=before, timeout=4000)
        page.get_by_role("button", name="Pause flicker").click()
        page.get_by_role("button", name="Time-lapse").click()
        first = stage.get_attribute("data-frame-id")
        page.get_by_role("button", name="Play", exact=True).click()
        page.wait_for_function("f=>document.querySelector('.tv-stage').dataset.frameId!==f", arg=first, timeout=4000)
        page.get_by_role("button", name="Pause", exact=True).click()
        page.locator("input[data-bind=tl]").fill("0")
        self.assertEqual(stage.get_attribute("data-frame-id"), "pre")
        self.shot(page, "viewer-timelapse")
        self.assertEqual(self.errors, [])

    def test_overlay_toggle_and_pan_zoom(self):
        page = self.open()
        page.get_by_label("Buildings (post)").uncheck()
        self.assertTrue(page.eval_on_selector("[data-ov=footprints-post]", "e=>getComputedStyle(e).display==='none'"))
        t0 = page.eval_on_selector(".tv-world", "e=>e.style.transform")
        page.get_by_role("button", name="Zoom in").click()
        page.wait_for_function("t=>document.querySelector('.tv-world').style.transform!==t", arg=t0)

    def test_gallery_card_and_unavailable_references(self):
        page = self.browser.new_page(viewport={"width": 1360, "height": 1000})
        self.addCleanup(page.close)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(self.base + "/#gallery")
        page.wait_for_selector("#temporal-cards img")
        self.assertIn("xBD pre/post pairs", page.locator("#temporal-cards").inner_text())
        page.locator("#temporal-cards img").first.scroll_into_view_if_needed()
        page.wait_for_function("document.querySelector('#temporal-cards img').naturalWidth>0")
        refs = page.locator("#reference-datasets article")
        for name in ("MTGL40-5", "Leaving the City"):
            card = refs.filter(has_text=name)
            self.assertIn("Unavailable — no accessible imagery", card.inner_text())
            self.assertEqual(card.locator(".card-actions").count(), 0)
        self.assertEqual(refs.filter(has_text="SpaceNet 7").locator(".card-actions").count(), 1)
        self.shot(page, "gallery")
        self.assertEqual(errors, [])

    def test_test_scenes_unreachable(self):
        hidden = "hurricane-matthew_00000010"
        listed = {s["id"] for s in json.loads(urlopen(self.base + "/api/temporal/xbd-pairs").read())["scenes"]}
        self.assertNotIn(hidden, listed)
        for path in (f"scenes/{hidden}/post.png", f"scenes/{hidden}/footprints-post.json", "../xbd/manifest.json",
                     "manifest.json"):
            with self.assertRaises(HTTPError) as ctx:
                urlopen(f"{self.base}/data/temporal/xbd-pairs/{path}")
            self.assertEqual(ctx.exception.code, 404, path)
        with self.assertRaises(HTTPError):
            urlopen(f"{self.base}/data/xbd/original/test/images/{hidden}_post_disaster.png")

    def test_narrow_viewport_has_no_horizontal_overflow(self):
        page = self.open(width=390, height=800)
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)
        self.shot(page, "viewer-mobile")


if __name__ == "__main__":
    unittest.main()

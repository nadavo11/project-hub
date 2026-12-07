"""Isolate the scene module and serve only the installed RescueNet assets."""
import json
import os
from pathlib import Path
import unittest
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]


class RescueNetViewer(unittest.TestCase):
    def test_real_masks_and_rapid_selection(self):
        scene, = json.loads((ROOT / "data/rescuenet/manifest.json").read_text())["scenes"]
        allowed = {f[k]: ROOT / f[k].lstrip("/") for f in scene["frames"] for k in ("image", "mask")}
        allowed.update({"/rescuenet.js": ROOT / "static/rescuenet.js", "/styles.css": ROOT / "static/styles.css"})
        allowed["/rescue-triplet.js"] = ROOT / "static/rescue-triplet.js"
        allowed["/rescue-sfm.js"] = ROOT / "static/rescue-sfm.js"
        scene = {k:v for k,v in scene.items() if k not in ("mapIndex","sfmReport","agreement")}  # Isolate the native RGB/mask pair.

        def handle(route):
            path = urlsplit(route.request.url).path
            if path == "/":
                route.fulfill(content_type="text/html", body='<meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="/styles.css"><main></main>')
            elif path in allowed:
                route.fulfill(path=allowed[path])
            else:
                route.abort()

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("HUB_TEST_CHROME", "/usr/bin/google-chrome"))
            try:
                for width in (1120, 390):
                    with self.subTest(width=width):
                        page = browser.new_page(viewport={"width": width, "height": 920})
                        try:
                            page.route("http://test.local/**", handle)
                            page.goto("http://test.local/")
                            page.evaluate('async s => { (await import("/rescuenet.js")).mount(document.querySelector("main"),s); }', scene)
                            page.wait_for_selector("canvas:not([hidden])")
                            self.assertIn("10778", page.locator("figcaption").inner_text())
                            page.select_option("select", "1")
                            page.select_option("select", "7")
                            page.wait_for_function('document.querySelector("figcaption").innerText.includes("Source 10786")')
                            page.get_by_label("Mask opacity").fill("0")
                            self.assertEqual(page.locator("canvas").evaluate("c=>c.style.opacity"), "0")
                            page.get_by_label("Mask opacity").fill("45")
                            page.locator("summary").click()
                            self.assertIn("2014-10-13", page.locator("[data-xmp]").inner_text())
                            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                            page.locator("summary").click()
                            if path := os.getenv("RESCUENET_SHOTS"):
                                page.screenshot(path=str(Path(path) / f"{width}.jpg"), type="jpeg", quality=55)
                        finally:
                            page.close()
            finally:
                browser.close()

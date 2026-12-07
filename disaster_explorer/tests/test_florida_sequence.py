"""Check original-frame navigation on the populated local explorer."""
import json
import os
from pathlib import Path
import unittest

from playwright.sync_api import expect, sync_playwright


class FloridaSequence(unittest.TestCase):
    def test_native_sequences_and_matching_orthophotos(self):
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.getenv("HUB_TEST_CHROME", "/usr/bin/google-chrome"))
            for scene, width, gaps in (("harlem-heights", 1440, [15]), ("sanibel-causeway-north", 390, [4, 5])):
                with self.subTest(scene=scene):
                    page = browser.new_page(viewport={"width": width, "height": 960})
                    page.goto(f"http://localhost:8796/#explorer/noaa/{scene}")
                    view = page.locator(".fl-view")
                    view.get_by_label("View", exact=True).select_option("photo")
                    captures = json.loads((Path(__file__).resolve().parents[1] / "data/noaa" / scene / "scene.json").read_text())["captures"]
                    prev, nxt = [view.get_by_role("button", name=n) for n in ("Previous frame", "Next frame")]
                    expect(prev).to_be_disabled()
                    ref = view.locator("figure img")
                    flight = Path(captures[0]["source_url"]).name.split("_")[0]
                    expect(ref).to_have_attribute("src", f"/data/noaa/{scene}/{flight}.png")
                    page.wait_for_function("document.querySelector('.fl-reference img').naturalWidth > 0")
                    for capture, gap in zip(captures[1:], gaps, strict=True):
                        nxt.click()
                        expect(view.locator(".fl-status")).to_contain_text(f"+{gap} s from previous")
                        expect(view.get_by_text("Open original JPEG", exact=False)).to_have_attribute("href", capture["url"])
                        expect(view.get_by_text("OSSIM camera model")).to_have_attribute("href", capture["geometry"])
                        page.wait_for_function("""() => {
                          const c=document.querySelector('.fl-stage canvas');
                          return c.getContext('2d').getImageData(c.width/2,c.height/2,1,1).data[3]>0;
                        }""")
                    expect(nxt).to_be_disabled()
                    if os.getenv("EXPLORER_SCREENSHOTS"):
                        view.screenshot(path=str(Path(os.environ["EXPLORER_SCREENSHOTS"]) / f"sequence-{scene}.jpg"))
                    for _ in gaps:
                        prev.click()
                    expect(prev).to_be_disabled()
                    view.get_by_label("View", exact=True).select_option("swipe")
                    expect(ref).to_be_hidden()
                    expect(nxt).to_be_hidden()
                    page.close()
            browser.close()

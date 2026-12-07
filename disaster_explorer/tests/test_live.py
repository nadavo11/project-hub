"""Live acceptance checks; run from disaster_explorer: python3 -m unittest discover -s tests -v

Requires the actual populated explorer and Hub, Pillow, Playwright and Chromium.
Set EXPLORER_SCREENSHOTS to persist screenshots, HUB_TEST_CHROME to override Chrome.
"""

from collections import Counter
import hashlib
import io
import json
import os
from pathlib import Path
import unittest
from urllib.error import HTTPError
from urllib.parse import unquote, urlsplit
from urllib.request import Request, urlopen

from PIL import Image
from playwright.sync_api import expect, sync_playwright


APP = "http://localhost:8796"
HUB = "http://localhost:8765"
ROOT = Path(__file__).resolve().parents[1]
DATASETS = ("xbd", "crasar", "aero")
NEW_DATASETS = ("zackenberg", "noaa", "fdot", "irma", "disasterview", "rescuenet", "michael", "a7")
HELD_OUT = {
    "xbd": "santa-rosa-wildfire_00000012",
    "crasar": "05-08-2020-mussettbayoufire-northof98",
    "aero": "aero-2-1",
}
ROLE_LABEL = {"train": "Train", "val": "Validation"}
PROTOCOL = {"xbd": "xbd-event-v1", "crasar": "crasar-multisensor-v1", "aero": "aero-area-v1"}


def read(url, **headers):
    with urlopen(Request(url, headers=headers), timeout=20) as response:
        return response.read()


def installed(dataset):
    return json.loads((ROOT / "data" / dataset / "manifest.json").read_bytes())


def browse(dataset):
    return json.loads(read(f"{APP}/api/browse/{dataset}"))


def collection_ids():
    return (*DATASETS, *(dataset for dataset in NEW_DATASETS
                        if (ROOT / "data" / dataset / "manifest.json").exists()))


def offline(url):
    return (ROOT / unquote(urlsplit(url).path.lstrip("/"))).read_bytes()


def local_urls(value):
    if isinstance(value, str) and value.startswith("/data/"):
        yield value
    elif isinstance(value, (list, dict)):
        for child in value.values() if isinstance(value, dict) else value:
            yield from local_urls(child)


class LiveData(unittest.TestCase):
    def test_registered_running_service(self):
        project, = (p for p in json.loads(read(HUB + "/api/projects"))["projects"]
                    if p["id"] == "disaster-explorer")
        self.assertEqual(project["state"], "ready")
        self.assertEqual(json.loads(read(project["url"].rstrip("/") + "/api/health")),
                         {"app": "disaster-explorer", "status": "ok"})

    def test_installed_scenes_and_delivered_assets(self):
        for dataset in DATASETS:
            with self.subTest(dataset=dataset):
                manifest = browse(dataset)
                self.assertEqual(dataset, manifest["id"])
                scenes = manifest["scenes"]
                self.assertTrue(scenes, "No installed scenes")
                ids = [s["id"] for s in scenes]
                self.assertEqual(len(ids), len(set(ids)), "Scene IDs must be unique")
                self.assertNotIn(HELD_OUT[dataset], ids)
                self.assertTrue(all(s.get("browseSplit") in ROLE_LABEL for s in scenes))
                urls = set(local_urls(scenes))
                self.assertTrue(urls, "No installed evidence referenced")
                for url in urls:
                    with self.subTest(url=url):
                        file = ROOT / unquote(urlsplit(url).path[1:])
                        self.assertTrue(file.is_file(), url)
                        with file.open("rb") as source:
                            prefix = source.read(64)
                        self.assertTrue(prefix, url)
                        self.assertEqual(read(APP + url, Range="bytes=0-63"), prefix, url)
                thumbnails = {s["thumbnail"] for s in scenes if s.get("thumbnail")}
                self.assertTrue(thumbnails, "No real previews installed")
                for url in thumbnails:
                    with Image.open(io.BytesIO(read(APP + url))) as image:
                        image.load()
                        self.assertGreater(min(image.size), 1, url)

    def test_held_out_assets_are_not_served(self):
        for dataset, scene_id in HELD_OUT.items():
            scene = next(s for s in installed(dataset)["scenes"] if s["id"] == scene_id)
            urls = {scene["thumbnail"]}
            if scene.get("detail"):
                urls.add(scene["detail"])
                detail = json.loads(offline(scene["detail"]))
                if dataset == "xbd":
                    urls.update(a["url"] for a in detail["assets"].values())
                else:
                    for layer in detail["layers"]:
                        urls.update([layer["labels"], layer["tiles"] + "0/0-0.webp"])
                    if detail.get("terrain"):
                        urls.add(detail["terrain"])
            else:
                urls.update(level["url"] for level in scene["levels"])
                urls.update(a["localUrl"] for a in scene["raw"] if a.get("localUrl"))
            raw = installed(dataset)
            urls.update(raw[k] for k in ("inventory", "releaseHeaders") if raw.get(k))
            for url in sorted(urls | {f"/data/{dataset}/manifest.json"}):
                with self.subTest(url=url):
                    self.assertTrue((ROOT / url[1:]).is_file(), "Fixture must be real")
                    for method in ("GET", "HEAD"):
                        with self.assertRaises(HTTPError) as denied:
                            with urlopen(Request(APP + url, method=method,
                                                 headers={"Range": "bytes=0-63"}), timeout=10):
                                pass
                        with denied.exception as error:
                            self.assertIn(error.code, (403, 404))

    def test_catalog_roles_match_frozen_development_membership(self):
        for dataset, protocol in PROTOCOL.items():
            with self.subTest(dataset=dataset):
                membership = json.loads((ROOT / "static/splits" / f"{protocol}.json").read_bytes())
                if dataset == "crasar":
                    membership = [row for group in membership["splits"].values() for row in group]
                rows = {r["unit"].lower(): r for r in membership}
                expected = {}
                for s in installed(dataset)["scenes"]:
                    if dataset == "aero":
                        unit = f'3daerorelief/area_{s["area"]}/pp{s["patch"]}'
                    elif dataset == "crasar":
                        layers = json.loads(offline(s["detail"]))["layers"]
                        unit = next(l["filename"] for l in layers if l["sensor"] == "UAS"
                                    ).removesuffix(".geo.tif").lower()
                    else:
                        unit = s["id"]
                    r = rows.get(unit)
                    if (r and r["split"] in ROLE_LABEL and r["native_split"] not in ("test", "hold")
                            and (dataset == "aero" or s["split"] == r["native_split"])):
                        expected[s["id"]] = r["split"]
                public = browse(dataset)
                self.assertEqual(public["browseProtocol"], protocol)
                self.assertEqual({s["id"]: s["browseSplit"] for s in public["scenes"]}, expected)

    def test_xbd_statistics_against_original_labels(self):
        for s in installed("xbd")["scenes"]:
            with self.subTest(scene=s["id"]):
                detail = json.loads(offline(s["detail"]))
                for name, asset in detail["assets"].items():
                    raw = offline(asset["url"])
                    self.assertEqual(hashlib.sha256(raw).hexdigest(), asset["sha256"], name)
                    if not name.endswith("_post_disaster.json"):
                        continue
                    records = json.loads(raw)["features"]["xy"]
                    counts = Counter(f["properties"]["subtype"] for f in records)
                    self.assertEqual(counts, Counter(s["counts"]))
                    self.assertEqual(set(detail["features"]["post"]),
                                     {f["properties"]["uid"] for f in records})
                    n = len(records) - counts["un-classified"]
                    self.assertEqual(s["stats"]["classifiedCount"], n)
                    if n:
                        self.assertAlmostEqual(s["stats"]["destroyedFraction"], counts["destroyed"] / n)
                    else:
                        self.assertIsNone(s["stats"].get("destroyedFraction"))

    def test_aero_lod_counts_against_binary_labels(self):
        for s in installed("aero")["scenes"]:
            with self.subTest(scene=s["id"]):
                counts = Counter()
                for level in s["levels"]:
                    payload = offline(level["url"])
                    stride = s.get("recordBytes", 16)
                    self.assertEqual(len(payload), stride * level["points"])
                    counts.update(payload[15::stride])
                    self.assertEqual(sum(counts.values()), level["total"])
                self.assertEqual(counts, Counter(dict(enumerate(s["sampleClassCounts"]))))
                self.assertLessEqual(sum(counts.values()), s["stats"]["pointCount"])

    def test_crasar_sensor_specific_annotations_and_dem(self):
        for s in installed("crasar")["scenes"]:
            with self.subTest(scene=s["id"]):
                detail = json.loads(offline(s["detail"]))
                base = detail["layers"][0]
                a, b, c, d, e, f = base["nativeTransform"]
                if base["nativeCRS"] == detail["crs"] and b == d == 0:
                    ox, oy = detail["origin"]
                    h, w = base["nativeShape"]
                    for actual, expected in zip(base["bounds"], (c-ox, oy-f, c-ox+a*w, oy-f-e*h)):
                        self.assertAlmostEqual(actual, expected, places=3)
                for layer in detail["layers"]:
                    labels = json.loads(offline(layer["labels"]))
                    self.assertEqual(Counter(f["label"] for f in labels["buildings"]), Counter(layer["hist"]))
                    self.assertEqual(len(labels["vectors"]), layer["vectors"])
                    self.assertEqual(len(labels["roads"]), layer["roads"])
                    with Image.open(io.BytesIO(offline(layer["tiles"] + "0/0-0.webp"))) as tile:
                        tile.load()
                    x0, y0, x1, y1 = layer["bounds"]
                    self.assertGreater(x1, x0)
                    self.assertGreater(y1, y0)
                if detail.get("terrain"):
                    dem = json.loads(offline(detail["terrain"]))
                    self.assertEqual(len(dem["values"]), dem["w"] * dem["h"])
                    values = [v for v in dem["values"] if v is not None]
                    self.assertGreater(max(values), min(values))
                    self.assertNotIn(dem["nodata"], values)


class LiveUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.addClassCleanup(cls.playwright.stop)
        cls.browser = cls.playwright.chromium.launch(
            executable_path=os.getenv("HUB_TEST_CHROME", "/usr/bin/google-chrome"))
        cls.addClassCleanup(cls.browser.close)

    def ready(self, page):
        count = len(collection_ids())
        expect(page.locator("#inventory-status")).to_contain_text(f"{count} / {len(DATASETS + NEW_DATASETS)} manifests")

    def capture(self, page, name):
        path = os.getenv("EXPLORER_SCREENSHOTS")
        if path:
            Path(path).mkdir(parents=True, exist_ok=True)
            page.wait_for_load_state("networkidle")
            page.evaluate("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
            page.screenshot(path=Path(path) / f"{name}.png", animations="disabled")

    def test_hub_launch_and_routes(self):
        context = self.browser.new_context(viewport={"width": 1366, "height": 900})
        self.addCleanup(context.close)
        page = context.new_page()
        page.goto(HUB)
        with context.expect_page() as popup:
            page.locator('[data-project-id="disaster-explorer"] button').click()
        app = popup.value
        errors = []
        app.on("pageerror", lambda error: errors.append(str(error)))
        app.on("response", lambda r: errors.append(f"{r.status} {r.url}")
               if r.status >= 400 and urlsplit(r.url).port == 8796 else None)
        self.ready(app)
        expect(app.locator("#dataset-cards").locator(":scope > *")).to_have_count(len(DATASETS + NEW_DATASETS))
        self.capture(app, "gallery-laptop")
        for route in ["explorer", "comparison", "geometry", "relevance"]:
            app.locator(f'nav [data-page="{route}"]').click()
            expect(app.locator("#relevance" if route == "relevance" else "#inspection")).to_be_visible()
        expect(app.locator("#matrix table")).to_be_visible()
        self.assertFalse(errors, errors)

    def test_mobile_gallery(self):
        page = self.browser.new_page(viewport={"width": 390, "height": 844},
                                     is_mobile=True, has_touch=True)
        self.addCleanup(page.close)
        page.goto(APP)
        self.ready(page)
        expect(page.locator("#dataset-cards").locator(":scope > *")).to_have_count(len(DATASETS + NEW_DATASETS))
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)
        self.capture(page, "gallery-mobile")
        records = browse("xbd")["scenes"]
        region = records[0]["region"]
        page.locator('[data-filter="dataset"]').select_option("xbd")
        page.locator('[data-filter="region"]').select_option(region)
        included = [s for s in records if s["region"] == region]
        expect(page.locator("#index-count")).to_contain_text(f"of {len(included)} matching")
        expect(page.locator("#scene-index .scene-meta").first).to_contain_text(region)

    def test_saved_held_out_records_and_deep_links(self):
        page = self.browser.new_page()
        self.addCleanup(page.close)
        requests = []
        page.on("request", lambda r: requests.append(unquote(urlsplit(r.url).path)))
        saved = [json.dumps(item, separators=(",", ":")) for item in HELD_OUT.items()]
        page.add_init_script(
            f"localStorage.setItem('disaster-atlas:bookmarks', JSON.stringify({json.dumps(saved)}))")
        page.goto(APP)
        self.ready(page)
        eligible = browse("crasar")["scenes"][0]
        card = page.locator(".index-card").filter(
            has=page.locator(f'a[href="#explorer/crasar/{eligible["id"]}"]'))
        card.locator("[data-bookmark]").click()
        page.locator("[data-saved-filter]").click()
        expect(page.locator("#scene-index h3")).to_have_text([eligible["title"]])
        for dataset, scene_id in HELD_OUT.items():
            for route in ("explorer", "comparison", "geometry"):
                with self.subTest(dataset=dataset, route=route):
                    page.goto(f"{APP}/#{route}/{dataset}/{scene_id}")
                    expect(page.locator(f'nav [data-page="{route}"]')).to_have_attribute(
                        "aria-current", "page")
                    expect(page.locator("#viewer")).to_contain_text("Scene not found")
                    expect(page.locator("#viewer .viewer-host")).to_have_count(0)
                    expect(page.locator("#pick-scene")).to_have_value("")
                    expect(page.locator("#view-save")).to_be_hidden()
                    expect(page.locator(f'a[href*="{scene_id}"], img[src*="{scene_id}"], '
                                        f'option[value="{scene_id}"]')).to_have_count(0)
        for path in requests:
            self.assertNotIn("/manifest.json", path)
            self.assertFalse(any(scene_id in path for scene_id in HELD_OUT.values()), path)
            self.assertNotIn("/Area_2/", path)

    def test_global_split_scopes_gallery_and_inspection(self):
        page = self.browser.new_page(viewport={"width": 1366, "height": 900})
        self.addCleanup(page.close)
        records = [(d, s) for d in collection_ids() for s in browse(d)["scenes"]]
        page.goto(APP)
        self.ready(page)
        scope = page.locator("#browse-split")
        expect(page.locator("#browse-policy")).to_contain_text("Held-out test scenes are hidden")
        expect(scope).to_have_value("both")
        self.assertEqual(scope.locator("option").evaluate_all("els=>els.map(e=>e.value)"),
                         ["both", "train", "val"])
        for split, label in ROLE_LABEL.items():
            with self.subTest(split=split):
                page.goto(APP + "/#gallery")
                scope.select_option(split)
                eligible = [(d,s) for d,s in records if s["browseSplit"] == split]
                expect(page.locator("#index-count")).to_contain_text(f"of {len(eligible)} matching")
                while page.locator("[data-more]").count():
                    page.locator("[data-more]").click()
                badges = page.locator(".index-card .role-badge")
                expect(badges).to_have_text(["Local development" if d not in DATASETS and
                                             s["nativeSplit"] in ("unpartitioned", "unsplit", "local-development")
                                             else label for d, s in eligible])
                previews = {s["thumbnail"] for _,s in eligible}
                gallery_images = page.locator("#gallery img:not(#temporal-cards img)").evaluate_all(
                    "els=>els.map(e=>new URL(e.src).pathname)")
                self.assertTrue(set(gallery_images) <= previews)
                self.assertEqual(set(page.locator(".index-cover").evaluate_all(
                    "els=>els.map(e=>e.hash)")), {f'#explorer/{d}/{s["id"]}' for d,s in eligible})
                if split == "val":
                    page.evaluate("window.scrollTo({top:0,behavior:'instant'})")
                    self.capture(page, "validation-only-gallery")
                for route in ("explorer", "comparison", "geometry", "relevance"):
                    nav_link = page.locator(f'nav [data-page="{route}"]')
                    nav_link.click()
                    expect(nav_link).to_have_attribute("aria-current", "page")
                    expect(scope).to_have_value(split)
                    if route == "relevance":
                        links = page.locator('#research-briefs a[href^="#explorer/"]')
                        for href in links.evaluate_all("els=>els.map(e=>e.hash)"):
                            self.assertIn(href, {f'#explorer/{d}/{s["id"]}' for d,s in eligible})
                        continue
                    dataset = page.locator("#pick-dataset").input_value()
                    ids = {s["id"] for d,s in eligible if d == dataset}
                    choices = set(page.locator("#pick-scene option").evaluate_all("els=>els.map(e=>e.value)"))
                    self.assertEqual(choices - {""}, ids)
                    rank = page.locator(".rank-link")
                    for href in rank.evaluate_all("els=>els.map(e=>e.hash)"):
                        self.assertIn(href.split("/")[2], ids)
                    if rank.count():
                        expect(rank.locator(".role-badge")).to_have_text([label] * rank.count())

    def test_damage_ranking_omits_unmeasured_scenes(self):
        page = self.browser.new_page()
        self.addCleanup(page.close)
        page.goto(APP + "/#comparison/xbd")
        self.ready(page)
        page.locator("#mode-tools summary").click()
        page.locator("#rank-metric").select_option("destroyedFraction")
        measured = [s for s in browse("xbd")["scenes"]
                    if s["stats"].get("destroyedFraction") is not None]
        page.locator("[data-threshold]").click()
        ranked = sorted((s for s in measured if s["stats"]["destroyedFraction"] >= .5),
                        key=lambda s: -s["stats"]["destroyedFraction"])
        self.assertEqual(page.locator(".rank-name").all_text_contents(),
                         [s["title"] for s in ranked[:12]])
        page.goto(APP + "/#explorer/xbd/missing-local-scene")
        expect(page.locator("#viewer")).to_contain_text("Scene not found")
        expect(page.locator("#viewer .viewer-host")).to_have_count(0)

    def test_scene_selection(self):
        page = self.browser.new_page(viewport={"width": 1366, "height": 900})
        self.addCleanup(page.close)
        page.goto(APP + "/#explorer")
        picker, scenes = page.locator("#pick-dataset"), page.locator("#pick-scene")
        for dataset in DATASETS:
            with self.subTest(dataset=dataset):
                picker.select_option(dataset)
                records = browse(dataset)["scenes"]
                expect(scenes.locator("option")).to_have_count(len(records))
                self.assertEqual(set(scenes.locator("option").evaluate_all("els=>els.map(e=>e.value)")),
                                 {r["id"] for r in records})
                for record in (records[0], records[-1]):
                    scenes.select_option(record["id"])
                    expect(scenes).to_have_value(record["id"])
                    expect(page.locator("#selected-context code")).to_have_text(record["id"])
                    expect(page.locator("#selected-context .role-badge")).to_have_text(
                        ROLE_LABEL[record["browseSplit"]])
                    widget = {"xbd": ".xbd-stage", "crasar": ".cr-map", "aero": '[data-k="state"]'}
                    expect(page.locator(widget[dataset])).to_be_visible()

    def test_xbd_region_mask_and_empty_footprints(self):
        page = self.browser.new_page(viewport={"width": 1366, "height": 900})
        self.addCleanup(page.close)
        scenes = browse("xbd")["scenes"]
        case = next(s for s in scenes if s["counts"]["destroyed"] > 0)
        page.goto(f'{APP}/#explorer/xbd/{case["id"]}')
        page.get_by_label("Comparison mode").select_option("swipe")
        page.get_by_label("Comparison position or opacity").fill("70")
        page.get_by_text("Footprints & masking", exact=True).click()
        page.get_by_label("Occlude damaged buildings").check()
        page.get_by_label("Footprint filter").select_option("destroyed")
        page.get_by_text("Inspect a building or magnify a region", exact=True).click()
        building = page.get_by_label("Building ID")
        building.select_option(index=1)
        expect(page.locator(".xbd-view")).to_contain_text(building.input_value())
        page.get_by_role("button", name="Zoom to region").click()
        page.locator(".xbd-stage").scroll_into_view_if_needed()
        self.capture(page, "xbd-swipe-mask-laptop")
        empty = next(s for s in scenes if s["stats"]["buildingCount"] == 0)
        page.locator("#pick-scene").select_option(empty["id"])
        expect(page.locator(".xbd-view")).to_contain_text("0 buildings")
        expect(page.locator(".xbd-view")).to_contain_text("no matching footprints")

    def test_crasar_available_and_missing_capture_modes(self):
        page = self.browser.new_page(viewport={"width": 390, "height": 844},
                                     is_mobile=True, has_touch=True)
        self.addCleanup(page.close)
        for s in browse("crasar")["scenes"]:
            detail = json.loads(read(APP + s["detail"]))
            page.goto(f'{APP}/#explorer/crasar/{s["id"]}')
            view = page.locator(".cr-tools").get_by_label("View", exact=True)
            expect(view).to_be_visible()
            self.assertEqual(view.locator('[value="compare"]').count(), int(len(detail["layers"]) > 1))
            self.assertEqual(view.locator('[value="height"]').count(), int(bool(detail["terrain"])))
            if len(detail["layers"]) > 1:
                view.select_option("compare")
                page.get_by_label("Capture B").select_option(index=1)
                page.get_by_label("Swipe boundary").fill("35")
                expect(page.locator(".cr-foot")).to_contain_text("labels are capture-specific")
            if detail["terrain"]:
                view.select_option("height")
                expect(page.locator(".cr-ip")).to_contain_text("DSM range")
                page.locator(".cr-map").scroll_into_view_if_needed()
                if s["id"] == "1001-harlem-heights":
                    self.capture(page, "crasar-dsm-mobile")
                    view.select_option("terrain")
                    expect(page.locator(".cr-foot")).to_contain_text("triangles · gaps excluded")
                    page.get_by_label("Surface color").select_option("height")
                    page.get_by_label("Relative relief").fill("18")
                    page.get_by_label("DSM surface.", exact=False).press("ArrowRight")
                    self.capture(page, "crasar-terrain-mobile")
            self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)

    def test_aero_split_camera_and_lod(self):
        page = self.browser.new_page(viewport={"width": 1366, "height": 900})
        self.addCleanup(page.close)
        s = browse("aero")["scenes"][0]
        page.goto(f'{APP}/#geometry/aero/{s["id"]}')
        more, status = page.locator('[data-k="more"]'), page.locator('[data-k="state"]')
        expect(status).to_contain_text("progressive sample")
        more.click()
        expect(status).to_contain_text(f'{s["levels"][-1]["total"]:,}')
        page.locator('[data-k="mode"]').select_option("split")
        page.locator('[data-k="pose"]').select_option("top")
        page.locator('[data-k="sync"]').uncheck()
        page.locator('[data-k="canvas"]').press("ArrowRight")
        expect(page.locator('[data-k="right"]')).to_be_visible()
        page.locator(".aero-stage").scroll_into_view_if_needed()
        page.locator('[data-k="pick"]').select_option("region")
        canvas = page.locator('[data-k="canvas"]')
        canvas.scroll_into_view_if_needed()
        b = canvas.bounding_box()
        page.mouse.move(b["x"] + b["width"] * .12, b["y"] + b["height"] * .33)
        page.mouse.down()
        page.mouse.move(b["x"] + b["width"] * .38, b["y"] + b["height"] * .65, steps=6)
        page.mouse.up()
        output = page.locator('[data-k="measure"]')
        expect(output).to_contain_text("loaded points in box (through depth)")
        total, breakdown = output.inner_text().replace(",", "").split(" loaded points in box (through depth): ")
        classes = [int(item.rsplit(" ", 1)[-1]) for item in breakdown.split(" · ")]
        self.assertEqual(int(total), sum(classes))
        self.assertTrue(0 < int(total) < s["levels"][-1]["total"])
        self.capture(page, "aero-split-laptop")


if __name__ == "__main__":
    unittest.main()

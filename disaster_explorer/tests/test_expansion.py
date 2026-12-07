"""Release acceptance on the populated live explorer (not mocked).

From disaster_explorer:
  python3 -m unittest discover -s tests -v
  .venv/bin/python -m unittest discover -s tests -p '*_source_test.py' -v
Set EXPLORER_RELEASE_SHOTS=1 on the first command to refresh small JPEGs in
static/screenshots from eligible records. No remote map or camera API is used.
"""
import csv
import hashlib
import io
import json
import os
import unittest
from urllib.error import HTTPError
from urllib.parse import urlsplit

from PIL import Image
from playwright.sync_api import expect, sync_playwright

from test_live import APP, DATASETS, NEW_DATASETS as NEW, ROOT, browse, collection_ids, installed, local_urls, read


class ExpansionData(unittest.TestCase):
    def test_epoch_layers_share_verified_grid_and_parent_pixels(self):
        for dataset in ("noaa", "zackenberg", "crasar"):
            with self.subTest(dataset=dataset):
                raw = {s["id"]: s for s in browse(dataset)["scenes"] if s.get("temporalGrid")}
                temporal = json.loads(read(f"{APP}/api/temporal/{dataset}-epochs"))
                self.assertTrue(raw)
                self.assertEqual(set(raw), {s["id"] for s in temporal["scenes"]})
                for s in temporal["scenes"]:
                    grid = raw[s["id"]]["temporalGrid"]
                    self.assertEqual(s["split"], raw[s["id"]]["browseSplit"])
                    for field in ("crs", "bounds", "size"):
                        self.assertEqual(s[field], grid[field])
                    w, h = s["size"]
                    left, bottom, right, top = s["bounds"]
                    self.assertTrue(right > left and top > bottom)
                    if s.get("gsd_m") and s["crs"] in ("EPSG:32617", "EPSG:32627"):
                        self.assertAlmostEqual((right - left) / w, s["gsd_m"], places=4)
                        self.assertAlmostEqual((top - bottom) / h, s["gsd_m"], places=4)
                    dates = [f["date"] for f in s["frames"]]
                    self.assertGreater(len(set(dates)), 1)
                    self.assertEqual(dates, sorted(dates))
                    for f in s["frames"]:
                        image = read(f'{APP}/data/temporal/{dataset}-epochs/{f["url"]}')
                        self.assertEqual(hashlib.sha256(image).hexdigest(), f["sha256"])
                        self.assertEqual(image, read(APP + f["source_asset"]))
                        with Image.open(io.BytesIO(image)) as im:
                            self.assertEqual(im.size, (w, h))

    def test_zackenberg_time_and_geotags_against_camera_files(self):
        scene, = browse("zackenberg")["scenes"]
        flights = json.loads(read(f'{APP}/data/zackenberg/{scene["id"]}/raw-index.json'))
        self.assertEqual([f["date"] for f in flights], ["2017-08-05", "2017-08-06", "2017-08-08"])
        for flight in flights:
            times = []
            for frame in flight["frames"]:
                with self.subTest(frame=frame["id"]):
                    body = read(APP + frame["url"])
                    self.assertEqual(hashlib.sha256(body).hexdigest(), frame["sha256"])
                    with Image.open(io.BytesIO(body)) as photo:
                        self.assertEqual(photo.size, (frame["width"], frame["height"]))
                        exif = photo.getexif()
                        ex, gps = exif.get_ifd(34665), exif.get_ifd(34853)
                        self.assertEqual(frame["dateTime"], ex[36867])
                        self.assertEqual(ex[36867][:10].replace(":", "-"), flight["date"])
                        self.assertAlmostEqual(float(ex[37386]), frame["focal_mm"])
                        for tag, ref, value in ((2, 1, "lat"), (4, 3, "lon")):
                            d, m, sec = map(float, gps[tag])
                            degrees = (d + m / 60 + sec / 3600) * (-1 if gps[ref] in ("W", "S") else 1)
                            self.assertAlmostEqual(degrees, frame[value], places=7)
                        self.assertAlmostEqual(float(gps[6]) * (-1 if gps[5] in (1, b"\1") else 1),
                                               frame["gpsAltitudeM"], places=3)
                        times.append(ex[36867])
            self.assertGreater(len(times), 1)
            self.assertEqual(times, sorted(times))

    def test_disasterview_semantics_reproduce_release_polygons(self):
        s, = browse("disasterview")["scenes"]
        frames = s["frames"]
        self.assertEqual(len(frames), 23)
        indices = [f["index"] for f in frames]
        self.assertEqual(indices, sorted(set(indices)))
        for f in frames:
            with self.subTest(frame=f["index"]):
                image, labels = read(APP + f["image"]), read(APP + f["label"])
                self.assertEqual(hashlib.sha256(image).hexdigest(), f["sha256"])
                self.assertEqual(hashlib.sha256(labels).hexdigest(), f["labelSha256"])
                with Image.open(io.BytesIO(image)) as im:
                    self.assertEqual(im.size, (f["width"], f["height"]))
                for line, poly in zip(labels.decode().splitlines(), f["polygons"], strict=True):
                    cls, *coords = line.split()
                    self.assertEqual(poly["classId"], int(cls))
                    self.assertIn(int(cls), range(len(s["classes"])))
                    self.assertEqual(poly["xy"], list(map(float, coords)))
                    self.assertTrue(all(0 <= n <= 1 for n in poly["xy"]))

    def test_development_projection_and_scene_assets(self):
        for dataset in NEW:
            with self.subTest(dataset=dataset):
                doc = browse(dataset)
                self.assertEqual(doc["id"], dataset)
                members = json.loads((ROOT / "static/splits" / (doc["browseProtocol"] + ".json")).read_text())
                if isinstance(members, dict):
                    members = [r for group in members["splits"].values() for r in group]
                roles = {r["unit"]: r for r in members if r["split"] in ("train", "val")
                         and r["native_split"].lower() not in ("test", "hold", "holdout")}
                expected = {s["id"]: roles[s["id"]]["split"] for s in installed(dataset)["scenes"]
                            if s["id"] in roles and s["split"] == roles[s["id"]]["native_split"]}
                self.assertEqual({s["id"]: s["browseSplit"] for s in doc["scenes"]}, expected)
                with self.assertRaises(HTTPError) as denied:
                    read(f"{APP}/data/{dataset}/manifest.json")
                with denied.exception as error:
                    self.assertEqual(error.code, 404)
                for s in doc["scenes"]:
                    stem = f'/data/{dataset}/{s["id"]}/'
                    assets = set(local_urls(s))
                    if s.get("detail"):
                        assets.update(local_urls(json.loads(read(APP + s["detail"]))))
                    self.assertIn(s["thumbnail"], assets)
                    self.assertTrue(s["thumbnail"].startswith(stem))
                    for url in sorted(assets):
                        with self.subTest(url=url):
                            file = ROOT / urlsplit(url).path[1:]
                            with file.open("rb") as source:
                                prefix = source.read(128)
                            self.assertTrue(prefix)
                            self.assertEqual(read(APP + url, Range="bytes=0-127"), prefix)
                            if file.suffix.lower() in (".jpg", ".jpeg", ".webp", ".png"):
                                data = read(APP + url)
                                self.assertEqual(hashlib.sha256(data).digest(),
                                                 hashlib.sha256(file.read_bytes()).digest())
                                with Image.open(io.BytesIO(data)) as image:
                                    if image.format == "JPEG":
                                        image.draft("RGB", (1500, 1500))
                                    image.load()
                                    self.assertGreater(min(image.size), 1)


class ExpansionBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pw = sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        cls.browser = pw.chromium.launch(executable_path=os.getenv("HUB_TEST_CHROME", "/usr/bin/google-chrome"))
        cls.addClassCleanup(cls.browser.close)

    def open(self, path, width=1360):
        page = self.browser.new_page(viewport={"width": width, "height": 850},
                                     is_mobile=width < 500, has_touch=width < 500)
        self.addCleanup(page.close)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        self.addCleanup(lambda: self.assertFalse(errors, errors))
        page.goto(APP + "/#" + path)
        return page

    def capture(self, page, name, subject):
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), page.viewport_size["width"] + 1)
        if os.getenv("EXPLORER_RELEASE_SHOTS") == "1":
            subject.evaluate("e => e.scrollIntoView({block:'start',behavior:'instant'})")
            page.wait_for_load_state("networkidle")
            page.evaluate("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
            dest = ROOT / "static/screenshots"
            dest.mkdir(exist_ok=True)
            page.screenshot(path=dest / (name + ".jpg"), type="jpeg", quality=73, animations="disabled")

    def test_readiness_and_gallery_links(self):
        page = self.open("gallery")
        for dataset in (*DATASETS, *NEW):
            with self.subTest(dataset=dataset):
                page.goto(APP + "/#gallery")
                card = page.locator(f'#dataset-cards > [data-dataset="{dataset}"]')
                expect(card).to_be_visible()
                page.goto(APP + "/#explorer/" + dataset)
                panel = page.locator("#collection-readiness")
                expect(panel).to_be_visible()
                detail = panel.locator("details").filter(has=page.locator(".readiness-list")).first
                if not detail.evaluate("e=>e.open"):
                    detail.locator("summary").first.click()
                audit = json.loads(read(f"{APP}/readiness/{dataset}.json"))
                rows = panel.locator(".readiness-list dd")
                expect(rows).to_have_count(10)
                self.assertEqual(len(audit["items"]), 10)
                self.assertTrue(audit["sources"])
                for state, evidence in audit["items"].values():
                    expect(panel).to_contain_text(evidence)
                    self.assertIn(state.lower(), {"officially available", "reconstructed", "externally sourced",
                                                  "feasible but missing", "unavailable"})
                    self.assertTrue(evidence)
                scenes = browse(dataset)["scenes"]
                if scenes:
                    expect(page.locator("#pick-scene")).to_have_value(scenes[0]["id"])
                else:
                    expect(page.locator("#viewer img, #viewer video")).to_have_count(0)
                    self.assertTrue(audit.get("blocker"), f"{dataset} unavailable without reason")
                    expect(page.locator("#inspection")).to_contain_text(audit["blocker"])
        page.goto(APP + "/#relevance")
        expect(page.locator("#readiness-matrix")).to_be_visible()
        expect(page.locator("#readiness-matrix tbody tr")).to_have_count(10)
        expect(page.locator("#readiness-matrix thead th")).to_have_count(1 + len(DATASETS) + len(NEW))

    def test_temporal_gallery_respects_split(self):
        docs = {d["id"]: json.loads(read(f'{APP}/api/temporal/{d["id"]}')) for d in json.loads(read(APP + "/api/temporal"))}
        page = self.open("gallery")
        expect(page.locator("#temporal-cards img").first).to_be_attached()
        for role in ("val", "train"):
            with self.subTest(role=role):
                page.locator("#browse-split").select_option(role)
                eligible = {f'/data/temporal/{c}/{frame["url"]}' for c, doc in docs.items()
                            for s in doc["scenes"] if s["split"] == role for frame in s["frames"]}
                urls = page.locator("#temporal-cards img").evaluate_all("els=>els.map(e=>new URL(e.src).pathname)")
                self.assertTrue(urls)
                self.assertFalse(set(urls) - eligible, set(urls) - eligible)

    def test_epoch_viewers_use_actual_acquisition_order(self):
        for dataset in ("zackenberg", "noaa", "crasar"):
            with self.subTest(dataset=dataset):
                name = dataset + "-epochs"
                scene = json.loads(read(f"{APP}/api/temporal/{name}"))["scenes"][0]
                page = self.open(f'temporal/{name}/{scene["id"]}')
                frames = sorted(scene["frames"], key=lambda f: f["date"])
                expect(page.locator(".tv-tick-label b")).to_have_text([f["date"] for f in frames])
                page.get_by_role("button", name="Time-lapse").click()
                page.locator("input[data-bind=tl]").fill(str(len(frames) - 1))
                expect(page.locator(".tv-stage")).to_have_attribute("data-frame-id", frames[-1]["id"])
                expected = f'/data/temporal/{name}/{frames[-1]["url"]}'
                page.wait_for_function("""url=>[...document.querySelectorAll('.tv-vp img')].some(
                    i=>new URL(i.src).pathname===url && i.naturalWidth>0)""", arg=expected)
                page.get_by_role("button", name="Swipe").click()
                self.capture(page, dataset + "-epochs", page.locator(".tv-stage"))
                page.close()

    def test_new_viewers_open_real_development_assets(self):
        for dataset in NEW:
            with self.subTest(dataset=dataset):
                doc = browse(dataset)
                if not doc["scenes"]:
                    audit = json.loads(read(f"{APP}/readiness/{dataset}.json"))
                    self.assertTrue(audit["blocker"] and audit["sources"], "Undocumented empty catalog")
                    continue
                s = doc["scenes"][0]
                for width in (1360, 390):
                    with self.subTest(width=width):
                        page = self.open(f'explorer/{dataset}/{s["id"]}', width)
                        expect(page.locator("#selected-context code")).to_have_text(s["id"])
                        host = page.locator("#viewer .viewer-host")
                        expect(host).to_be_visible()
                        if dataset == "zackenberg":
                            mode = host.get_by_label("Evidence")
                            mode.select_option("change")
                            change = s["changes"][-1]
                            expect(host.locator('[data-z="base"]')).to_have_attribute("src", change["url"])
                            expect(host.locator('[data-z="caption"]')).to_contain_text(change["after"])
                            mode.select_option("raw")
                            host.get_by_label("Photo", exact=True).fill("1")
                            frame = s["rawFrames"][1]
                            expect(host.locator('[data-z="base"]')).to_have_attribute("src", frame["thumbnail"])
                            expect(host.locator('[data-z="caption"]')).to_contain_text(frame["dateTime"])
                            if width > 500:
                                self.capture(page, "zackenberg-flight", host)
                            mode.select_option("map")
                            host.get_by_label("Map layer").select_option("points")
                            expect(host.locator('[data-z="values"]')).to_contain_text("Tie point 1/")
                            host.locator('[data-z="points"]').press("ArrowRight")
                            expect(host.locator('[data-z="values"]')).to_contain_text("Tie point 2/")
                        elif dataset == "disasterview":
                            index, frame = next((i, f) for i, f in enumerate(s["frames"][1:], 1) if f["polygons"])
                            page.get_by_label("Frame", exact=True).fill(str(index + 1))
                            page.get_by_label("Show semantic polygons").check()
                            expect(host.locator("img")).to_have_attribute("src", frame["image"])
                            expect(host.locator("svg polygon")).to_have_count(len(frame["polygons"]))
                            expect(host.locator("figcaption")).to_contain_text(f'source frame {frame["index"]}')
                        elif dataset in ("noaa", "fdot"):
                            detail = json.loads(read(APP + s["detail"]))
                            mode = host.get_by_label("View", exact=True)
                            mode.select_option("geo")
                            expect(host.locator(".fl-status")).to_contain_text("WGS84 survey footprints")
                            if dataset == "noaa":
                                mode.select_option("photo")
                                host.get_by_label("Camera frame").select_option(index=1)
                                shot = detail["captures"][1]
                                expect(host.locator(".fl-status")).to_contain_text(shot["exif"]["timestamp"])
                                expect(host.get_by_text("OSSIM camera model")).to_have_attribute("href", shot["geometry"])
                            mode.select_option("swipe")
                            host.get_by_label("Left layer").select_option(index=0)
                            host.get_by_label("Swipe boundary").fill("47")
                            for l in (detail["layers"][0], detail["layers"][-1]):
                                expect(host.locator(".fl-status")).to_contain_text(l["date"])
                            expect(host.get_by_text("Parent UAS survey")).to_have_attribute(
                                "href", "#explorer/crasar/" + detail["overlap"]["parent"])
                        stage = host.locator("img:visible, canvas:visible, video:visible").first
                        expect(stage).to_be_visible()
                        page.wait_for_function("""() => [...document.querySelectorAll('#viewer img')]
                            .filter(e=>e.offsetWidth>0).every(e=>e.complete && e.naturalWidth>0)""")
                        assets = page.evaluate("performance.getEntriesByType('resource').map(e=>new URL(e.name).pathname)")
                        self.assertTrue(any(p.startswith(f'/data/{dataset}/{s["id"]}/') and p != s["thumbnail"]
                                            for p in assets), f"{dataset} loaded only a gallery thumbnail")
                        name = "florida" if dataset == "noaa" else dataset
                        self.capture(page, name + ("" if width > 500 else "-mobile"), host)
                        page.close()

    def test_irma_is_searchable_metadata_not_flight_imagery(self):
        records = list(csv.DictReader(io.StringIO(read(APP + "/readiness/irma-sorties.csv").decode())))
        goodland = [r for r in records if "goodland" in r["record_id"].lower()]
        self.assertTrue(goodland)
        self.assertEqual(browse("irma")["scenes"], [])
        for width in (1360, 390):
            with self.subTest(width=width):
                page = self.open("explorer/irma", width)
                host = page.locator("#viewer .viewer-host")
                page.get_by_label("Find mission").fill("Goodland")
                expect(host.locator("tbody tr")).to_have_count(len(goodland))
                expect(host.locator("[data-count]")).to_have_text(f"{len(goodland)} of {len(records)} published records")
                for item, record in zip(host.locator("tbody tr").all(), goodland, strict=True):
                    self.assertEqual(item.locator("td").all_text_contents()[:3],
                                     [record["record_id"], record["pictures"] or "—", record["videos"] or "—"])
                expect(host.locator("img, canvas, video")).to_have_count(0)
                blocker = json.loads(read(f"{APP}/readiness/irma.json"))["blocker"]
                expect(page.locator("#collection-access")).to_contain_text(blocker)
                self.capture(page, "irma" if width > 500 else "irma-mobile", host)
                page.close()

    def test_legacy_geometry_and_dated_swipe(self):
        s = next(s for s in browse("crasar")["scenes"] if s["id"] == "1001-harlem-heights")
        detail = json.loads(read(APP + s["detail"]))
        candidates = [(i, l, detail["pairs"][f"0:{i}"]["commonSupportM2"])
                      for i, l in enumerate(detail["layers"]) if l["phase"] == "PRE"]
        i, pre, shared = max(candidates, key=lambda entry: entry[2])
        self.assertGreater(shared, 0)
        page = self.open(f'explorer/crasar/{s["id"]}')
        page.get_by_label("Dated reference").select_option(str(i))
        expect(page.get_by_label("View", exact=True)).to_have_value("compare")
        expect(page.get_by_label("Capture A")).to_have_value(str(i))
        expect(page.get_by_label("Capture B")).to_have_value("0")
        expect(page.get_by_label("Swipe boundary")).to_have_value("50")
        page.get_by_label("Swipe boundary").fill("48")
        for selector, date in (("Capture A", pre["date"]), ("Capture B", detail["layers"][0]["date"])):
            expect(page.get_by_label(selector).locator("option:checked")).to_contain_text(date)
        expect(page.locator(".cr-foot")).to_contain_text("labels are capture-specific")
        self.capture(page, "crasar", page.locator(".cr-tools"))
        epochs = s["temporalGrid"]["frames"]
        page.get_by_text("Map time series", exact=False).first.click()
        page.get_by_label("Map observation").fill(str(len(epochs)))
        expect(page.locator(f'.crasar img[src="{epochs[-1]["url"]}"]')).to_be_visible()
        page.get_by_text("Overlapping Florida aerial imagery", exact=True).click()
        for dataset in ("fdot", "noaa"):
            expect(page.locator(f'.crasar a[href="#explorer/{dataset}/harlem-heights"]')).to_be_visible()
        s = browse("aero")["scenes"][0]
        page.goto(APP + f'/#geometry/aero/{s["id"]}')
        expect(page.locator('[data-k="state"]')).to_contain_text("progressive sample")
        page.locator('[data-k="mode"]').select_option("split")
        page.locator('[data-k="more"]').click()
        expect(page.locator('[data-k="state"]')).to_contain_text(f'{s["levels"][-1]["total"]:,}')
        self.capture(page, "aero", page.locator(".aero-bar"))
        page.get_by_text("Source footage & reconstruction evidence", exact=True).click()
        before = page.locator('[data-k="settingText"]').inner_text()
        page.locator('[data-k="setting"]').select_option("mapper")
        self.assertNotEqual(page.locator('[data-k="settingText"]').inner_text(), before)
        self.assertTrue(page.locator('[data-k="settingLink"]').get_attribute("href").endswith("/mapper.ini"))

    def test_overlap_filters_and_mobile_layout(self):
        records = {(d, s["id"]): s for d in collection_ids() for s in browse(d)["scenes"]}
        for width in (1360, 390):
            with self.subTest(width=width):
                page = self.open("overlap", width)
                area, layer = page.locator("#overlap-area"), page.locator("#overlap-layer")
                area.select_option("ian")
                layer.select_option("postMap")
                expect(page.locator("#overlap-plot")).to_be_visible()
                layer.select_option("all")
                choices = page.locator("#overlap-scene option").evaluate_all("es=>es.map(e=>e.value)")
                visible = {tuple(json.loads(v)) for v in choices}
                self.assertFalse(visible - records.keys())
                self.assertNotIn("aero", {d for d, _ in visible}, "Local reconstruction is not WGS84")
                selected = tuple(json.loads(page.locator("#overlap-scene").input_value()))
                details = page.locator("#overlap-details")
                expect(details).to_contain_text(records[selected]["title"])
                def bounds(key):
                    s = records[key]
                    return s.get("geoBounds") or s["bounds"]
                a = bounds(selected)
                expected = {}
                for key in visible - {selected}:
                    b = bounds(key)
                    box = (max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3]))
                    if box[2] > box[0] and box[3] > box[1]:
                        expected["#explorer/" + "/".join(key)] = box
                peers = details.locator("li")
                self.assertTrue(expected, "Ian comparison must contain an evidenced geographic overlap")
                self.assertEqual(set(peers.locator("a").evaluate_all("es=>es.map(e=>e.hash)")), set(expected))
                for item in peers.all():
                    actual = item.locator("small").inner_text().rsplit("Intersection: ", 1)[1]
                    for got, want in zip(map(float, actual.split(", ")), expected[item.locator("a").get_attribute("href")], strict=True):
                        self.assertAlmostEqual(got, want, places=5)
                page.locator("#overlap-zoom").select_option("scene")
                self.capture(page, "overlap" if width > 500 else "overlap-mobile", page.locator("#overlap-root"))
                layer.select_option("original")
                camera = tuple(json.loads(page.locator("#overlap-scene").input_value()))
                self.assertEqual(camera[0], "noaa")
                expect(page.locator("#overlap-plot polygon.original-footprint")).to_have_count(
                    len(records[camera]["originalFootprints"]))
                area.select_option("all")
                layer.select_option("all")
                page.locator("#browse-split").select_option("val")
                for v in page.locator("#overlap-scene option").evaluate_all("es=>es.map(e=>e.value).filter(Boolean)"):
                    self.assertEqual(records[tuple(json.loads(v))]["browseSplit"], "val")
                page.close()


if __name__ == "__main__":
    unittest.main()

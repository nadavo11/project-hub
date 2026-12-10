"""Rich chat components: schema validator (rich_components.py) and browser renderers (static/rich.js).

    python -m unittest -v test_rich
HUB_TEST_CHROME overrides the browser; HUB_RICH_SHOTS=<dir> saves 1440x900 gallery screenshots there.
"""

import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen
import zlib

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

import rich_components
from server import HubServer, Workspace
from test_ui import FixtureLauncher

ROOT = Path(__file__).resolve().parent
SCHEMA = json.loads((ROOT / "static/rich-schema.json").read_text())
DEV_ASSETS = Path.home() / ".local/share/project-hub-dev/log-assets"


def fence(kind, spec):
    return f"```{kind}\n{spec if isinstance(spec, str) else json.dumps(spec, indent=1)}\n```"


class ValidatorTests(unittest.TestCase):
    def errors(self, kind, spec):
        return rich_components.validate_spec(kind, spec if isinstance(spec, str) else json.dumps(spec))

    def test_every_schema_example_is_valid(self):
        for kind, component in SCHEMA["components"].items():
            with self.subTest(kind=kind):
                self.assertEqual(self.errors(kind, component["example"]), [])

    def test_rich_js_recognises_exactly_the_schema_types(self):
        source = (ROOT / "static/rich.js").read_text()
        listed = json.loads(re.search(r"const TYPES = (\[[^\]]*\])", source).group(1).replace("'", '"'))
        self.assertEqual(listed, list(SCHEMA["components"]))

    def test_unknown_fields_and_missing_fields_are_named(self):
        errors = self.errors("chart", {"data": [{"a": 1, "b": 2}], "x": "a", "colour": "red"})
        self.assertEqual(len(errors), 1)
        self.assertTrue(errors[0].startswith('unknown field "colour" (allowed: '), errors)
        self.assertEqual(self.errors("metrics", {}), ['missing required field "items"'])
        self.assertEqual(self.errors("links", {"items": [{"label": "x"}]}), ['items[0]: missing required field "target"'])

    def test_data_source_choices_are_exclusive(self):
        self.assertEqual(self.errors("table", {"columns": ["a"]}), ["provide one of: rows, source"])
        self.assertEqual(self.errors("table", {"rows": [[1]], "columns": ["a"], "source": "r.csv"}),
                         ["provide only one of: rows, source (got rows, source)"])
        self.assertEqual(self.errors("sources", {"items": [{"title": "t", "url": "https://a.b", "log": 3}]}),
                         ["items[0]: provide at most one of: url, log, path (got url, log)"])

    def test_chart_columns_and_chart_type_options_are_checked(self):
        data = [{"step": 1, "loss": 0.5}]
        self.assertEqual(self.errors("chart", {"data": data, "x": "step", "y": ["loss", "acc"]}),
                         ['y: column "acc" not found in data (columns: step, loss)'])
        self.assertEqual(self.errors("chart", {"data": data, "x": "step", "bins": 10}),
                         ['"bins" is only allowed when chart_type is histogram'])
        self.assertEqual(self.errors("chart", {"chart_type": "histogram", "data": data, "x": "loss", "bins": 10}), [])
        self.assertEqual(self.errors("chart", {"chart_type": "pie", "data": data})[0].split(":")[0], "chart_type")

    def test_table_rows_match_columns(self):
        self.assertEqual(self.errors("table", {"columns": ["a", "b"], "rows": [[1, 2], [3]]}),
                         ["rows[1]: has 1 cell but there are 2 columns"])
        self.assertEqual(self.errors("table", {"rows": [[1, 2]]}), ["columns: required when rows are arrays"])
        self.assertEqual(self.errors("table", {"rows": [{"a": 1}, {"a": 2, "b": 3}]}), [])

    def test_link_targets_limits_and_json_errors(self):
        self.assertEqual(self.errors("links", {"items": [{"label": "x", "target": "log#12"}, {"label": "y", "target": "#chat/3"},
                                                         {"label": "z", "target": "project:aerial"}]}), [])
        bad = self.errors("links", {"items": [{"label": "x", "target": "javascript:alert(1)"}]})
        self.assertEqual(len(bad), 1)
        self.assertTrue(bad[0].startswith("items[0].target: must look like"), bad)
        rows = [[i] for i in range(SCHEMA["limits"]["max_table_rows"] + 1)]
        self.assertEqual(self.errors("table", {"columns": ["i"], "rows": rows}),
                         [f"rows: must have at most {SCHEMA['limits']['max_table_rows']} items (got {len(rows)})"])
        self.assertTrue(self.errors("chart", '{"data": [{"a": NaN}]}')[0].startswith("invalid JSON"))
        self.assertEqual(self.errors("callout", "  "), ["empty block: expected a JSON object"])
        self.assertEqual(self.errors("callout", "[]"), ["expected a JSON object, got array"])
        huge = json.dumps({"text": "x" * (SCHEMA["limits"]["max_block_bytes"] + 1)})
        self.assertTrue(self.errors("callout", huge)[0].startswith("spec is too large"))

    def test_markdown_scan_reports_components_mermaid_and_unclosed_fences(self):
        text = "\n".join([
            "Intro", fence("metrics", {"items": [{"label": "AUC", "value": 0.77}]}),
            "```python\nprint(1)\n```",
            "```mermaid\nsequenceDiagram\n A->>B: hi\n```",
            "```mermaid\n---\ntitle: t\n---\nnotADiagram\n a\n```",
            fence("callout", {"tone": "loud", "text": "x"}),
            "```chart\n{\"data\": [",
        ])
        results = rich_components.validate(text)
        self.assertEqual([(r["index"], r["type"], r["ok"]) for r in results],
                         [(0, "metrics", True), (1, "mermaid", True), (2, "mermaid", True), (3, "callout", False), (4, "chart", False)])
        self.assertEqual(results[1]["warnings"], [])
        self.assertIn('unknown diagram type "notADiagram"', results[2]["warnings"][0])
        self.assertEqual(results[3]["errors"], ["tone: must be one of: info, warning, success, failure"])
        self.assertIn("fence is not closed", results[4]["warnings"][0])

    def test_nested_blocks_and_markdown_fences_are_validated(self):
        spec = {"tabs": [{"label": "a"}, {"label": "b", "blocks": [{"type": "chart", "spec": {"data": [{"a": 1}], "x": "q"}}, {"type": "mermaid"}]},
                         {"label": "c", "text": "x\n" + fence("callout", {"tone": "loud", "text": "t"})}]}
        self.assertEqual(self.errors("tabs", spec), [
            "tabs[0]: provide at least one of: text, blocks",
            'tabs[1].blocks[0].spec.x: column "q" not found in data (columns: a)',
            'tabs[1].blocks[1]: missing required field "source" (mermaid blocks take the diagram text)',
            "tabs[2].text: block 1 (callout): tone: must be one of: info, warning, success, failure"])
        self.assertEqual(self.errors("details", {"summary": "s", "blocks": [{"type": "tabs", "spec": {}}]})[0].split(":")[0], "blocks[0].type")
        self.assertEqual(self.errors("chart", {"data": [{"a": 1, "lo": 0}], "band_lower": "lo"}),
                         ["provide band_lower and band_upper together (missing band_upper)"])
        self.assertEqual(self.errors("chart", {"data": [{"a": 1, "b": 2}], "pareto": {"x": "lower", "y": "higher"}}),
                         ['"pareto" is only allowed when chart_type is scatter'])
        self.assertTrue(self.errors("figure", {"svg": "<div>not svg</div>"})[0].startswith("svg: must look like"))
        self.assertEqual(self.errors("demo", {"params": [{"id": "1x"}]}),
                         ["params[0].id: must look like an identifier such as sigma or n_iter", "provide at least one of: svg, tex, text, plot"])

    def test_cli_exit_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            good, bad = Path(tmp, "good.md"), Path(tmp, "bad.md")
            good.write_text(fence("callout", {"text": "ok"}))
            bad.write_text(fence("callout", {"text": "ok", "icon": "x"}))
            run = lambda path: subprocess.run([sys.executable, str(ROOT / "rich_components.py"), str(path)],
                                              capture_output=True, text=True)
            self.assertEqual(run(good).returncode, 0)
            failed = run(bad)
            self.assertEqual(failed.returncode, 1)
            self.assertIn('unknown field "icon"', failed.stdout)


# ---------------------------------------------------------------------------------------------------------------
# Browser: a gallery of every component built from real ProjectHub log results (numbers quoted from the cited
# log entries); images are copies of real log assets when the dev data directory exists, placeholders otherwise.

MATCHERS = [  # log#1 "Subset results" (2 HPatches scenes, 4 HardMatch pairs)
    {"model": "RoMa", "auc3": 0.770, "auc5": 0.862, "auc10": 0.931, "maa10": 0.611, "sec": 2.72, "mib": 2217},
    {"model": "LoMa-B", "auc3": 0.632, "auc5": 0.787, "auc10": 0.893, "maa10": 0.574, "sec": 3.36, "mib": 1808},
    {"model": "LoMa-R", "auc3": 0.666, "auc5": 0.814, "auc10": 0.907, "maa10": 0.618, "sec": 3.38, "mib": 1808},
    {"model": "SP+LightGlue", "auc3": 0.697, "auc5": 0.818, "auc10": 0.909, "maa10": 0.504, "sec": 0.20, "mib": 911},
    {"model": "SIFT", "auc3": 0.352, "auc5": 0.459, "auc10": 0.580, "maa10": 0.269, "sec": 0.04, "mib": None},
]
PILOT_B = [  # log#24 Pilot B, n = 8 locations per crop size
    {"crop_m": 160, "top1": 87.5, "top3": 100.0, "median_err_m": 26.4},
    {"crop_m": 80, "top1": 62.5, "top3": 87.5, "median_err_m": 29.2},
    {"crop_m": 40, "top1": 62.5, "top3": 75.0, "median_err_m": 29.2},
    {"crop_m": 20, "top1": 12.5, "top3": 37.5, "median_err_m": 102.0},
]
BACKENDS_CSV = """backend,g,masks,time_s,coverage,median_area_px,peak_vram_mib
UnSAMv2+,0.1,83,4.14,0.036,419,2774
UnSAMv2+,0.3,101,3.86,0.450,6022,2774
UnSAMv2+,0.6,25,3.82,0.472,21590,2774
UnSAMv2+,0.9,10,3.79,0.302,42679,2774
SAM ViT-H AMG (fp16),,273,2.04,0.672,1404,3847
"""  # log#6 "Backends on estrel-2025 crop"
PIPELINE = """flowchart LR
  pair[Image pair + GT] --> matcher[Matcher, native defaults]
  matcher --> matches[Tentative matches]
  matches --> fit{Robust fit}:::intervene
  fit -->|HPatches| H[Homography -> corner error AUC@3/5/10]
  fit -->|HardMatch| F[Fundamental -> epipolar mAA@10]
  F --> score[Score, failed fit = 0]
  H --> score"""  # log#1 "Evaluation pipeline"
ARTIFACT = """<!doctype html><meta charset=utf-8><style>
body{margin:0;font:14px system-ui;background:#141826;color:#e8ecf8;padding:18px}
h1{font-size:16px;margin:0 0 10px}label{color:#adb6ce}output{font-weight:700;color:#7fdfd2}
.bar{height:16px;border-radius:5px;background:#7fdfd2;margin:4px 0 10px}</style>
<h1>Pilot B: top-1 hit rate by crop side (log#24)</h1>
<label>Crop side <input id=s type=range min=0 max=3 value=0> <output id=o></output></label>
<div class=bar id=b></div><p id=t></p>
<script>const d=[[160,7],[80,5],[40,5],[20,1]];const f=()=>{const [m,h]=d[s.value];o.textContent=m+' m';
b.style.width=(h/8*100)+'%';t.textContent=h+'/8 locations hit (top-1, within 10 m)'};s.oninput=f;f()</script>"""

def wilson(hits, n, z=1.96):
    """95% Wilson score interval for hits/n, in percent."""
    p = hits / n
    centre, half = (p + z * z / (2 * n)) / (1 + z * z / n), z * ((p * (1 - p) + z * z / (4 * n)) / n) ** 0.5 / (1 + z * z / n)
    return round(100 * (centre - half), 1), round(100 * (centre + half), 1)


PILOT_B_CI = [{**row, "top1_lo": wilson(round(row["top1"] * 8 / 100), 8)[0], "top1_hi": wilson(round(row["top1"] * 8 / 100), 8)[1]}
              for row in PILOT_B]
PINHOLE_SVG = ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 420 160' font-family='system-ui' font-size='12'>"
               "<rect x='20' y='50' width='60' height='60' rx='6' fill='none' stroke='#8fb3ff' stroke-width='2'/>"
               "<text x='50' y='130' fill='#adb6ce' text-anchor='middle'>camera C</text>"
               "<line x1='80' y1='80' x2='400' y2='80' stroke='#adb6ce' stroke-dasharray='4 4'/>"
               "<line x1='160' y1='30' x2='160' y2='130' stroke='#7fdfd2' stroke-width='2'/>"
               "<text x='166' y='28' fill='#7fdfd2'>image plane (z = f)</text>"
               "<line x1='80' y1='80' x2='380' y2='20' stroke='#f3cf86' stroke-width='1.6'/>"
               "<circle cx='380' cy='20' r='5' fill='#f3cf86'/><text x='372' y='42' fill='#f3cf86' text-anchor='end'>X = (X, Y, Z)</text>"
               "<circle cx='160' cy='64' r='4' fill='#ff9e8a'/><text x='168' y='68' fill='#ff9e8a'>x = f X / Z</text>"
               "<script>document.title='pwned'</script></svg>")
CORR_MATCHES = [[x, y, x * 0.98 + 6, y * 1.01 + 3, (x + y) % 7 != 0] for x in range(60, 760, 70) for y in range(80, 760, 85)]
HELIX = [[round(math.cos(i / 6), 4), round(math.sin(i / 6), 4), round(i / 40, 4)] for i in range(120)]
PLY_CLOUD = "ply\nformat ascii 1.0\nelement vertex 200\nproperty float x\nproperty float y\nproperty float z\nproperty uchar red\nproperty uchar green\nproperty uchar blue\nend_header\n" + "".join(
    f"{(i % 20) / 10 - 1:.2f} {(i // 20) / 5 - 1:.2f} -0.2 {40 + i % 200} 120 200\n" for i in range(200))

GALLERY = [
    ("user", "How do the five matchers compare on the PointMatch Atlas subset? Include speed."),
    ("assistant", "\n\n".join([
        "Here is the **log#1** baseline (2 HPatches scenes, 4 HardMatch pairs). RoMa leads on HPatches; "
        "LoMa-R edges it on HardMatch.",
        fence("metrics", {"items": [
            {"label": "Best HPatches AUC@5", "value": 0.862, "note": "RoMa", "href": "log#1"},
            {"label": "Best HardMatch mAA@10", "value": 0.618, "delta": "+0.007 vs RoMa", "direction": "up_good", "note": "LoMa-R"},
            {"label": "Fastest learned matcher", "value": 0.20, "unit": "s/pair", "delta": "−2.52 s vs RoMa", "direction": "down_good", "note": "SuperPoint+LightGlue"},
            {"label": "Peak CUDA memory (RoMa)", "value": 2217, "unit": "MiB", "delta": "+1306 vs SP+LG", "direction": "down_good"},
        ]}),
        fence("chart", {"title": "Accuracy by matcher", "chart_type": "bar", "data": MATCHERS, "x": "model",
                        "y": ["auc5", "auc10", "maa10"], "y_label": "score", "y_range": [0, 1],
                        "caption": "HPatches AUC@5/@10 and HardMatch mAA@10 from log#1. Subset results, not comparable to published full-benchmark numbers."}),
        fence("chart", {"title": "Speed vs accuracy", "chart_type": "scatter", "data": [m for m in MATCHERS], "x": "sec", "y": "auc5",
                        "group_by": "model", "log_x": True, "x_label": "median time", "x_unit": "s/pair", "y_label": "HPatches AUC@5", "height": 300}),
        fence("table", {"title": "Full results", "columns": [
            {"key": "model", "label": "Model"}, {"key": "auc3", "label": "AUC@3", "better": "higher"},
            {"key": "auc5", "label": "AUC@5", "better": "higher"}, {"key": "auc10", "label": "AUC@10", "better": "higher"},
            {"key": "maa10", "label": "HardMatch mAA@10", "better": "higher"}, {"key": "sec", "label": "Time", "unit": "s/pair", "better": "lower"},
            {"key": "mib", "label": "Peak CUDA", "unit": "MiB"}], "rows": MATCHERS, "caption": "SIFT runs on CPU (no CUDA peak)."}),
        fence("callout", {"tone": "warning", "title": "Subset numbers",
                          "text": "These come from **2 HPatches scenes and 4 HardMatch pairs** — useful for ranking, not for comparison with published benchmarks. See log#1."}),
    ])),
    ("user", "Plot the shrinking-patch pilot and show the backend sweep from the CSV."),
    ("assistant", "\n\n".join([
        "Pilot B from #log/24: top-1 hits fall sharply below 40 m crops.",
        fence("chart", {"title": "Shrinking-patch self-localization (n = 8 per size)", "chart_type": "line", "data": PILOT_B,
                        "x": "crop_m", "y": ["top1", "top3"], "log_x": True, "x_label": "crop side", "x_unit": "m",
                        "y_label": "hit rate", "y_unit": "%", "y_range": [0, 105],
                        "reference": [{"axis": "y", "value": 5.8, "label": "chance (area-weighted) 5.8%"}]}),
        fence("chart", {"title": "Coverage vs mask size", "chart_type": "scatter", "source": "results/backends.csv",
                        "x": "median_area_px", "y": "coverage", "group_by": "backend", "log_x": True,
                        "x_label": "median mask area", "x_unit": "px", "y_label": "coverage", "height": 280}),
        fence("table", {"title": "Backends on estrel-2025 crop (log#6)", "source": "results/backends.csv",
                        "caption": "n = 1 crop, RTX 5060 8 GB. Loaded from `results/backends.csv`."}),
        fence("chart", {"title": "Hit rate by crop size", "chart_type": "heatmap", "matrix": {
            "values": [[87.5, 62.5, 62.5, 12.5], [100.0, 87.5, 75.0, 37.5]], "x": ["160 m", "80 m", "40 m", "20 m"], "y": ["top-1", "top-3"]},
            "height": 220}),
    ])),
    ("user", "Show me the HSA map against the orthophoto, and the segmentation outputs."),
    ("assistant", "\n\n".join([
        "Drag the handle to compare the 2025 orthophoto with the v003 semantic render (log#24 source scene).",
        fence("compare", {"title": "Orthophoto vs semantic map", "before": {"src": "log-asset:gallery/ortho.jpg", "label": "Orthophoto 2025"},
                          "after": {"src": "log-asset:gallery/semantic.png", "label": "v003 semantic render"},
                          "caption": "Crops of `hsa_c2_photo_vs_map.jpg` (0.2 m/px)."}),
        fence("overlay", {"title": "Semantic layer over the orthophoto", "base": "log-asset:gallery/ortho.jpg", "base_label": "Base: 2025 orthophoto",
                          "layers": [{"src": "log-asset:gallery/semantic-alpha.png", "label": "Semantic render", "opacity": 0.55}]}),
        fence("images", {"title": "Segmentation outputs", "columns": 3, "items": [
            {"src": "log-asset:describe-atlas/agentic_amg_segmap_v2.png", "label": "AMG v2", "caption": "Agentic AMG segment map"},
            {"src": "log-asset:describe-atlas/hsa_tool_amg_view.jpg", "label": "Tool view", "caption": "AMG tool view"},
            {"src": "log-asset:describe-atlas/hsa_c1_v001_render.jpg", "label": "v001", "caption": "HSA v001 render"}]}),
    ])),
    ("user", "Sources, related work and the interactive pilot viewer, please."),
    ("assistant", "\n\n".join([
        fence("sources", {"items": [
            {"title": "PointMatch Atlas baseline: 5 matchers", "log": 1, "note": "Subset results and pipeline"},
            {"title": "RoMa: Robust Dense Feature Matching", "url": "https://arxiv.org/abs/2305.15404", "authors": "Edstedt et al.", "year": 2024, "kind": "paper"},
            {"title": "LightGlue: Local Feature Matching at Light Speed", "url": "https://arxiv.org/abs/2306.13643", "authors": "Lindenberger et al.", "year": 2023, "kind": "paper"},
            {"title": "Backend sweep CSV", "path": "results/backends.csv", "kind": "dataset"}]}),
        fence("links", {"title": "Related", "items": [
            {"label": "Matcher baseline", "target": "log#1"}, {"label": "Network-only pilot", "target": "#log/24"},
            {"label": "Aerial project", "target": "project:aerial"}, {"label": "Issue tracker", "target": "#issues"},
            {"label": "LightGlue repo", "target": "https://github.com/cvg/LightGlue"}]}),
        "The evaluation pipeline (fit stage marked as the intervention point):",
        f"```mermaid\n{PIPELINE}\n```",
        fence("artifact", {"path": "reports/pilot-b.html", "title": "Pilot B explorer", "height": 220,
                           "caption": "Sandboxed: scripts run, but the page cannot reach the hub."}),
        fence("callout", {"tone": "success", "title": "Pre-registered criterion met", "text": "Pilot A: ≥6/12 hits required, **10/12** observed (log#24)."}),
        "A malformed block degrades to an error card:",
        "```chart\n{\"chart_type\": \"pie\", \"data\": [{\"a\": 1}], \"colour\": \"red\"}\n```",
    ])),
    ("user", "Explain the trade-offs visually: Pareto front, uncertainty, geometry and matches."),
    ("assistant", "\n\n".join([
        fence("tabs", {"title": "Matchers (log#1)", "tabs": [
            {"label": "Headline", "blocks": [{"type": "metrics", "spec": {"items": [{"label": "Best AUC@5", "value": 0.862, "note": "RoMa", "href": "log#1"}]}}]},
            {"label": "Speed vs accuracy", "blocks": [{"type": "chart", "spec": {
                "chart_type": "scatter", "data": MATCHERS[:4], "x": "sec", "y": "auc5", "point_labels": "model", "log_x": True,
                "pareto": {"x": "lower", "y": "higher"}, "x_label": "median time", "x_unit": "s/pair", "y_label": "HPatches AUC@5"}}]},
            {"label": "Pipeline", "text": "Fit stage marked as the intervention point.\n\n```mermaid\n" + PIPELINE + "\n```"}]}),
        fence("chart", {"title": "Pilot B top-1 with 95% Wilson interval", "data": PILOT_B_CI, "x": "crop_m", "y": "top1",
                        "band_lower": "top1_lo", "band_upper": "top1_hi", "log_x": True, "y_unit": "%", "y_range": [0, 105],
                        "caption": "n = 8 locations per size (log#24); band = Wilson score interval computed from the hit counts."}),
        fence("details", {"summary": "How the interval is computed", "text": "$$\\frac{\\hat p + \\frac{z^2}{2n} \\pm z\\sqrt{\\frac{\\hat p(1-\\hat p)}{n} + \\frac{z^2}{4n^2}}}{1 + \\frac{z^2}{n}}$$",
                          "blocks": [{"type": "table", "spec": {"rows": PILOT_B_CI}}]}),
        fence("figure", {"title": "Pinhole projection", "svg": PINHOLE_SVG, "illustrative": True,
                         "caption": "A point $X$ projects to $x = fX/Z$ on the image plane."}),
        fence("demo", {"title": "Gaussian blur width", "params": [{"id": "sigma", "label": "σ", "min": 0.3, "max": 3, "step": 0.1, "value": 1, "unit": "px"},
                                                                  {"id": "half", "label": "Half-width marker", "control": "toggle", "value": True}],
                       "derived": {"fwhm": "2*sqrt(2*log(2))*sigma"},
                       "tex": "g(x) = \\frac{1}{ {{sigma | 2}} \\sqrt{2\\pi}} e^{-x^2/(2 \\cdot {{sigma^2 | 2}})}",
                       "text": "FWHM = **{{fwhm | 2}} px**",
                       "plot": {"x_range": ["-6", "6"], "y_range": [0, 1.4], "series": [{"y": "exp(-x^2/(2*sigma^2))/(sigma*sqrt(2*pi))", "label": "g(x)"}],
                                "points": [{"x": "half ? fwhm/2 : 99", "y": "exp(-(fwhm/2)^2/(2*sigma^2))/(sigma*sqrt(2*pi))", "label": "half max"}],
                                "x_label": "x (px)"}}),
        fence("correspondences", {"title": "Synthetic matches (test fixture)", "left": {"src": "log-asset:gallery/ortho.jpg", "label": "Orthophoto"},
                                  "right": {"src": "log-asset:gallery/semantic.png", "label": "Semantic render"}, "coords": "pixels",
                                  "matches": CORR_MATCHES, "max_lines": 60,
                                  "keypoints": {"left": [[100, 100], [300, 300]]},
                                  "boxes": {"right": [{"box": [200, 200, 180, 120], "label": "building"}]}}),
    ])),
    ("user", "Show the reconstruction and where the queries landed."),
    ("assistant", "\n\n".join([
        fence("scene3d", {"title": "Synthetic reconstruction (test fixture)", "illustrative": True, "up": "z",
                          "points": [{"label": "Helix", "positions": HELIX, "values": [p[2] for p in HELIX], "size": 4},
                                     {"label": "Ground (PLY)", "src": "recon/ground.ply", "size": 3}],
                          "cameras": [{"position": [2.5, 0, 1.5], "look_at": [0, 0, 1.5], "label": "cam A"},
                                      {"position": [0, 2.5, 1.5], "rotation": [[-1, 0, 0], [0, 0, -1], [0, -1, 0]], "label": "cam B", "colour": "#ff9e8a"}],
                          "lines": [{"label": "Trajectory", "points": [[2.5, 0, 1.5], [1.8, 1.8, 1.5], [0, 2.5, 1.5]]}],
                          "meshes": [{"label": "Plane", "vertices": [[-1, -1, 3], [1, -1, 3], [1, 1, 3], [-1, 1, 3]], "faces": [[0, 1, 2], [0, 2, 3]], "opacity": 0.4}],
                          "labels": [{"position": [0, 0, 3.2], "text": "top"}]}),
        fence("map", {"title": "Query locations (test fixture bounds)", "image": {"src": "log-asset:gallery/ortho.jpg", "bounds": [[32.0700, 34.7700], [32.0760, 34.7790]], "label": "Orthophoto"},
                      "layers": [{"type": "points", "label": "Ground truth", "coords": [[32.0731, 34.7741], [32.0745, 34.7760]], "labels": ["q1", "q2"], "colour": "#6fe39a"},
                                 {"type": "line", "label": "Error q1", "coords": [[32.0731, 34.7741], [32.0736, 34.7752]], "dashed": True, "colour": "#ff7a6b"},
                                 {"type": "polygon", "label": "Search area", "coords": [[32.0720, 34.7720], [32.0750, 34.7720], [32.0750, 34.7770], [32.0720, 34.7770]]}]}),
    ])),
]


def _png(path, width, height, rgb):
    raw = b"".join(b"\x00" + bytes(rgb) * width for _ in range(height))
    chunk = lambda tag, data: struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def prepare_assets(assets):
    """Copy real log assets (and derive compare/overlay crops) when available; otherwise write placeholders."""
    (assets / "gallery").mkdir(parents=True)
    (assets / "describe-atlas").mkdir()
    names = ["agentic_amg_segmap_v2.png", "hsa_tool_amg_view.jpg", "hsa_c1_v001_render.jpg"]
    try:
        from PIL import Image
        source = Image.open(DEV_ASSETS / "describe-atlas/hsa_c2_photo_vs_map.jpg").convert("RGB")
        for name in names:
            shutil.copy(DEV_ASSETS / "describe-atlas" / name, assets / "describe-atlas" / name)
    except (ImportError, OSError):
        for name, colour in zip(names, [(60, 90, 140), (90, 140, 90), (140, 90, 60)]):
            _png(assets / "describe-atlas" / name, 64, 48, colour)
        _png(assets / "gallery/ortho.jpg", 64, 64, (70, 90, 70))
        _png(assets / "gallery/semantic.png", 64, 64, (90, 70, 120))
        _png(assets / "gallery/semantic-alpha.png", 64, 64, (90, 70, 120))
        return
    ortho = source.crop((12, 48, 832, 868))
    semantic = source.crop((844, 48, 1664, 868))
    ortho.save(assets / "gallery/ortho.jpg", quality=90)
    semantic.save(assets / "gallery/semantic.png")
    rgba = semantic.convert("RGBA")
    rgba.putdata([(r, g, b, 0 if r + g + b < 120 else 255) for r, g, b, _ in rgba.getdata()])
    rgba.save(assets / "gallery/semantic-alpha.png")


@unittest.skipIf(sync_playwright is None, "Install Playwright to run browser regressions.")
class RichBrowserTests(unittest.TestCase):
    THREAD = 7
    FILES = {"results/backends.csv": (BACKENDS_CSV, "text/csv; charset=utf-8"),
             "reports/pilot-b.html": (ARTIFACT, "text/html; charset=utf-8"),
             "recon/ground.ply": (PLY_CLOUD, "application/octet-stream")}

    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(
            executable_path=os.environ.get("HUB_TEST_CHROME", "/usr/bin/google-chrome"), args=["--no-sandbox"])

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        prepare_assets(self.root / "log-assets")
        self.log_patch = patch("server.Handler.log_message")
        self.log_patch.start()
        self.server = HubServer(("127.0.0.1", 0), FixtureLauncher(self.root), Workspace(self.root / "workspace.json"))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.context = self.browser.new_context(viewport={"width": 1440, "height": 900})
        self.serve_missing_static()
        self.context.route(re.compile(rf".*/api/agents/threads/{self.THREAD}/file\?.*"), self.thread_file)
        self.page = self.context.new_page()
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.on("console", lambda m: m.type == "error" and self.errors.append(m.text))

    def tearDown(self):
        self.context.close()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.log_patch.stop()
        self.temp.cleanup()
        self.assertEqual(self.errors, [], "Unexpected browser errors")

    def serve_missing_static(self):
        """Serve the rich-component statics from disk only if this server build does not route them yet."""
        for path in ("/rich.js", "/rich.css", "/diagram.js", "/rich-schema.json", "/vendor/plotly/plotly-cartesian.min.js"):
            try:
                urlopen(self.url + path).close()
                continue
            except HTTPError:
                pass
            file = ROOT / "static" / path.lstrip("/")
            kind = {".js": "text/javascript", ".css": "text/css", ".json": "application/json"}[file.suffix]
            self.context.route(self.url + path, self.static_handler(file, kind))

    @staticmethod
    def static_handler(file, kind):
        return lambda route: route.fulfill(body=file.read_bytes(), content_type=kind + "; charset=utf-8")

    def thread_file(self, route):
        """Stand-in for GET /api/agents/threads/<id>/file?path=… (served by the hub in production)."""
        from urllib.parse import parse_qs, urlsplit
        path = parse_qs(urlsplit(route.request.url).query).get("path", [""])[0]
        if path not in self.FILES:
            route.fulfill(status=404, content_type="application/json", body=json.dumps({"error": "Not found."}))
            return
        body, kind = self.FILES[path]
        route.fulfill(body=body, content_type=kind)

    def open_gallery(self, messages, streaming=False):
        self.page.goto(self.url + "/#projects")
        self.page.wait_for_function("typeof hubRich !== 'undefined' && typeof hubMarkdown !== 'undefined'")
        self.page.add_style_tag(content="""
            html[data-rich-gallery], html[data-rich-gallery] body { height: auto; overflow: auto; }
            html[data-rich-gallery] body > :not(#rich-gallery, dialog, #js-plotly-tester, svg) { display: none !important; }
            #rich-gallery { max-width: 860px; margin: 0 auto; padding: 36px 28px 120px; }
            .g-msg { margin: 0 0 30px; font-size: 15px; line-height: 1.6; }
            .g-user { width: fit-content; max-width: 72%; margin-left: auto; padding: 10px 16px; border-radius: 18px;
                      background: var(--subtle); border: 1px solid var(--border); }
            .g-assistant .md p { margin: 0 0 12px; }
        """)
        self.page.evaluate("""([messages, thread, streaming]) => {
            document.documentElement.dataset.view = 'chat';
            document.documentElement.dataset.richGallery = '';
            const root = document.createElement('main');
            root.id = 'rich-gallery';
            for (const [role, text] of messages) {
                const msg = document.createElement('section');
                msg.className = 'g-msg g-' + role;
                if (role === 'user') msg.textContent = text;
                else msg.append(hubMarkdown.render(text, { thread, streaming }));
                root.append(msg);
            }
            document.body.append(root);
        }""", [messages, self.THREAD, streaming])

    def wait_rendered(self):
        self.page.wait_for_function("""() => {
            const hosts = [...document.querySelectorAll('#rich-gallery hub-rich:not([data-type=scene3d])')];  // 3D scenes start when visible
            return hosts.length && hosts.every(h => !h.querySelector('.rich-skeleton'))
                && [...document.querySelectorAll('#rich-gallery hub-rich[data-type=chart]')].every(h => h.querySelector('.main-svg, .rich-error, .rich-notice'));
        }""", timeout=20000)

    def test_gallery_renders_every_component(self):
        self.open_gallery(GALLERY)
        self.wait_rendered()
        gallery = self.page.locator("#rich-gallery")
        kinds = gallery.locator("hub-rich").evaluate_all("nodes => nodes.map(n => n.dataset.type)")
        self.assertEqual(set(kinds), set(SCHEMA["components"]) | {"mermaid"})
        self.assertEqual(gallery.locator("hub-rich[data-type=chart]:has(.main-svg)").count(), 6)
        self.assertEqual(gallery.locator(".rich-error").count(), 1)
        error = gallery.locator(".rich-error").inner_text()
        self.assertIn("chart_type: must be one of", error)
        self.assertIn('unknown field "colour"', error)
        self.assertEqual(gallery.locator(".rich-error details.rich-raw").count(), 1)
        # Inline table: best values highlighted, sorting by a numeric column.
        table = gallery.locator("hub-rich[data-type=table]").first
        self.assertEqual(table.locator("td.rich-best").count(), 5)
        table.get_by_role("button", name=re.compile("^Time")).click()
        self.assertEqual(table.locator("tbody tr").first.locator("td").first.inner_text(), "SIFT")
        # Table from a project file via the thread file endpoint.
        sourced = gallery.locator("hub-rich[data-type=table]").nth(1)
        self.assertEqual(sourced.locator("tbody tr").count(), 5)
        self.assertIn("SAM ViT-H AMG (fp16)", sourced.inner_text())
        # Chart ↔ data toggle (accessible fallback).
        chart = gallery.locator("hub-rich[data-type=chart]").first
        chart.get_by_role("button", name="Data").click()
        self.assertEqual(chart.locator(".rich-chart-data tbody tr").count(), 5)
        chart.get_by_role("button", name="Chart").click()
        self.assertTrue(chart.locator(".rich-plot").is_visible())
        # Images, compare and overlay load the real assets.
        self.page.evaluate("document.querySelectorAll('#rich-gallery img[loading=lazy]').forEach(i => { i.loading = 'eager'; })")
        self.page.wait_for_function("""() => [...document.querySelectorAll('#rich-gallery img')].every(i => i.complete && i.naturalWidth > 0)""")
        self.assertEqual(gallery.locator(".rich-img-missing").count(), 0)
        self.save_shots()
        compare = gallery.locator(".rich-compare")
        compare.locator("input[type=range]").evaluate("n => { n.value = '20'; n.dispatchEvent(new Event('input', {bubbles: true})); }")
        self.assertEqual(compare.evaluate("n => n.style.getPropertyValue('--pos')"), "20%")
        layer = gallery.locator(".rich-overlay-layer")
        gallery.locator(".rich-overlay-row input[type=checkbox]").uncheck()
        self.assertTrue(layer.is_hidden())
        # Diagram reuses the log renderer, with tooltips instead of click-to-expand.
        diagram = gallery.locator("hub-rich[data-type=mermaid]")
        self.assertEqual(diagram.locator(".log-flow-node").count(), 7)
        self.assertEqual(diagram.locator(".log-flow-node.intervene").count(), 1)
        self.assertGreater(diagram.locator(".log-flow-node title").count(), 0)
        # Artifact runs sandboxed: scripts allowed, no same-origin access.
        frame = gallery.locator("iframe.rich-artifact-frame")
        self.assertEqual(frame.get_attribute("sandbox"), "allow-scripts")
        self.page.frame_locator("iframe.rich-artifact-frame").locator("text=7/8 locations hit").wait_for()
        # Internal links stay in the app.
        self.assertEqual(gallery.locator(".rich-chip", has_text="Matcher baseline").get_attribute("href"), "#log/1")
        self.assertIsNone(gallery.locator(".rich-chip", has_text="Matcher baseline").get_attribute("target"))
        self.assertEqual(gallery.locator(".rich-chip", has_text="LightGlue repo").get_attribute("target"), "_blank")
        self.assertEqual(gallery.locator("a.md-logref", has_text="#log/24").get_attribute("href"), "#log/24")
        gallery.locator(".rich-chip", has_text="Aerial project").click()
        self.page.wait_for_function("location.hash === '#projects'")
        self.page.evaluate("delete document.documentElement.dataset.richGallery")
        self.page.locator("[data-project-id='aerial'].rich-flash").wait_for()

    def save_shots(self):
        target = os.environ.get("HUB_RICH_SHOTS")
        if not target:
            return
        Path(target).mkdir(parents=True, exist_ok=True)
        self.page.wait_for_timeout(400)
        sections = self.page.locator("#rich-gallery > section")
        stops = [("metrics", 1, 0), ("chart", 1, 1), ("table", 1, 0), ("chart", 3, 0), ("chart", 3, 1), ("chart", 3, 2),
                 ("compare", 5, 0), ("overlay", 5, 0), ("images", 5, 0), ("sources", 7, 0), ("mermaid", 7, 0), ("artifact", 7, 0)]
        for index, (kind, message, nth) in enumerate(stops, 1):
            host = sections.nth(message).locator(f"hub-rich[data-type={kind}]").nth(nth)
            host.evaluate("n => n.scrollIntoView({block: 'start'})")
            self.page.evaluate("window.scrollBy(0, -40)")
            self.page.wait_for_timeout(250)
            self.page.screenshot(path=f"{target}/gallery-{index:02d}-{kind}.png")
        self.page.locator("#rich-gallery > section").nth(5).locator(".rich-img").first.click()
        self.page.locator("dialog.rich-lightbox[open]").wait_for()
        self.page.wait_for_timeout(300)
        self.page.screenshot(path=f"{target}/gallery-13-lightbox.png")
        self.page.keyboard.press("Escape")

    def test_streaming_placeholders_and_stable_nodes(self):
        self.open_gallery([])
        result = self.page.evaluate("""([thread, closed, open]) => {
            const partial = hubMarkdown.render('Working…\\n\\n' + open, { thread, streaming: true });
            const first = hubMarkdown.render('Done.\\n\\n' + closed + '\\n\\nmore', { thread, streaming: true }).querySelector('hub-rich');
            const second = hubMarkdown.render('Done.\\n\\n' + closed + '\\n\\nmore text', { thread, streaming: true }).querySelector('hub-rich');
            const final = hubMarkdown.render('Done.\\n\\n' + closed, { thread }).querySelector('hub-rich');
            return { pending: !!partial.querySelector('.rich-pending .rich-skeleton'), raw: partial.querySelector('pre') !== null,
                     stable: first === second, reusedAtEnd: second === final };
        }""", [self.THREAD, fence("metrics", {"items": [{"label": "AUC", "value": 0.77}]}), '```metrics\n{"items": [{"label"'])
        self.assertEqual(result, {"pending": True, "raw": False, "stable": True, "reusedAtEnd": True})

    def test_js_validator_matches_python(self):
        self.open_gallery([])
        self.page.wait_for_function("hubRich.schema !== null")
        cases = [
            ("chart", {"data": [{"a": 1, "b": 2}], "x": "a", "colour": "red"}),
            ("chart", {"data": [{"step": 1, "loss": 0.5}], "x": "step", "y": ["loss", "acc"], "bins": 3}),
            ("chart", {"chart_type": "heatmap", "matrix": {"values": [[1, 2]]}, "data": []}),
            ("table", {"columns": ["a", "b"], "rows": [[1, 2], [3], "x"]}),
            ("table", {"rows": [[1, 2]], "sortable": "yes"}),
            ("metrics", {"items": [{"label": "", "value": True, "direction": "sideways"}], "extra": 1}),
            ("images", {"items": [], "columns": 9}),
            ("compare", {"before": {"src": "a.png"}, "after": {}}),
            ("overlay", {"base": "a.png", "layers": [{"src": "m.png", "opacity": 2, "blend": "glow"}]}),
            ("sources", {"items": [{"title": "t", "url": "https://a.b", "log": 3, "kind": "blog"}]}),
            ("links", {"items": [{"label": "x", "target": "javascript:alert(1)"}, {"label": "y", "target": "log#1.5"}]}),
            ("artifact", {"path": "", "height": 50}),
            ("callout", {"tone": "loud", "text": 5}),
            ("callout", ["text"]),
            ("scene3d", {"points": [{"positions": [[1, 2]], "src": "a.ply"}], "cameras": [{"position": [0, 0, 0], "rotation": [[1, 0, 0]], "look_at": [1, 1, 1], "fov": 200}]}),
            ("scene3d", {"title": "empty", "up": "x", "meshes": [{"vertices": [[0, 0, 0]], "faces": [[0, 1, -1]]}]}),
            ("map", {"layers": [{"type": "points", "coords": [[91, 0], [0, -181], [1]]}], "image": {"src": "x.png", "bounds": [[0, 0]]}}),
            ("map", {"title": "x"}),
        ]
        for kind, spec in cases:
            with self.subTest(kind=kind, spec=spec):
                text = json.dumps(spec)
                self.assertEqual(self.page.evaluate("([k, t]) => hubRich.validate(k, t)", [kind, text]),
                                 rich_components.validate_spec(kind, text))
                self.assertNotEqual(rich_components.validate_spec(kind, text), [])
        for kind, component in SCHEMA["components"].items():
            self.assertEqual(self.page.evaluate("([k, s]) => hubRich.validate(k, s)", [kind, component["example"]]), [])

    def test_visual_components_interact(self):
        self.open_gallery(GALLERY[-4:-2])
        self.wait_rendered()
        gallery = self.page.locator("#rich-gallery")
        # Tabs: lazy panels, keyboard navigation, nested chart with a Pareto front over the labelled points.
        tabs = gallery.locator("hub-rich[data-type=tabs]")
        self.assertEqual(tabs.locator("[role=tab]").count(), 3)
        self.assertEqual(tabs.locator("[role=tabpanel]:not([hidden]) .rich-metric").count(), 1)
        self.assertEqual(tabs.locator("hub-rich[data-type=chart]").count(), 0)
        tabs.locator("[role=tab]").first.press("ArrowRight")
        tabs.locator("hub-rich[data-type=chart] .main-svg").first.wait_for()
        self.assertEqual(tabs.locator("[role=tab][aria-selected=true]").inner_text(), "Speed vs accuracy")
        self.assertEqual(tabs.locator(".legendtext").evaluate_all("n => n.map(t => t.textContent)"), ["auc5", "Pareto front"])
        front = self.page.evaluate("""rows => hubRich.paretoFront(rows.map(r => [r.sec, r.auc5, r.model]), {x: 'lower', y: 'higher'}).map(p => p[2])""", MATCHERS)
        self.assertEqual(front, ["SIFT", "SP+LightGlue", "RoMa"])
        tabs.locator("[role=tab]").nth(1).press("End")
        tabs.locator(".log-flow-node.intervene").wait_for()
        # Band chart: two invisible edge traces + the series; legend hides the edges.
        band = gallery.locator("hub-rich[data-type=chart]").last
        self.assertEqual(band.evaluate("n => n.querySelector('.rich-plot').data.map(t => t.fill || 'none')"), ["none", "tonexty", "none"])
        # Details: closed, content built when opened.
        details = gallery.locator("details.rich-details")
        self.assertEqual(details.locator("hub-rich").count(), 0)
        details.locator("summary").click()
        details.locator(".rich-table tbody tr").nth(3).wait_for()
        self.assertGreater(details.locator(".katex").count(), 0)
        # Figure: SVG drawn as an image, its script inert.
        figure = gallery.locator(".rich-figure-img")
        self.page.wait_for_function("document.querySelector('.rich-figure-img').naturalWidth > 0")
        self.assertTrue(figure.get_attribute("src").startswith("data:image/svg+xml"))
        self.assertNotEqual(self.page.title(), "pwned")
        self.assertEqual(gallery.locator("hub-rich[data-type=figure] .rich-badge").inner_text(), "Illustrative")
        # Demo: slider drives formula, text and plot; reset restores.
        demo = gallery.locator("hub-rich[data-type=demo]")
        self.assertIn("2.35", demo.locator(".rich-demo-text").inner_text())
        self.assertEqual(demo.locator(".rich-demo-point").count(), 1)
        demo.locator("input[type=range]").evaluate("n => { n.value = '2'; n.dispatchEvent(new Event('input', {bubbles: true})); }")
        self.page.wait_for_function("document.querySelector('.rich-demo-text').textContent.includes('4.71')")
        self.assertIn("2.00", demo.locator(".rich-demo-tex").inner_text())
        demo.locator("input[type=checkbox]").uncheck()
        self.page.wait_for_function("document.querySelectorAll('.rich-demo-point').length === 0")
        demo.get_by_role("button", name="Reset").click()
        self.page.wait_for_function("document.querySelector('.rich-demo-text').textContent.includes('2.35')")
        self.assertEqual(demo.locator(".rich-demo-point").count(), 1)
        # Correspondences: subsampled lines, counts over every match, toggles.
        corr = gallery.locator("hub-rich[data-type=correspondences]")
        corr.locator("svg.rich-corr").wait_for()
        inliers = sum(1 for m in CORR_MATCHES if m[4])
        self.assertIn(f"Inliers {inliers}", corr.inner_text())
        self.assertIn(f"{len(CORR_MATCHES)} matches", corr.inner_text())
        self.assertEqual(corr.locator(".rich-corr-match").count(), 60)
        corr.get_by_label(re.compile("^Outliers")).uncheck()
        self.assertEqual(corr.locator(".rich-corr-match.outlier").count(), 0)
        self.assertEqual(corr.locator(".rich-corr-box rect").count(), 1)
        corr.get_by_role("button", name="Stacked").click()
        self.assertEqual(corr.locator(".rich-corr-labels.vertical").count(), 1)
        if target := os.environ.get("HUB_RICH_SHOTS"):
            Path(target).mkdir(parents=True, exist_ok=True)
            for kind in ("tabs", "chart", "details", "figure", "demo", "correspondences"):
                host = gallery.locator(f"hub-rich[data-type={kind}]").last
                host.evaluate("n => n.scrollIntoView({block: 'start'})")
                self.page.evaluate("window.scrollBy(0, -40)")
                self.page.wait_for_timeout(250)
                self.page.screenshot(path=f"{target}/visual-{kind}.png")

    def test_scene3d_and_offline_map(self):
        external, errors = [], []
        self.page.on("request", lambda r: external.append(r.url) if not r.url.startswith((self.url, "data:")) else None)
        self.page.on("pageerror", lambda e: errors.append(str(e)))
        self.open_gallery(GALLERY[-2:])
        self.wait_rendered()
        gallery = self.page.locator("#rich-gallery")
        # scene3d: three.js loads lazily, PLY comes through the thread file endpoint, layers toggle, orbit redraws.
        scene = gallery.locator("hub-rich[data-type=scene3d]")
        scene.locator("canvas.rich-scene-canvas").wait_for(timeout=20000)
        self.assertEqual(scene.locator(".rich-badge").inner_text(), "Illustrative")
        self.assertIn("320 points", scene.inner_text())  # 120 inline + 200 from the PLY
        self.assertIn("2 cameras", scene.inner_text())
        labels = scene.locator(".rich-scene-label")
        self.assertEqual(labels.evaluate_all("n => n.map(x => x.textContent)"), ["cam A", "cam B", "top"])
        self.assertTrue(labels.nth(2).is_visible())
        canvas = scene.locator("canvas")
        canvas.scroll_into_view_if_needed()
        box = canvas.bounding_box()
        self.page.mouse.move(box["x"] + 200, box["y"] + 200)
        self.page.mouse.down(); self.page.mouse.move(box["x"] + 320, box["y"] + 240, steps=4); self.page.mouse.up()
        self.page.wait_for_timeout(100)
        before = labels.nth(0).evaluate("n => n.style.transform")
        scene.get_by_role("checkbox", name="Labels", exact=True).uncheck()
        self.page.wait_for_timeout(100)
        self.assertFalse(labels.nth(2).is_visible())
        scene.get_by_role("button", name="Reset view").click()
        self.page.wait_for_timeout(100)
        self.assertNotEqual(labels.nth(0).evaluate("n => n.style.transform"), before)
        # map: offline SVG over a local image, layers, scale bar, zoom keeps the cursor point fixed.
        geo = gallery.locator("hub-rich[data-type=map]")
        geo.locator("svg.rich-map image").wait_for()
        self.assertEqual(geo.locator(".rich-map-layer.points circle").count(), 2)
        self.assertEqual(geo.locator(".rich-map-layer.polygon path").count(), 1)
        self.assertRegex(geo.locator(".rich-map-scale text").text_content(), r"^\d+(\.\d+)? (m|km)$")
        geo.scroll_into_view_if_needed()
        mbox = geo.locator("svg.rich-map").bounding_box()
        cx, cy = mbox["x"] + mbox["width"] / 2, mbox["y"] + mbox["height"] / 2
        self.page.mouse.move(cx, cy)
        here = geo.locator(".rich-map-readout").inner_text()
        self.assertRegex(here, r"^32\.07\d+, 34\.77\d+$")
        width = geo.locator("svg.rich-map image").evaluate("n => +n.getAttribute('width')")
        self.page.mouse.wheel(0, -400)
        self.page.wait_for_function("w => +document.querySelector('svg.rich-map image').getAttribute('width') > w * 1.5", arg=width)
        self.page.mouse.move(cx + 1, cy); self.page.mouse.move(cx, cy)
        self.assertEqual(geo.locator(".rich-map-readout").inner_text()[:7], here[:7])
        geo.get_by_role("checkbox", name="Ground truth").uncheck()
        self.assertEqual(geo.locator(".rich-map-layer.points").count(), 0)
        self.assertEqual(external, [])
        self.assertEqual(errors, [])
        if target := os.environ.get("HUB_RICH_SHOTS"):
            Path(target).mkdir(parents=True, exist_ok=True)
            geo.get_by_role("checkbox", name="Ground truth").check()
            geo.get_by_role("button", name="Reset view").click()
            for kind in ("scene3d", "map"):
                host = gallery.locator(f"hub-rich[data-type={kind}]")
                host.evaluate("n => n.scrollIntoView({block: 'start'})")
                self.page.evaluate("window.scrollBy(0, -40)")
                self.page.wait_for_timeout(300)
                self.page.screenshot(path=f"{target}/visual-{kind}.png")

    def test_scene3d_releases_offscreen_webgl_contexts(self):
        scene = {"points": [{"positions": [[0, 0, 0], [1, 1, 1]]}]}
        self.open_gallery([("assistant", "\n\n".join(fence("scene3d", {**scene, "title": f"Scene {i}", "height": 300}) + "\n\n" + "filler\n\n" * 30 for i in range(9)))])
        hosts = self.page.locator("#rich-gallery hub-rich[data-type=scene3d]")
        for i in range(9):
            hosts.nth(i).scroll_into_view_if_needed()
            hosts.nth(i).locator("canvas, .rich-scene-snapshot").first.wait_for(timeout=20000)
        self.assertLessEqual(self.page.locator("#rich-gallery canvas.rich-scene-canvas").count(), 6)
        self.assertGreaterEqual(self.page.locator("#rich-gallery .rich-scene-snapshot").count(), 3)
        hosts.nth(0).scroll_into_view_if_needed()
        hosts.nth(0).locator("canvas.rich-scene-canvas").wait_for()  # resumes when scrolled back

    def test_full_mermaid_renders_other_diagram_types_as_inert_images(self):
        external = []
        self.page.on("request", lambda r: external.append(r.url) if "tracker.test" in r.url else None)
        self.open_gallery([("assistant", "\n\n".join([
            "```mermaid\nsequenceDiagram\n  Q->>M: features\n  M-->>Q: matches\n```",
            "```mermaid\nclassDiagram\n  class A[\"<img src=http://tracker.test/a.png onerror=window.__pwned=1>\"]\n```",
            "```mermaid\nsequenceDiagram\n  A->>: broken\n```",
            "```mermaid\nflowchart LR\n  a --> b\n```"]))])
        diagrams = self.page.locator("#rich-gallery hub-rich[data-type=mermaid]")
        self.page.wait_for_function("document.querySelectorAll('.rich-mermaid-img').length === 2 && document.querySelectorAll('.rich-mermaid .warn').length === 1")
        self.page.wait_for_function("[...document.querySelectorAll('.rich-mermaid-img')].every(i => i.complete && i.naturalWidth > 0)")
        src = diagrams.nth(0).locator("img").get_attribute("src")
        self.assertTrue(src.startswith("data:image/svg+xml"))
        self.assertGreater(diagrams.nth(0).locator("img").evaluate("i => i.naturalWidth"), 300)
        self.assertIsNone(self.page.evaluate("window.__pwned || null"))
        self.assertEqual(external, [])
        self.assertIn("could not be rendered", diagrams.nth(2).inner_text())
        self.assertTrue(diagrams.nth(2).locator("details.rich-raw").evaluate("d => d.open"))
        self.assertEqual(diagrams.nth(3).locator("svg.log-flow").count(), 1)  # flowcharts keep the built-in renderer
        self.assertEqual(self.page.locator("body > [id^=dhub-mermaid], body > #hub-mermaid-1").count(), 0)

    def test_expression_evaluator_is_safe(self):
        self.open_gallery([])
        result = self.page.evaluate("""() => {
            const run = (s, env = {}) => { try { return hubRich.compileExpr(s).run(env); } catch (e) { return 'error: ' + e.message; } };
            return [run('2 + 3 * 4 ^ 2'), run('-x^2', {x: 3}), run('a > 1 ? max(a, 4) : -1', {a: 2}), run('clamp(9, 0, 5)'), run('pi'),
                    run('constructor'), run('constructor(1)'), run('alert(1)'), run('x.y'), run('1 +'), run('flag * 2', {flag: true})];
        }""")
        self.assertEqual(result[:5], [50, -9, 4, 5, 3.141592653589793])
        self.assertEqual(result[5:10], ['error: unknown name "constructor"', 'error: unknown function "constructor"',
                                        'error: unknown function "alert"', 'error: unexpected "."', "error: unexpected end"])
        self.assertEqual(result[10], 2)

    def test_chat_flowchart_lr_reads_left_to_right(self):
        chain = ("flowchart LR\n  a[Load imagery] --> b[Tile into crops] --> c[Extract features] --> d[Match descriptors]"
                 " --> e[Robust fit] --> f[Score] --> g[Report]")
        self.open_gallery([("assistant", f"Pipeline:\n\n```mermaid\n{PIPELINE}\n```\n\nChain:\n\n```mermaid\n{chain}\n```")])
        self.wait_rendered()
        svgs = self.page.locator("#rich-gallery .rich-diagram svg.log-flow")
        self.assertEqual(svgs.count(), 2)
        for index in range(2):
            geometry = svgs.nth(index).evaluate("""svg => ({frame: svg.parentElement.clientWidth, width: svg.getBoundingClientRect().width,
                nodes: Object.fromEntries([...svg.querySelectorAll('.log-flow-node')].map(n => [n.dataset.node, n.getBoundingClientRect().toJSON()]))})""")
            nodes = geometry["nodes"]
            self.assertLessEqual(geometry["width"], geometry["frame"] + 1)  # folded into rows, no vertical stack, no overflow
            # Edge labels ("HPatches", "HardMatch") sit in the gaps, never under a node box.
            overlaps = svgs.nth(index).evaluate("""svg => {
                const boxes = [...svg.querySelectorAll('.log-flow-node rect, .log-flow-node polygon')].map(n => n.getBoundingClientRect());
                return [...svg.querySelectorAll('.log-flow-label')].filter(l => { const r = l.getBoundingClientRect();
                    return boxes.some(b => r.left < b.right - 1 && r.right > b.left + 1 && r.top < b.bottom - 1 && r.bottom > b.top + 1); })
                    .map(l => l.textContent); }""")
            self.assertEqual(overlaps, [])
            first, second = (nodes["pair"], nodes["matcher"]) if index == 0 else (nodes["a"], nodes["b"])
            self.assertAlmostEqual(first["top"], second["top"], delta=1)
            self.assertGreater(second["left"], first["right"])
            if index == 1:
                tops = sorted({round(n["top"]) for n in nodes.values()})
                self.assertEqual(len(tops), 2)  # two left-to-right rows
                for k, n in zip("abcdef", "bcdefg"):  # reading order: left to right within a row, then the next row
                    same = abs(nodes[k]["top"] - nodes[n]["top"]) < 1
                    self.assertTrue(nodes[k]["right"] < nodes[n]["left"] if same else nodes[k]["bottom"] < nodes[n]["top"], (k, n))
        # Diagrams outside chat (no wrapLR hook) keep the original geometry exactly.
        log = self.page.evaluate("""s => [760, 1300].map(w => [...hubDiagram.mermaid(s, w, {}).querySelectorAll('.log-flow-node')]
            .map(n => n.dataset.node + '@' + n.getAttribute('transform')).join(' '))""", PIPELINE)
        self.assertEqual(log, [
            "pair@translate(127.80000000000001,0) matcher@translate(95.4,65) matches@translate(120.60000000000001,130) "
            "fit@translate(130.8,195) H@translate(0,274) F@translate(198,274) score@translate(106.2,354)",
            "pair@translate(0,39.5) matcher@translate(190,39.5) matches@translate(444.8,39.5) fit@translate(649.2,32.5) "
            "H@translate(833.2,0) F@translate(833.2,64) score@translate(1080.8,39.5)"])
        if target := os.environ.get("HUB_RICH_SHOTS"):
            svgs.first.scroll_into_view_if_needed()
            self.page.screenshot(path=f"{target}/gallery-14-mermaid-lr.png")

    def test_log_tab_still_renders_diagrams(self):
        entry = self.server.log.create({"title": "Matcher baseline", "kind": "result", "actor": "seed",
                                        "diagrams": [{"title": "Evaluation pipeline", "source": PIPELINE}],
                                        "blocks": [{"id": "fit", "name": "Robust fit", "summary": "RANSAC"}]})
        self.page.goto(f"{self.url}/#log/{entry['number']}")
        report = self.page.locator(".log-report")
        report.locator(".log-flow").wait_for()
        self.assertEqual(report.locator(".log-flow-node").count(), 7)
        self.assertEqual(report.locator(".log-flow-node title").count(), 0)
        report.locator('.log-flow-node[data-node="fit"]').click()
        self.page.wait_for_function("document.querySelector('.log-block[data-block=\"fit\"]').open")


if __name__ == "__main__":
    unittest.main()

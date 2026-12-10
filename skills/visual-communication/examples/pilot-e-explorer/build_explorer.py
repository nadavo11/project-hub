"""Pilot E — self-contained interactive explorer of the HSA geolocation test episodes (log#21).

Every value comes from describe-atlas: per_episode.json (top-1 position, error, success), episodes_private.json
(truth centre, query crops), the per-query method outputs in results/<method>/ (candidate-list length or score-map
size, used to explain "truth rank") and the 2025 orthophoto. Run shown: canonical "b3" of log#21 (rev 18). Output: hsa_explorer.html (no network, works in a sandboxed
iframe). Run: ~/.cache/projecthub-visual/venv/bin/python build_explorer.py
"""
import base64
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
TOK = json.loads((HERE.parents[1] / "design-system/tokens.json").read_text())
DA = Path.home() / "describe-atlas/data"
G = DA / "hsa/game"
PRIV = json.loads((G / "episodes_private.json").read_text())
EPIS = {e["episode_id"]: e for e in PRIV["episodes"]}
PER = [r for r in json.loads((G / "results/per_episode.json").read_text()) if r["split"] == "test"]
MPP, SIZE = PRIV["scene"]["m_per_px"], PRIV["scene"]["size_px"]
METHODS = [("b1", "B1", "flat text map"), ("b2_semantic__estrel-2025-hsa-v003", "B2", "class raster (HSA)"),
           ("b0_dino", "B0", "DINOv2 retrieval"), ("b3", "B3", "HSA reader"), ("m1", "M1", "iterative solver")]
ORTHO_W = 1024


def b64(img, q=80):
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=q, optimize=True, progressive=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


ortho = Image.open(DA / "agentic/data/scenes/estrel-2025.jpg")
assert ortho.size == (SIZE, SIZE)
ortho_uri = b64(ortho.resize((ORTHO_W, ORTHO_W), Image.LANCZOS), q=78)

R = {(r["method"], r["episode_id"], r["year"]): r for r in PER}


def n_hyp(method, query_id):
    """Size of the hypothesis set the truth rank is taken over (see describe_atlas/hsa/game/metrics.py)."""
    d = G / "results" / method
    if (d / f"{query_id}.json").exists():
        return len(json.loads((d / f"{query_id}.json").read_text())["candidates"]), "list"
    return int(np.load(d / f"{query_id}.npz")["scores"].size), "grid"


eps = sorted({r["episode_id"] for r in PER})
data = []
for e in eps:
    ep = EPIS[e]
    item = {"id": e, "quadrant": ep["quadrant"], "centre": ep["centre_px"], "queries": {}, "res": {}}
    for year in (2011, 2025):
        q = ep["queries"][str(year)]
        item["queries"][year] = b64(Image.open(G / q["path"]).resize((300, 300), Image.LANCZOS), q=82)
        item["res"][year] = {}
        for m, _, _ in METHODS:
            r = R[(m, e, year)]
            item["res"][year][m] = {"x": r["top1_x_px"], "y": r["top1_y_px"], "err": round(r["err_m"], 1),
                                     "ok": bool(r["success_25m"]), "rank": r["truth_rank"]}
            item["res"][year][m]["n"], item["res"][year][m]["kind"] = n_hyp(m, r["query_id"])
    data.append(item)

pal = TOK["themes"]["paper"]
# same method colours as pilot D (results.png)
mcol = {"b1": "#9aa3b5", "b2_semantic__estrel-2025-hsa-v003": "#6f8fc4", "b0_dino": "#262d3d",
        "b3": pal["intervene"], "m1": pal["memory"]}
cfg = {"methods": [{"key": m, "short": s, "name": n, "color": mcol[m]} for m, s, n in METHODS], "mpp": MPP,
       "size": SIZE, "radius_m": 25, "episodes": data,
       "run": {"b3": "b3", "log": "log#21", "rev": 18, "other_b3": [f"{m} {sum(bool(r['success_25m']) for r in PER if r['method'] == m and r['year'] == 2011)}/16"
                    for m in sorted({r["method"] for r in PER if r["method"].startswith("b3__")})
                    if sum(1 for r in PER if r["method"] == m and r["year"] == 2011) == 16],
       "b3_2011": sum(bool(r["success_25m"]) for r in PER if r["method"] == "b3" and r["year"] == 2011)}}

html = (HERE / "template.html").read_text()
for k, v in pal.items():
    html = html.replace("{{" + k + "}}", v)
html = html.replace("{{ORTHO}}", ortho_uri).replace("{{DATA}}", json.dumps(cfg, separators=(",", ":")))
(HERE / "hsa_explorer.html").write_text(html)
print("wrote hsa_explorer.html", round(len(html) / 1e6, 2), "MB;", len(data), "episodes")

"""Inspect one preselected anchor and actual RoMaV2/DINOv2 outputs; not accuracy."""

import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw


def render(folder, landmark):
    raw = (folder / "cohort.json").read_bytes()
    c = json.loads(raw)
    m, f = [json.loads((folder / name).read_bytes()) for name in ("matching.json", "features.json")]
    if not (m["cohort_sha256"] == f["provenance"]["cohort_sha256"] == hashlib.sha256(raw).hexdigest()):
        raise ValueError("Results refer to a different frozen cohort")
    anchor = next(p for p in c["landmarks"] if p["id"] == landmark)
    if not landmark.startswith("grid-") or not landmark[5:].isdigit():
        raise ValueError("Select a frozen grid landmark")
    sheet = Image.new("RGB", (360 * len(c["images"]), 310), "white")
    draw = ImageDraw.Draw(sheet)
    for i, row in enumerate(c["images"]):
        panel = i * 360
        path = folder / row["url"]
        if path.resolve().parent != (folder / "images").resolve() or hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError("Changed or nonlocal preview")
        with Image.open(path) as image:
            w, h = image.size
            image.thumbnail((354, 246))
            pw, ph = image.size
            sheet.paste(image, (panel, 20))
        draw.text((panel+2, 2), f"{row.get('date') or 'undated'} | {row['source_id']}", fill="black")
        if row["year"] == c["anchor_year"]:
            points = [("Frozen anchor " + landmark, anchor["xy"], "white")]
        else:
            points = []
            for name, records, method, color in (("RoMaV2 forced", m["records"], "roma-v2", "cyan"),
                                                 ("DINOv2 top patch", f["records"], "dinov2", "orange")):
                hits = [r for r in records if (r["landmark"], r["year"], r["method"]) == (landmark, row["year"], method)]
                if len(hits) != 1:
                    raise ValueError(f"Ambiguous or missing {name} record")
                points.append((name, hits[0]["xy"], color))
        for j, (label, xy, color) in enumerate(points):
            legend = label + ": no in-view prediction"
            if xy is not None and 0 <= xy[0] < w and 0 <= xy[1] < h:
                x, y = panel + (xy[0]+.5)*pw/w-.5, 20 + (xy[1]+.5)*ph/h-.5
                radius = 7 if j == 0 else 4
                box = (x-radius, y-radius, x+radius, y+radius)
                draw.ellipse(box, outline="black", width=4)
                draw.ellipse(box, outline=color, width=2)
                legend = f"{label}: ({xy[0]:.1f}, {xy[1]:.1f}) preview px"
            draw.rectangle((panel+3, 272+j*15, panel+11, 280+j*15), fill=color, outline="black")
            draw.text((panel+16, 269+j*15), legend, fill="black")
    dest = folder / f"diagnostic-{landmark}.jpg"
    sheet.save(dest, quality=90)
    return dest


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--landmark", default="grid-06")
    args = cli.parse_args()
    print(render(args.folder, args.landmark))

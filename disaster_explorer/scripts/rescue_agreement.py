"""Join frozen model predictions to the native query mask; displacement is not accuracy."""
import hashlib
import json
import math
from pathlib import Path
import sys

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from browse import catalog


def build(root=ROOT, pilot="pointmatch"):
    sid = "michael-train"
    scene = catalog(root, "rescuenet")[1][sid]
    folder = root / "data/rescuenet" / sid / pilot
    raw = (folder / "cohort.json").read_bytes()
    cohort = json.loads(raw)
    matching, features = (json.loads((folder / n).read_text()) for n in ("matching.json", "features.json"))
    digest = hashlib.sha256(raw).hexdigest()
    if digest != matching["cohort_sha256"] or digest != features["provenance"]["cohort_sha256"]:
        raise ValueError("Mismatched inference results")
    query, before, after = cohort["images"]
    source, = (f for f in scene["frames"] if f["id"] == query["source_id"])
    mask = root / source["mask"].lstrip("/")
    if (query["source_sha256"] != source["sourceMembers"]["image"]["sha256"] or
            hashlib.sha256(mask.read_bytes()).hexdigest() != source["sourceMembers"]["mask"]["sha256"]):
        raise ValueError("Changed native image or damage mask")
    sx, _, tx, _, sy, ty = query["source_center_to_preview_center"]
    gx, _, _, _, gy, _ = cohort["map_grid"]["pixel_corner_to_crs"]
    rows = []
    with Image.open(mask) as im:
        for anchor in cohort["landmarks"]:
            x,y = anchor["xy"]
            px,py = math.floor((x-tx)/sx+.5), math.floor((y-ty)/sy+.5)
            cls = im.getpixel((px,py))
            row = dict(anchor=anchor["id"], nativePixel=[px,py], classId=cls, label=scene["classes"][cls])
            for method, doc in (("roma-v2",matching),("dinov2",features)):
                ends = []
                for image in (before,after):
                    entry, = (r for r in doc["records"] if (r["method"],r["landmark"],r["year"]) ==
                              (method,anchor["id"],image["year"]))
                    xy = entry.get("xy")
                    ends.append(xy if xy and 0 <= xy[0] < image["width"] and 0 <= xy[1] < image["height"] else None)
                a,b = ends
                row[method] = dict(mapEndpoints=ends, displacementM=round(math.hypot((a[0]-b[0])*gx,(a[1]-b[1])*gy),2)
                                   if a is not None and b is not None else None)
            rows.append(row)
    output = dict(sourceFrame=source["id"],cohortSha256=digest,mask=source["mask"],rows=rows,
                  interpretation="Distance on the common map grid between each method's pre/post predictions for a fixed drone pixel. Agreement is not accuracy. Null means missing or out of view; no independent endpoints or class-level reliability estimate.")
    (folder / "agreement.json").write_text(json.dumps(output,indent=2,allow_nan=False)+"\n")


if __name__ == "__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot",choices=("pointmatch","pointmatch-10780"),default="pointmatch")
    build(pilot=parser.parse_args().pilot)

"""Freeze or verify proposed CRASAR event-level overlays; never modify the dataset."""
import argparse
import csv
import hashlib
import itertools
import json
from collections import Counter, defaultdict
from datetime import date, datetime

import numpy as np
from scipy.spatial import cKDTree

from crasar_split_audit import HF, INV, REV, ROOT, bounds, check_tree, intersects, load_tags, ring, sites, verified

PARTS = ("train", "val", "test")
PROTOCOLS = {"event": ("new-event", "Hurricane Ida", (32, 8, 12)),
             "multisensor": ("multisensor", "Hurricane Harvey", (33, 7, 12))}


def heldout_pairs(scenes, footprints, tags):
    pairs = []
    for s in ("val", "test"):
        for scene in scenes[s].values():
            products = [p for p in scene["products"] if p["platform"] != "UAS_DSM"]
            for ref, query in itertools.permutations(products, 2):
                if query["phase"] != "POST" or ref["platform"] == "UAS":
                    continue
                if query["platform"] != "UAS" and ref["phase"] != "PRE":
                    continue
                a, b = ref["path"], query["path"]
                gap = (date.fromisoformat(query["date"])-date.fromisoformat(ref["date"])).days
                overlap = (intersects(bounds(tags[a])[2], bounds(tags[b])[2])
                           if tags[a] and tags[b] else None)
                shared = footprints[a].keys() & footprints[b].keys()
                transitions = Counter(f"{footprints[a][k]} → {footprints[b][k]}" for k in shared)
                primary = (ref["platform"]=="SATELLITE" and ref["phase"]=="PRE" and
                           query["platform"]=="UAS" and gap>0 and bool(shared))
                pairs.append({"split": s, "survey": scene["unit"], "event": scene["event"],
                              "reference": a, "query": b, "reference_platform": ref["platform"],
                              "query_platform": query["platform"], "reference_date": ref["date"],
                              "query_date": query["date"], "reference_phase": ref["phase"],
                              "query_phase": query["phase"], "query_minus_reference_days": gap,
                              "shared_exact_rings": len(shared), "primary_outdated_reference": primary,
                              "shared_ring_label_transitions": dict(sorted(transitions.items())),
                              "wgs84_envelopes_intersect": overlap})
    return pairs


def temporal_summary(pairs):
    lines = ["", "Outdated-reference audit (CSV capture dates at day precision; PRE/POST relative to disaster):",
             "Each pair is two delivered clips under one parent survey, not two independent events.",
             "Counts below show pairs / pairs with ≥1 identical annotated WGS84 footprint; lag = query minus reference."]
    for split in ("val", "test"):
        groups = defaultdict(list)
        for p in pairs:
            if p["split"] == split:
                groups[p["reference_phase"],p["reference_platform"],p["query_platform"]].append(p)
        for (phase, ref, query), group in sorted(groups.items()):
            lag = [p["query_minus_reference_days"] for p in group]
            dates = sorted(set(p["reference_date"] for p in group))
            lines.append(f"  {split} {phase} {ref} → POST {query}: {len(group)} / "
                         f"{sum(p['shared_exact_rings']>0 for p in group)}; "
                         f"surveys={len(set(p['survey'] for p in group))}; lag {min(lag)}..{max(lag)} d; "
                         f"reference dates {', '.join(dates)}.")
        for p in pairs:
            if p["split"]==split and p["reference_phase"]=="PRE" and p["query_platform"]=="UAS":
                lines.append(f"    {p['reference'].rsplit('/',1)[1]} → {p['survey']} UAS {p['query_date']}: "
                             f"{p['query_minus_reference_days']} d; {p['shared_exact_rings']} exact rings.")
                if split == "val":
                    lines.append("      Paired BDA labels: "+", ".join(
                        f"{k}: {v}" for k,v in p["shared_ring_label_transitions"].items()))
    return lines


def build(verify_tree, protocol):
    label, hurricane, expected = PROTOCOLS[protocol]
    multisensor = protocol == "multisensor"
    valid_events = (hurricane, "Kilauea Eruption")
    stem = f"crasar-{protocol}-v1"
    files = {e["path"]: e for e in json.loads(INV.read_text())}
    if verify_tree:
        check_tree(files)
    csv_rows = csv.DictReader(verified(files["statistics.csv"]).decode().splitlines())
    rows = {r["Orthomosaic"]: r for r in csv_rows}
    imagery = [files[p] for p in sorted(files) if "/imagery/" in p]
    tags = load_tags(imagery)
    sets = {s: defaultdict(set) for s in PARTS}
    geo = {s: [] for s in PARTS}
    counts = {s: Counter() for s in PARTS}
    labels = {s: Counter() for s in PARTS}
    scenes = {s: {} for s in PARTS}
    assigned = {s: set() for s in PARTS}
    footprints = defaultdict(dict)
    for e in imagery:
        p = e["path"]
        native, _, sensor, name = p.split("/")
        parent, _, suffix = name.partition(".geo.tif")
        base = parent+".geo.tif"
        assert f"{native}/imagery/UAS/{base}" in files
        event = rows[base]["Event"]
        s = "test" if native == "test" else "val" if event in valid_events else "train"
        survey = scenes[s].setdefault(parent, {"unit": parent, "parent": event, "event": event,
                                               "split": s, "native_split": native, "products": []})
        assert survey["native_split"] == native
        counts[s][sensor] += 1
        d = sets[s]
        d["events"].add(event)
        d["survey parents"].add(parent)
        if suffix:
            token = suffix[1:].split("-visual")[0].split(".tif")[0].removesuffix(".geo")
            d["Maxar catalog IDs" if sensor=="SATELLITE" else "NOAA product IDs"].add(token)
        else:
            token = None
        product = {"path": p, "platform": sensor, "parent": parent, "source_product_id": token}
        survey["products"].append(product)
        assigned[s].add(p)
        if tags[p]:
            geo[s].append(bounds(tags[p]))
        if sensor == "UAS_DSM":
            continue
        if multisensor:
            product.update(date=datetime.strptime(rows[name]["Date (mm/dd/yyy)"], "%m/%d/%Y").date().isoformat(),
                           phase=rows[name]["Pre/Post Event"])
        d["imagery LFS digests"].add(e["lfs"]["oid"])
        ap = f"{native}/annotations/{sensor}/"
        kinds = ["building_damage_assessment", "building_alignment_adjustments"]
        if sensor == "UAS":
            kinds += ["road_damage_assessment", "road_alignment_adjustments"]
        product["annotations"] = [ap+k+"/"+name+".json" for k in kinds]
        assigned[s].update(product["annotations"])
        for item in json.loads(verified(files[product["annotations"][0]])):
            key = ring(item["EPSG:4326"])
            d["exact rings"].add(key)
            if multisensor and s != "train":
                assert key not in footprints[p] or footprints[p][key] == item["label"]
                footprints[p][key] = item["label"]
            d["building IDs"].add(item["building_id"])
            d["view IDs"].add(item["view_id"])
            labels[s][item["label"]] += 1

    scoped = {p for p in files if p.split("/")[0] in {"train", "valid", "test"}}
    assert set.union(*assigned.values()) == scoped
    assert sum(map(len, assigned.values())) == len(scoped)
    assert assigned["test"] == {p for p in scoped if p.startswith("test/")}
    assert tuple(len(scenes[s]) for s in PARTS) == expected
    assert sets["val"]["events"] == set(valid_events)
    for a, b in itertools.combinations(PARTS, 2):
        assert not (sets[a]["events"] & sets[b]["events"])
    membership = {
        "protocol": f"CRASAR {label}-v1", "status": "proposed research overlay; not an official split",
        "dataset": "CRASAR/CRASAR-U-DROIDs", "revision": REV, "source": f"{HF}/tree/{REV}",
        "rule": f"Keep native test; validate on every {hurricane} and Kilauea Eruption survey; train on the rest.",
        "event_source": "statistics.csv, parent UAS row. The parent event takes precedence over individual clip rows.",
        "unit": "UAS survey basename (without .geo.tif), parented by event; each enclosed product and its annotations inherit the survey assignment.",
        "inventory_sha256": hashlib.sha256(INV.read_bytes()).hexdigest(),
        "statistics_git_blob": files["statistics.csv"]["oid"],
        "splits": {s: [scenes[s][k] for k in sorted(scenes[s])] for s in PARTS},
    }
    if multisensor:
        membership["heldout_pairs"] = heldout_pairs(scenes, footprints, tags)
    serialized = json.dumps(membership, indent=2, ensure_ascii=False)+"\n"
    lines = [
        f"CRASAR {label}-v1 | "+("Primary proposed multisensor new-disaster validation (frozen overlay)"
                                  if multisensor else "Sensitivity only: new-disaster validation (frozen overlay)"),
        "Not the native benchmark. Native folders, explorer assignments and all test assets remain unchanged.",
        f"Revision {REV}; exact membership: {stem}.json",
        "Membership SHA-256: "+hashlib.sha256(serialized.encode()).hexdigest(),
        f"Deterministic event rule (no seed): {hurricane} and Kilauea Eruption → val; preserve native",
        "test; all remaining native train/valid surveys → train. Derived assets follow the parent UAS",
        "survey’s CSV event, not a possibly inconsistent clip event. No geographic optimization.",
        f"All {len(scoped)} split-scoped imagery/DSM/annotation files assigned exactly once; all "
        f"{len(assigned['test'])} native test paths unchanged.", "",
        "Set    surveys  crewed  satellite  imagery  DSM  BDA views   events"]
    for s in PARTS:
        c = counts[s]
        lines.append(f"{s:5} {c['UAS']:7} {c['CREWED']:7} {c['SATELLITE']:10} "
                     f"{sum(c.values())-c['UAS_DSM']:8} {c['UAS_DSM']:4} {sum(labels[s].values()):10}   "
                     +", ".join(sorted(sets[s]["events"])))
        lines.append("      BDA views by label: "+", ".join(f"{k}: {v}" for k,v in sorted(labels[s].items())))
    lines += ["", "Pairwise intersections — distinct keys; exact rings use published WGS84 coordinates,",
              "ignoring starting vertex, closure and winding but retaining vertex order and precision."]
    for a,b in itertools.combinations(PARTS, 2):
        lines.append(f"  {a} × {b}: "+", ".join(f"{k}={len(sets[a][k]&sets[b][k])}"
                    for k in ("events", "survey parents", "Maxar catalog IDs", "NOAA product IDs",
                              "imagery LFS digests", "exact rings", "building IDs", "view IDs")))
        extents = list(itertools.product(geo[a], geo[b]))
        envelopes = sum(intersects(aa[2], bb[2]) for aa,bb in extents)
        rectangles = sum(aa[0]==bb[0] and intersects(aa[1], bb[1]) for aa,bb in extents)
        _, xa = sites(sets[a]["exact rings"])
        _, xb = sites(sets[b]["exact rings"])
        nearest = 2*6371.0088*np.arcsin(cKDTree(xa).query(xb)[0].min()/2)
        lines.append(f"    Geotags incl. DSM: {envelopes}/{len(extents)} WGS84 envelope intersections; "
                     f"{rectangles} positive-area same-CRS grid intersections;"
                     f" nearest labeled-ring representative points {nearest:.3f} km.")
    lines += ["Geotag coverage: "+", ".join(f"{s} {len(geo[s])}/{sum(counts[s].values())}" for s in PARTS)+".",
              *["  Unverified raster extent: "+p for p,t in tags.items() if t is None],
              "Zero measured intersections do not certify unseen/nodata-free ground, raw frames, or new hardware.",
              "Distance uses mean ring vertices on a sphere, not minimum distance between polygon edges."]
    if multisensor:
        lines += temporal_summary(membership["heldout_pairs"])
        lines += ["", "Use strictly earlier PRE satellite → POST UAS with overlapping ground as the primary",
                  "outdated-reference stratum. All four Harvey surveys have cross-platform captures, but",
                  "only Sienna Village supplies a PRE satellite reference. None of its 16 shared building",
                  "rings has a damaged post-event label. This validates pairing, not localization under",
                  "confirmed structural change. Unchanged BDA labels do not imply unchanged image content.",
                  "Kilauea is UAS-only; all held-out",
                  "crewed references are POST. Same-day ordering is unknown; negative lags mean future",
                  "references and must be excluded from prospective evaluations. Earlier POST references",
                  "test latency after the event, not pre/post disaster change. Native test offers PRE satellite",
                  "references at Michael and Idalia only (Mayfield and Mussett Bayou are UAS-only).",
                  "Exact rings show common annotated ground, not identical visible pixels or localization",
                  "ground truth. No raw camera trajectories. Sensor change, reference age and severity are",
                  "confounded. Report per-event results and coverage; one validation PRE reference cannot",
                  "support tuning across reference ages, or claims of generalization across disaster types.",
                  "Keep Ida + Kilauea (crasar-event-v1) as a UAS-focused sensitivity analysis only;"]
    else:
        lines += ["Only two validation disasters; val has NO satellite imagery. Use only as a sensitivity",
                  "analysis, not satellite validation. See crasar-multisensor-v1.txt for the primary alternative;"]
    flag = " --protocol multisensor" if multisensor else ""
    lines += [
              "retain native split for comparable benchmark scores. No records moved and no model trained.",
              "", f"Reproduce from disaster_explorer/: .venv/bin/python adapters/crasar_event_v1.py{flag} --verify-tree --check",
              "Omit --check to regenerate the two static artifacts. See crasar.txt for native findings and methodology."]
    return serialized, "\n".join(lines)+"\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--protocol", choices=PROTOCOLS, default="event")
    parser.add_argument("--verify-tree", action="store_true")
    parser.add_argument("--check", action="store_true", help="compare both artifacts without replacing them")
    args = parser.parse_args()
    for suffix, content in zip((".json", ".txt"), build(args.verify_tree, args.protocol), strict=True):
        path = ROOT / "static/splits" / f"crasar-{args.protocol}-v1{suffix}"
        if args.check:
            if path.read_text() != content:
                raise SystemExit(f"Audit mismatch: {path}")
        else:
            path.write_text(content)

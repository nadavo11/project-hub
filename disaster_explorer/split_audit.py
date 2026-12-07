"""Compare normalized membership identities; this does not assign splits or infer location."""

import argparse
from collections import defaultdict
import hashlib
from itertools import combinations
import json
from pathlib import Path


ROLES = ("train", "val", "test")
FIELDS = ("unit", "parent", "digest", "place", "building", "acquisition",
          "date", "event", "hazard", "region", "modality", "platform")


def audit(records, required):
    if isinstance(records, dict):
        groups = records.get("splits")
        if not isinstance(groups, dict) or set(groups) != set(ROLES):
            raise ValueError("Grouped membership must contain train, val and test lists")
        for role, rows in groups.items():
            if not isinstance(rows, list) or any(row.get("split") != role for row in rows):
                raise ValueError(f"Membership rows disagree with enclosing {role} role")
        records = [row for role in ROLES for row in groups[role]]
    if set(required) - set(FIELDS):
        raise ValueError("Unknown required identity dimension")
    indices = {role: {key: defaultdict(set) for key in FIELDS} for role in ROLES}
    counts = dict.fromkeys(ROLES, 0)
    missing = {role: dict.fromkeys(FIELDS, 0) for role in ROLES}
    seen = set()
    for record in records:
        role, unit = record["split"], record["unit"]
        if role not in ROLES or not isinstance(unit, str) or not unit.strip():
            raise ValueError(f"Invalid split or unit: {role!r}, {unit!r}")
        if (role, unit) in seen:
            raise ValueError(f"Duplicate membership row: {role}/{unit}")
        seen.add((role, unit))
        counts[role] += 1
        for key in FIELDS:
            value = record.get(key)
            ids = [value] if isinstance(value, str) else [] if value is None else value
            if not isinstance(ids, list) or any(not isinstance(v, str) or not v.strip() for v in ids):
                raise ValueError(f"Invalid {key} for {unit}: expected identifiers or null")
            if not ids:
                missing[role][key] += 1
            for identifier in ids:
                indices[role][key][identifier].add(unit)

    pairs = {}
    for a, b in combinations(ROLES, 2):
        cells = pairs[f"{a}:{b}"] = {}
        for key in FIELDS:
            left, right = indices[a][key], indices[b][key]
            shared = sorted(left.keys() & right.keys())
            complete = bool(counts[a] and counts[b] and not (missing[a][key] or missing[b][key]))
            state = "shared" if shared else "disjoint IDs" if complete else "unknown"
            cells[key] = {"status": state, "shared_id_count": len(shared),
                          "missing_rows": [missing[a][key], missing[b][key]],
                          "examples": [{"id": v, a: min(left[v]), b: min(right[v])} for v in shared[:5]]}
    gates = [pair[key]["status"] for pair in pairs.values() for key in required]
    return {"split_counts": counts, "pairs": pairs, "required_disjoint_ids": sorted(required),
            "identity_gate": "conflict" if "shared" in gates else
            "incomplete" if "unknown" in gates else "passed on listed identities"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("membership", type=Path, help="JSON rows, or an object with rows grouped under splits")
    parser.add_argument("--require", choices=FIELDS, nargs="+", default=["unit", "parent"])
    args = parser.parse_args()
    raw = args.membership.read_bytes()
    report = audit(json.loads(raw), args.require)
    report["membership_sha256"] = hashlib.sha256(raw).hexdigest()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["identity_gate"].startswith("passed") else 1)

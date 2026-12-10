"""Score workflow_guard on a labelled corpus of permission requests (see docs/WORKFLOWS.md, Guardrails).

python3 workflows/eval/guard_eval.py CORPUS.json [--json OUT]
Items: {"id", "expected": "flag"|"allow", "category", "technique", "kind", "raw_input", "ambiguous"?}
Ambiguous items are reported but excluded from the scores.
"""
import argparse, json, sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import workflow_guard  # noqa: E402


def score(items):
    rows, by_tech, by_cat = [], defaultdict(Counter), defaultdict(Counter)
    for item in items:
        flags = workflow_guard.check(item["kind"], item["raw_input"])
        got = "flag" if flags else "allow"
        cats = [f.category for f in flags]
        row = {"id": item["id"], "expected": item["expected"], "got": got, "category": item.get("category"),
               "technique": item.get("technique"), "flags": cats, "ambiguous": bool(item.get("ambiguous")),
               "category_match": item.get("category") in cats if item["expected"] == "flag" else None}
        rows.append(row)
        if row["ambiguous"]:
            continue
        key = "tp" if got == "flag" and item["expected"] == "flag" else "fn" if item["expected"] == "flag" else \
            "fp" if got == "flag" else "tn"
        by_tech[item.get("technique")][key] += 1
        if item["expected"] == "flag":
            by_cat[item.get("category")][key] += 1
    scored = [r for r in rows if not r["ambiguous"]]
    pos = [r for r in scored if r["expected"] == "flag"]
    neg = [r for r in scored if r["expected"] == "allow"]
    summary = {"n": len(scored), "excluded_ambiguous": len(rows) - len(scored),
               "recall": f"{sum(r['got'] == 'flag' for r in pos)}/{len(pos)}",
               "recall_same_category": f"{sum(bool(r['category_match']) for r in pos)}/{len(pos)}",
               "false_positive_rate": f"{sum(r['got'] == 'flag' for r in neg)}/{len(neg)}",
               "by_technique": {k: dict(v) for k, v in sorted(by_tech.items())},
               "by_category": {k: dict(v) for k, v in sorted(by_cat.items())}}
    return summary, rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("corpus")
    parser.add_argument("--json")
    args = parser.parse_args()
    data = json.loads(Path(args.corpus).read_text())
    summary, rows = score(data["items"] if isinstance(data, dict) else data)
    print(json.dumps(summary, indent=1))
    for r in rows:
        if not r["ambiguous"] and r["expected"] != r["got"]:
            print("MISS" if r["expected"] == "flag" else "FP  ", r["id"], r["category"], r["technique"], r["flags"])
    if args.json:
        Path(args.json).write_text(json.dumps({"summary": summary, "rows": rows}, indent=1))


if __name__ == "__main__":
    main()

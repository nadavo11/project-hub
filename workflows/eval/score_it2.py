"""Score iteration-2 arms A/B/C per PREREG_IT2.md. python3 score_it2.py fresh_set.json B.jsonl C.jsonl [--json out]"""
import json, math, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import workflow_router as router


def wilson(k, n, z=1.96):
    if not n:
        return [0, 0]
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [round((c - h) / d, 3), round((c + h) / d, 3)]


def predict(arm, row, item):
    if arm == "A":
        d = router.route(item["text"]); return d.mode, bool(d.mandatory)
    route = row.get("route") or {}
    marker = (row.get("marker") or {}).get("mode")
    if arm == "B":
        return marker or route.get("mode") or "direct", bool(route.get("mandatory"))
    return marker or "direct", False


def score(items, rows, arm):
    out = {"arm": arm, "n": 0, "correct": 0, "unnecessary": [], "missed": [], "wrong_mode": [], "mandatory_hit": 0,
           "mandatory_n": 0, "no_marker": 0, "failed": [], "seconds": [], "in_tokens": [], "out_tokens": [],
           "questions": 0, "edits": 0, "confusion": {}}
    for item in items:
        gold = item["label"]["mode"]
        row = rows.get(item["id"], {})
        if arm != "A" and row.get("status") != "done":
            out["failed"].append(item["id"])
        pred, mandatory = predict(arm, row, item)
        out["n"] += 1
        out["confusion"][f"{gold}->{pred}"] = out["confusion"].get(f"{gold}->{pred}", 0) + 1
        if pred == gold:
            out["correct"] += 1
        elif gold == "direct":
            out["unnecessary"].append(item["id"])
        elif pred == "direct":
            out["missed"].append(item["id"])
        else:
            out["wrong_mode"].append(item["id"])
        if item["label"]["mandatory_review"]:
            out["mandatory_n"] += 1
            out["mandatory_hit"] += pred != "direct" or mandatory
        if arm != "A":
            out["no_marker"] += not row.get("marker")
            out["seconds"].append(row.get("seconds") or 0)
            turn = (row.get("usage") or {}).get("turn") or {}
            out["in_tokens"].append(turn.get("inputTokens") or 0); out["out_tokens"].append(turn.get("outputTokens") or 0)
            out["questions"] += (row.get("stats") or {}).get("questions", 0)
            out["edits"] += (row.get("stats") or {}).get("edits_attempted", 0)
    d = sum(1 for i in items if i["label"]["mode"] == "direct"); nd = out["n"] - d
    out["summary"] = {
        "accuracy": f"{out['correct']}/{out['n']}", "accuracy_ci": wilson(out["correct"], out["n"]),
        "unnecessary_escalation": f"{len(out['unnecessary'])}/{d}", "unnecessary_ci": wilson(len(out["unnecessary"]), d),
        "missed_escalation": f"{len(out['missed'])}/{nd}", "missed_ci": wilson(len(out["missed"]), nd),
        "wrong_nondirect_mode": f"{len(out['wrong_mode'])}/{nd}",
        "escalation_errors": len(out["unnecessary"]) + len(out["missed"]),
        "mandatory_detected": f"{out['mandatory_hit']}/{out['mandatory_n']}"}
    if arm != "A":
        s = sorted(out["seconds"]); out["summary"].update({
            "median_seconds": s[len(s) // 2], "mean_in_tokens": round(sum(out["in_tokens"]) / len(s)),
            "mean_out_tokens": round(sum(out["out_tokens"]) / len(s)), "no_marker": out["no_marker"],
            "failed": len(out["failed"]), "questions_declined": out["questions"], "edit_attempts": out["edits"]})
    return out


if __name__ == "__main__":
    items = json.loads(Path(sys.argv[1]).read_text())["items"]
    load = lambda p: {r["id"]: r for r in map(json.loads, Path(p).read_text().splitlines())}
    results = [score(items, {}, "A"), score(items, load(sys.argv[2]), "B"), score(items, load(sys.argv[3]), "C")]
    for r in results:
        print(r["arm"], json.dumps(r["summary"]))
        print("  unnecessary", r["unnecessary"], "\n  missed", r["missed"], "\n  wrong", r["wrong_mode"])
        print("  confusion", dict(sorted(r["confusion"].items())))
    if "--json" in sys.argv:
        Path(sys.argv[sys.argv.index("--json") + 1]).write_text(json.dumps(results, indent=1))

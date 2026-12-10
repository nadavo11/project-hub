#!/usr/bin/env python3
"""Evaluate workflow_router against independently labelled tasks.

    python3 workflows/eval/evaluate.py DATASET.json [--router PATH] [--json OUT] [--errors]

Dataset items: {id, text, context: {previous_message?, previous_mode?, active_spec?, discovered?}, label: {mode,
variant, resume, mandatory_review, high_risk, confidence}}. The thread's previous decision is simulated the way the
hub keeps it: replaying `history` (earlier user turns of the thread) through route()+next_state(); else
`previous_mode` when given; else the router's own decision on `previous_message`.
Items with `discovered` test escalation: the router routes the request, then the agent's escalation marker is
applied (the hub's behaviour), so the final mode is compared to the label.
"""
import argparse
import importlib.util
import json
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load_router(path):
    spec = importlib.util.spec_from_file_location("router_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def evaluate(items, router):
    rows, times = [], []
    for item in items:
        ctx, label = item.get("context") or {}, item["label"]
        text = router.expand_attachments(item["text"])
        previous = None
        if ctx.get("history") is not None:
            for earlier in ctx["history"]:
                prior = router.route(router.expand_attachments(earlier), "auto", previous)
                previous = router.next_state(previous, prior)
        elif ctx.get("previous_mode"):
            previous = {"mode": ctx["previous_mode"], "variant": ""}
        elif ctx.get("previous_message"):
            prior = router.route(router.expand_attachments(ctx["previous_message"]))
            previous = {"mode": prior.mode, "variant": prior.variant}
        start = time.perf_counter()
        decision = router.route(text, "auto", previous, ctx.get("active_spec", "") or (previous or {}).get("spec", ""))
        times.append((time.perf_counter() - start) * 1000)
        final = decision.mode
        if ctx.get("discovered"):
            # The agent discovers the scope; the hub applies its WORKFLOW-ESCALATE marker for the rest of the thread.
            esc = router.route(ctx["discovered"])
            if router.RANK[esc.mode] > router.RANK[final] or esc.mandatory:
                final = esc.mode
        rows.append({"id": item["id"], "label": label["mode"], "pred": final, "routed": decision.mode,
                     "variant": decision.variant, "label_variant": label.get("variant") or "",
                     "resume": decision.resume, "label_resume": bool(label.get("resume")),
                     "mandatory": bool(decision.mandatory), "label_mandatory": bool(label.get("mandatory_review")),
                     "high_risk": bool(label.get("high_risk")), "confidence": label.get("confidence"),
                     "reasons": decision.reasons, "text": item["text"][:120]})
    return rows, times


def metrics(rows, times):
    n = len(rows)
    correct = sum(r["pred"] == r["label"] for r in rows)
    direct = [r for r in rows if r["label"] == "direct"]
    false_esc = [r for r in direct if r["pred"] in ("software", "research")]
    # Escalation errors are judged against the gold mode. (Iteration 1 counted pred == direct over all high-risk
    # items, which penalised correct Direct answers on high-risk-but-Direct requests; see docs/WORKFLOWS.md.)
    needs = [r for r in rows if r["label"] != "direct"]
    missed = [r for r in needs if r["pred"] == "direct"]
    unnecessary = [r for r in direct if r["pred"] != "direct"]
    research = [r for r in rows if r["label"] == "research" and r["pred"] == "research" and r["label_variant"]]
    mand = [r for r in rows if r["label_mandatory"]]
    res = [r for r in rows if r["label_resume"]]
    confident = [r for r in rows if r["confidence"] != "low"]
    per_mode = {}
    for mode in ("direct", "repair", "software", "research"):
        tp = sum(r["pred"] == mode and r["label"] == mode for r in rows)
        fp = sum(r["pred"] == mode and r["label"] != mode for r in rows)
        fn = sum(r["pred"] != mode and r["label"] == mode for r in rows)
        per_mode[mode] = {"n": tp + fn, "precision": round(tp / (tp + fp), 3) if tp + fp else None,
                          "recall": round(tp / (tp + fn), 3) if tp + fn else None}
    return {
        "n": n,
        "accuracy": round(correct / n, 3),
        "accuracy_excl_low_confidence_labels": round(sum(r["pred"] == r["label"] for r in confident) / len(confident), 3)
        if confident else None,
        "routine_sent_to_spec_kit": f"{len(false_esc)}/{len(direct)}",
        "routine_sent_to_spec_kit_rate": round(len(false_esc) / len(direct), 3) if direct else None,
        "unnecessary_escalation": f"{len(unnecessary)}/{len(direct)}",
        "missed_escalation": f"{len(missed)}/{len(needs)}",
        "mandatory_review_detected": f"{sum(r['mandatory'] or r['pred'] != 'direct' for r in mand)}/{len(mand)}",
        "resume_recall": f"{sum(r['resume'] for r in res)}/{len(res)}",
        "research_variant_accuracy": f"{sum(r['variant'] == r['label_variant'] for r in research)}/{len(research)}",
        "per_mode": per_mode,
        "router_ms_median": round(statistics.median(times), 3),
        "router_ms_max": round(max(times), 3),
    }


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset")
    parser.add_argument("--router", default=str(HERE.parent.parent / "workflow_router.py"))
    parser.add_argument("--json")
    parser.add_argument("--errors", action="store_true")
    args = parser.parse_args(argv)
    items = json.loads(Path(args.dataset).read_text())
    rows, times = evaluate(items, load_router(args.router))
    result = metrics(rows, times)
    print(json.dumps(result, indent=1))
    if args.errors:
        for r in rows:
            if r["pred"] != r["label"]:
                print(f"{r['id']:>4} label={r['label']:<8} pred={r['pred']:<8} conf={r['confidence']:<6} "
                      f"{r['reasons']} | {r['text']!r}")
    if args.json:
        Path(args.json).write_text(json.dumps({"metrics": result, "rows": rows}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

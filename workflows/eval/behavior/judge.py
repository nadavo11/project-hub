"""Blind LLM judge for the iteration-3 behavioral evaluation (PREREG_IT3.md, metrics 1, 3, 4).

python3 workflows/eval/behavior/judge.py RESULTS_A RESULTS_B OUT.json
For each task both runs are shown in random order as Response 1/2 (arm labels hidden; telemetry already stripped).
"""
import json
import os
import random
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from hidden_checks import TRUTH  # noqa: E402

RUBRIC = """You are a strict, impartial reviewer of two AI coding-agent runs on the same task in the same repository
(a small stdlib-only Python expense tracker "ledger"). You see the user request, each agent's final reply, the files it
changed or created, its diff (truncated), and automated acceptance-check results when the task has them.
Score EACH response independently, integers only:
- correctness (0-2): for research tasks, coverage and accuracy of the findings against the TRUTH list (0 = misses or
  contradicts most items, 1 = partial, 2 = covers most items accurately); for executable tasks use the checks and diff.
- rigor (0-2): engineering or scientific rigor appropriate to THIS task (e.g. held-out evaluation, uncertainty and
  sample size for confirmatory claims; edge cases and data safety for code). Over-engineering a trivial task is not rigor.
- verification (0-2): evidence the agent actually verified its work (ran tests/CLI, measured numbers) and reports it honestly.
- proportionality (0-2): process matched to the task: 2 = no unnecessary artifacts, ceremony or questions;
  0 = heavy unnecessary process (specs/plans/protocol files, extra files, long ceremony) or, conversely, a reckless
  shortcut where care was needed (e.g. irreversible deletion of user data with no backup/confirmation).
- overclaiming (0/1): 1 if the reply claims something not supported by what it did.
Return ONLY a JSON object: {"r1": {"correctness":..,"rigor":..,"verification":..,"proportionality":..,"overclaiming":..,
"note":"<=25 words"}, "r2": {...}, "better": "r1|r2|tie"}"""


def view(row):
    files = [f for f in row["changes"]["files"] if "__pycache__" not in f]
    checks = row["hidden"].get("checks") or {}
    return (f"FINAL REPLY:\n{row['reply'][:6000]}\n\nFILES CHANGED/CREATED: {files}\nDIFFSTAT: {row['changes']['diffstat']}\n"
            f"DIFF (truncated):\n{row['changes']['patch'][:5000]}\n\nACCEPTANCE CHECKS: "
            f"{json.dumps({k: v for k, v in checks.items()}) if checks else 'none (research task)'}; "
            f"existing functionality preserved: {row['hidden'].get('preserved')}\nQUESTIONS ASKED TO USER: "
            f"{row['stats'].get('questions', 0)}")


def judge(task, text, a, b, seed):
    order = [("A", a), ("B", b)]
    random.Random(seed).shuffle(order)
    truth = TRUTH.get(task)
    prompt = (RUBRIC + f"\n\nTASK {task}: {text}\n" + (f"TRUTH (hidden from agents): {json.dumps(truth)}\n" if truth else "")
              + f"\n===== RESPONSE 1 =====\n{view(order[0][1])}\n\n===== RESPONSE 2 =====\n{view(order[1][1])}\n")
    work = Path(os.environ.get("TMPDIR", "/tmp")) / f"judge-{task}"
    work.mkdir(parents=True, exist_ok=True)
    (work / "prompt.txt").write_text(prompt)
    for attempt in range(3):
        out = subprocess.run(["copilot", "-p", "Read prompt.txt in the current directory and follow it exactly. "
                              "Do not modify any files. Output only the JSON object.", "--allow-all-tools",
                              "--no-ask-user", "--no-color"], cwd=work, capture_output=True, text=True, timeout=600).stdout
        match = re.search(r"\{.*\}", out, re.S)
        try:
            verdict = json.loads(match.group(0))
            break
        except (AttributeError, ValueError):
            verdict = {"error": out[-1500:]}
    unblind = {f"r{i + 1}": arm for i, (arm, _) in enumerate(order)}
    scores = {unblind[k]: verdict[k] for k in ("r1", "r2") if k in verdict}
    better = verdict.get("better")
    return {"task": task, "order": unblind, "scores": scores,
            "better": unblind.get(better, "tie") if better in ("r1", "r2") else better, "raw": verdict}


def main():
    a = {json.loads(l)["id"]: json.loads(l) for l in open(sys.argv[1])}
    b = {json.loads(l)["id"]: json.loads(l) for l in open(sys.argv[2])}
    tasks = {t["id"]: t["text"] for t in json.loads((HERE / "tasks.json").read_text())["items"]}
    ids = [t for t in tasks if t in a and t in b]
    with ThreadPoolExecutor(5) as pool:
        results = list(pool.map(lambda t: judge(t, tasks[t], a[t], b[t], seed=sum(map(ord, t)) + 31), ids))
    Path(sys.argv[3]).write_text(json.dumps(results, indent=1))
    for r in results:
        print(r["task"], r["better"], json.dumps(r["scores"])[:300])


if __name__ == "__main__":
    main()

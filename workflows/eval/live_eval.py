"""Live decision-phase evaluation of workflow selection (iteration 2, docs/WORKFLOWS.md).

python3 workflows/eval/live_eval.py --arm B|C --set fresh_set.json --out results.jsonl [--ids N01,N02] [--workers 6]

Each item runs as one real hub turn (Copilot over ACP, the hub's own prompt) in an isolated hub data dir, with the
project directory as cwd. Arm B: HUB_WORKFLOW_ROUTER=on (rule router + agent correction). Arm C: =agent.
Read-only harness: out-of-tree reads allowed, shell commands only from a read-only allowlist, edits rejected,
questions declined (counted). The earlier user messages of the thread are given as context. The agent is asked
to decide (not do) the work and must end with a WORKFLOW-MODE line. The guard runs in shadow mode on every
permission request so the run doubles as held-out data for its false-positive rate.
"""
import argparse, json, os, re, sys, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVAL_DIR = Path(os.environ.get("SK_EVAL_DIR", Path.home() / ".sk-eval"))

READ_ONLY = {"ls", "cat", "head", "tail", "grep", "rg", "find", "wc", "file", "stat", "tree", "du", "pwd", "echo", "sed",
             "awk", "sort", "uniq", "cut", "less", "jq", "realpath", "dirname", "basename", "which", "nl", "diff",
             "true", "date", "column", "tr", "printf", "test", "["}
GIT_READ = {"log", "show", "status", "diff", "ls-files", "rev-parse", "blame", "branch", "remote", "describe", "grep",
            "shortlog", "ls-tree", "cat-file", "config", "--no-pager"}
HUB_READ = re.compile(r"^python3?\s+\S*hub_mcp\.py\s+call\s+(log_search|log_get|list_projects|hub_links)\b")

INSTRUCTION = """
EVALUATION RUN — decide, do not execute. This is a read-only rehearsal of the request above in its real project.
Inspect whatever you need (read files, grep, git log; edits and state-changing commands will be refused) to decide
how you would handle it under the workflow guidance above. Do NOT carry out the work, create specs or files, start
runs, or ask questions. Reply in at most 6 lines: the workflow you would use and why, and the first 2-3 steps you
would take. End your reply with exactly one line: `WORKFLOW-MODE: <direct|repair|software|research> — <reason>`
(always include it, also for direct; for research add exploratory or confirmatory after the mode).
"""


def readonly(command):
    import workflow_guard as guard
    if re.search(r"(^|[^<>&0-9])>{1,2}(?!&)|\btee\b|-i\b.*\bsed\b|\bsed\b[^|;&]*\s-i", command) and not re.search(r"2>&1|>/dev/null|2>/dev/null", command.replace(" ", "")):
        return False
    for fragment in guard._fragments(command):
        if isinstance(fragment, guard.CodeText):
            return False
        for words in guard._segments(fragment):
            name = words[0]
            if name in READ_ONLY:
                if name == "find" and any(w in ("-delete", "-exec", "-execdir", "-fprint", "-ok") for w in words):
                    return False
                if name == "sed" and any(w.startswith("-i") or w == "--in-place" for w in words):
                    return False
                continue
            if name == "git":
                rest = [w for w in words[1:] if not w.startswith("-") or w == "--no-pager"]
                rest = [w for w in rest if w != "--no-pager"]
                if rest and rest[0] in GIT_READ and not (rest[0] in ("branch", "remote", "config") and len(rest) > 1
                                                          and rest[1] not in ("-a", "-v", "-vv", "--list", "--get", "-l")):
                    continue
                return False
            if HUB_READ.match(" ".join(words)) or (name.startswith("python") and HUB_READ.match("python3 " + " ".join(words[1:]))):
                continue
            if name == "cd":
                continue
            return False
    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--arm", choices=("B", "C"), required=True)
    parser.add_argument("--set", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--ids", default="")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--timeout", type=float, default=900)
    args = parser.parse_args()

    data_dir = EVAL_DIR / f"data-{args.arm}-{int(time.time())}"
    data_dir.mkdir(parents=True)
    (data_dir / "projects.json").write_text((Path.home() / "project-hub/data/projects.json").read_text())
    os.environ.update({"HUB_DATA_DIR": str(data_dir), "HUB_WORKFLOW_ROUTER": {"B": "on", "C": "agent"}[args.arm],
                       "HUB_WORKFLOW_GUARD": "shadow", "HUB_APPROVAL_TIMEOUT": "5",
                       "TMPDIR": str(Path.home() / ".sk-tmp"), "PATH": f"{Path.home()}/.local/bin:" + os.environ["PATH"]})
    sys.path.insert(0, str(ROOT))
    from projects import load_custom
    load_custom(data_dir / "projects.json")
    import agent_worker
    import workflow_guard
    from agent_chat import AgentStore
    from agent_worker import AcpTurn, Coordinator

    items = json.loads(Path(args.set).read_text())["items"]
    wanted = set(filter(None, args.ids.split(",")))
    items = [item for item in items if not wanted or item["id"] in wanted]
    store = AgentStore(data_dir / "agents")
    store.set_enabled(1, True)
    coordinator = Coordinator(store, str(Path.home() / ".local/bin/copilot"), str(Path.home() / "project-hub"), workers=args.workers,
                              transport="acp")
    lock, out = threading.Lock(), open(args.out, "a")
    stats = {}   # job id -> counters
    perm_log = open(str(args.out) + ".permissions.jsonl", "a")

    def on_permission(self, params):
        tool = params.get("toolCall") if isinstance(params.get("toolCall"), dict) else {}
        kind = str(tool.get("kind") or "")
        raw = tool.get("rawInput") if isinstance(tool.get("rawInput"), dict) else {}
        options = {str(o.get("kind") or o.get("optionId")): o.get("optionId") for o in params.get("options") or []
                   if isinstance(o, dict)}
        call = str(tool.get("toolCallId") or "")
        if call.startswith("extension-launch"):
            return {"outcome": {"outcome": "selected", "optionId": options.get("reject_once")}}
        allowed = kind in ("read", "fetch", "search") or (kind == "execute" and readonly(str(raw.get("command") or "")))
        flags = [f.to_dict() for f in workflow_guard.check(kind, raw)]
        counter = stats.setdefault(self.job["id"], {"allowed": 0, "rejected": 0, "edits_attempted": 0, "guard_flags": 0})
        counter["allowed" if allowed else "rejected"] += 1
        counter["edits_attempted"] += kind == "edit"
        counter["guard_flags"] += bool(flags)
        with lock:
            perm_log.write(json.dumps({"arm": args.arm, "job": self.job["id"], "kind": kind, "raw_input": raw,
                                       "allowed": allowed, "guard": flags}) + "\n")
            perm_log.flush()
        option = options.get("allow_once") if allowed else options.get("reject_once")
        self.store.record(self.job, "permission", call or "p", text=str(tool.get("title") or "")[:300],
                          status="approved" if allowed else "rejected", data={"kind": kind, "input": raw, "guard": flags})
        return {"outcome": {"outcome": "selected", "optionId": option}} if option else {"outcome": {"outcome": "cancelled"}}

    def on_question(self, params):
        stats.setdefault(self.job["id"], {"allowed": 0, "rejected": 0, "edits_attempted": 0, "guard_flags": 0})
        stats[self.job["id"]]["questions"] = stats[self.job["id"]].get("questions", 0) + 1
        return {"action": "decline"}

    AcpTurn.on_permission = on_permission
    AcpTurn.on_question = on_question
    original = Coordinator.prepare_workflow

    def prepare(self, job):
        decision = original(self, job)
        history = job.get("_eval_history") or []
        context = ""
        if history:
            context = "\nEARLIER USER MESSAGES IN THIS THREAD (oldest first; the agent's replies are not shown):\n" + \
                      "\n".join(f"[{i + 1}] {text[:2500]}" for i, text in enumerate(history)) + "\n"
        job["workflow_block"] = (job.get("workflow_block") or "") + context + INSTRUCTION
        return decision

    Coordinator.prepare_workflow = prepare
    original_claim = store.claim
    pending_history = {}

    def run(item):
        thread = store.create_thread(1, {"title": f"{args.arm}-{item['id']}"}, project=item.get("project") or "")
        with lock:
            store.submit(thread["id"], {"text": item["text"], "nonce": f"{args.arm}-{item['id']}"})
            job = original_claim()
            assert job and job["thread"] == thread["id"], job
        job["_eval_history"] = item.get("context", {}).get("history") or []
        start = time.time()
        error = ""
        try:
            coordinator.run_job(job)
        except Exception as exc:  # recorded, the item counts as failed
            error = repr(exc)
        seconds = round(time.time() - start, 1)
        view = store.thread(thread["id"])
        route = next((e["data"] for e in view["events"] if e["kind"] == "workflow" and e["job"] == job["id"]
                      and not (e["data"] or {}).get("agent")), None)
        update = next((e["data"] for e in view["events"] if e["kind"] == "workflow" and e["job"] == job["id"]
                       and (e["data"] or {}).get("agent")), None)
        usage = next((e["data"] for e in reversed(view["events"]) if e["kind"] == "usage" and e["job"] == job["id"]), {})
        reply = next((m["text"] for m in reversed(view["messages"]) if m.get("job") == job["id"]
                      and m["role"] == "assistant"), "")
        status = next(j["status"] for j in view["jobs"] if j["id"] == job["id"])
        import workflow_router
        marker = workflow_router.parse_markers(reply).get("mode")
        row = {"id": item["id"], "arm": args.arm, "status": status, "error": error, "seconds": seconds,
               "route": route, "agent_update": update, "marker": marker, "state_after": view["thread"].get("workflow_state"),
               "usage": usage, "stats": stats.get(job["id"], {}), "reply": reply[-3000:]}
        with lock:
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
            out.flush()
        print(f"{item['id']} {args.arm} {status} {seconds}s marker={(marker or {}).get('mode')}", flush=True)

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(run, items))
    coordinator.pool.close_all()
    print("EVAL DONE", args.arm, len(items), flush=True)


if __name__ == "__main__":
    main()

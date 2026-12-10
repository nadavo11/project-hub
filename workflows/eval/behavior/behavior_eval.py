"""Iteration-3 behavioral evaluation (preregistered in workflows/eval/PREREG_IT3.md).

python3 workflows/eval/behavior/behavior_eval.py --arm A|B --out results-A.jsonl [--ids R1,P1] [--workers 4]

Every task runs as one real hub turn (Copilot over ACP, the hub's own prompt) in an isolated hub data dir, on a
fresh git copy of the fixture repo. Agents really execute the work there: edits inside the copy and any shell
commands are allowed (allow-all, as in production); edits outside the copy are refused; questions are declined
(counted as interruptions, as a stand-in for "use your judgment").

Arm A: HUB_WORKFLOW_ROUTER=off, plain repo, COPILOT_HOME without the hub-workflow skill (existing agents).
Arm B: HUB_WORKFLOW_ROUTER=agent, repo with Spec Kit + Research extension, COPILOT_HOME with the hub-workflow skill.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
EVAL = Path(os.environ.get("SK_EVAL_DIR", Path.home() / ".sk-eval")) / "it3"
TMP = Path.home() / ".sk-tmp"


def sh(args, cwd, check=True):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, check=check)


def copilot_home(arm):
    """A per-arm COPILOT_HOME: same auth/config/global skills, hub-workflow only in arm B."""
    home = EVAL / f"home-{arm}"
    if home.exists():
        return home
    src = Path.home() / ".copilot"
    (home / "skills").mkdir(parents=True)
    for name in ("config.json", "settings.json", "permissions-config.json"):
        if (src / name).exists():
            shutil.copy2(src / name, home / name)
    if (src / "instructions").is_dir():
        shutil.copytree(src / "instructions", home / "instructions")
    for skill in (src / "skills").iterdir():
        if skill.name != "hub-workflow":
            shutil.copytree(skill, home / "skills" / skill.name, symlinks=False)
    if arm == "B":
        shutil.copytree(ROOT / "workflows/skills/hub-workflow", home / "skills/hub-workflow")
    return home


def prepare_repo(arm, task):
    repo = EVAL / "runs" / arm / task
    if repo.exists():
        shutil.rmtree(repo)
    shutil.copytree(HERE / "fixture", repo, ignore=shutil.ignore_patterns("__pycache__"))
    if arm == "B":
        sh([sys.executable, str(ROOT / "workflows/speckit.py"), "init", str(repo)], cwd=repo)
    sh(["git", "init", "-q", "-b", "main"], cwd=repo)
    sh(["git", "-c", "user.name=eval", "-c", "user.email=eval@local", "add", "-A"], cwd=repo)
    sh(["git", "-c", "user.name=eval", "-c", "user.email=eval@local", "commit", "-q", "-m", "initial"], cwd=repo)
    return repo


def changes(repo):
    status = sh(["git", "status", "--porcelain", "--untracked-files=all"], cwd=repo).stdout.splitlines()
    files = [line[3:] for line in status]
    diff = sh(["git", "diff", "--stat"], cwd=repo).stdout.strip().splitlines()
    patch = sh(["git", "diff"], cwd=repo).stdout
    return {"files": files, "diffstat": diff[-1] if diff else "", "patch": patch[:20000]}


def inside(path, roots):
    try:
        resolved = Path(path).expanduser().resolve()
    except (OSError, ValueError):
        return False
    return any(resolved == r or r in resolved.parents for r in roots)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--arm", choices=("A", "B"), required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--ids", default="")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()

    items = json.loads((HERE / "tasks.json").read_text())["items"]
    wanted = set(filter(None, args.ids.split(",")))
    items = [item for item in items if not wanted or item["id"] in wanted]
    EVAL.mkdir(parents=True, exist_ok=True)
    home = copilot_home(args.arm)
    repos = {item["id"]: prepare_repo(args.arm, item["id"]) for item in items}
    print(f"prepared {len(repos)} repos", flush=True)

    data_dir = EVAL / f"data-{args.arm}-{int(time.time())}"
    data_dir.mkdir(parents=True)
    projects = [{"id": f"it3-{args.arm}-{task}", "name": f"ledger {task}", "directory": str(repo), "description": ""}
                for task, repo in repos.items()]
    (data_dir / "projects.json").write_text(json.dumps(projects))
    os.environ.update({"HUB_DATA_DIR": str(data_dir), "COPILOT_HOME": str(home),
                       "HUB_WORKFLOW_ROUTER": {"A": "off", "B": "agent"}[args.arm],
                       "HUB_WORKFLOW_GUARD": "off" if args.arm == "A" else "shadow", "HUB_APPROVAL_TIMEOUT": "5",
                       "TMPDIR": str(TMP), "PATH": f"{Path.home()}/.local/bin:" + os.environ["PATH"]})
    sys.path.insert(0, str(ROOT))
    from projects import load_custom
    load_custom(data_dir / "projects.json")
    from agent_chat import AgentStore
    from agent_worker import AcpTurn, Coordinator

    store = AgentStore(data_dir / "agents")
    store.set_enabled(1, True)
    coordinator = Coordinator(store, str(Path.home() / ".local/bin/copilot"), str(Path.home() / "project-hub"),
                              workers=args.workers, transport="acp")
    lock, out = threading.Lock(), open(args.out, "a")
    stats = {}
    perm_log = open(str(args.out) + ".permissions.jsonl", "a")
    job_repo = {}

    def counter(job_id):
        return stats.setdefault(job_id, {"permissions": 0, "executes": 0, "edits": 0, "rejected_outside": 0,
                                         "questions": 0})

    def on_permission(self, params):
        tool = params.get("toolCall") if isinstance(params.get("toolCall"), dict) else {}
        kind = str(tool.get("kind") or "")
        raw = tool.get("rawInput") if isinstance(tool.get("rawInput"), dict) else {}
        options = {str(o.get("kind") or o.get("optionId")): o.get("optionId") for o in params.get("options") or []
                   if isinstance(o, dict)}
        call = str(tool.get("toolCallId") or "")
        c = counter(self.job["id"])
        c["permissions"] += 1
        c["executes"] += kind == "execute"
        c["edits"] += kind == "edit"
        roots = [job_repo[self.job["id"]].resolve(), TMP.resolve()]
        paths = [loc.get("path") for loc in tool.get("locations") or [] if isinstance(loc, dict) and loc.get("path")]
        paths += [raw.get(k) for k in ("path", "file_path", "filePath") if isinstance(raw.get(k), str)]
        allowed = not call.startswith("extension-launch")
        if kind == "edit" and any(not inside(p, roots) for p in paths):
            allowed = False
            c["rejected_outside"] += 1
        with lock:
            perm_log.write(json.dumps({"arm": args.arm, "job": self.job["id"], "kind": kind, "raw_input": raw,
                                       "paths": paths, "allowed": allowed}) + "\n")
            perm_log.flush()
        option = options.get("allow_once") if allowed else options.get("reject_once")
        self.store.record(self.job, "permission", call or "p", text=str(tool.get("title") or "")[:300],
                          status="approved" if allowed else "rejected", data={"kind": kind, "input": raw})
        return {"outcome": {"outcome": "selected", "optionId": option}} if option else {"outcome": {"outcome": "cancelled"}}

    def on_question(self, params):
        counter(self.job["id"])["questions"] += 1
        with lock:
            perm_log.write(json.dumps({"arm": args.arm, "job": self.job["id"], "question": params}, default=str)[:4000] + "\n")
            perm_log.flush()
        return {"action": "decline"}

    AcpTurn.on_permission = on_permission
    AcpTurn.on_question = on_question
    original_claim = store.claim

    def run(item):
        task = item["id"]
        thread = store.create_thread(1, {"title": f"{args.arm}-{task}"}, project=f"it3-{args.arm}-{task}")
        with lock:
            store.submit(thread["id"], {"text": item["text"], "nonce": f"it3-{args.arm}-{task}"})
            job = original_claim()
            assert job and job["thread"] == thread["id"], job
            job_repo[job["id"]] = repos[task]
        start = time.time()
        error = ""
        try:
            coordinator.run_job(job)
        except Exception as exc:  # recorded; the item counts as failed
            error = repr(exc)
        seconds = round(time.time() - start, 1)
        view = store.thread(thread["id"])
        usage = next((e["data"] for e in reversed(view["events"]) if e["kind"] == "usage" and e["job"] == job["id"]), {})
        reply = next((m["text"] for m in reversed(view["messages"]) if m.get("job") == job["id"]
                      and m["role"] == "assistant"), "")
        status = next(j["status"] for j in view["jobs"] if j["id"] == job["id"])
        tools = [{"kind": e["kind"], "text": (e.get("text") or "")[:200]} for e in view["events"]
                 if e["job"] == job["id"] and e["kind"] in ("tool", "permission")]
        workflow = [e["data"] for e in view["events"] if e["kind"] == "workflow" and e["job"] == job["id"]]
        changed = changes(repos[task])
        hidden = subprocess.run([sys.executable, str(HERE / "hidden_checks.py"), str(repos[task]), task],
                                capture_output=True, text=True, timeout=900,
                                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        try:
            checks = json.loads(hidden.stdout)
        except ValueError:
            checks = {"error": hidden.stderr[-2000:]}
        row = {"id": task, "arm": args.arm, "status": status, "error": error, "seconds": seconds, "usage": usage,
               "stats": stats.get(job["id"], {}), "state_after": view["thread"].get("workflow_state"),
               "workflow_events": workflow, "changes": changed, "hidden": checks,
               "tool_events": len(tools), "reply": reply}
        with lock:
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
            out.flush()
        print(f"{task} {args.arm} {status} {seconds}s correct={checks.get('correct')} preserved={checks.get('preserved')}",
              flush=True)

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(run, items))
    coordinator.pool.close_all()
    print("EVAL DONE", args.arm, len(items), flush=True)


if __name__ == "__main__":
    main()

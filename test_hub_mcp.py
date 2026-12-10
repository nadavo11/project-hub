"""ProjectHub MCP server: protocol, tools, turn scoping and the persistent wake path (temp stores only)."""

from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import time
import unittest

from agent_chat import AgentStore
from log import LogStore

ROOT = Path(__file__).resolve().parent


class McpProcess:
    def __init__(self, env):
        self.process = subprocess.Popen([sys.executable, str(ROOT / "hub_mcp.py")], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
        self.next_id = 0

    def send(self, message):
        self.process.stdin.write(json.dumps(message) + "\n")
        self.process.stdin.flush()

    def read(self, timeout=20):
        ready, _, _ = select.select([self.process.stdout], [], [], timeout)
        if not ready:
            raise AssertionError("no reply from hub_mcp.py within the timeout")
        line = self.process.stdout.readline()
        return json.loads(line)  # every stdout line must be valid JSON-RPC

    def rpc(self, method, params=None):
        self.next_id += 1
        self.send({"jsonrpc": "2.0", "id": self.next_id, "method": method, **({"params": params} if params is not None else {})})
        reply = self.read()
        assert reply["id"] == self.next_id, reply
        return reply

    def call(self, name, **arguments):
        return self.rpc("tools/call", {"name": name, "arguments": arguments})["result"]

    def close(self):
        self.process.stdin.close()
        self.process.wait(timeout=10)
        self.process.stdout.close()
        self.process.stderr.close()


class HubMcpTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.data = Path(self.temp.name) / "data"
        (self.data / "log-assets/run1").mkdir(parents=True)
        (self.data / "log-assets/run1/curve.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        log = LogStore(self.data / "log.json", self.data / "log-assets")
        log.create({"actor": "test", "title": "Hierarchical Semantic Atlas direction", "kind": "direction",
                    "summary": "HSA: an explicit semantic map for localization.", "tags": ["hsa"]})
        log.create({"actor": "test", "title": "HSA construction pipeline", "kind": "method", "status": "done",
                    "evidence": "preliminary", "summary": "Builds the atlas with logged tools.",
                    "contract": {"inputs": ["orthophoto"], "outputs": ["atlas"], "success_criteria": ["coverage"]},
                    "blocks": [{"id": "seg", "name": "Segmenter", "summary": "SAM masks"}],
                    "diagrams": [{"title": "Pipeline", "format": "mermaid", "source": "flowchart LR\n seg --> b"},
                                 {"title": "Curve", "format": "image", "path": "run1/curve.png"}],
                    "results": [{"title": "Coverage", "columns": ["Split", "Cov"], "rows": [["dev", "0.91"]]}],
                    "parents": [{"number": 1, "relation": "implements"}], "body": "Long report " * 50})
        log.create({"actor": "test", "title": "Unrelated optimizer note", "kind": "insight", "summary": "Adam."})
        self.cwd = Path(self.temp.name) / "work"
        self.cwd.mkdir()
        self.store = AgentStore(self.data / "agents")
        self.store.set_enabled(7, True)
        self.thread = self.store.create_thread(7, {"title": "Research thread"})
        self.other = self.store.create_thread(7, {"title": "Other thread"})
        env = {**os.environ, "HUB_DATA_DIR": str(self.data), "HUB_AGENT_DIR": str(self.data / "agents"),
               "HUB_THREAD_ID": str(self.thread["id"]), "HUB_AGENT_CWD": str(self.cwd)}
        env.pop("HUB_JOB_TOKEN", None)
        self.env = env
        self.mcp = McpProcess(env)
        self.addCleanup(self.mcp.close)
        init = self.mcp.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                           "clientInfo": {"name": "test", "version": "1"}})
        self.assertEqual(init["result"]["protocolVersion"], "2025-06-18")
        self.mcp.send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def start_turn(self, thread=None, nonce="n1"):
        thread = thread or self.thread
        self.store.submit(thread["id"], {"text": "Go", "nonce": nonce})
        for job in iter(self.store.claim, None):
            if job["thread"] == thread["id"]:
                return job
        raise AssertionError("no job claimed")

    def watches(self, thread=None):
        with self.store.connect() as db:
            return [dict(row) for row in db.execute("SELECT * FROM watches WHERE thread=? ORDER BY id",
                                                    ((thread or self.thread)["id"],))]

    # ---- protocol ----
    def test_protocol_negotiation_listing_and_errors(self):
        other = McpProcess(self.env)
        self.addCleanup(other.close)
        old = other.rpc("initialize", {"protocolVersion": "2024-11-05", "capabilities": {}})["result"]
        self.assertEqual(old["protocolVersion"], "2024-11-05")
        future = other.rpc("initialize", {"protocolVersion": "2099-01-01", "capabilities": {}})["result"]
        self.assertEqual(future["protocolVersion"], "2025-06-18")
        self.assertEqual(future["serverInfo"]["name"], "projecthub")
        self.assertEqual(self.mcp.rpc("ping")["result"], {})
        tools = {tool["name"]: tool for tool in self.mcp.rpc("tools/list")["result"]["tools"]}
        for name in ("log_search", "log_get", "list_projects", "hub_links", "schedule_wakeup", "wait_for_process",
                     "wait_for_file", "wait_for_log", "wait_for_port", "run_background", "list_waits", "cancel_wait",
                     "notify_user", "gpu_status", "validate_components"):
            self.assertIn(name, tools)
            self.assertEqual(tools[name]["inputSchema"]["type"], "object")
            self.assertTrue(tools[name]["description"])
        self.assertEqual(self.mcp.rpc("nope/method")["error"]["code"], -32601)
        self.assertEqual(self.mcp.rpc("tools/call", {"name": "nope", "arguments": {}})["error"]["code"], -32602)
        bad = self.mcp.call("log_get", number=2, bogus=1)
        self.assertTrue(bad["isError"])
        self.assertIn("Unknown argument", bad["content"][0]["text"])
        self.mcp.process.stdin.write("{not json\n")
        self.mcp.process.stdin.flush()
        self.assertEqual(self.mcp.read()["error"]["code"], -32700)

    # ---- research ----
    def test_log_search_get_links_and_projects(self):
        found = self.mcp.call("log_search", query="hsa pipeline")
        self.assertFalse(found["isError"])
        numbers = [item["number"] for item in found["structuredContent"]["results"]]
        self.assertEqual(numbers[0], 2)
        self.assertNotIn(3, numbers)
        self.assertEqual(found["structuredContent"]["results"][0]["link"], "log#2")
        self.assertEqual([r["number"] for r in self.mcp.call("log_search", query="", kind="insight")
                          ["structuredContent"]["results"]], [3])
        entry = self.mcp.call("log_get", number=2)["structuredContent"]
        self.assertEqual(entry["contract"]["inputs"], ["orthophoto"])
        self.assertEqual(entry["blocks"][0]["id"], "seg")
        self.assertEqual(entry["results"][0]["rows"], [["dev", "0.91"]])
        self.assertEqual(entry["parents"][0]["link"], "log#1")
        self.assertEqual(entry["images"][0]["ref"], "log-asset:run1/curve.png")
        self.assertNotIn("body", entry)
        full = self.mcp.call("log_get", number=2, sections=["body", "diagrams"], max_body_chars=200)["structuredContent"]
        self.assertTrue(full["body_truncated"])
        self.assertIn("flowchart", full["diagrams"][0]["source"])
        self.assertTrue(self.mcp.call("log_get", number=99)["isError"])
        children = self.mcp.call("log_get", number=1, sections=["relations"])["structuredContent"]["children"]
        self.assertEqual(children[0]["number"], 2)
        self.assertEqual(self.mcp.call("hub_links", kind="log", id="log#2")["structuredContent"]["href"], "#log/2")
        thread_link = self.mcp.call("hub_links", kind="thread", id=str(self.thread["id"]))["structuredContent"]
        self.assertEqual(thread_link["href"], f"#chat/7/thread/{self.thread['id']}")
        asset = self.mcp.call("hub_links", kind="log-asset", id="run1/curve.png")["structuredContent"]
        self.assertEqual(asset["ref"], "log-asset:run1/curve.png")
        self.assertTrue(self.mcp.call("hub_links", kind="log-asset", id="../secret.png")["isError"])
        projects = self.mcp.call("list_projects")["structuredContent"]["projects"]
        self.assertIn("sample4geo", {p["id"] for p in projects})
        self.assertTrue(all({"id", "name", "kind"} <= set(p) for p in projects))

    # ---- turn scoping ----
    def test_waits_and_notifications_require_a_running_turn_of_this_thread(self):
        refused = self.mcp.call("schedule_wakeup", seconds=60, note="later")
        self.assertTrue(refused["isError"])
        self.assertIn("no running turn", refused["content"][0]["text"])
        self.assertIn("nothing was registered", refused["content"][0]["text"])
        self.assertTrue(self.mcp.call("notify_user", title="hi")["isError"])
        self.assertTrue(self.mcp.call("run_background", command=["true"])["isError"])
        self.start_turn(self.other, "other")  # another thread's turn grants nothing here
        self.assertTrue(self.mcp.call("wait_for_port", port=9)["isError"])
        self.assertEqual(self.watches(), [])
        listing = self.mcp.call("list_waits")
        self.assertFalse(listing["isError"])
        self.assertFalse(listing["structuredContent"]["turn_running"])

    def test_cli_call_resolves_the_thread_from_the_job_token(self):
        job = self.start_turn()
        env = {k: v for k, v in self.env.items() if k != "HUB_THREAD_ID"}

        def cli(token, *args):
            return subprocess.run([sys.executable, str(ROOT / "hub_mcp.py"), "call", *args], capture_output=True,
                                  text=True, timeout=30, env={**env, "HUB_JOB_TOKEN": token})

        refused = cli("bogus", "schedule_wakeup", '{"seconds": 60}')
        self.assertEqual(refused.returncode, 1)
        self.assertIn("nothing was registered", refused.stdout)
        done = cli(job["token"], "schedule_wakeup", '{"seconds": 60, "note": "cli"}', "--json")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["registered"][0]["kind"], "timer")
        self.assertEqual([w["thread"] for w in self.watches()], [self.thread["id"]])

    def test_cli_validate_components_reads_the_draft_from_stdin(self):
        draft = 'Result:\n\n```metrics\n{"items": [{"label": "AUC", "value": 0.9}], "bogus": 1}\n```\n'
        run = subprocess.run([sys.executable, str(ROOT / "hub_mcp.py"), "call", "validate_components",
                              "--markdown", "-", "--json"], input=draft, capture_output=True, text=True,
                             timeout=30, env=self.env)
        self.assertEqual(run.returncode, 0, run.stderr)
        report = json.loads(run.stdout)
        self.assertFalse(report["ok"])
        self.assertIn("bogus", json.dumps(report))

    def test_timer_wakeup_fires_through_the_coordinator_wake_path(self):
        job = self.start_turn()
        result = self.mcp.call("schedule_wakeup", seconds=30, note="check training curve")
        self.assertFalse(result["isError"], result)
        registered = result["structuredContent"]["registered"]
        self.assertEqual(len(registered), 1)
        watch = registered[0]
        self.assertEqual(watch["kind"], "timer")
        self.assertIn(f"watch #{watch['id']}", result["content"][0]["text"])
        self.assertEqual(self.watches()[0]["state"], "armed")
        duplicate = self.mcp.call("schedule_wakeup", seconds=30)
        self.assertTrue(duplicate["isError"])
        self.assertIn("Already waiting", duplicate["content"][0]["text"])
        self.store.finish(job, "done", response="Waiting for the timer.\nTASK_STATUS: IN_PROGRESS")
        self.assertEqual(self.store.check_watches(time.time() + 5), 0)
        self.assertEqual(self.store.check_watches(time.time() + 31), 1)
        self.assertEqual(self.watches()[0]["state"], "fired")
        wake = self.store.claim()
        self.assertEqual(wake["thread"], self.thread["id"])
        self.assertEqual(wake["session_id"], self.thread["session_id"])
        self.assertIn(f"[Hub wake-up] Watch #{watch['id']} fired", wake["text"])
        self.assertIn("check training curve", wake["text"])

    def test_at_time_waits_list_and_cancel(self):
        self.start_turn()
        at = (datetime.now().astimezone() + timedelta(minutes=5)).isoformat(timespec="seconds")
        timer = self.mcp.call("schedule_wakeup", at=at)["structuredContent"]["registered"][0]
        self.assertAlmostEqual(timer["expires_in_seconds"], 300, delta=5)
        self.assertTrue(self.mcp.call("schedule_wakeup", at="2001-01-01T00:00:00")["isError"])
        self.assertTrue(self.mcp.call("schedule_wakeup")["isError"])
        log = self.cwd / "train.log"
        log.write_text("start\n")
        kinds = [self.mcp.call("wait_for_file", path=str(self.cwd / "done.flag"))["structuredContent"],
                 self.mcp.call("wait_for_log", path=str(log), contains="epoch 3", max_seconds=600)["structuredContent"],
                 self.mcp.call("wait_for_port", port=1)["structuredContent"],
                 self.mcp.call("wait_for_process", pid=os.getpid())["structuredContent"]]
        self.assertEqual([k["registered"][0]["kind"] for k in kinds], ["file", "log", "port", "exit"])
        listing = self.mcp.call("list_waits")["structuredContent"]
        self.assertEqual(len(listing["active"]), 5)
        cancelled = self.mcp.call("cancel_wait", id=timer["id"])
        self.assertFalse(cancelled["isError"])
        self.assertEqual(self.watches()[0]["state"], "cancelled")
        self.assertTrue(self.mcp.call("cancel_wait", id=timer["id"])["isError"])
        port = kinds[2]["registered"][0]["id"]
        self.store.cancel_watch(self.thread["id"], port)
        text = self.mcp.call("list_waits")["content"][0]["text"]
        self.assertIn(f"watch #{port} [port] cancelled", text)
        self.assertIn("Cancelled by the operator.", text)
        with log.open("a") as stream:
            stream.write("epoch 3 done\n")
        self.assertEqual(self.store.check_watches(), 1)  # the log watch fires; the turn is still running
        self.assertEqual(sum(w["state"] == "fired" for w in self.watches()), 1)

    def test_run_background_wakes_on_crash_and_respects_wake_on_exit(self):
        job = self.start_turn()
        result = self.mcp.call("run_background", command=["sh", "-c", "echo hello; exit 3"], note="smoke",
                               contains="Traceback")
        self.assertFalse(result["isError"], result)
        data = result["structuredContent"]
        self.assertEqual(data["cwd"], str(self.cwd))
        self.assertEqual(sorted(w["kind"] for w in data["watches"]), ["exit", "log"])
        quiet = self.mcp.call("run_background", command=["true"], wake_on_exit=False)["structuredContent"]
        self.assertEqual([w["state"] for w in quiet["watches"]], ["cancelled"])
        deadline = time.time() + 10
        while not Path(data["status_file"]).exists() and time.time() < deadline:
            time.sleep(0.05)
        self.store.finish(job, "done", response="Started.\nTASK_STATUS: IN_PROGRESS")
        self.assertEqual(self.store.check_watches(), 1)
        wake = self.store.claim()
        self.assertIn("non-zero status (3)", wake["text"])
        self.assertIn("hello", wake["text"])
        self.assertTrue(self.mcp.call("run_background", command=["true"], cwd="relative")["isError"])

    def test_notify_user_records_a_notify_event(self):
        job = self.start_turn()
        result = self.mcp.call("notify_user", title="Training done", message="R@1 0.61", level="success")
        self.assertFalse(result["isError"], result)
        with self.store.connect() as db:
            row = db.execute("SELECT * FROM events WHERE job=? AND kind='notify'", (job["id"],)).fetchone()
        self.assertEqual(json.loads(row["text"]), {"title": "Training done", "message": "R@1 0.61", "level": "success"})
        self.assertTrue(self.mcp.call("notify_user", title="x", level="loud")["isError"])

    def test_gpu_status_parses_nvidia_smi_and_degrades_gracefully(self):
        bin_dir = Path(self.temp.name) / "bin"
        bin_dir.mkdir()
        fake = bin_dir / "nvidia-smi"
        fake.write_text("#!/bin/sh\ncase \"$1\" in\n"
                        "  --query-gpu=*) echo '0, GPU-a, NVIDIA RTX, 37, 1000, 24000, 55' ;;\n"
                        "  --query-compute-apps=*) echo 'GPU-a, 4242, python, 900' ;;\nesac\n")
        fake.chmod(0o755)
        mcp = McpProcess({**self.env, "PATH": f"{bin_dir}:/usr/bin:/bin"})
        self.addCleanup(mcp.close)
        gpus = mcp.call("gpu_status")["structuredContent"]
        self.assertTrue(gpus["available"])
        self.assertEqual(gpus["gpus"][0]["memory_total_mib"], 24000)
        self.assertEqual(gpus["gpus"][0]["processes"][0]["pid"], 4242)
        empty = Path(self.temp.name) / "empty"
        empty.mkdir()
        absent = McpProcess({**self.env, "PATH": str(empty)})
        self.addCleanup(absent.close)
        result = absent.call("gpu_status")
        self.assertFalse(result["isError"])
        self.assertFalse(result["structuredContent"]["available"])

    def test_validate_components_uses_rich_components_or_reports_unavailable(self):
        result = self.mcp.call("validate_components", markdown="Plain text, no components.")
        if (ROOT / "rich_components.py").exists():
            self.assertFalse(result["isError"], result)
            self.assertTrue(result["structuredContent"]["ok"])
            bad = self.mcp.call("validate_components", markdown='```chart\n{"not valid json\n```')
            self.assertFalse(bad["structuredContent"]["ok"])
        else:
            self.assertTrue(result["isError"])
            self.assertIn("Validator unavailable", result["content"][0]["text"])


    def test_validate_components_warns_about_files_the_hub_cannot_show(self):
        if not (ROOT / "rich_components.py").exists():
            self.skipTest("rich_components.py is not present")
        (self.cwd / "mask.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        outside = Path(self.temp.name) / "elsewhere.png"
        outside.write_bytes(b"\x89PNG\r\n\x1a\n")
        spec = {"base": "mask.png", "layers": [{"src": str(outside), "label": "Outside"},
                                               {"src": "log-asset:run1/curve.png", "label": "Asset"},
                                               {"src": "missing.png", "label": "Missing"}]}
        result = self.mcp.call("validate_components", markdown="```overlay\n" + json.dumps(spec) + "\n```")
        self.assertTrue(result["structuredContent"]["ok"], result)
        warnings = result["structuredContent"]["file_warnings"]
        self.assertEqual(len(warnings), 2, warnings)
        self.assertIn("outside this thread's project folder", warnings[0])
        self.assertIn("missing.png: file not found", warnings[1])
        self.assertIn("File warnings", result["content"][0]["text"])
        clean = self.mcp.call("validate_components", markdown="```overlay\n" + json.dumps(
            {"base": "mask.png", "layers": [{"src": "log-asset:run1/curve.png", "label": "Asset"}]}) + "\n```")
        self.assertEqual(clean["structuredContent"]["file_warnings"], [])
        nested = {"tabs": [{"label": "Flow", "blocks": [{"type": "mermaid", "source": "flowchart LR; a-->b"}]},
                           {"label": "Mask", "text": "```image\n" + json.dumps({"src": "gone.png"}) + "\n```"}]}
        result = self.mcp.call("validate_components", markdown="```tabs\n" + json.dumps(nested) + "\n```")
        self.assertTrue(result["structuredContent"]["ok"], result)
        self.assertEqual(result["structuredContent"]["file_warnings"], ["gone.png: file not found"])

    def test_validate_components_accepts_files_in_other_registered_projects(self):
        if not (ROOT / "rich_components.py").exists():
            self.skipTest("rich_components.py is not present")
        sibling = Path(self.temp.name) / "sibling-atlas"
        (sibling / ".private").mkdir(parents=True)
        (sibling / "segmap.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (sibling / ".private/hidden.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (self.data / "projects.json").write_text(json.dumps(
            [{"id": "sibling-test", "name": "Sibling test", "directory": str(sibling)}]))
        mcp = McpProcess(self.env)
        self.addCleanup(mcp.close)
        mcp.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}})
        spec = {"base": str(sibling / "segmap.png"),
                "layers": [{"src": str(sibling / ".private/hidden.png"), "label": "Hidden"}]}
        result = mcp.call("validate_components", markdown="```overlay\n" + json.dumps(spec) + "\n```")
        warnings = result["structuredContent"]["file_warnings"]
        self.assertEqual(len(warnings), 1, warnings)
        self.assertIn("hidden.png", warnings[0])


if __name__ == "__main__":
    unittest.main()

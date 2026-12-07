"""Browser tests for the upgraded private agent chat (timeline, approvals, palette, session bar).

Seeds a real temporary AgentStore with the structured rows the worker writes, then drives Chrome against an
ephemeral hub. Screenshots go to HUB_CHAT_SHOTS when set (1440x900).
    python -m unittest -v test_chat_ui
"""

import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

from server import HubServer, Workspace
import test_ui

SHOTS = os.environ.get("HUB_CHAT_SHOTS", "")

CONFIG = {
    "options": [
        {"id": "model", "name": "Model", "type": "select", "currentValue": "claude-sonnet-4.5", "options": [
            {"value": "claude-sonnet-4.5", "name": "Claude Sonnet 4.5"},
            {"value": "gpt-5", "name": "GPT-5", "description": "OpenAI reasoning model"},
        ]},
        {"id": "mode", "name": "Mode", "type": "select",
         "currentValue": "https://agentclientprotocol.com/protocol/session-modes#agent", "options": [
             {"value": "https://agentclientprotocol.com/protocol/session-modes#agent", "name": "Agent"},
             {"value": "https://agentclientprotocol.com/protocol/session-modes#plan", "name": "Plan"},
             {"value": "https://agentclientprotocol.com/protocol/session-modes#autopilot", "name": "Autopilot"},
         ]},
        {"id": "reasoning_effort", "name": "Reasoning effort", "type": "select", "currentValue": "medium", "options": [
            {"value": "low", "name": "Low"}, {"value": "medium", "name": "Medium"}, {"value": "high", "name": "High"},
        ]},
    ],
    "modes": None,
}
COMMANDS = [
    {"name": "model", "description": "Select the AI model"},
    {"name": "review", "description": "Run the code review agent", "hint": "[focus]"},
    {"name": "compact", "description": "Summarise the conversation to free context"},
    {"name": "cwd", "description": "Change the working directory", "hint": "<path>"},
    {"name": "plan", "description": "Create an implementation plan", "hint": "<task>"},
]
OLD_MODEL = "\n".join([
    "import torch", "", "", "class Matcher(torch.nn.Module):", "    def __init__(self, dim=256):",
    "        super().__init__()", "        self.proj = torch.nn.Linear(dim, dim)", "",
    "    def forward(self, a, b):", "        corr = torch.einsum('bnd,bmd->bnm', a, b)",
    "        return corr.softmax(-1)", "",
])
NEW_MODEL = "\n".join([
    "import torch", "", "", "class Matcher(torch.nn.Module):", "    def __init__(self, dim=256, topk=64):",
    "        super().__init__()", "        self.proj = torch.nn.Linear(dim, dim)", "        self.topk = topk", "",
    "    def forward(self, a, b):", "        corr = torch.einsum('bnd,bmd->bnm', self.proj(a), b)",
    "        vals, idx = corr.topk(self.topk, dim=-1)",
    "        return vals.softmax(-1), idx", "",
])


@unittest.skipIf(sync_playwright is None, "Install Playwright to run browser regressions.")
class AgentChatBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(
            executable_path=os.environ.get("HUB_TEST_CHROME", "/usr/bin/google-chrome"), args=["--no-sandbox"])

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.workspace = Workspace(self.root / "workspace.json")
        self.general = self.workspace.list("channels")[0]
        self.log_patch = patch("server.Handler.log_message")
        self.log_patch.start()
        self.server = HubServer(("127.0.0.1", 0), test_ui.FixtureLauncher(self.root), self.workspace)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.context = self.browser.new_context(viewport={"width": 1440, "height": 900})
        self.page = self.context.new_page()
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.store = self.server.agents

    def tearDown(self):
        self.context.close()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.log_patch.stop()
        self.temp.cleanup()
        self.assertEqual(self.errors, [], "Unexpected browser runtime errors")

    # -- helpers -------------------------------------------------------------------------------------------
    def wait_until(self, predicate, timeout=10):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return
            self.page.wait_for_timeout(100)
        self.fail("Timed out waiting for chat state")

    def shot(self, name):
        if SHOTS:
            Path(SHOTS).mkdir(parents=True, exist_ok=True)
            self.page.wait_for_timeout(250)
            self.page.screenshot(path=str(Path(SHOTS) / f"{name}.png"))

    def tool(self, job, call, status, data, agent=None, parent=None, ago=30.0, took=None):
        now = time.time()
        payload = {"title": "", "kind": "other", "input": {}, "output": "", "diffs": [], "locations": [],
                   "started": now - ago, "ended": None, "duration": None, "error": None, "permission": None, **data}
        if took is not None:
            payload.update(ended=now - ago + took, duration=took)
        self.store.record(job, "tool", call, text=payload["title"] or None, status=status, data=payload,
                          agent=agent, parent=parent)

    def seed(self):
        """A thread with one finished turn and one running turn covering every timeline element."""
        store, gid = self.store, self.general["id"]
        store.set_enabled(gid, True)
        tid = store.create_thread(gid, {"title": "Matcher ablation"})["id"]
        store.set_snapshot(tid, context={"used": 64200, "size": 200000, "at": time.time()},
                           commands=COMMANDS, config=CONFIG)
        store.submit(tid, {"text": "Summarise yesterday's benchmark.", "nonce": "n0"})
        first = store.claim()
        self.tool(first, "r0", "completed", {"title": "Viewing results.csv", "kind": "read",
                                             "input": {"path": "/work/results.csv"}, "output": "pair,auc\n"}, took=0.3)
        store.finish(first, "done", response="Benchmark summary:\n\n```metrics\n" + json.dumps({"items": [
            {"label": "AUC@10", "value": 0.931, "delta": "+0.022"},
            {"label": "Median time", "value": 2.72, "unit": "s/pair", "delta": "-0.66", "direction": "down_good"}]})
            + "\n```\n\nThe dense correlation still dominates runtime.")
        store.submit(tid, {"text": "Profile the matcher and fix the slow path.", "nonce": "n1"})
        job = store.claim()
        store.record(job, "thought", "thought::1", status="done",
                     text="The slow path is probably the dense correlation; check the einsum before touching I/O.")
        store.record(job, "plan", "plan", data={"entries": [
            {"content": "Profile the forward pass", "priority": "high", "status": "completed"},
            {"content": "Replace dense softmax with top-k", "priority": "high", "status": "in_progress"},
            {"content": "Re-run the benchmark", "priority": "medium", "status": "pending"}]})
        self.tool(job, "t1", "completed", {"title": "Viewing model.py", "kind": "read",
                                           "input": {"path": "/work/matcher/model.py"}, "output": OLD_MODEL}, ago=60, took=0.2)
        self.tool(job, "t2", "completed", {"title": "Viewing loss.py", "kind": "read",
                                           "input": {"path": "/work/matcher/loss.py"}, "output": "def loss(): ..."}, ago=59, took=0.1)
        self.tool(job, "t3", "completed", {"title": "Searching for def match", "kind": "search",
                                           "input": {"pattern": "def match", "path": "/work/matcher"},
                                           "output": "matcher/model.py:12\nmatcher/eval.py:40"}, ago=58, took=0.4)
        self.tool(job, "t4", "completed", {"title": "Run tests", "kind": "execute",
                                           "input": {"command": "pytest -q tests/test_match.py"},
                                           "output": "....\n4 passed in 4.21s"}, ago=55, took=4.2)
        self.tool(job, "t5", "completed", {"title": "Edit model.py", "kind": "edit",
                                           "input": {"path": "/work/matcher/model.py"},
                                           "diffs": [{"path": "/work/matcher/model.py", "old": OLD_MODEL, "new": NEW_MODEL}],
                                           "locations": [{"path": "/work/matcher/model.py", "line": 5}]}, ago=48, took=0.1)
        self.tool(job, "t6", "failed", {"title": "Benchmark", "kind": "execute",
                                        "input": {"command": "python bench.py --pairs 500"},
                                        "output": "Traceback (most recent call last):\n  File \"bench.py\", line 9\nRuntimeError: CUDA out of memory",
                                        "error": {"code": "exit_code", "message": "Process exited with code 1"}}, ago=45, took=7.9)
        self.tool(job, "t7", "completed", {"title": "Schedule a check", "kind": "execute", "input": {
            "command": "python3 /home/op/project-hub/hub_mcp.py call schedule_wakeup '{\"seconds\": 600, \"note\": \"check benchmark\"}'"},
            "output": "Wake-up armed: watch #1"}, ago=36, took=0.6)
        self.tool(job, "t8", "completed", {"title": "Map matcher call sites", "kind": "other", "input": {
            "agent_type": "explore", "description": "Map call sites", "prompt": "Find every caller of Matcher.forward."},
            "output": "Found **4** call sites: eval.py:40, train.py:88, bench.py:9, demo.py:3."}, ago=34, took=21.5)
        store.record(job, "subagent", "agent-a", text="explore", status="completed", agent="agent-a", parent="t8", data={
            "name": "explore", "description": "Map every call site of Matcher.forward",
            "started": time.time() - 34, "ended": time.time() - 12.5, "duration": 21.5})
        self.tool(job, "s1", "completed", {"title": "Searching for Matcher(", "kind": "search",
                                           "input": {"pattern": "Matcher("}, "output": "4 matches"},
                  agent="agent-a", parent="t8", ago=33, took=0.5)
        self.tool(job, "s2", "completed", {"title": "Viewing eval.py", "kind": "read",
                                           "input": {"path": "/work/matcher/eval.py"}, "output": "..."},
                  agent="agent-a", parent="t8", ago=32, took=0.2)
        self.tool(job, "t9", "in_progress", {"title": "Benchmark fp16 variant", "kind": "other", "input": {
            "agent_type": "general-purpose", "description": "Benchmark fp16", "prompt": "Run bench.py with --fp16."}}, ago=20)
        store.record(job, "subagent", "agent-b", text="general-purpose", status="running", agent="agent-b", parent="t9",
                     data={"name": "general-purpose", "description": "Benchmark the fp16 variant on 500 pairs",
                           "started": time.time() - 20})
        self.tool(job, "s3", "in_progress", {"title": "Run fp16 bench", "kind": "execute",
                                             "input": {"command": "python bench.py --pairs 500 --fp16"}},
                  agent="agent-b", parent="t9", ago=12)
        self.tool(job, "t10", "in_progress", {"title": "Profile", "kind": "execute",
                                              "input": {"command": "python -m cProfile -s cumtime bench.py --pairs 50"}}, ago=9)
        store.set_draft(job, "I found the slow path: the **dense correlation** in `Matcher.forward` builds a full "
                             "N×M matrix. Switching to top-k keeps")
        return tid, job

    def open_thread(self, tid):
        self.page.goto(f"{self.url}/#chat/{self.general['id']}")
        self.page.get_by_role("button", name="+ New", exact=True).click()
        self.page.get_by_label("Operator key", exact=True).fill(self.store.key)
        self.page.get_by_role("button", name="Unlock Agent chat", exact=True).click()
        self.page.get_by_role("tab", name="Matcher ablation", exact=True).click()
        self.page.locator(".agent-turn").first.wait_for()

    # -- tests ---------------------------------------------------------------------------------------------
    def test_live_turn_timeline_tools_diff_subagents_and_draft(self):
        tid, job = self.seed()
        self.open_thread(tid)
        page = self.page
        draft = page.locator(".agent-message.is-draft")
        draft.wait_for()
        self.assertIn("dense correlation", draft.inner_text())
        activity = page.locator(".agent-turn").last.locator(".agent-activity")
        self.assertEqual(activity.get_attribute("open"), "")
        self.assertIn("Working", activity.locator(".thought-title").inner_text())
        self.assertEqual(page.locator(".tool-card.status-failed").count(), 1)
        self.assertIn("1 failed", activity.locator(".thought-failed").inner_text())
        self.assertGreaterEqual(page.locator(".tool-card.status-in_progress").count(), 1)
        timeline = activity.inner_text()
        self.assertIn("Read 2 files, 1 search, ran 1 command", timeline)
        group = page.locator(".tool-group").first
        group.locator("summary").first.click()
        self.wait_until(lambda: "Ran pytest -q tests/test_match.py" in group.inner_text())
        self.assertIn("Edited model.py", timeline)
        self.assertIn("+5 −3", timeline)
        self.assertIn("Scheduled wake-up", timeline)
        self.assertIn("Delegated to 2 subagents", timeline)
        self.assertIn("1 of 3 done", timeline)
        # The draft streams in over SSE without a reload.
        self.store.set_draft(job, "I found the slow path: the **dense correlation** in `Matcher.forward` builds a full "
                                  "N×M matrix. Switching to top-k keeps memory linear in N.")
        self.wait_until(lambda: "memory linear" in draft.inner_text())
        self.shot("01-live-turn")

        edit = page.locator(".tool-card[data-kind='edit']")
        edit.locator("summary").click()
        self.wait_until(lambda: edit.locator(".diff-line.is-add").count() > 0)
        self.assertGreater(edit.locator(".diff-line.is-del").count(), 0)
        failed = page.locator(".tool-card.status-failed")
        failed.locator("summary").click()
        failed.locator(".tool-error").wait_for()
        self.assertIn("Process exited with code 1", failed.locator(".tool-error").inner_text())
        self.assertIn("CUDA out of memory", failed.locator(".tool-output").inner_text())
        edit.scroll_into_view_if_needed()
        self.shot("02-diff-and-failure")

        explore = page.locator(".subagent-card", has_text="explore")
        explore.locator("summary").first.click()
        self.wait_until(lambda: "returned to the main agent" in explore.inner_text().lower())
        self.assertIn("1 search, read 1 file", explore.inner_text())
        self.assertIn("Found 4 call sites", explore.locator(".sub-result").inner_text())
        running = page.locator(".subagent-card.status-running")
        self.assertIn("Main agent waiting", running.inner_text())
        running.locator("summary").first.click()
        self.wait_until(lambda: "python bench.py --pairs 500 --fp16" in running.inner_text())
        page.locator(".deleg-group").scroll_into_view_if_needed()
        self.shot("03-subagents")

        # A finished turn collapses and keeps the rich reply full width.
        self.store.finish(job, "done", response="Top-k correlation cuts memory from O(NM) to O(Nk).")
        self.wait_until(lambda: page.locator(".agent-message.is-draft").count() == 0)
        self.wait_until(lambda: page.locator(".agent-message.assistant").count() == 2)
        self.wait_until(lambda: activity.get_attribute("open") is None)
        self.assertIn("Worked for", activity.locator(".thought-title").inner_text())

    def test_session_bar_selectors_context_meter_and_session_copy(self):
        tid, _ = self.seed()
        self.open_thread(tid)
        page = self.page
        model = page.get_by_label("Thread model", exact=True)
        model.wait_for()
        options = model.locator("option").all_text_contents()
        self.assertEqual(options, ["Default (Claude Sonnet 4.5)", "Claude Sonnet 4.5", "GPT-5"])
        self.assertEqual(page.get_by_label("Agent mode", exact=True).locator("option").all_text_contents(),
                         ["Default (Agent)", "Agent", "Plan", "Autopilot"])
        self.assertEqual(page.get_by_label("Reasoning effort", exact=True).locator("option").all_text_contents(),
                         ["Default (Medium)", "Low", "Medium", "High"])
        model.select_option("gpt-5")
        self.wait_until(lambda: self.store.thread(tid)["thread"]["model"] == "gpt-5")
        page.get_by_label("Agent mode", exact=True).select_option("plan")
        self.wait_until(lambda: self.store.thread(tid)["thread"]["mode"] == "plan")
        page.get_by_label("Tool permissions", exact=True).select_option("ask")
        self.wait_until(lambda: self.store.thread(tid)["thread"]["permission"] == "ask")
        meter = page.locator(".ctx-meter")
        self.assertEqual(meter.inner_text().strip(), "64k / 200k")
        self.assertIn("32% used", meter.get_attribute("aria-label"))
        meter.click()
        pop = page.get_by_role("dialog", name="Context window usage")
        pop.wait_for()
        self.assertIn("64,200 tokens", pop.inner_text())
        self.shot("04-session-bar-context")
        page.keyboard.press("Escape")
        self.assertFalse(pop.is_visible())

    def test_permission_and_question_approvals(self):
        tid, job = self.seed()
        permission = self.store.create_approval(job, "permission", "t11", {
            "toolCall": {"toolCallId": "t11", "title": "Clean the build directory", "kind": "execute", "status": "pending",
                         "rawInput": {"command": "rm -rf build/ && make -j8"}},
            "options": [{"optionId": "allow-once", "name": "Allow once", "kind": "allow_once"},
                        {"optionId": "allow-always", "name": "Always allow", "kind": "allow_always"},
                        {"optionId": "reject-once", "name": "Reject", "kind": "reject_once"}]})
        question = self.store.create_approval(job, "question", "question:2", {
            "message": "Which split should I benchmark on?",
            "requestedSchema": {"type": "object", "required": ["split"], "properties": {
                "split": {"type": "string", "title": "Split", "enum": ["val", "test"], "enumNames": ["Validation", "Test"]},
                "pairs": {"type": "integer", "title": "Pairs", "minimum": 1, "description": "How many image pairs"},
                "fp16": {"type": "boolean", "title": "Use fp16"}}}})
        self.open_thread(tid)
        page = self.page
        card = page.locator(".approval-card.type-permission")
        card.wait_for()
        self.assertIn("Allow this tool call?", card.inner_text())
        self.assertIn("rm -rf build/ && make -j8", card.inner_text())
        self.wait_until(lambda: page.title().startswith("(2)"))
        form = page.locator(".approval-card.type-question")
        self.assertIn("Which split should I benchmark on?", form.inner_text())
        card.scroll_into_view_if_needed()
        self.shot("05-approvals")
        allow = card.get_by_role("button", name="Allow once", exact=True)
        allow.focus()
        page.keyboard.press("Enter")
        self.wait_until(lambda: self.store.approval(permission["id"])["state"] == "answered")
        self.assertIn("allow-once", json.dumps(self.store.approval(permission["id"])["answer"]))
        page.locator(".approval-card.is-answered", has_text="Allow once").wait_for()
        form.get_by_label("Split", exact=True).select_option("test")
        form.get_by_label("Pairs", exact=True).fill("250")
        form.get_by_label("Use fp16", exact=True).check()
        form.get_by_role("button", name="Submit answer", exact=True).click()
        self.wait_until(lambda: self.store.approval(question["id"])["state"] == "answered")
        answer = self.store.approval(question["id"])["answer"]
        answer = answer if isinstance(answer, dict) else json.loads(answer)
        self.assertEqual(answer, {"action": "accept", "content": {"split": "test", "pairs": 250, "fp16": True}})
        self.wait_until(lambda: page.locator(".approval-card.is-answered").count() >= 1)
        self.wait_until(lambda: not page.title().startswith("("))

    def test_command_palette_navigation_native_prompt_and_unsupported(self):
        tid, _ = self.seed()
        self.open_thread(tid)
        page = self.page
        message = page.get_by_role("textbox", name="Message agent", exact=True)
        message.click()
        message.type("/")
        palette = page.locator(".cmd-palette")
        palette.wait_for()
        names = palette.locator(".cmd-name").all_text_contents()
        for name in ("/model", "/review", "/cwd", "/stop", "/new"):
            self.assertIn(name, names)
        cwd = palette.locator(".cmd-item", has_text="/cwd")
        self.assertEqual(cwd.get_attribute("aria-disabled"), "true")
        self.assertIn("project folder", cwd.inner_text())
        first = palette.locator(".cmd-item").nth(0)
        self.assertEqual(first.get_attribute("aria-selected"), "true")
        page.keyboard.press("ArrowDown")
        self.assertEqual(palette.locator(".cmd-item").nth(1).get_attribute("aria-selected"), "true")
        self.assertEqual(message.get_attribute("aria-activedescendant"), palette.locator(".cmd-item").nth(1).get_attribute("id"))
        self.shot("06-palette")
        message.type("cw")
        self.assertEqual(palette.locator(".cmd-item").nth(0).locator(".cmd-name").inner_text(), "/cwd")
        page.keyboard.press("Enter")
        self.assertIn("not available here", palette.locator(".cmd-note").inner_text())
        before = len(self.store.thread(tid)["messages"])
        self.assertEqual(len(self.store.thread(tid)["messages"]), before)
        self.assertEqual(message.input_value(), "/cw")
        self.shot("07-palette-unsupported")
        page.keyboard.press("Escape")
        self.assertFalse(palette.is_visible())
        message.fill("")
        message.type("/rev")
        palette.wait_for()
        page.keyboard.press("Tab")
        self.assertEqual(message.input_value(), "/review ")
        self.assertFalse(palette.is_visible())
        message.fill("")
        message.type("/mod")
        palette.wait_for()
        page.keyboard.press("Enter")
        self.wait_until(lambda: page.evaluate("document.activeElement.getAttribute('aria-label')") == "Thread model")
        self.assertEqual(message.input_value(), "")

    def test_waits_panel_interrupt_and_notify_toast(self):
        tid, job = self.seed()
        with self.store.transaction() as db:
            self.store.arm_specs(db, job, [{"kind": "timer", "seconds": 900, "note": "check the fp16 benchmark"}])
        self.open_thread(tid)
        page = self.page
        panel = page.locator(".agent-watches")
        panel.wait_for()
        self.assertIn("check the fp16 benchmark", panel.inner_text())
        self.assertRegex(panel.locator(".agent-watch-time").inner_text(), r"\d")
        self.store.notify(tid, "Benchmark finished", "AUC@10 0.934 on 500 pairs", "success")
        toast = page.locator("#workspaceToast")
        self.wait_until(lambda: "Benchmark finished" in toast.inner_text())
        self.assertIn("Notified you: Benchmark finished", page.locator(".agent-activity").last.inner_text())
        message = page.get_by_role("textbox", name="Message agent", exact=True)
        message.fill("Use the validation split instead.")
        interrupt = page.get_by_role("button", name="Interrupt & send", exact=True)
        self.assertTrue(interrupt.is_visible())
        self.shot("08-waits-interrupt-toast")
        panel.get_by_role("button", name="Cancel wait #1 (check the fp16 benchmark)").click()
        self.wait_until(lambda: not self.store.thread(tid)["watches"] or
                        all(watch["state"] != "armed" for watch in self.store.thread(tid)["watches"]))
        interrupt.click()
        self.wait_until(lambda: any(item["text"] == "Use the validation split instead."
                                    for item in self.store.thread(tid)["messages"]))
        jobs = self.store.thread(tid)["jobs"]
        self.assertEqual(jobs[-1]["status"], "queued")
        self.assertIn(next(item for item in jobs if item["id"] == job["id"])["status"], ("cancelling", "cancelled"))

    def test_load_older_pages_from_first_fetch_and_does_not_replay_notifications(self):
        store, gid = self.store, self.general["id"]
        store.set_enabled(gid, True)
        tid = store.create_thread(gid, {"title": "Matcher ablation"})["id"]
        store.submit(tid, {"text": "Run the sweep", "nonce": "older"})
        job = store.claim()
        store.record(job, "usage", "usage", status="completed", data={"used": 1000, "size": 200000})
        store.notify(tid, "Early finding", "seen long ago", "info")
        for index in range(260):
            store.event(job, "status", f"sweep step {index}")
        self.open_thread(tid)
        page = self.page
        older = page.get_by_role("button", name="Load earlier activity")
        older.wait_for()
        # A live update to the oldest row must not move the paging cursor past unseen history.
        store.record(job, "usage", "usage", status="completed", data={"used": 2000, "size": 200000}, replace=True)
        page.wait_for_timeout(800)
        older.click()
        self.wait_until(lambda: "sweep step 0" in page.locator(".agent-log").text_content())
        self.assertNotIn("Early finding", page.locator("#workspaceToast").inner_text())

    def test_mobile_rich_thread_keeps_composer_in_view(self):
        tid, _ = self.seed()
        self.page.set_viewport_size({"width": 390, "height": 760})
        self.open_thread(tid)
        page = self.page
        page.locator(".agent-message.is-draft").wait_for()
        composer = page.locator(".agent-composer").bounding_box()
        self.assertLessEqual(composer["y"] + composer["height"], 760)
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 390)
        if SHOTS:
            Path(SHOTS).mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(Path(SHOTS) / "09-mobile.png"))


if __name__ == "__main__":
    unittest.main()


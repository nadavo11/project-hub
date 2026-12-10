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
        self.context.add_init_script(test_ui.PIN_CHAT_BARS)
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
            "output": "Agent started in background with agent_id: agent-a."}, ago=34, took=21.5)
        store.record(job, "subagent", "agent-a", text="explore", status="completed", agent="agent-a", parent="t8", data={
            "name": "explore", "description": "Map every call site of Matcher.forward",
            "result": "Found **4** call sites: eval.py:40, train.py:88, bench.py:9, demo.py:3.",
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
        self.assertNotIn("Agent started in background", explore.locator(".sub-result").inner_text())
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

    def test_workflow_picker_turn_badge_and_spec_panel(self):
        tid, job = self.seed()
        spec = self.root / "proj" / "specs" / "20261210-notebooks"
        spec.mkdir(parents=True)
        (spec / "spec.md").write_text("# Notebooks\n\nPer-project notebooks with an API.\n")
        (spec / "tasks.md").write_text("- [x] T001 schema\n- [ ] T002 API\n")
        self.store.set_workflow_state(tid, {"mode": "software", "variant": "", "spec": "specs/20261210-notebooks"})
        self.store.record(job, "workflow", "route", text="Software", status="shadow", data={
            "mode": "software", "variant": "", "label": "Software", "source": "auto", "injected": False,
            "flag": "shadow", "mandatory": ["schema"], "reasons": ["schema change"], "resume": False})
        self.store.record(job, "workflow", "route", data={"agent": {"mode": "direct", "variant": "", "label": "Direct",
                                                                    "reasons": ["only a label"]}})
        with patch.dict(os.environ, {"HUB_WORKFLOW_ROUTER": "shadow"}), \
                patch("agent_chat.hub_projects.project_directory", return_value=str(self.root / "proj")):
            self.open_thread(tid)
            page = self.page
            picker = page.get_by_label("Workflow", exact=True)
            picker.wait_for()
            self.assertEqual(picker.locator("option").all_text_contents(),
                             ["Auto", "Direct", "Repair", "Software", "Research · exploratory", "Research · confirmatory"])
            picker.select_option("research:confirmatory")
            self.wait_until(lambda: self.store.thread(tid)["thread"]["workflow"] == "research:confirmatory")
            badge = page.locator(".tl-workflow")
            badge.wait_for()
            self.assertIn("Workflow: Direct", badge.inner_text())
            self.assertIn("agent corrected from Software", badge.inner_text())
            self.assertIn("Why: only a label", badge.get_attribute("title"))
            chip = page.locator(".sb-spec")
            self.assertEqual(chip.inner_text().strip(), "20261210-notebooks")
            chip.click()
            panel = page.get_by_role("dialog", name="Active specification")
            panel.get_by_text("Per-project notebooks with an API.").wait_for()
            self.assertIn("1/2 tasks", panel.inner_text())
            box = panel.bounding_box()
            self.assertLessEqual(box["x"] + box["width"], 1440)
            self.shot("09-workflow-spec-panel")
            page.keyboard.press("Escape")
            self.assertFalse(panel.is_visible())
        with patch.dict(os.environ, {"HUB_WORKFLOW_ROUTER": "off"}):
            self.page.reload()
            self.page.get_by_role("button", name="Unlock Agent chat", exact=True).or_(
                self.page.get_by_role("tab", name="Matcher ablation", exact=True)).first.wait_for()
            if self.page.get_by_role("button", name="Unlock Agent chat", exact=True).is_visible():
                self.page.get_by_label("Operator key", exact=True).fill(self.store.key)
                self.page.get_by_role("button", name="Unlock Agent chat", exact=True).click()
            self.page.get_by_role("tab", name="Matcher ablation", exact=True).click()
            self.page.get_by_label("Thread model", exact=True).wait_for()
            self.assertFalse(self.page.get_by_label("Workflow", exact=True).is_visible())
            self.assertFalse(self.page.locator(".sb-spec").is_visible())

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
        self.assertRegex(panel.locator(".agent-watch-time").inner_text(), r"^fires in \d")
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

    def story_thread(self):
        """A finished multi-segment turn as the Copilot worker records it, woken by the hub, with startup chatter."""
        store, gid = self.store, self.general["id"]
        store.set_enabled(gid, True)
        tid = store.create_thread(gid, {"title": "Matcher ablation"})["id"]
        store.set_snapshot(tid, context={"used": 41000, "size": 136000, "at": time.time()})
        store.submit(tid, {"text": "Check the metrics and summarise.", "nonce": "s0"})
        job = store.claim()
        store.event(job, "status", "Matched to Copilot session 19d0da7e-d18a-4fc9-8ca7-b0f16411f3dc")
        store.event(job, "status", "Copilot agent host started (ACP, PID 732233). Full user permissions per the thread's "
                                   "permission policy; actions are reported below.")
        store.record(job, "permission", "extension-launch-c365", status="rejected",
                     text='Launch extension "user:copilot-cli-telegram-bridge"? This extension will run arbitrary code.',
                     data={"title": "Launch extension", "decision": "reject_once", "by": "policy"})
        store.event(job, "session.warning", "Warning: Connected Connectors could not be loaded; existing local and "
                                            "self-hosted MCP servers remain available.")
        store.event(job, "status", "Hub MCP tools are blocked by the organization's Copilot policy (1 MCP server was "
                                   "blocked by policy: 'projecthub').")
        store.record(job, "status", "session-note:ext1", status="session-note",
                     text="Copilot extension telegram-bridge was not started in hub threads (HUB_ACP_EXTENSIONS=deny)",
                     data={"category": "session-note", "source": "extension", "level": "info"})
        self.tool(job, "a1", "completed", {"title": "Viewing metrics.csv", "kind": "read",
                                           "input": {"path": "/work/metrics.csv"}, "output": "epoch,loss"}, took=0.2)
        store.event(job, "assistant", "First segment: the **loss plateaus** at epoch 5 in `metrics.csv`.")
        self.tool(job, "a2", "completed", {"title": "Viewing eval.csv", "kind": "read",
                                           "input": {"path": "/work/eval.csv"}, "output": "auc"}, took=0.1)
        self.tool(job, "a3", "completed", {"title": "Run", "kind": "execute",
                                           "input": {"command": "python summarise.py"}, "output": "ok"}, took=1.1)
        store.event(job, "assistant", "Second segment: AUC peaks at 0.66 on the validation split.\n\n"
                                      "| Mechanism | AUC | Notes |\n|---|---|---|\n| Ratio | 0.66 | " + "wide notes " * 30 + "|\n\n"
                                      "```metrics\n" + json.dumps({"items": [{"label": "Validation AUC", "value": 0.66,
                                                                             "note": "best", "href": "log#1"}]}) + "\n```\n")
        final = ("Final answer: keep the top-k matcher.\n\n```log-json\n" + json.dumps({"title": "Top-k matcher ablation"})
                 + "\n```\n\nLOG: none (engineering only)\nTASK_STATUS: DONE")
        store.event(job, "assistant", final)
        store.event(job, "status", "Completed.")
        store.finish(job, "done", response=final)
        with store.transaction() as db:
            db.execute("INSERT INTO messages(thread,role,text,created,nonce) VALUES(?,'user',?,?,?)",
                       (tid, "[Hub wake-up] Watch #5 fired: the 2 min timer elapsed.\nYour note when arming it: "
                             "check the sweep\nInspect the current state and continue. To keep waiting, register a new wait.",
                        time.time(), "wake-1"))
        return tid, job

    def test_multi_segment_turn_reads_in_order_with_protocol_chips_and_session_notes(self):
        tid, job = self.story_thread()
        self.open_thread(tid)
        page = self.page
        reply = page.locator(".agent-message.assistant").last
        reply.wait_for()
        story = reply.locator(".msg-story")
        story.wait_for()
        # Every text segment is visible in order inside the reply, without expanding anything.
        text = reply.locator(".msg-text").inner_text()
        first, second, last = (text.index("First segment"), text.index("Second segment"), text.index("Final answer"))
        self.assertLess(first, second)
        self.assertLess(second, last)
        self.assertTrue(reply.get_by_text("Second segment", exact=False).is_visible())
        # Table columns never wrap letter by letter, even next to a very wide column.
        head = reply.locator(".md-table th").first.bounding_box()
        cell = reply.locator(".md-table td").first.bounding_box()
        self.assertGreater(head["width"], 60)
        self.assertGreater(cell["width"], 60)
        # A linked metric tile is one quiet link: nothing inside is underlined, a chip names the target.
        tile = reply.locator("a.rich-metric")
        tile.wait_for()
        self.assertEqual(tile.get_attribute("href"), "#log/1")
        self.assertEqual(tile.locator(".rich-metric-go").inner_text(), "log#1")
        self.assertEqual(tile.evaluate("""a => [a, ...a.querySelectorAll('*')].map(n => getComputedStyle(n).textDecorationLine)
            .filter(v => v !== 'none')"""), [])
        steps = story.locator(".story-steps")
        self.assertEqual(steps.count(), 1)
        self.assertIn("Read 1 file, ran 1 command", steps.inner_text())
        self.assertIsNone(steps.get_attribute("open"))
        steps.locator("summary").click()
        self.wait_until(lambda: "python summarise.py" in steps.inner_text())
        # Hub protocol lines become chips; the raw text stays behind a disclosure.
        self.assertNotIn("TASK_STATUS", text)
        self.assertNotIn("LOG: none", text)
        self.assertNotIn("log-json", text)
        chips = reply.locator(".hub-protocol .proto-chip").all_inner_texts()
        self.assertEqual(chips, ["Research Log: Top-k matcher ablation", "Research Log: none — engineering only", "Task: done"])
        self.assertFalse(reply.locator(".proto-raw").is_visible())
        reply.locator(".hub-protocol > summary").click()
        self.assertIn("TASK_STATUS: DONE", reply.locator(".proto-raw").inner_text())
        # Startup chatter collapses into one quiet line.
        activity = page.locator(".agent-activity").first
        activity.locator("summary").first.click()
        notes = activity.locator(".session-notes")
        self.assertEqual(notes.count(), 1)
        self.assertRegex(notes.inner_text(), r"Session notes · [67]\b")
        self.assertIn("hub MCP blocked by policy", notes.inner_text())
        self.assertIsNone(notes.get_attribute("open"))
        self.assertFalse(activity.locator(".agent-event", has_text="Connectors").is_visible())
        self.assertEqual(activity.locator(":scope .agent-events > .agent-event", has_text="Matched to").count(), 0)
        notes.locator("summary").click()
        notes.scroll_into_view_if_needed()
        self.shot("12-session-notes")
        notes.locator("summary").click()
        # Hub wake-ups are labelled as the hub, not the operator.
        wake = page.locator(".agent-message.is-hub")
        self.assertEqual(wake.locator(".msg-author").inner_text().split("\n")[0].strip()[:3], "Hub")
        self.assertNotIn("You", wake.locator(".msg-author").inner_text())
        self.assertIn("Watch #5 fired", wake.inner_text())
        self.assertFalse(wake.get_by_text("To keep waiting", exact=False).is_visible())
        self.assertEqual(wake.locator(".msg-avatar.is-hub").count(), 1)
        page.locator(".agent-activity").first.locator("summary").first.click()
        reply.locator(".hub-protocol > summary").click()
        wake.scroll_into_view_if_needed()
        self.shot("10-multi-segment-story")

    def test_context_meter_follows_live_usage(self):
        tid, job = self.seed()
        self.open_thread(tid)
        meter = self.page.locator(".ctx-meter")
        self.wait_until(lambda: meter.inner_text().strip() == "64k / 200k")
        self.store.record(job, "usage", "usage", text="91000 / 200000 tokens", data={"used": 91000, "size": 200000})
        self.wait_until(lambda: meter.inner_text().strip() == "91k / 200k")
        time.sleep(0.05)
        self.store.set_snapshot(tid, context={"used": 120500, "size": 200000, "at": time.time()})
        self.wait_until(lambda: meter.inner_text().strip() == "121k / 200k")
        self.assertIn("60% used", meter.get_attribute("aria-label"))

    def test_approval_card_names_files_command_and_change(self):
        tid, job = self.seed()
        path = "/work/proj/summary.txt"
        self.store.create_approval(job, "permission", "toolu_create", {
            "toolCall": {"toolCallId": "toolu_create", "title": "Create file", "kind": "edit", "status": "pending",
                         "rawInput": {"fileName": path, "diff": f"\ndiff --git a{path} b{path}\ncreate file mode 100644\n"
                                      f"--- a/dev/null\n+++ b{path}\n@@ -1,0 +1,2 @@\n+e2e summary\n+second line\n"},
                         "locations": [{"path": path}]},
            "options": [{"optionId": "allow_once", "name": "Allow once", "kind": "allow_once"},
                        {"optionId": "reject_once", "name": "Deny", "kind": "reject_once"}]})
        self.store.create_approval(job, "permission", "toolu_exec", {
            "toolCall": {"toolCallId": "toolu_exec", "title": "python bench.py --pairs 500", "kind": "execute",
                         "status": "pending", "rawInput": {"command": "python bench.py --pairs 500", "commands": ["python"]}},
            "options": [{"optionId": "allow_once", "name": "Allow once", "kind": "allow_once"}]})
        self.open_thread(tid)
        page = self.page
        cards = page.locator(".approval-card.type-permission")
        self.wait_until(lambda: cards.count() == 2)
        create = cards.nth(0)
        # The call has not run yet, so the card asks in the imperative.
        self.assertIn("Create summary.txt", create.locator(".approval-subject").inner_text())
        self.assertIn("Run python bench.py", cards.nth(1).locator(".approval-subject").inner_text())
        self.assertIn(path, create.locator(".approval-paths").inner_text())
        self.assertIn("+2 −0", create.locator(".approval-diffsum").inner_text())
        self.assertEqual(create.locator(".diff-line.is-add").count(), 2)
        command = cards.nth(1)
        self.assertEqual(command.locator(".approval-command").inner_text(), "python bench.py --pairs 500")
        self.assertEqual(command.locator(".approval-desc").count(), 0)
        create.scroll_into_view_if_needed()
        self.shot("11-approval-details")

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


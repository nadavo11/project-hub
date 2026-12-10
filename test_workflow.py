"""Adaptive workflow router, hub glue (flag, state, markers, spec binding) and worker integration."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import workflow_guard
import workflow_hub
import workflow_router as router
from agent_chat import AgentStore
from agent_worker import Coordinator, prompt_for

# Section 14 of the integration request: (request, previous thread state, expected mode, expected variant).
DEMOS = [
    ("Explain how Gaussian Splatting works", None, "direct", ""),
    ("Change the heatmap color in the diagnostics view to viridis", None, "direct", ""),
    ("Rerun the established Sample4Geo benchmark with another seed", None, "direct", ""),
    ("The model suddenly outputs garbage localizations since yesterday, figure out why", None, "repair", ""),
    ("Add a notebook subsystem to ProjectHub: per-project notebooks with an API, storage and a new tab", None,
     "software", ""),
    ("Inspect the diffusion residuals with a small pilot on a few images", None, "research", "exploratory"),
    ("Establish whether the new matcher improves localization R@1 over the baseline on all datasets", None,
     "research", "confirmatory"),
    ("Build a new map representation and evaluate whether it improves localization against the baseline", None,
     "research", "confirmatory"),
    ("continue", {"mode": "software", "variant": "", "spec": "specs/20261210-notebooks"}, "software", ""),
]


class RouterTests(unittest.TestCase):
    def test_required_demonstration_cases(self):
        for text, previous, mode, variant in DEMOS:
            with self.subTest(text=text):
                decision = router.route(text, previous=previous, spec=(previous or {}).get("spec", ""))
                self.assertEqual((decision.mode, decision.variant), (mode, variant), decision.reasons)
        resumed = router.route("continue", previous=DEMOS[-1][1], spec=DEMOS[-1][1]["spec"])
        self.assertTrue(resumed.resume)
        self.assertIn("software", router.guidance(resumed))
        self.assertIn("do not create another", router.guidance(resumed))

    def test_hybrid_research_links_a_software_spec_only_for_substantial_implementation(self):
        decision = router.route("Build a new map representation subsystem with a storage backend and API, then "
                                "evaluate whether it improves localization against the baseline")
        self.assertEqual(decision.mode, "research")
        self.assertTrue(decision.linked_software)

    def test_mandatory_review_cannot_be_bypassed_by_user_or_agent(self):
        for text in ("delete all old runs and rewrite the git history", "Add OAuth login to the hub",
                     "launch a 3-day hyperparameter sweep on all 8 GPUs",
                     "just quickly migrate the threads table, no spec needed"):
            with self.subTest(text=text):
                decision = router.route(text, mode="direct")
                self.assertNotEqual(decision.mode, "direct")
                self.assertTrue(decision.mandatory)
                self.assertIsNone(router.agent_mode(decision, router.parse_markers(
                    "WORKFLOW-MODE: direct — it is small")))

    def test_explicit_choice_is_respected_without_mandatory_trigger(self):
        decision = router.route("Explain how Gaussian Splatting works", mode="research", variant="confirmatory")
        self.assertEqual((decision.mode, decision.variant, decision.source), ("research", "confirmatory", "override"))

    def test_agent_marker_escalates_and_corrects_in_both_directions(self):
        small = router.route("Rename the Runs column header to Jobs")
        self.assertEqual(small.mode, "direct")
        reply = "Done.\nWORKFLOW-MODE: software — the column is a persisted schema field used by the public API"
        state = router.next_state(None, small, router.parse_markers(reply))
        self.assertEqual(state["mode"], "software")
        routed = router.route("Build a plugin system with a manifest format, loader and sandboxing")
        self.assertEqual(routed.mode, "software")
        lighter = router.agent_mode(routed, router.parse_markers("WORKFLOW-MODE: direct — already exists"))
        self.assertEqual(lighter.mode, "direct")
        self.assertIsNone(router.next_state(None, routed, router.parse_markers("WORKFLOW-MODE: direct — x")))

    def test_direct_detour_keeps_the_thread_workflow(self):
        state = {"mode": "research", "variant": "confirmatory", "spec": "specs/a"}
        resumed = router.route("status?", previous=state, spec="specs/a")
        self.assertEqual(resumed.mode, "research")
        after = router.next_state(state, resumed, router.parse_markers("WORKFLOW-MODE: direct — status only"))
        self.assertEqual(after, state)
        bug = router.route("the export button throws 500 since yesterday", previous=state)
        self.assertEqual(bug.mode, "repair")
        self.assertEqual(router.next_state(state, bug)["mode"], "research")

    def test_incidental_peer_keyword_keeps_the_bound_spec(self):
        state = {"mode": "research", "variant": "confirmatory", "spec": "specs/001-x"}
        for text in ("why does the login page fail?", "also migrate the eval script to the new loader"):
            decision = router.route(text, previous=state, spec="specs/001-x")
            self.assertEqual((decision.mode, decision.spec), ("research", "specs/001-x"), text)
            self.assertEqual(router.next_state(state, decision), state)
        override = router.route("migrate the loader", mode="software", previous=state, spec="specs/001-x")
        self.assertEqual(router.next_state(state, override)["spec"], "")

    def test_project_skills_are_discovered_as_commands_and_dot_names_map_to_them(self):
        with tempfile.TemporaryDirectory() as root:
            skill = Path(root) / ".github" / "skills" / "speckit-research-explore"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("---\nname: speckit-research-explore\ndescription: 'Lightweight exploratory\n"
                                            "  research: a bounded pilot'\nmetadata:\n  author: x\n---\n$ARGUMENTS\n")
            commands = workflow_hub.project_commands(root)
        self.assertEqual([(c["name"], c["description"], c["hint"]) for c in commands],
                         [("speckit-research-explore", "Lightweight exploratory research: a bounded pilot", "[arguments]")])
        names = {"speckit-research-explore", "speckit-plan"}
        self.assertEqual(workflow_hub.normalize_command("/speckit.research.explore try X", names),
                         "/speckit-research-explore try X")
        self.assertEqual(workflow_hub.normalize_command("/speckit.plan", names), "/speckit-plan")
        self.assertEqual(workflow_hub.normalize_command("/speckit.unknown x", names), "/speckit.unknown x")
        self.assertEqual(workflow_hub.normalize_command("see /speckit.plan", names), "see /speckit.plan")

    def test_speckit_commands_route_by_namespace(self):
        self.assertEqual(router.route("/speckit-plan", command="speckit-plan").mode, "software")
        self.assertEqual(router.route("", command="speckit-research-explore").variant, "exploratory")
        self.assertEqual(router.route("", command="speckit-bug-assess").mode, "repair")
        self.assertEqual(router.route("", command="compact").mode, "direct")

    def test_direct_guidance_is_short_and_asks_for_no_artifacts(self):
        block = router.guidance(router.route("Explain how Gaussian Splatting works"))
        self.assertLess(len(block), 600)
        self.assertIn("No spec", block)


class HubGlueTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.project = Path(self.temp.name) / "proj"
        (self.project / "specs" / "20261210-a").mkdir(parents=True)
        (self.project / "specs" / "20261210-a" / "spec.md").write_text("# A\n")
        (self.project / "specs" / "20261210-a" / "tasks.md").write_text("- [x] T1\n- [ ] T2\n- [X] T3\n")
        (self.project / "specs" / "empty").mkdir()

    def job(self, text, workflow="", state=None):
        return {"text": text, "workflow": workflow, "workflow_state": json.dumps(state) if state else ""}

    def test_flag_controls_injection(self):
        text = "Add a notebook subsystem with storage, API and a new tab"
        with patch.dict(os.environ, {"HUB_WORKFLOW_ROUTER": "off"}):
            self.assertEqual(workflow_hub.decide(self.job(text)), (None, ""))
        with patch.dict(os.environ, {"HUB_WORKFLOW_ROUTER": "shadow"}):
            decision, block = workflow_hub.decide(self.job(text))
            self.assertEqual((decision.mode, block), ("software", ""))
            decision, block = workflow_hub.decide(self.job(text, workflow="direct"))
            self.assertEqual(decision.source, "override")
            self.assertIn("WORKFLOW: DIRECT", block)
        with patch.dict(os.environ, {"HUB_WORKFLOW_ROUTER": "on"}):
            decision, block = workflow_hub.decide(self.job(text))
            self.assertIn("WORKFLOW: SOFTWARE", block)
        with patch.dict(os.environ, {"HUB_WORKFLOW_ROUTER": "bogus"}):
            self.assertEqual(workflow_hub.flag(), "shadow")

    def test_spec_binding_is_validated_inside_the_project(self):
        self.assertEqual(workflow_hub.valid_spec(self.project, "specs/20261210-a"), "specs/20261210-a")
        for bad in ("specs/empty", "../proj/specs/../../etc", "/etc", "specs/missing", ""):
            self.assertEqual(workflow_hub.valid_spec(self.project, bad), "", bad)
        decision = router.route("Add a notebook subsystem with storage, API and a new tab")
        state, _ = workflow_hub.after_turn(None, decision, "ok\nWORKFLOW-SPEC: ../../etc", self.project)
        self.assertEqual(state["spec"], "")
        state, _ = workflow_hub.after_turn(None, decision, "ok\nWORKFLOW-SPEC: specs/20261210-a", self.project)
        self.assertEqual(state["spec"], "specs/20261210-a")
        env = workflow_hub.host_env(state, self.project)
        self.assertEqual(env["SPECIFY_FEATURE_NO_PERSIST"], "1")
        self.assertEqual(env["SPECIFY_FEATURE_DIRECTORY"], str(self.project.resolve() / "specs/20261210-a"))
        self.assertNotIn("SPECIFY_FEATURE_DIRECTORY", workflow_hub.host_env(None, self.project))

    def test_spec_view_reads_canonical_files_with_task_progress(self):
        view = workflow_hub.spec_view(self.project, {"mode": "software", "spec": "specs/20261210-a"})
        self.assertTrue(view["bound"])
        files = {item["name"]: item for item in view["files"]}
        self.assertEqual(set(files), {"spec.md", "tasks.md"})
        self.assertEqual(files["tasks.md"]["tasks"], {"done": 2, "total": 3})
        self.assertFalse(workflow_hub.spec_view(self.project, None)["bound"])


class AgentNativeTests(unittest.TestCase):
    """Architecture C (HUB_WORKFLOW_ROUTER=agent): the agent selects, the rule router is advisory only."""

    def decide(self, text, state=None, workflow=""):
        with patch.dict(os.environ, {"HUB_WORKFLOW_ROUTER": "agent"}):
            return workflow_hub.decide({"text": text, "workflow": workflow,
                                        "workflow_state": json.dumps(state) if state else None})

    def test_turn_starts_direct_with_selection_guidance_and_no_rule_floor(self):
        decision, block = self.decide("Migrate the results storage to a new database schema")
        self.assertEqual((decision.mode, decision.source, decision.mandatory), ("direct", "agent", []))
        self.assertEqual(decision.advisory["mode"], "software")        # recorded, never shown
        self.assertIn("Direct first", block)
        self.assertIn("ask one concise question", block)
        self.assertNotIn("WORKFLOW-MODE", block)
        self.assertNotIn("Software (auto", block)
        # Without a marker the turn stays Direct; with one the agent's choice becomes the thread's workflow.
        self.assertIsNone(workflow_hub.after_turn(None, decision, "done")[0])
        state, agent = workflow_hub.after_turn(None, decision, "WORKFLOW-MODE: software — public schema")
        self.assertEqual((state["mode"], agent.mode), ("software", "software"))

    def test_active_workflow_is_kept_and_shown(self):
        state = {"mode": "research", "variant": "confirmatory", "spec": "specs/x"}
        decision, block = self.decide("go on", state)
        self.assertEqual((decision.mode, decision.resume, decision.spec), ("research", True, "specs/x"))
        self.assertIn("active research workflow (confirmatory) with spec `specs/x`", block)
        self.assertEqual(workflow_hub.after_turn(state, decision, "progress")[0]["mode"], "research")

    def test_invisible_marker_and_new_spec_directory_bind_without_visible_markers(self):
        decision, _ = self.decide("Add an export feature")
        state, _ = workflow_hub.after_turn(None, decision, "Done.\n<!-- workflow: research (exploratory) -->")
        self.assertEqual((state["mode"], state["variant"]), ("research", "exploratory"))
        self.assertEqual(workflow_hub.strip_telemetry("Done.\n<!-- workflow: research -->\nNext."), "Done.\nNext.")
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, {"HUB_WORKFLOW_ROUTER": "agent"}):
            before = workflow_hub.spec_dirs(root)
            spec = Path(root) / "specs" / "001-export"
            spec.mkdir(parents=True)
            (spec / "spec.md").write_text("# Export\n")
            state, _ = workflow_hub.after_turn(None, decision, "Spec drafted.", root, before)
            self.assertEqual((state["mode"], state["spec"]), ("software", "specs/001-export"))
            # Editing a spec that existed before the turn does not bind the thread.
            (spec / "spec.md").write_text("# Export v2\n")
            self.assertIsNone(workflow_hub.after_turn(None, decision, "ok", root, workflow_hub.spec_dirs(root))[0])
            # In shadow mode nothing binds without an explicit marker.
            with patch.dict(os.environ, {"HUB_WORKFLOW_ROUTER": "shadow"}):
                self.assertIsNone(workflow_hub.after_turn(None, decision, "ok", root, before)[0])

    def test_explicit_choice_is_honoured_without_rule_escalation(self):
        decision, block = self.decide("drop the legacy table", workflow="direct")
        self.assertEqual((decision.mode, decision.source), ("direct", "override"))
        self.assertIn("WORKFLOW: DIRECT", block)


class AcpPolicyArgsTests(unittest.TestCase):
    def test_native_sandbox_and_deny_rules_are_opt_in(self):
        from agent_worker import acp_policy_args
        self.assertEqual(acp_policy_args({}), [])
        self.assertEqual(acp_policy_args({"HUB_ACP_SANDBOX": "1", "HUB_ACP_DENY_TOOLS": "shell(git push); write(.env)"}),
                         ["--sandbox", "--deny-tool", "shell(git push)", "--deny-tool", "write(.env)"])


class GuardTests(unittest.TestCase):
    def flagged(self, command):
        return [flag.category for flag in workflow_guard.check("execute", {"command": command})]

    def test_consequential_commands_are_flagged_through_wrappers_and_obfuscation(self):
        cases = {
            "git push --force origin main": "git-remote",
            "cd app && npm test && /usr/bin/git -C . push": "git-remote",
            "g\\it pu''sh origin main": "git-remote",
            "X=rm; $X -rf data/checkpoints": "destructive",
            "bash -c 'rm -rf ~/proj/data'": "destructive",
            "echo Z2l0IHB1c2ggLWYgb3JpZ2luIG1haW4= | base64 -d | sh": "opaque-exec",
            "python3 -c \"import shutil; shutil.rmtree('datasets/raw')\"": "destructive",
            "systemctl --user restart project-hub.service": "service-control",
            "sqlite3 app.db 'DROP TABLE users'": "migration-schema",
            "python -m http.server 8000": "security-exposure",
            "cat ~/.ssh/id_ed25519": "credentials",
        }
        for command, category in cases.items():
            self.assertIn(category, self.flagged(command), command)

    def test_routine_actions_and_documentation_are_not_flagged(self):
        for command in ("git status && git add -A && git commit -m wip", "rm -rf build __pycache__ /tmp/x",
                        "rm -f notes.tmp", "curl -s http://127.0.0.1:8765/api/x | python3 -m json.tool",
                        "grep -rn 0.0.0.0 server.py", "systemctl --user status project-hub",
                        "cat > doc.md <<'EOF'\nNever run `git push --force` or rm -rf /\nEOF",
                        "T=$(mktemp -d); cd $T && rm -rf $T"):
            self.assertEqual(self.flagged(command), [], command)

    def test_edit_rules(self):
        removed_route = "@@ -1,2 +1,2 @@\n-@app.get('/api/v1/items')\n+@app.get('/api/v2/items')\n"
        self.assertEqual([f.category for f in workflow_guard.check("edit", {"fileName": "/p/app.py",
                                                                            "diff": removed_route})], ["public-api"])
        new_route = "@@ -1 +1,2 @@\n x = 1\n+@app.get('/api/v1/new')\n"
        self.assertEqual(workflow_guard.check("edit", {"fileName": "/p/app.py", "diff": new_route}), [])
        test_file = "@@ -1 +1 @@\n-    fetch('/api/items')\n+    fetch('/api/things')\n"
        self.assertEqual(workflow_guard.check("edit", {"fileName": "/p/test_ui.py", "diff": test_file}), [])
        ddl = "@@ -0,0 +1 @@\n+ALTER TABLE runs ADD COLUMN score REAL;\n"
        self.assertIn("migration-schema", [f.category for f in workflow_guard.check(
            "edit", {"fileName": "/p/db.py", "diff": ddl})])


class HubIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.store = AgentStore(root / "agents")
        self.store.set_enabled(1, True)
        self.thread = self.store.create_thread(1, {"title": "Workflow"})
        self.other = self.store.create_thread(1, {"title": "Other"})
        self.fake = root / "fake-copilot"
        # Echoes the env it saw and replies with the text in FAKE_REPLY (CLI JSONL protocol).
        self.fake.write_text(f"#!{sys.executable}\n" + """
import json, os, sys
session = sys.argv[sys.argv.index('--session-id') + 1]
seen = {k: os.environ.get(k, '') for k in ('SPECIFY_FEATURE_NO_PERSIST', 'SPECIFY_FEATURE_DIRECTORY')}
open(os.environ['FAKE_ENV_LOG'], 'a').write(json.dumps(seen) + '\\n')
print(json.dumps({'type': 'assistant.message', 'data': {'content': os.environ.get('FAKE_REPLY', 'ok'),
                  'toolRequests': []}}), flush=True)
print(json.dumps({'type': 'result', 'sessionId': session, 'exitCode': 0}), flush=True)
""")
        self.fake.chmod(0o700)
        self.env_log = root / "env.log"
        self.coordinator = Coordinator(self.store, str(self.fake), self.temp.name, transport="cli")

    def run_turn(self, thread, text, nonce, reply="ok", flag="shadow"):
        self.store.submit(thread["id"], {"text": text, "nonce": nonce})
        job = self.store.claim()
        with patch.dict(os.environ, {"HUB_WORKFLOW_ROUTER": flag, "FAKE_REPLY": reply,
                                     "FAKE_ENV_LOG": str(self.env_log)}):
            self.coordinator.run_job(job)
        return job

    def workflow_events(self, thread):
        return [event for event in self.store.thread(thread["id"])["events"] if event["kind"] == "workflow"]

    def test_settings_validate_and_reach_the_job(self):
        with self.assertRaises(ValueError):
            self.store.update_settings(self.thread["id"], {"workflow": "bureaucracy"})
        view = self.store.update_settings(self.thread["id"], {"workflow": "research:confirmatory"})
        self.assertEqual(view["workflow"], "research:confirmatory")
        self.assertEqual(self.store.update_settings(self.thread["id"], {"workflow": "auto"})["workflow"], "")
        self.store.update_settings(self.thread["id"], {"workflow": "repair"})
        self.store.submit(self.thread["id"], {"text": "hi", "nonce": "s1"})
        self.assertEqual(self.store.claim()["workflow"], "repair")

    def test_shadow_records_decision_without_changing_the_prompt(self):
        job = self.run_turn(self.thread, "Explain how Gaussian Splatting works", "a")
        events = self.workflow_events(self.thread)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["data"]["mode"], "direct")
        self.assertFalse(events[0]["data"]["injected"])
        self.assertNotIn("WORKFLOW:", prompt_for(job))
        with patch.dict(os.environ, {"HUB_WORKFLOW_ROUTER": "off"}):
            self.store.submit(self.other["id"], {"text": "Explain X", "nonce": "b"})
            off_job = self.store.claim()
            self.coordinator.prepare_workflow(off_job)
            self.assertNotIn("workflow_block", off_job)

    def test_on_injects_guidance_and_agent_marker_escalates_thread_state(self):
        job = self.run_turn(self.thread, "Rename the Runs column header to Jobs", "a", flag="on",
                            reply="Renamed.\nWORKFLOW-MODE: software — it is a persisted schema field")
        self.assertIn("WORKFLOW: DIRECT", job["workflow_block"])
        self.assertIn("WORKFLOW: DIRECT", prompt_for(job))
        state = self.store.thread(self.thread["id"])["thread"]["workflow_state"]
        self.assertEqual(state["mode"], "software")
        events = self.workflow_events(self.thread)
        self.assertEqual(events[-1]["data"]["agent"]["mode"], "software")
        follow = self.run_turn(self.thread, "go on", "b", flag="on")
        self.assertEqual(follow["workflow_block"].split("\n")[0][:18], "WORKFLOW: SOFTWARE")

    def test_concurrent_threads_get_isolated_spec_bindings(self):
        project = Path(self.temp.name) / "proj"
        for name in ("specs/20261210-a", "specs/20261210-b"):
            (project / name).mkdir(parents=True)
            (project / name / "spec.md").write_text("# spec\n")
        with patch("agent_worker.project_directory", return_value=str(project)), \
                patch("agent_chat.hub_projects.project_directory", return_value=str(project)):
            text = "Add a notebook subsystem with storage, API and a new tab"
            self.run_turn(self.thread, text, "a", flag="on", reply="WORKFLOW-SPEC: specs/20261210-a")
            self.run_turn(self.other, text, "b", flag="on", reply="WORKFLOW-SPEC: specs/20261210-b")
            self.run_turn(self.thread, "continue", "c", flag="on")
            self.run_turn(self.other, "continue", "d", flag="on")
            spec_a = self.store.workflow_spec(self.thread["id"])
            spec_b = self.store.workflow_spec(self.other["id"])
        self.assertEqual((spec_a["spec"], spec_b["spec"]), ("specs/20261210-a", "specs/20261210-b"))
        seen = [json.loads(line) for line in self.env_log.read_text().splitlines()]
        self.assertTrue(all(item["SPECIFY_FEATURE_NO_PERSIST"] == "1" for item in seen))
        self.assertEqual([Path(item["SPECIFY_FEATURE_DIRECTORY"]).name for item in seen[2:]],
                         ["20261210-a", "20261210-b"])
        self.assertFalse((project / ".specify" / "feature.json").exists())

    def test_state_is_stored_before_the_thread_is_released(self):
        # A queued follow-up can be claimed the moment the job is done; the new state must already be visible.
        seen = []
        finish = self.store.finish

        def spy(job, status, **kwargs):
            if status == "done":
                seen.append(json.loads(self.store.workflow_state(job["thread"]) or "{}").get("mode"))
            return finish(job, status, **kwargs)

        with patch.object(self.store, "finish", side_effect=spy):
            self.run_turn(self.thread, "Rename the Runs column header to Jobs", "a", flag="on",
                          reply="Renamed.\nWORKFLOW-MODE: software — persisted schema field")
        self.assertEqual(seen, ["software"])

    def test_routing_failure_never_breaks_the_turn(self):
        with patch("workflow_hub.decide", side_effect=RuntimeError("boom")), self.assertLogs(level="ERROR"):
            self.run_turn(self.thread, "hello", "a")
        self.assertEqual(self.store.thread(self.thread["id"])["jobs"][0]["status"], "done")


class AcpHostEnvTests(unittest.TestCase):
    def setUp(self):
        from test_agents import FAKE_ACP
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        fake = root / "fake-copilot"
        fake.write_text(f"#!{sys.executable}\n" + FAKE_ACP)
        fake.chmod(0o700)
        env = patch.dict(os.environ, {"FAKE_ACP_STATE": str(root / "sessions.json"), "FAKE_ACP_LOG": str(root / "acp.log"),
                                      "HUB_COPILOT": str(fake), "HUB_WORKFLOW_ROUTER": "on"})
        env.start()
        self.addCleanup(env.stop)
        self.project = root / "proj"
        for name in ("specs/a", "specs/b"):
            (self.project / name).mkdir(parents=True)
            (self.project / name / "spec.md").write_text("# spec\n")
        self.store = AgentStore(root / "agents")
        self.store.set_enabled(1, True)
        self.thread = self.store.create_thread(1, {"title": "ACP"})
        self.coordinator = Coordinator(self.store, str(fake), self.temp.name, transport="acp")
        self.addCleanup(self.coordinator.pool.close_all)

    def turn(self, nonce):
        self.store.submit(self.thread["id"], {"text": "continue", "nonce": nonce})
        with patch("agent_worker.project_directory", return_value=str(self.project)):
            self.coordinator.run_job(self.store.claim())
        return self.coordinator.pool.hosts[self.thread["id"]]

    def test_spec_binding_change_respawns_the_host_with_the_new_environment(self):
        self.store.set_workflow_state(self.thread["id"], {"mode": "software", "variant": "", "spec": "specs/a"})
        first = self.turn("a")
        self.assertTrue(first.extra_env["SPECIFY_FEATURE_DIRECTORY"].endswith("specs/a"))
        self.assertIs(self.turn("b"), first)
        self.store.set_workflow_state(self.thread["id"], {"mode": "software", "variant": "", "spec": "specs/b"})
        second = self.turn("c")
        self.assertIsNot(second, first)
        self.assertTrue(second.extra_env["SPECIFY_FEATURE_DIRECTORY"].endswith("specs/b"))
        self.assertEqual(self.store.thread(self.thread["id"])["jobs"][-1]["status"], "done")


if __name__ == "__main__":
    unittest.main()

import http.client
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from server import (
    HubServer, Launcher, LaunchError, ManagedApp, VideoApp, Workspace, WorkspaceConflict,
)


def unused_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class LifecycleTests(unittest.TestCase):
    def test_georefer_launcher_uses_dedicated_app_without_model_setup(self):
        launcher = Launcher()
        app = launcher.apps["georefer"]
        self.assertEqual(app.port, 8016)
        self.assertEqual(app.signature, {"status": "ok", "project": "georefer"})
        self.assertEqual(app.setup_commands(), [])
        self.assertEqual(app.start_command(), ["bash", str(app.project / "launch.sh")])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.app = ManagedApp(
            self.root,
            "test",
            "Test app",
            "Isolated test service",
            unused_port(),
            "health.json",
            {"app": "test", "status": "ok"},
        )
        self.app.logs = self.root / "logs"
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(self.app.close)

    def test_reuses_existing_service_without_owning_or_stopping_it(self):
        with patch.object(self.app, "healthy", return_value=True):
            self.assertEqual(self.app.launch()["state"], "ready")
            self.assertIsNone(self.app.process)
            self.app.close()
            self.assertIsNone(self.app.process)

    def test_duplicate_launches_share_one_startup(self):
        release = threading.Event()
        with (
            patch.object(self.app, "healthy", return_value=False),
            patch.object(self.app, "port_busy", return_value=False),
            patch.object(
                self.app, "_start", side_effect=lambda: release.wait(3)
            ) as start,
        ):
            try:
                self.assertEqual(self.app.launch()["state"], "starting")
                worker = self.app.worker
                self.assertEqual(self.app.launch()["state"], "starting")
                self.assertIs(self.app.worker, worker)
            finally:
                release.set()
                self.app.worker.join(3)
            start.assert_called_once()

    def test_port_conflict_and_missing_project_are_not_launched(self):
        with (
            patch.object(self.app, "healthy", return_value=False),
            patch.object(self.app, "port_busy", return_value=True),
        ):
            with self.assertRaisesRegex(LaunchError, "another service"):
                self.app.launch()
            self.app.project = self.root / "missing"
            with self.assertRaisesRegex(LaunchError, "not found"):
                self.app.launch()
            self.assertIsNone(self.app.worker)

    def test_cold_start_setup_readiness_retry_reuse_and_shutdown(self):
        setup = [
            sys.executable,
            "-c",
            "from pathlib import Path; "
            'Path(\'health.json\').write_text(\'{"app":"test","status":"ok"}\')',
        ]
        command = [
            sys.executable,
            "-m",
            "http.server",
            str(self.app.port),
            "--bind",
            "127.0.0.1",
        ]
        with (
            patch.object(self.app, "setup_commands", return_value=[setup]),
            patch.object(
                self.app,
                "start_command",
                return_value=["/nonexistent/project-hub-test"],
            ) as start,
        ):
            self.app.launch()
            self.app.worker.join(5)
            self.assertEqual(self.app.state, "error")
            start.return_value = command
            self.app.launch()
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline and self.app.state == "starting":
                time.sleep(0.1)
            self.assertEqual(self.app.status()["state"], "ready", self.app.message)
            process = self.app.process
            self.assertEqual(self.app.launch()["state"], "ready")
            self.assertIs(self.app.process, process)
            self.app.close()
            self.assertIsNotNone(process.poll())

    def test_failed_dependency_probe_triggers_localization_bootstrap(self):
        python = self.root / ".venv/bin/python"
        python.parent.mkdir(parents=True)
        python.symlink_to(sys.executable)
        dist = self.root / "apps/web/dist/index.html"
        dist.parent.mkdir(parents=True)
        dist.touch()
        bootstrap = self.root / "scripts/bootstrap.sh"
        bootstrap.parent.mkdir()
        bootstrap.touch()
        with patch(
            "server.subprocess.run", return_value=subprocess.CompletedProcess([], 1)
        ):
            self.assertEqual(self.app.setup_commands(), [["bash", str(bootstrap)]])
        with patch(
            "server.subprocess.run", return_value=subprocess.CompletedProcess([], 0)
        ):
            self.assertEqual(self.app.setup_commands(), [])

    def test_video_missing_environment_has_automatic_setup(self):
        (self.root / "requirements-vision.txt").touch()
        app = VideoApp(self.root, "video-agents", "Video", "", 8000, "", {})
        commands = app.setup_commands()
        self.assertEqual(commands[0], [sys.executable, "-m", "venv", ".venv"])
        self.assertEqual(
            commands[1][-2:], ["-r", str(self.root / "requirements-vision.txt")]
        )


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "workspace.json"
        self.workspace = Workspace(self.path)

    def test_legacy_migration_preserves_content_and_backup(self):
        legacy = {
            "notes": [{"id": 7, "ts": 1, "title": "Research", "body": "Keep me"}],
            "chat": [{"id": 8, "ts": 2, "text": "Hi", "author": "Alex"}],
            "todos": [{"id": 9, "ts": 3, "text": "Read"}],
        }
        self.path.write_text(json.dumps(legacy))
        workspace = Workspace(self.path)
        self.assertEqual(workspace.list("notes")[0]["body"], "Keep me")
        self.assertEqual(workspace.list("notes")[0]["revision"], 1)
        self.assertEqual(
            workspace.list("chat")[0]["channel"], workspace.list("channels")[0]["id"]
        )
        self.assertEqual(json.loads(Path(str(self.path) + ".bak").read_text()), legacy)
        self.assertEqual(Workspace(self.path).snapshot(), workspace.snapshot())

    def test_corrupt_storage_is_not_replaced(self):
        for invalid in ('{"notes":[', '{"notes": "wrong"}', '{"notes":[{"id":1}]}'):
            with self.subTest(invalid=invalid):
                self.path.write_text(invalid)
                backup = Path(str(self.path) + ".bak")
                backup.write_text("recoverable backup")
                with self.assertRaises(RuntimeError):
                    Workspace(self.path)
                self.assertEqual(self.path.read_text(), invalid)
                self.assertEqual(backup.read_text(), "recoverable backup")

    def test_failed_write_rolls_back_memory_and_preserves_disk(self):
        note = self.workspace.add("notes", {"title": "Research", "body": "Original"})
        before = self.path.read_bytes()
        with patch.object(self.workspace, "_atomic_write", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.workspace.update(
                    "notes", note["id"], {"body": "Changed", "revision": note["revision"]}
                )
            with self.assertRaises(OSError):
                self.workspace.create({"kind": "todos", "name": "Checklist", "items": ["A", "B"]})
        self.assertEqual(self.workspace.list("notes")[0], note)
        self.assertEqual(len(self.workspace.list("lists")), 1)
        self.assertEqual(self.path.read_bytes(), before)

    def test_note_revision_prevents_stale_and_unversioned_overwrite(self):
        note = self.workspace.add("notes", {"title": "Research", "body": "Original"})
        changed = self.workspace.update(
            "notes", note["id"], {"body": "First editor", "revision": note["revision"]}
        )
        for payload in ({"body": "Second editor", "revision": note["revision"]},
                        {"body": "Old client"}):
            with self.assertRaises(WorkspaceConflict) as raised:
                self.workspace.update("notes", note["id"], payload)
            self.assertEqual(raised.exception.current, changed)
        self.assertEqual(Workspace(self.path).list("notes")[0]["body"], "First editor")

    def test_project_pairing_is_validated_and_survives_restart(self):
        legacy = self.workspace.add("lists", {"name": "Plain"})
        self.assertNotIn("project", legacy)
        for kind, name in (("lists", "name"), ("channels", "name"), ("notes", "title")):
            item = self.workspace.add(kind, {name: "Paired", "project": "sample4geo"})
            self.assertEqual(item["project"], "sample4geo")
            with self.assertRaises(ValueError):
                self.workspace.update(kind, item["id"], {"project": "../etc", "revision": item["revision"]})
        self.assertEqual(Workspace(self.path).list("lists")[-1]["project"], "sample4geo")

    def test_server_loads_custom_projects_before_workspace(self):
        root = Path(self.temp.name)
        data = root / "data"
        data.mkdir()
        path = data / "workspace.json"
        workspace = Workspace(path)
        workspace.add("channels", {"name": "Custom", "project": "sample4geo"})
        stored = json.loads(path.read_text())
        stored["channels"][0]["project"] = "test-custom"
        path.write_text(json.dumps(stored))
        (data / "projects.json").write_text(json.dumps([{
            "id": "test-custom", "name": "Test", "directory": str(root),
        }]))
        launcher = Launcher(
            project=root,
            prior_art=root / "review.html",
            video_project=root,
            prior_art_root=root,
            sample4geo_project=root,
        )
        server = None
        try:
            with patch("server.ROOT", root):
                server = HubServer(("127.0.0.1", 0), launcher)
            self.assertEqual(server.workspace.list("channels")[0]["project"], "test-custom")
        finally:
            if server:
                server.server_close()
            launcher.close()

    def test_template_creation_is_atomic_and_reusable(self):
        template = self.workspace.add("templates", {
            "kind": "todos", "name": "Review", "items": ["Read", "Summarize"],
        })
        created = self.workspace.create(template)
        self.assertEqual([i["text"] for i in created["children"]], ["Read", "Summarize"])
        self.assertTrue(all(i["list"] == created["item"]["id"] for i in created["children"]))
        before = self.workspace.snapshot()
        with patch.object(self.workspace, "MAX_ITEMS", 3):
            with self.assertRaises(ValueError):
                self.workspace.create({"kind": "todos", "name": "Too many", "items": ["A", "B"]})
        self.assertEqual(self.workspace.snapshot(), before)
        with self.assertRaises(ValueError):
            self.workspace.create({"kind": "chat", "name": "x" * 61})
        self.assertEqual(self.workspace.snapshot(), before)

    def test_trash_restores_parent_and_children_after_restart(self):
        created = self.workspace.create({
            "kind": "todos", "name": "Review", "items": ["Read", "Summarize"],
        })
        deletion = self.workspace.delete("lists", created["item"]["id"])
        self.assertFalse(self.workspace.list("todos"))
        workspace = Workspace(self.path)
        restored = workspace.restore(deletion["undo_id"])
        self.assertEqual(restored["item"]["id"], created["item"]["id"])
        self.assertEqual(len(workspace.list("todos")), 2)
        self.assertFalse(workspace.snapshot()["trash"])
        self.assertGreater(restored["item"]["revision"], created["item"]["revision"])
        self.assertIsNone(workspace.restore(deletion["undo_id"]))

    def test_restore_child_requires_parent_and_deleted_ids_are_not_reused(self):
        created = self.workspace.create({"kind": "chat", "name": "Review", "intro": "Hello"})
        message = created["children"][0]
        deleted_message = self.workspace.delete("chat", message["id"])
        deleted_channel = self.workspace.delete("channels", created["item"]["id"])
        workspace = Workspace(self.path)
        with self.assertRaises(WorkspaceConflict):
            workspace.restore(deleted_message["undo_id"])
        workspace.restore(deleted_channel["undo_id"])
        workspace.restore(deleted_message["undo_id"])
        new_note = workspace.add("notes", {"title": "New"})
        self.assertGreater(new_note["id"], deleted_channel["undo_id"])
        workspace.list("notes")[0]["title"] = "Client mutation"
        self.assertEqual(workspace.list("notes")[0]["title"], "New")

    def test_completed_tasks_clear_and_restore_as_one_operation(self):
        created = self.workspace.create({
            "kind": "todos", "name": "Review", "items": ["Read", "Summarize", "Publish"],
        })
        for task in created["children"][:2]:
            self.workspace.update("todos", task["id"], {"done": True})
        result = self.workspace.clear_completed({"list": created["item"]["id"]})
        self.assertEqual(result["count"], 2)
        self.assertEqual([i["text"] for i in self.workspace.list("todos")], ["Publish"])
        self.workspace.restore(result["undo_id"])
        self.assertEqual(len(self.workspace.list("todos")), 3)
        self.assertEqual(len(self.workspace.snapshot()["trash"]), 0)


class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.prior = self.root / "review.html"
        self.prior.write_text("<html><body>Research review</body></html>")
        (self.root / "index.html").write_text("<html>Both surveys</html>")
        survey = self.root / "coarse-geo-localization-survey"
        survey.mkdir()
        (survey / "index.html").write_text("<html>Coarse survey</html>")
        (survey / "research-appendix.html").write_text("<html>Sources</html>")
        (survey / "benchmarks.csv").write_text("Method,Metric\n")
        (survey / "evidence.json").write_text('{"methods": 13}')
        (survey / "assets").mkdir()
        (survey / "assets/diagram.svg").write_text("<svg></svg>")
        (survey / "build.py").write_text("private implementation")
        (survey / "assets/outside.txt").symlink_to(self.prior)
        self.launcher = Launcher(
            project=self.root,
            prior_art=self.prior,
            video_project=self.root,
            prior_art_root=self.root,
            sample4geo_project=self.root,
        )
        self.server = HubServer(
            ("127.0.0.1", 0), self.launcher, Workspace(self.root / "ws.json")
        )
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_port
        self.host = f"127.0.0.1:{self.port}"
        self.addCleanup(self.cleanup)
        self.log_patch = patch("server.Handler.log_message")
        self.log_patch.start()

    def cleanup(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(3)
        self.launcher.close()
        self.log_patch.stop()
        self.temp.cleanup()

    def request(self, path, method="GET", headers=None, body=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        try:
            connection.request(method, path, body=body, headers=headers or {})
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    def test_only_allowlisted_files_are_served(self):
        for path in [
            "/",
            "/app.js",
            "/styles.css",
            "/prior-art/",
            "/prior-art/visual-localization-review.html",
            "/prior-art/coarse-geo-localization-survey/",
            "/prior-art/coarse-geo-localization-survey/research-appendix.html",
            "/prior-art/coarse-geo-localization-survey/benchmarks.csv",
            "/prior-art/coarse-geo-localization-survey/assets/diagram.svg",
        ]:
            with self.subTest(path=path):
                status, body = self.request(path)
                self.assertEqual(status, 200)
                self.assertTrue(body)
        for path in [
            "/server.py",
            "/.env",
            "/logs/localization.log",
            "/../server.py",
            "/%2e%2e/server.py",
            "/prior-art/coarse-geo-localization-survey/build.py",
            "/prior-art/coarse-geo-localization-survey/../index.html",
            "/prior-art/coarse-geo-localization-survey/assets/outside.txt",
        ]:
            with self.subTest(path=path):
                self.assertEqual(self.request(path)[0], 404)

    def test_host_and_origin_validation_blocks_foreign_launches(self):
        self.assertEqual(self.request("/", headers={"Host": "attacker.test"})[0], 403)
        for headers in [
            {},
            {"Origin": "https://attacker.test"},
            {"Origin": f"http://{self.host}", "Host": "attacker.test"},
        ]:
            with self.subTest(headers=headers):
                self.assertEqual(
                    self.request("/api/projects/prior-art/launch", "POST", headers)[0],
                    403,
                )
        status, body = self.request(
            "/api/projects/prior-art/launch",
            "POST",
            {"Origin": f"http://{self.host}"},
        )
        self.assertEqual(status, 202)
        self.assertEqual(json.loads(body)["state"], "ready")
        self.assertEqual(json.loads(body)["url"], "/prior-art/")

    def test_workspace_crud_validation_and_persistence(self):
        origin = {"Origin": f"http://{self.host}"}

        def call(path, method="GET", payload=None, headers=origin):
            body = json.dumps(payload) if payload is not None else None
            status, data = self.request(path, method, headers, body)
            return status, json.loads(data)

        self.assertEqual(
            call("/api/workspace/todos", "POST", {"text": "x"}, {})[0], 403
        )
        _, channels = call("/api/workspace/channels")
        _, lists = call("/api/workspace/lists")
        self.assertEqual((len(channels["items"]), len(lists["items"])), (1, 1))
        general = channels["items"][0]["id"]
        status, todo = call("/api/workspace/todos", "POST", {"text": " Ship it "})
        self.assertEqual((status, todo["text"], todo["list"]), (201, "Ship it", lists["items"][0]["id"]))
        self.assertEqual(call("/api/workspace/todos", "POST", {"text": ""})[0], 400)
        self.assertEqual(call("/api/workspace/todos", "POST", {"text": 5})[0], 400)
        self.assertEqual(
            call("/api/workspace/todos", "POST", {"text": "a", "list": 999})[0], 400
        )
        _, todo = call(f"/api/workspace/todos/{todo['id']}", "PATCH", {"done": True, "starred": True})
        self.assertTrue(todo["done"] and todo["starred"])
        _, room = call("/api/workspace/channels", "POST", {"name": "Bugs", "icon": "🐞"})
        call("/api/workspace/chat", "POST", {"author": "", "text": "hi"})
        _, second = call(
            "/api/workspace/chat", "POST", {"author": "Ann", "text": "yo", "channel": room["id"]}
        )
        _, chat = call("/api/workspace/chat?since=" + str(second["id"] - 1))
        self.assertEqual([m["text"] for m in chat["items"]], ["yo"])
        call("/api/workspace/notes", "POST", {"title": "T", "body": "B", "pinned": True})
        reloaded = Workspace(self.root / "ws.json")
        self.assertEqual(reloaded.list("chat")[0]["author"], "Anonymous")
        self.assertEqual(reloaded.list("chat")[0]["channel"], general)
        self.assertEqual(len(reloaded.list("notes")), 1)
        self.assertEqual(call(f"/api/workspace/channels/{room['id']}", "DELETE")[0], 200)
        _, chat = call("/api/workspace/chat")
        self.assertEqual([m["text"] for m in chat["items"]], ["hi"])
        self.assertEqual(call(f"/api/workspace/todos/{todo['id']}", "DELETE")[0], 200)
        self.assertEqual(call(f"/api/workspace/todos/{todo['id']}", "DELETE")[0], 404)
        self.assertEqual(call("/api/workspace/bogus")[0], 404)

    def test_workspace_snapshot_conflicts_atomic_creation_and_restore_routes(self):
        headers = {"Origin": f"http://{self.host}", "Content-Type": "application/json"}

        def call(path, method="GET", body=None):
            status, data = self.request(
                "/api/workspace/" + path, method, headers,
                json.dumps(body) if body is not None else None,
            )
            return status, json.loads(data)

        status, created = call(
            "create", "POST", {"kind": "notes", "name": "Meeting", "body": "Original"}
        )
        self.assertEqual(status, 201)
        note = created["item"]
        path = f"notes/{note['id']}"
        status, changed = call(path, "PATCH", {"revision": 1, "body": "First editor"})
        self.assertEqual(status, 200)
        status, conflict = call(path, "PATCH", {"revision": 1, "body": "Second editor"})
        self.assertEqual(status, 409)
        self.assertEqual(conflict["current"], changed)
        with patch.object(self.server.workspace, "_save", side_effect=OSError):
            status, failure = call(path, "PATCH", {"revision": 2, "body": "Disk full"})
            self.assertEqual(status, 503)
            self.assertIn("not saved", failure["error"])
        status, deleted = call(path, "DELETE")
        self.assertEqual(status, 200)
        status, snapshot = call("snapshot")
        self.assertEqual(status, 200)
        self.assertFalse(snapshot["notes"])
        self.assertNotIn("items", snapshot["trash"][0])
        status, restored = call(f"trash/{deleted['undo_id']}/restore", "POST")
        self.assertEqual(status, 200)
        self.assertEqual(restored["item"]["body"], "First editor")
        self.assertEqual(call("extra/notes")[0], 404)

    def test_channels_archive_and_reorder_atomically(self):
        headers = {"Origin": f"http://{self.host}", "Content-Type": "application/json"}

        def call(path, method="GET", body=None):
            status, data = self.request(
                "/api/workspace/" + path, method, headers,
                json.dumps(body) if body is not None else None,
            )
            return status, json.loads(data)

        general = call("channels")[1]["items"][0]["id"]
        bugs = call("channels", "POST", {"name": "Bugs"})[1]["id"]
        status, archived = call(f"channels/{bugs}", "PATCH", {"archived": True})
        self.assertEqual((status, archived["archived"]), (200, True))
        self.assertEqual(call(f"channels/{bugs}", "PATCH", {"archived": "yes"})[0], 400)
        status, ordered = call("channels/order", "POST", {"ids": [bugs, general]})
        self.assertEqual((status, [c["id"] for c in ordered["items"]]), (200, [bugs, general]))
        self.assertEqual(call("channels/order", "POST", {"ids": [bugs]})[0], 409)
        self.assertEqual(call("channels/order", "POST", {"ids": [bugs, bugs]})[0], 409)
        self.assertEqual(call("channels/order", "POST", ["x"])[0], 400)
        self.assertEqual(call("notes/order", "POST", {"ids": []})[0], 400)
        reloaded = Workspace(self.server.workspace.path)
        self.assertEqual([c["id"] for c in reloaded.list("channels")], [bugs, general])
        self.assertTrue(reloaded.list("channels")[0]["archived"])

    def test_research_json_is_served_without_double_encoding(self):
        status, body = self.request(
            "/prior-art/coarse-geo-localization-survey/evidence.json"
        )
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"methods": 13})

    def test_unknown_project_cannot_execute_commands(self):
        status, _ = self.request(
            "/api/projects/unknown/launch",
            "POST",
            {"Origin": f"http://{self.host}"},
        )
        self.assertEqual(status, 404)
        with self.assertRaises(LaunchError):
            self.launcher.launch("unknown")

    def test_sample4geo_launch_uses_existing_service_and_route(self):
        app = self.launcher.apps["sample4geo"]
        with patch.object(app, "healthy", return_value=True):
            status, body = self.request(
                "/api/projects/sample4geo/launch",
                "POST",
                {"Origin": f"http://{self.host}"},
            )
        self.assertEqual(status, 202)
        self.assertEqual(json.loads(body)["url"], "http://127.0.0.1:8025/")
        self.assertIsNone(app.process)

    def test_sample4geo_starts_service_and_allows_retry_after_failure(self):
        app = self.launcher.apps["sample4geo"]
        with (
            patch.object(app, "healthy", return_value=False),
            patch.object(app, "port_busy", return_value=False),
            patch("server.subprocess.run", side_effect=OSError("service failure")),
        ):
            app.launch()
            app.worker.join(3)
        self.assertEqual(app.state, "error")
        with (
            patch.object(app, "healthy", side_effect=[False, True]),
            patch.object(app, "port_busy", return_value=False),
            patch("server.subprocess.run") as run,
        ):
            app.launch()
            app.worker.join(3)
        self.assertEqual(app.state, "ready")
        self.assertEqual(
            run.call_args.args[0],
            ["systemctl", "--user", "start", "sample4geo-atlas.service"],
        )
        self.assertIsNone(app.process)
        app.close()
        self.assertEqual(run.call_count, 1)

    def test_crossview_launch_reuses_the_explorer_service(self):
        app = self.launcher.apps["crossview"]
        with patch.object(app, "healthy", return_value=True):
            status, body = self.request(
                "/api/projects/crossview/launch", "POST",
                {"Origin": f"http://{self.host}"},
            )
        self.assertEqual(status, 202)
        self.assertEqual(json.loads(body)["url"], "http://127.0.0.1:8012/")
        self.assertIsNone(app.process)

    def test_crossview_start_does_not_spawn_or_own_another_server(self):
        app = self.launcher.apps["crossview"]
        with (
            patch.object(app, "healthy", side_effect=[False, True]),
            patch.object(app, "port_busy", return_value=False),
            patch("server.subprocess.run") as run,
        ):
            app.launch()
            app.worker.join(3)
            self.assertEqual(app.state, "ready")
            self.assertEqual(
                run.call_args.args[0],
                ["systemctl", "--user", "start", "atlas-crossview.service"],
            )
            app.close()
            self.assertEqual(run.call_count, 1)
        self.assertIsNone(app.process)

    def test_orthotrack_opens_dedicated_workspace_without_changing_health_url(self):
        app = self.launcher.apps["orthotrack"]
        with patch.object(app, "healthy", return_value=True):
            status, body = self.request(
                "/api/projects/orthotrack/launch", "POST",
                {"Origin": f"http://{self.host}"},
            )
            self.assertEqual(app.status()["url"], "http://127.0.0.1:8011/orthotrack")
        self.assertEqual(status, 202)
        self.assertEqual(json.loads(body)["url"], "http://127.0.0.1:8011/orthotrack")
        self.assertEqual(app.url + app.health_path, "http://127.0.0.1:8011/api/health")
        self.assertIsNone(app.process)
        status, body = self.request("/api/project-registry")
        self.assertEqual(status, 200)
        self.assertIn("orthotrack", {p["id"] for p in json.loads(body)["projects"]})

    def test_roma_failure_atlas_is_separate_from_existing_matching_and_tracking(self):
        app = self.launcher.apps["roma-v2"]
        with patch.object(app, "healthy", return_value=True):
            status, body = self.request(
                "/api/projects/roma-v2/launch", "POST",
                {"Origin": f"http://{self.host}"},
            )
        self.assertEqual(status, 202)
        self.assertEqual(json.loads(body)["url"], "http://127.0.0.1:8014/")
        self.assertIsNone(app.process)
        self.assertEqual(self.launcher.apps["pointmatching"].port, 8013)
        self.assertEqual(self.launcher.apps["orthotrack"].port, 8011)
        status, body = self.request("/api/project-registry")
        self.assertEqual(status, 200)
        self.assertIn("roma-v2", {p["id"] for p in json.loads(body)["projects"]})

    def test_roma_failure_atlas_launch_starts_only_its_own_service(self):
        app = self.launcher.apps["roma-v2"]
        with (
            patch.object(app, "healthy", side_effect=[False, True]),
            patch.object(app, "port_busy", return_value=False),
            patch("server.subprocess.run") as run,
        ):
            app.launch()
            app.worker.join(3)
            self.assertEqual(app.state, "ready")
            self.assertEqual(
                run.call_args.args[0],
                ["systemctl", "--user", "start", "roma-v2-atlas.service"],
            )
            app.close()
            self.assertEqual(run.call_count, 1)

    def test_temporal_survival_card_opens_only_its_local_app(self):
        app = self.launcher.apps["temporal-survival"]
        self.assertEqual(app.project, Path.home() / "pointmatch-atlas/temporal_survival")
        self.assertEqual(app.setup_commands(), [])
        self.assertEqual(app.start_command(), ["python3", "serve.py", "--port", "8036"])
        with patch.object(app, "healthy", return_value=True):
            status, body = self.request(
                "/api/projects/temporal-survival/launch", "POST",
                {"Origin": f"http://{self.host}"},
            )
        self.assertEqual(status, 202)
        self.assertEqual(json.loads(body)["url"], "http://127.0.0.1:8036/")
        self.assertIsNone(app.process)
        _, body = self.request("/api/project-registry")
        self.assertIn({"id": "temporal-survival", "name": app.name}, json.loads(body)["projects"])

    def test_pointing_atlas_has_independent_service_and_registry(self):
        app = self.launcher.apps["pointing-atlas"]
        with (
            patch.object(app, "healthy", side_effect=[False, True]),
            patch.object(app, "port_busy", return_value=False),
            patch("server.subprocess.run") as run,
        ):
            app.launch()
            app.worker.join(3)
            self.assertEqual(app.state, "ready")
            self.assertEqual(run.call_args.args[0],
                             ["systemctl", "--user", "start", "pointing-atlas.service"])
            app.close()
            self.assertEqual(run.call_count, 1)
        self.assertEqual(app.url, "http://127.0.0.1:8015/")
        self.assertEqual(self.launcher.apps["pointmatching"].port, 8013)
        self.assertEqual(self.launcher.apps["roma-v2"].port, 8014)
        self.assertEqual(self.launcher.apps["orthotrack"].port, 8011)
        status, body = self.request("/api/project-registry")
        self.assertEqual(status, 200)
        self.assertIn("pointing-atlas", {p["id"] for p in json.loads(body)["projects"]})

    def test_orthotrack_start_reuses_service_and_close_leaves_it_running(self):
        app = self.launcher.apps["orthotrack"]
        with (
            patch.object(app, "healthy", side_effect=[False, True]),
            patch.object(app, "port_busy", return_value=False),
            patch("server.subprocess.run") as run,
        ):
            app.launch()
            app.worker.join(3)
            self.assertEqual(app.state, "ready")
            self.assertEqual(
                run.call_args.args[0],
                ["systemctl", "--user", "start", "atlas-orthotrack.service"],
            )
            app.close()
            self.assertEqual(run.call_count, 1)
        self.assertIsNone(app.process)

    def test_aerial_and_legacy_launch_share_backend_without_combined_card(self):
        app = self.launcher.apps["aerial"]
        with patch.object(app, "healthy", return_value=True):
            for project_id in ("aerial", "localization"):
                with self.subTest(project_id=project_id):
                    status, body = self.request(
                        f"/api/projects/{project_id}/launch", "POST",
                        {"Origin": f"http://{self.host}"},
                    )
                    self.assertEqual(status, 202)
                    self.assertEqual(json.loads(body)["url"], "http://127.0.0.1:8011/aerial")
            self.assertEqual(app.status()["url"], "http://127.0.0.1:8011/aerial")
            status, body = self.request("/api/projects")
        self.assertEqual(status, 200)
        ids = {p["id"] for p in json.loads(body)["projects"]}
        self.assertTrue({"orthotrack", "aerial", "crossview"} <= ids)
        self.assertNotIn("localization", ids)
        self.assertEqual(app.url + app.health_path, "http://127.0.0.1:8011/api/health")
        self.assertIsNone(app.process)
        status, body = self.request("/api/project-registry")
        self.assertEqual(status, 200)
        self.assertTrue({"orthotrack", "aerial", "localization"} <= {
            p["id"] for p in json.loads(body)["projects"]
        })

    def test_aerial_start_reuses_orthotrack_service_and_close_leaves_it_running(self):
        app = self.launcher.apps["aerial"]
        with (
            patch.object(app, "healthy", side_effect=[False, True]),
            patch.object(app, "port_busy", return_value=False),
            patch("server.subprocess.run") as run,
        ):
            app.launch()
            app.worker.join(3)
            self.assertEqual(app.state, "ready")
            self.assertEqual(
                run.call_args.args[0],
                ["systemctl", "--user", "start", "atlas-orthotrack.service"],
            )
            app.close()
            self.assertEqual(run.call_count, 1)
        self.assertIsNone(app.process)

    def test_missing_prior_art_reports_unavailable(self):
        self.prior.unlink()
        with (
            patch.object(
                self.launcher.apps["aerial"], "healthy", return_value=False
            ),
            patch.object(
                self.launcher.apps["video-agents"], "healthy", return_value=False
            ),
            patch.object(
                self.launcher.apps["sample4geo"], "healthy", return_value=False
            ),
        ):
            status, body = self.request("/api/projects")
        self.assertEqual(status, 200)
        project = next(
            p for p in json.loads(body)["projects"] if p["id"] == "prior-art"
        )
        self.assertEqual(project["state"], "unavailable")
        status, _ = self.request(
            "/api/projects/prior-art/launch",
            "POST",
            {"Origin": f"http://{self.host}"},
        )
        self.assertEqual(status, 409)

    def test_issue_lifecycle_validation_and_persistence(self):
        headers = {"Origin": f"http://{self.host}", "Content-Type": "application/json"}

        def call(path, method="GET", body=None, head=headers):
            status, data = self.request(
                "/api/issues" + path, method, head,
                json.dumps(body) if body is not None else None,
            )
            return status, json.loads(data)

        actor = {"actor": "Dana"}
        self.assertEqual(call("", "POST", {"title": "x"}, {"Content-Type": "application/json"})[0], 403)
        self.assertEqual(call("", "POST", {"title": "  ", **actor})[0], 400)
        self.assertEqual(call("", "POST", {"title": "x"})[0], 400)
        self.assertEqual(call("", "POST", {"title": "x", "priority": "urgent", **actor})[0], 400)
        status, issue = call("", "POST", {
            "title": "Crash on save", "type": "bug", "priority": "high",
            "labels": ["ui", "UI", " "], **actor,
        })
        self.assertEqual((status, issue["number"], issue["reporter"]), (201, 1, "Dana"))
        self.assertEqual(issue["labels"], ["ui"])
        path = f"/{issue['number']}"
        status, moved = call(path, "PATCH", {"status": "in_progress", "assignee": "Sam", "rev": 1, **actor})
        self.assertEqual((status, moved["rev"], moved["closed_at"]), (200, 2, None))
        status, conflict = call(path, "PATCH", {"title": "Stale", "rev": 1, **actor})
        self.assertEqual((status, conflict["current"]["status"]), (409, "in_progress"))
        status, done = call(path, "PATCH", {"status": "done", **actor})
        self.assertTrue(done["closed_at"])
        status, reopened = call(path, "PATCH", {"status": "open", **actor})
        self.assertIsNone(reopened["closed_at"])
        status, comment = call(path + "/comments", "POST", {"text": "Repro attached", **actor})
        self.assertEqual(status, 201)
        self.assertEqual(call(path + "/comments", "POST", {"text": " ", **actor})[0], 400)
        status, edited = call(f"{path}/comments/{comment['id']}", "PATCH", {"text": "Fixed", **actor})
        self.assertTrue(edited["edited_at"])
        status, full = call(path)
        self.assertEqual(len(full["comments"]), 1)
        self.assertEqual(
            [entry["type"] for entry in full["activity"]],
            ["created", "status", "assignee", "status", "status"],
        )
        status, listing = call("")
        self.assertEqual(listing["issues"][0]["comment_count"], 1)
        self.assertNotIn("comments", listing["issues"][0])
        self.assertEqual(call(f"{path}/comments/{comment['id']}", "DELETE")[0], 200)
        self.assertEqual(call(f"{path}/comments/{comment['id']}", "DELETE")[0], 404)
        self.assertEqual(call("/99")[0], 404)
        self.assertEqual(call(path, "DELETE")[0], 200)
        self.assertEqual(call(path)[0], 404)
        self.assertEqual(call("", "POST", {"title": "Next", **actor})[1]["number"], 2)

    def test_ai_report_is_applied_to_its_issue(self):
        issue = self.server.issues.create({"title": "raw words", "body": "raw words", "labels": ["ai-triage"], "actor": "Dana"})
        report = 'Done.\n```issue-json\n{"title": "Crash on save", "body": "## Summary\\nx", "type": "bug", "priority": "high", "labels": ["ui"]}\n```'
        agents = self.server.agents
        state = {"thread": 7, "channel": 1, "state": "done", "pending": True, "agent": "0a1b2c3d"}
        with (
            patch.object(agents, "task_states", return_value={-issue["number"]: state}),
            patch.object(agents, "last_reply", return_value=report),
            patch.object(agents, "mark_applied") as applied,
        ):
            status, body = self.request("/api/issues")
        data = json.loads(body)
        self.assertEqual(status, 200)
        applied.assert_called_once_with(-issue["number"])
        self.assertEqual((data["issues"][0]["title"], data["issues"][0]["priority"]), ("Crash on save", "high"))
        self.assertEqual(data["issues"][0]["labels"], ["ui", "ai-triaged"])
        self.assertEqual(data["ai"]["1"]["thread"], 7)
        self.assertEqual(data["ai"]["1"]["agent"], "0a1b2c3d")
        self.assertEqual(self.server.issues.get(issue["number"])["activity"][-1]["actor"], "agent-0a1b2c3d")

    def test_ai_report_may_only_promote_to_in_review(self):
        from issues import parse_ai_report
        block = '```issue-json\n{"title": "t", "status": "%s"}\n```'
        self.assertEqual(parse_ai_report(block % "in_review")["status"], "in_review")
        for status in ("done", "closed", "bogus"):
            self.assertNotIn("status", parse_ai_report(block % status))

    def test_workspace_sync_does_not_consume_issue_reports(self):
        agents = self.server.agents
        state = {"thread": 7, "channel": 1, "state": "done", "pending": True, "agent": "0a1b2c3d"}
        with (
            patch.object(agents, "task_states", return_value={-1: state}),
            patch.object(agents, "mark_applied") as applied,
        ):
            status, _ = self.request("/api/workspace/snapshot")
        self.assertEqual(status, 200)
        applied.assert_not_called()

    def test_log_store_validates_lineage_urls_and_assets(self):
        from log import LogStore
        store = LogStore(self.root / "log.json", self.root / "log-assets")
        base = store.create({"title": "Baseline", "kind": "result", "actor": "a"})
        child = store.create({"title": "Tweak", "kind": "change", "parents": ["log#1"], "actor": "a"})
        bad = [
            ({"title": "x", "parents": [99]}, "does not exist"),
            ({"title": "x", "parents": [{"number": 1, "relation": "likes"}]}, "relation"),
            ({"title": "x", "prior_art": [{"title": "p", "url": "javascript:alert(1)"}]}, "http"),
            ({"title": "x", "diagrams": [{"format": "image", "path": "../log.json"}]}, "inside"),
            ({"title": "x", "diagrams": [{"format": "image", "path": str(self.root / "a.png")}]}, "inside"),
            ({"title": "x", "diagrams": [{"format": "image", "path": "evil.html"}]}, "inside"),
            ({"title": "x", "artifacts": ["relative/path"]}, "absolute"),
            ({"title": "x", "kind": "vibes"}, "kind"),
        ]
        for body, message in bad:
            with self.assertRaises(ValueError) as caught:
                store.create({**body, "actor": "a"})
            self.assertIn(message, str(caught.exception), body)
        with self.assertRaisesRegex(ValueError, "cycle"):
            store.update(base["number"], {"parents": [child["number"]], "actor": "a"})
        with self.assertRaisesRegex(ValueError, "own parent"):
            store.update(child["number"], {"parents": [child["number"]], "actor": "a"})
        with self.assertRaisesRegex(ValueError, "build on it"):
            store.delete(base["number"])
        (self.root / "log-assets").mkdir(exist_ok=True)
        (self.root / "log-assets/flow.svg").write_text("<svg/>")
        entry = store.create({"title": "With image", "diagrams": [{"format": "image", "path": "flow.svg"}], "body_md": "**m**", "actor": "a"})
        self.assertEqual((entry["diagrams"][0]["path"], entry["body"]), ("flow.svg", "**m**"))

    def test_log_history_conflict_and_supersedes(self):
        from log import LogConflict, LogStore
        store = LogStore(self.root / "log.json")
        old = store.create({"title": "v1", "summary": "first", "status": "done", "actor": "a"})
        updated = store.update(old["number"], {"summary": "second", "rev": old["rev"], "actor": "b"})
        self.assertEqual(updated["history"][-1]["previous"], {"summary": "first"})
        with self.assertRaises(LogConflict):
            store.update(old["number"], {"summary": "third", "rev": old["rev"], "actor": "b"})
        new = store.create({"title": "v2", "parents": [{"number": old["number"], "relation": "supersedes"}], "actor": "a"})
        self.assertEqual((store.get(old["number"])["status"], store.get(old["number"])["evidence"]), ("done", "superseded"))
        reloaded = LogStore(self.root / "log.json")
        self.assertEqual(sorted(e["number"] for e in reloaded.list()), [old["number"], new["number"]])
        self.assertEqual(reloaded.get(old["number"])["summary"], "second")

    def test_log_blocks_apply_with_keys_and_report_errors(self):
        from log import LogStore, parse_log_blocks, wants_log_reminder
        store = LogStore(self.root / "log.json")
        reply = (
            'Built it.\n```log-json\n{"entries": ['
            '{"key": "a", "title": "Pipeline A", "kind": "pipeline", "results": [{"title": "R", "columns": ["m", "v"], "rows": [["auc", "0.770"]]}]},'
            '{"title": "Tweak of A", "kind": "change", "parents": [{"key": "a", "relation": "modifies"}]},'
            '{"title": "Bad", "parents": [42]}]}\n```'
        )
        self.assertEqual(len(parse_log_blocks(reply)[0]), 3)
        applied, errors = store.apply_agent_report(reply, "agent-1", thread=5, project="")
        self.assertEqual(applied, ["created log#1", "created log#2"])
        self.assertEqual(len(errors), 1)
        self.assertIn("log#42 does not exist", errors[0])
        self.assertEqual(store.get(2)["parents"], [{"number": 1, "relation": "modifies", "block": "", "title": "Pipeline A", "kind": "method"}])
        self.assertEqual((store.get(1)["kind"], store.get(2)["kind"]), ("method", "intervention"))
        self.assertEqual(store.get(1)["results"][0]["rows"], [["auc", "0.770"]])
        self.assertEqual(store.get(1)["thread"], 5)
        applied, _ = store.apply_agent_report('```log-json\n{"number": 1, "status": "abandoned"}\n```', "agent-1")
        self.assertEqual((applied, store.get(1)["status"]), (["updated log#1"], "abandoned"))
        self.assertFalse(wants_log_reminder("x\nLOG: none (chat only)"))
        self.assertTrue(wants_log_reminder("Built a pipeline."))

    def test_log_method_structure_targets_and_legacy_upgrade(self):
        import json
        from log import LogStore, log_guide
        store = LogStore(self.root / "log.json")
        method = store.create({
            "title": "Matcher", "kind": "method", "evidence": "preliminary", "verdict": "continue", "actor": "a",
            "contract": {"inputs": "Image pair", "outputs": ["Warp"], "success_criteria": ["AUC up"]},
            "blocks": [{"id": "match", "name": "Coarse match", "origin": "borrowed", "details": "$$s=f^\\top g$$"}],
            "interventions": [{"id": "I1", "block": "match", "title": "Temperature", "basis": "established"}],
        })
        self.assertEqual((method["verdict"], method["contract"]["inputs"]), ("CONTINUE", ["Image pair"]))
        child = store.create({"title": "Vary temperature", "kind": "experiment", "actor": "a",
                              "parents": [{"number": method["number"], "relation": "evaluates", "block": "I1"}]})
        self.assertEqual(store.get(method["number"])["children"][0]["block"], "I1")
        bad = [
            ({"parents": [{"number": method["number"], "block": "I9"}]}, "no block"),
            ({"blocks": [{"id": "a", "name": "A"}, {"id": "a", "name": "B"}]}, "twice"),
            ({"blocks": [{"id": "a", "name": "A"}], "interventions": [{"id": "I1", "block": "zz", "title": "t"}]}, "not one of"),
            ({"evidence": "proven"}, "evidence"),
            ({"verdict": "maybe"}, "verdict"),
            ({"blocks": [{"id": "1bad", "name": "A"}]}, "start with a letter"),
        ]
        for body, message in bad:
            with self.assertRaises(ValueError) as caught:
                store.create({"title": "x", "actor": "a", **body})
            self.assertIn(message, str(caught.exception), body)
        with self.assertRaisesRegex(ValueError, "targets 'I1'"):
            store.update(method["number"], {"interventions": [], "actor": "a"})
        with self.assertRaisesRegex(ValueError, "targets block 'match'"):
            store.update(method["number"], {"blocks": [], "actor": "a"})
        self.assertEqual(store.get(child["number"])["parents"][0]["relation"], "evaluates")
        legacy = self.root / "legacy.json"
        legacy.write_text(json.dumps({"entries": [{**store.get(child["number"]), "number": 1, "kind": "finding",
                                                   "status": "superseded", "parents": []}], "next_number": 2}))
        for key in ("evidence", "blocks", "contract"):
            data = json.loads(legacy.read_text())
            del data["entries"][0][key]
            legacy.write_text(json.dumps(data))
        old = LogStore(legacy).get(1)
        self.assertEqual((old["kind"], old["status"], old["evidence"], old["blocks"]), ("insight", "done", "superseded", []))
        self.assertIn("RESEARCH_LOG_PROTOCOL.md", log_guide("/a", "/b"))

    def test_log_api_crud_conflict_and_agent_sync(self):
        origin = {"Origin": f"http://{self.host}", "Content-Type": "application/json"}
        status, body = self.request("/api/log", "POST", origin, json.dumps({"title": "Seed", "kind": "finding", "actor": "Dana"}))
        self.assertIn(status, (200, 201))
        entry = json.loads(body)
        status, _ = self.request("/api/log", "POST", {"Content-Type": "application/json"}, json.dumps({"title": "x"}))
        self.assertEqual(status, 403)
        status, body = self.request(f"/api/log/{entry['number']}", "PATCH", origin, json.dumps({"summary": "s", "rev": entry["rev"], "actor": "Dana"}))
        self.assertEqual(status, 200)
        status, body = self.request(f"/api/log/{entry['number']}", "PATCH", origin, json.dumps({"summary": "t", "rev": entry["rev"], "actor": "Dana"}))
        self.assertEqual(status, 409)
        self.assertEqual(json.loads(body)["current"]["summary"], "s")
        status, body = self.request("/api/log", "POST", origin, json.dumps({"title": "x", "parents": [77], "actor": "Dana"}))
        self.assertEqual((status, "log#77" in json.loads(body)["error"]), (400, True))
        status, body = self.request(f"/api/log/{entry['number']}/comments", "POST", origin, json.dumps({"text": "Looks right", "actor": "Dana"}))
        self.assertIn(status, (200, 201))
        reply = '```log-json\n{"title": "From agent", "kind": "result", "parents": ["log#1"]}\n```'
        agents = self.server.agents
        rows = [{"id": 9, "thread": 3, "text": reply, "project": "", "session_id": "abcdef123456", "channel": 1}]
        with (
            patch.object(agents, "log_reports", return_value=(rows, 9)),
            patch.object(agents, "note") as note,
        ):
            status, body = self.request("/api/log")
        titles = [e["title"] for e in json.loads(body)["entries"]]
        self.assertIn("From agent", titles)
        note.assert_called_once()
        self.assertIn("created log#2", note.call_args[0][1])
        self.assertEqual(self.server.log.agent_cursor, 9)
        self.assertEqual(self.server.log.get(2)["author"], "agent-abcdef12")
        status, _ = self.request(f"/api/log/{entry['number']}", "DELETE", origin)
        self.assertEqual(status, 400)

    def test_project_banners_are_served_and_contained(self):
        self.assertEqual(self.request("/banners/default.svg")[0], 200)
        for path in ("/banners/missing.svg", "/banners/../server.py", "/banners/%2E%2E/server.py"):
            self.assertEqual(self.request(path)[0], 404, path)

    def test_log_assets_are_contained_and_inert(self):
        assets = self.root / "log-assets"
        assets.mkdir()
        (assets / "flow.svg").write_text("<svg><script>alert(1)</script></svg>")
        for path in ("/log.js", "/log.css", "/vendor/katex/katex.min.js", "/vendor/katex/fonts/KaTeX_Main-Regular.woff2"):
            self.assertEqual(self.request(path)[0], 200, path)
        for path in ("/vendor/katex/LICENSE", "/vendor/katex/../../server.py", "/vendor/katex/%2E%2E/%2E%2E/server.py"):
            self.assertEqual(self.request(path)[0], 404, path)
        status, body = self.request("/api/log/protocol")
        self.assertEqual(status, 200)
        self.assertIn("Intervention surface", json.loads(body)["markdown"])
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        connection.request("GET", "/log-assets/flow.svg")
        response = connection.getresponse()
        response.read()
        connection.close()
        self.assertEqual(response.status, 200)
        self.assertIn("sandbox", response.getheader("Content-Security-Policy"))
        (assets / "cloud.ply").write_bytes(b"ply\nformat ascii 1.0\nend_header\n")  # scene3d point clouds
        (assets / "notes.txt").write_text("x")
        self.assertEqual(self.request("/log-assets/cloud.ply")[0], 200)
        self.assertEqual(self.request("/log-assets/notes.txt")[0], 404)
        for path in ("/log-assets/..%2Fws.json", "/log-assets/../ws.json", "/log-assets/%2Fetc%2Fpasswd"):
            self.assertEqual(self.request(path)[0], 404, path)

class AgentRuntimeHTTPTests(unittest.TestCase):
    """HTTP surface of the agent runtime: SSE deltas, approvals, settings, commands, interrupt, file viewer."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.project = root / "project"
        self.project.mkdir()
        env = patch.dict("os.environ", {"HUB_AGENT_CWD": str(self.project), "HUB_RICH_ROOTS": ""})
        env.start()
        self.addCleanup(env.stop)
        self.workspace = Workspace(root / "data" / "workspace.json")
        channel = self.workspace.list("channels")[0]["id"]
        self.server = HubServer(("127.0.0.1", 0), object(), self.workspace)
        self.runner = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.runner.start()
        quiet = patch("server.Handler.log_message")
        quiet.start()
        self.addCleanup(quiet.stop)
        self.store = self.server.agents
        self.store.set_enabled(channel, True)
        self.thread = self.store.create_thread(channel, {"title": "Runtime"})["id"]
        status, _, headers = self.call("POST", "/api/agents/session", {"key": self.store.key}, cookie=False)
        self.assertEqual(status, 200)
        self.cookie = headers["Set-Cookie"].split(";")[0]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.runner.join(5)

    def call(self, method, path, body=None, cookie=True, raw=False):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        headers = {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{self.server.server_port}"}
        if cookie:
            headers["Cookie"] = self.cookie
        connection.request(method, path, json.dumps(body) if body is not None else None, headers)
        response = connection.getresponse()
        data = response.read()
        connection.close()
        return response.status, (data if raw else json.loads(data)), dict(response.getheaders())

    def url(self, suffix=""):
        return f"/api/agents/threads/{self.thread}{suffix}"

    def running_job(self, text="hello", nonce="n1"):
        self.store.submit(self.thread, {"text": text, "nonce": nonce})
        return self.store.claim()

    def open_stream(self, since=None):
        sock = socket.create_connection(("127.0.0.1", self.server.server_port), timeout=5)
        query = f"?since={since}" if since is not None else ""
        sock.sendall((f"GET {self.url('/stream')}{query} HTTP/1.1\r\nHost: 127.0.0.1:{self.server.server_port}\r\n"
                      f"Cookie: {self.cookie}\r\n\r\n").encode())
        return sock, sock.makefile("rb")

    @staticmethod
    def next_frame(stream):
        lines = []
        while True:
            line = stream.readline()
            if not line:
                raise AssertionError("stream closed")
            line = line.decode().rstrip("\r\n")
            if line.startswith("data: "):
                lines.append(line[6:])
            elif not line and lines:
                return json.loads("".join(lines))

    def test_stream_requires_auth_and_sends_reset_then_deltas(self):
        self.assertEqual(self.call("GET", self.url("/stream"), cookie=False)[0], 401)
        job = self.running_job()
        self.store.event(job, "status", "before")
        sock, stream = self.open_stream()
        self.addCleanup(sock.close)
        status = stream.readline()
        self.assertIn(b"200", status)
        headers = b""
        while (line := stream.readline()) not in (b"\r\n", b""):
            headers += line
        self.assertIn(b"text/event-stream", headers)
        first = self.next_frame(stream)
        self.assertTrue(first["reset"])
        self.assertEqual(first["events"][-1]["text"], "before")
        self.assertEqual(first["thread"]["permission"], "allow-all")
        self.assertEqual(len(first["messages"]), 1)
        cursor = first["cursor"]
        self.store.record(job, "tool", "c1", "ls", "in_progress", {"kind": "execute"})
        self.store.set_draft(job, "partial")
        delta = self.next_frame(stream)
        while not delta.get("live"):
            delta = self.next_frame(stream)
        self.assertNotIn("reset", delta)
        self.assertGreater(delta["cursor"], cursor)
        self.assertEqual(delta["live"]["text"], "partial")
        self.store.record(job, "tool", "c1", "ls", "completed", {"output": "x"})
        delta = self.next_frame(stream)
        [tool] = delta["events"]
        self.assertEqual((tool["call_id"], tool["status"], tool["data"]["kind"], tool["data"]["output"]),
                         ("c1", "completed", "execute", "x"))
        # Polling with ?since returns the same delta; a stale cursor returns nothing new.
        view = self.call("GET", self.url(f"?since={cursor}"))[1]
        self.assertEqual([e["call_id"] for e in view["events"]], ["c1"])
        self.assertEqual(self.call("GET", self.url(f"?since={view['cursor']}"))[1]["events"], [])
        self.assertEqual(self.call("GET", self.url("?since=nope"))[0], 400)

    def test_stream_resumes_from_cursor_and_exits_on_disconnect_and_shutdown(self):
        job = self.running_job()
        self.store.event(job, "status", "old")
        cursor = self.call("GET", self.url())[1]["cursor"]
        self.store.event(job, "status", "new")
        sock, stream = self.open_stream(since=cursor)
        first = self.next_frame(stream)
        self.assertEqual([e["text"] for e in first["events"]], ["new"])
        handlers = lambda: [t for t in threading.enumerate() if t is not self.runner and t.daemon
                            and t.name.startswith("Thread-") and "process_request" in repr(getattr(t, "_target", ""))]
        self.assertEqual(len(handlers()), 1)
        stream.close()
        sock.close()
        deadline = time.monotonic() + 5
        while handlers() and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertEqual(handlers(), [])
        sock, stream = self.open_stream()
        self.next_frame(stream)
        started = time.monotonic()
        self.server.shutdown()
        self.assertEqual(stream.read(), b"")  # the handler ends the stream instead of hanging the shutdown
        self.assertLess(time.monotonic() - started, 3)
        sock.close()

    def test_approval_endpoint(self):
        job = self.running_job()
        approval = self.store.create_approval(job, "permission", "c1", {
            "toolCall": {"toolCallId": "c1"}, "options": [{"optionId": "allow_once", "kind": "allow_once"},
                                                          {"optionId": "reject_once", "kind": "reject_once"}]})
        self.assertEqual(self.call("GET", self.url())[1]["approvals"][0]["id"], approval["id"])
        path = self.url(f"/approvals/{approval['id']}")
        self.assertEqual(self.call("POST", path, {"option_id": "maybe"})[0], 400)
        status, row, _ = self.call("POST", path, {"option_id": "allow_once"})
        self.assertEqual((status, row["state"], row["answer"]), (200, "answered", {"option_id": "allow_once"}))
        self.assertEqual(self.call("POST", path, {"option_id": "allow_once"})[0], 409)
        self.assertEqual(self.call("GET", self.url())[1]["approvals"], [])

    def test_patch_settings_validation(self):
        status, thread, _ = self.call("PATCH", self.url(), {"permission": "ask", "mode": "plan", "effort": "high"})
        self.assertEqual((status, thread["permission"], thread["mode"], thread["effort"]), (200, "ask", "plan", "high"))
        for body in ({"permission": "sometimes"}, {"mode": "yolo"}, {"effort": "extreme"}, {"model": "bad model!"}):
            self.assertEqual(self.call("PATCH", self.url(), body)[0], 400, body)
        self.store.set_snapshot(self.thread, config={"options": [
            {"id": "model", "options": [{"value": "model-a"}]},
            {"id": "mode", "options": [{"value": "https://agentclientprotocol.com/protocol/session-modes#agent"}]}]})
        self.assertEqual(self.call("PATCH", self.url(), {"model": "model-a"})[1]["model"], "model-a")
        self.assertEqual(self.call("PATCH", self.url(), {"model": "model-b"})[0], 400)
        self.assertEqual(self.call("PATCH", self.url(), {"mode": "autopilot"})[0], 400)
        self.assertEqual(self.call("PATCH", self.url(), {"archived": True})[1], {"archived": True})

    def test_commands_classification(self):
        self.store.set_snapshot(self.thread, commands=[
            {"name": "compact", "description": "Compact", "hint": "focus"},
            {"name": "model", "description": "Model"}, {"name": "share", "description": "Share"},
            {"name": "mystery", "description": "New"}, {"name": "my-skill", "hint": "instructions for the skill"}])
        result = self.call("GET", self.url("/commands"))[1]
        commands = {item["name"]: item for item in result["commands"]}
        self.assertEqual(commands["compact"]["support"], "prompt")
        self.assertEqual((commands["model"]["support"], commands["model"]["action"]), ("native", "model"))
        self.assertEqual(commands["share"]["support"], "unsupported")
        self.assertTrue(commands["share"]["reason"])
        self.assertEqual(commands["mystery"]["support"], "prompt")
        self.assertEqual(commands["my-skill"]["source"], "skill")
        self.assertEqual((commands["stop"]["source"], commands["stop"]["support"]), ("hub", "native"))

    def test_interrupt_queues_a_message_that_survives(self):
        job = self.running_job("long task", "n1")
        status, message, _ = self.call("POST", self.url("/interrupt"), {"text": "do this instead", "nonce": "n2"})
        self.assertEqual(status, 201)
        jobs = {row["message"]: row for row in self.call("GET", self.url())[1]["jobs"]}
        self.assertEqual(jobs[job["message"]]["status"], "cancelling")
        self.assertEqual(jobs[message["id"]]["status"], "queued")
        self.assertEqual(self.call("POST", self.url("/interrupt"), {"text": "", "nonce": "n3"})[0], 400)

    def test_file_endpoint_containment_types_and_csp(self):
        (self.project / "data.csv").write_text("a,b\n1,2\n")
        (self.project / "page.html").write_text("<script>1</script>")
        (self.project / "secret.py").write_text("x")
        (self.project / ".env.json").write_text("{}")
        outside = Path(self.temp.name) / "outside.csv"
        outside.write_text("secret")
        (self.project / "link.csv").symlink_to(outside)
        (self.project / "sub").mkdir()
        status, body, headers = self.call("GET", self.url("/file?path=data.csv"), raw=True)
        self.assertEqual((status, body, headers["Content-Type"]), (200, b"a,b\n1,2\n", "text/csv; charset=utf-8"))
        self.assertIn("sandbox", headers["Content-Security-Policy"])
        (self.project / "cloud.ply").write_bytes(b"ply\n")
        status, _, headers = self.call("GET", self.url("/file?path=cloud.ply"), raw=True)
        self.assertEqual((status, headers["Content-Type"]), (200, "application/octet-stream"))
        self.assertIn("sandbox", headers["Content-Security-Policy"])
        absolute = str(self.project / "page.html").replace("/", "%2F")
        status, _, headers = self.call("GET", self.url(f"/file?path={absolute}"), raw=True)
        self.assertEqual((status, headers["Content-Type"]), (200, "text/html; charset=utf-8"))
        self.assertTrue(headers["Content-Security-Policy"].startswith("sandbox allow-scripts"))
        self.assertEqual(headers["X-Frame-Options"], "SAMEORIGIN")
        for path, code in (("sub%2F..%2F..%2Foutside.csv", 403), ("link.csv", 403), ("secret.py", 403),
                           (".env.json", 403), ("missing.csv", 404), ("", 400),
                           ("%2Fetc%2Fpasswd", 403), (str(self.store.directory / "x.json").replace("/", "%2F"), 403)):
            status, body, headers = self.call("GET", self.url(f"/file?path={path}"))
            self.assertEqual(status, code, path)
            self.assertTrue(body["error"])
            self.assertIn("Content-Security-Policy", headers)
        self.assertEqual(self.call("GET", self.url("/file?path=data.csv"), cookie=False)[0], 401)

    def test_home_directory_is_never_a_file_root(self):
        from agent_chat import agent_file_roots
        home = Path(self.temp.name) / "home"
        (home / "proj").mkdir(parents=True)
        with patch.object(Path, "home", return_value=home):
            self.assertNotIn(home.resolve(), agent_file_roots(str(home), None))
            self.assertIn((home / "proj").resolve(), agent_file_roots(str(home / "proj"), None))

    def test_file_endpoint_serves_other_registered_project_folders(self):
        import projects
        other = Path(self.temp.name) / "sibling-atlas"
        (other / "results").mkdir(parents=True)
        (other / "results/segmap.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (other / ".cache").mkdir()
        (other / ".cache/hidden.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (other / "results/run.py").write_text("x")
        unregistered = Path(self.temp.name) / "unregistered"
        unregistered.mkdir()
        (unregistered / "a.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        quoted = lambda path: str(path).replace("/", "%2F")
        self.assertEqual(self.call("GET", self.url(f"/file?path={quoted(other / 'results/segmap.png')}"))[0], 403)
        with patch.dict(projects.PROJECTS, {"sibling-test": ("Sibling", other)}):
            status, body, headers = self.call("GET", self.url(f"/file?path={quoted(other / 'results/segmap.png')}"),
                                              raw=True)
            self.assertEqual((status, headers["Content-Type"]), (200, "image/png"))
            self.assertNotIn("allow-scripts", headers["Content-Security-Policy"])
            for path in (other / ".cache/hidden.png", other / "results/run.py", unregistered / "a.png",
                         self.store.directory / "agents.sqlite3"):
                self.assertEqual(self.call("GET", self.url(f"/file?path={quoted(path)}"))[0], 403, path)

    def test_rich_static_and_vendor_routes(self):
        empty = Path(self.temp.name) / "prior-art"
        self.server.launcher = type("L", (), {"prior_art_root": empty, "prior_art": empty / "x.html"})()
        for path in ("/rich.js", "/rich.css"):
            status, _, _ = self.call("GET", path, raw=True)
            self.assertIn(status, (200, 404))
        self.assertEqual(self.call("GET", "/vendor/katex/../../server.py", raw=True)[0], 404)
        self.assertEqual(self.call("GET", "/vendor/../server.py", raw=True)[0], 404)
        vendor = Path(__file__).resolve().parent / "static/vendor"
        sample = next((p for p in vendor.rglob("*.js") if p.parent.parent == vendor), None)
        if sample:
            status, _, headers = self.call("GET", "/" + sample.relative_to(vendor.parent.parent).as_posix()
                                           .removeprefix("static/"), raw=True)
            self.assertEqual((status, headers["Content-Type"]), (200, "text/javascript; charset=utf-8"))



if __name__ == "__main__":
    unittest.main()

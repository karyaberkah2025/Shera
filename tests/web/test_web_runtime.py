import json
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.checker.checker import Checker, check

from src.interp.interpreter import Interpreter
from src.modules.loader import load_linked_project
from src.runtime.web import TaskStore, create_http_server, make_web_host_registry

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # Optional local browser-test dependency.
    sync_playwright = None


class SheraWebVerticalSliceTests(unittest.TestCase):

    def start_cli_server(self, data_dir):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "src.cli.main",
                "run",
                "--web",
                "--data-dir",
                data_dir,
                "--args",
                json.dumps([port]),
                str(ROOT / "examples/web_tasks/main.sx"),
            ],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        base = f"http://127.0.0.1:{port}"
        deadline = time.monotonic() + 8
        page = None
        while time.monotonic() < deadline:
            if process.poll() is not None:
                stdout, stderr = process.communicate()
                self.fail(f"web CLI exited before listening: {stdout}\n{stderr}")
            try:
                with urllib.request.urlopen(base + "/", timeout=0.5) as response:
                    page = response.read().decode("utf-8")
                    break
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                time.sleep(0.1)
        self.assertIsNotNone(page, "shera run --web did not start listening")
        return process, base, page

    def stop_cli_server(self, process):
        if process.poll() is None:
            process.send_signal(signal.SIGINT)
        try:
            stdout, stderr = process.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            stdout, stderr = process.communicate()
            self.fail(f"web CLI did not stop cleanly: {stdout}\n{stderr}")
        self.assertEqual(process.returncode, 0, f"{stdout}\n{stderr}")

    def load_app(self):
        linked = load_linked_project(ROOT / "examples/web_tasks/main.sx", ROOT)
        result = check(linked.program)
        self.assertEqual(result.errors, [])
        return linked.program


    def test_imported_task_list_type_and_iteration_binding_are_preserved(self):
        linked = load_linked_project(ROOT / "examples/web_tasks/main.sx", ROOT)
        checker = Checker(linked.program)
        checker.check()
        self.assertEqual(checker.errors, [])

        self.assertIn("Task", checker.forms)
        self.assertIn("all_tasks", checker.acts)
        self.assertEqual(
            str(checker.acts["all_tasks"].return_type),
            "List<Task>",
        )

        render = next(act for act in linked.program.acts if act.name == "render_page")
        self.assertEqual(render.body[0].kind, "hold")
        self.assertEqual(render.body[0].name, "tasks")
        self.assertEqual(render.body[0].expr.kind, "call")
        self.assertEqual(render.body[0].expr.children[0].value, "all_tasks")
        self.assertEqual(render.body[2].kind, "iter")
        self.assertEqual(render.body[2].name, "task")

        # Re-evaluate the declaration expression after the checker symbol
        # tables have been populated, then exercise the exact iteration block.
        list_type = checker.infer(render.body[0].expr, {})
        self.assertEqual(list_type, "List<Task>")
        checker.errors.clear()
        checker.check_block(
            [render.body[2]],
            {"tasks": list_type, "page": "Text"},
            "render_page",
            mutable={"page"},
        )
        self.assertEqual(checker.errors, [])

    def test_web_task_manager_is_shera_source_and_renders_a_page(self):
        with tempfile.TemporaryDirectory() as data_dir:
            program = self.load_app()
            runtime = Interpreter(program, host_functions=make_web_host_registry(data_dir))
            html = runtime.call("handle_request", ["GET", "/", "", 0, False])
            self.assertIn("<h1>Shera Tasks</h1>", html)
            self.assertIn("Add task", html)

    def test_create_complete_delete_and_persist_tasks(self):
        with tempfile.TemporaryDirectory() as data_dir:
            program = self.load_app()
            runtime = Interpreter(program, host_functions=make_web_host_registry(data_dir))

            created = runtime.call("handle_request", ["POST", "/tasks", "Compile Shera", 0, False])
            self.assertIn("Compile Shera", created)
            tasks = TaskStore(data_dir).list_tasks()
            self.assertEqual(len(tasks), 1)
            self.assertEqual(tasks[0]["title"], "Compile Shera")
            task_id = tasks[0]["id"]

            completed = runtime.call(
                "handle_request", ["POST", "/tasks/toggle", "", task_id, True]
            )
            self.assertIn("Completed", completed)
            self.assertTrue(TaskStore(data_dir).list_tasks()[0]["completed"])

            deleted = runtime.call(
                "handle_request", ["POST", "/tasks/delete", "", task_id, False]
            )
            self.assertNotIn("Compile Shera", deleted)
            self.assertEqual(TaskStore(data_dir).list_tasks(), [])
            self.assertEqual(TaskStore(data_dir).list_tasks(), [])

    def test_create_task_title_is_html_escaped(self):
        with tempfile.TemporaryDirectory() as data_dir:
            program = self.load_app()
            runtime = Interpreter(program, host_functions=make_web_host_registry(data_dir))
            page = runtime.call(
                "handle_request", ["POST", "/tasks", "<script>alert(1)</script>", 0, False]
            )
            self.assertIn("&lt;script&gt;", page)
            self.assertNotIn("<script>", page)

    def test_real_http_get_and_post_requests_execute_shera_handlers(self):
        with tempfile.TemporaryDirectory() as data_dir:
            program = self.load_app()
            runtime = Interpreter(program, host_functions=make_web_host_registry(data_dir))
            server = create_http_server(runtime, "handle_request", port=0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            address, port = server.server_address
            base = f"http://{address}:{port}"
            try:
                with urllib.request.urlopen(base + "/", timeout=3) as response:
                    page = response.read().decode("utf-8")
                    self.assertEqual(response.status, 200)
                    self.assertIn("Shera Tasks", page)

                payload = urllib.parse.urlencode({"title": "HTTP task"}).encode("utf-8")
                request = urllib.request.Request(
                    base + "/tasks",
                    data=payload,
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
                with urllib.request.urlopen(request, timeout=3) as response:
                    page = response.read().decode("utf-8")
                    self.assertIn("HTTP task", page)

                tasks = TaskStore(data_dir).list_tasks()
                self.assertEqual(len(tasks), 1)
                task_id = tasks[0]["id"]

                toggle = urllib.parse.urlencode(
                    {"id": str(task_id), "completed": "true"}
                ).encode("utf-8")
                request = urllib.request.Request(
                    base + "/tasks/toggle",
                    data=toggle,
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
                with urllib.request.urlopen(request, timeout=3) as response:
                    page = response.read().decode("utf-8")
                    self.assertIn("Completed", page)

                delete = urllib.parse.urlencode({"id": str(task_id)}).encode("utf-8")
                request = urllib.request.Request(
                    base + "/tasks/delete",
                    data=delete,
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
                with urllib.request.urlopen(request, timeout=3) as response:
                    page = response.read().decode("utf-8")
                    self.assertNotIn("HTTP task", page)
                self.assertEqual(TaskStore(data_dir).list_tasks(), [])
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=3)


    def test_cli_run_web_starts_server_and_executes_shera_routes(self):
        with tempfile.TemporaryDirectory() as data_dir:
            process, base, page = self.start_cli_server(data_dir)
            try:
                self.assertIn("Shera Tasks", page)
                payload = urllib.parse.urlencode({"title": "CLI-launched Shera task"}).encode("utf-8")
                request = urllib.request.Request(
                    base + "/tasks",
                    data=payload,
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
                with urllib.request.urlopen(request, timeout=3) as response:
                    body = response.read().decode("utf-8")
                    self.assertIn("CLI-launched Shera task", body)
            finally:
                self.stop_cli_server(process)

    def test_cli_server_restart_preserves_persisted_tasks(self):
        with tempfile.TemporaryDirectory() as data_dir:
            first, first_base, _ = self.start_cli_server(data_dir)
            try:
                payload = urllib.parse.urlencode({"title": "Survives process restart"}).encode("utf-8")
                request = urllib.request.Request(
                    first_base + "/tasks",
                    data=payload,
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
                with urllib.request.urlopen(request, timeout=3) as response:
                    body = response.read().decode("utf-8")
                    self.assertIn("Survives process restart", body)
            finally:
                self.stop_cli_server(first)

            second, second_base, page = self.start_cli_server(data_dir)
            try:
                with urllib.request.urlopen(second_base + "/", timeout=3) as response:
                    page = response.read().decode("utf-8")
                self.assertIn("Survives process restart", page)
            finally:
                self.stop_cli_server(second)

    @unittest.skipUnless(sync_playwright is not None, "install the optional web-test extra to run Chromium tests")
    def test_real_chromium_browser_can_create_complete_and_delete_tasks(self):
        with tempfile.TemporaryDirectory() as data_dir:
            program = self.load_app()
            runtime = Interpreter(program, host_functions=make_web_host_registry(data_dir))
            server = create_http_server(runtime, "handle_request", port=0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            address, port = server.server_address
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch()
                    page = browser.new_page()
                    page.goto(f"http://{address}:{port}/", wait_until="domcontentloaded")
                    page.get_by_placeholder("New task").fill("Browser acceptance task")
                    page.get_by_role("button", name="Add task").click()
                    page.get_by_text("Browser acceptance task").wait_for(state="visible")
                    page.get_by_role("button", name="Complete").click()
                    page.get_by_text("(Completed)", exact=True).wait_for(state="visible")
                    page.get_by_role("button", name="Delete").click()
                    page.get_by_text("Browser acceptance task").wait_for(state="hidden")
                    browser.close()
                self.assertEqual(TaskStore(data_dir).list_tasks(), [])
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=3)

    def test_http_rejects_oversized_request_body(self):
        with tempfile.TemporaryDirectory() as data_dir:
            program = self.load_app()
            runtime = Interpreter(program, host_functions=make_web_host_registry(data_dir))
            server = create_http_server(runtime, "handle_request", port=0, max_request_bytes=32)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            address, port = server.server_address
            request = urllib.request.Request(
                f"http://{address}:{port}/tasks",
                data=b"title=" + (b"x" * 64),
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            try:
                with self.assertRaises(urllib.error.HTTPError) as raised:
                    urllib.request.urlopen(request, timeout=3)
                self.assertEqual(raised.exception.code, 413)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import html
import json
import os
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from src.runtime.capabilities import HostFunctionRegistry


MAX_REQUEST_BYTES = 64 * 1024
MAX_TASKS = 10_000


class TaskStore:
    """Small persistent adapter. It stores task records, not application policy."""

    def __init__(self, data_dir: str | Path):
        self.data_dir = Path(data_dir).expanduser().resolve()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.data_dir / "tasks.json"
        self._lock = threading.RLock()

    def _read(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"task store cannot be read: {exc}") from exc
        if not isinstance(raw, list):
            raise RuntimeError("task store must contain a JSON array")
        tasks: list[dict[str, Any]] = []
        for index, item in enumerate(raw):
            if not isinstance(item, dict) or set(item) != {"id", "title", "completed"}:
                raise RuntimeError(f"task store record {index} has an invalid shape")
            task_id = item["id"]
            if isinstance(task_id, bool) or not isinstance(task_id, int):
                raise RuntimeError(f"task store record {index} has an invalid id")
            if not isinstance(item["title"], str) or not isinstance(item["completed"], bool):
                raise RuntimeError(f"task store record {index} has invalid field types")
            tasks.append({
                "id": task_id,
                "title": item["title"],
                "completed": item["completed"],
            })
        return sorted(tasks, key=lambda task: task["id"])

    def _write(self, tasks: list[dict[str, Any]]) -> None:
        temp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self.data_dir,
                prefix=".tasks-",
                suffix=".tmp",
                delete=False,
            ) as handle:
                temp_path = Path(handle.name)
                json.dump(tasks, handle, ensure_ascii=False, separators=(",", ":"))
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_path, self.path)
        except OSError as exc:
            raise RuntimeError(f"task store cannot be written: {exc}") from exc
        finally:
            if temp_path is not None and temp_path.exists():
                temp_path.unlink(missing_ok=True)

    def list_tasks(self) -> list[dict[str, Any]]:
        with self._lock:
            return self._read()

    def create_task(self, title: str) -> dict[str, Any]:
        if not isinstance(title, str):
            raise TypeError("task title must be Text")
        with self._lock:
            tasks = self._read()
            if len(tasks) >= MAX_TASKS:
                raise RuntimeError(f"task store limit reached ({MAX_TASKS})")
            next_id = max((task["id"] for task in tasks), default=0) + 1
            record = {"id": next_id, "title": title, "completed": False}
            tasks.append(record)
            self._write(tasks)
            return dict(record)

    def set_completed(self, task_id: int, completed: bool) -> bool:
        with self._lock:
            tasks = self._read()
            for task in tasks:
                if task["id"] == task_id:
                    task["completed"] = bool(completed)
                    self._write(tasks)
                    return True
            return False

    def delete_task(self, task_id: int) -> bool:
        with self._lock:
            tasks = self._read()
            remaining = [task for task in tasks if task["id"] != task_id]
            if len(remaining) == len(tasks):
                return False
            self._write(remaining)
            return True


def create_http_server(
    interpreter,
    handler_name: str,
    host: str = "127.0.0.1",
    port: int = 0,
    max_request_bytes: int = MAX_REQUEST_BYTES,
) -> HTTPServer:
    """Create a bounded, single-threaded HTTP server backed by a Shera act."""

    class SheraRequestHandler(BaseHTTPRequestHandler):
        server_version = "SheraLocal/0.1"

        def log_message(self, format: str, *args: Any) -> None:
            return

        def _respond(self, status: int, body: str, head_only: bool = False) -> None:
            payload = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'",
            )
            self.end_headers()
            if not head_only:
                self.wfile.write(payload)

        def _dispatch(self, head_only: bool = False) -> None:
            method = "GET" if head_only else self.command
            parsed_url = urlsplit(self.path)
            query = parse_qs(parsed_url.query, keep_blank_values=True)
            form: dict[str, list[str]] = {}

            if method == "POST":
                raw_length = self.headers.get("Content-Length", "0")
                try:
                    content_length = int(raw_length)
                except ValueError:
                    self._respond(400, "invalid Content-Length")
                    return
                if content_length < 0 or content_length > max_request_bytes:
                    self._respond(413, "request body too large")
                    return
                content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
                if content_type != "application/x-www-form-urlencoded":
                    self._respond(415, "expected application/x-www-form-urlencoded")
                    return
                try:
                    raw_body = self.rfile.read(content_length).decode("utf-8")
                    form = parse_qs(raw_body, keep_blank_values=True)
                except (UnicodeDecodeError, ValueError):
                    self._respond(400, "invalid form body")
                    return

            values = dict(query)
            values.update(form)

            def field(name: str, default: str = "") -> str:
                found = values.get(name)
                return found[-1] if found else default

            try:
                task_id = int(field("id", "0"))
            except ValueError:
                self._respond(400, "invalid task id")
                return
            completed = field("completed", "false").lower() in ("true", "1", "yes", "on")
            arguments = [
                method,
                parsed_url.path or "/",
                field("title"),
                task_id,
                completed,
            ]
            try:
                body = interpreter.invoke_host_callback(handler_name, arguments)
                if not isinstance(body, str):
                    raise TypeError("Shera HTTP handler must return Text")
            except Exception:
                self._respond(500, "Shera handler failed")
                return
            self._respond(200, body, head_only=head_only)

        def do_GET(self) -> None:
            self._dispatch()

        def do_HEAD(self) -> None:
            self._dispatch(head_only=True)

        def do_POST(self) -> None:
            self._dispatch()

    return HTTPServer((host, port), SheraRequestHandler)


def _serve_http(interpreter, port: int, handler_name: str) -> int:
    if port < 1 or port > 65535:
        raise ValueError("HTTP port must be between 1 and 65535")
    server = create_http_server(interpreter, handler_name, host="127.0.0.1", port=port)
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def make_web_host_registry(data_dir: str | Path) -> HostFunctionRegistry:
    """Opt-in host allow-list for the first local Shera web application."""
    store = TaskStore(data_dir)
    registry = HostFunctionRegistry()
    registry.register(
        "host.http.serve",
        lambda args, runtime: _serve_http(runtime, args[0], args[1]),
        effects=("Net",),
    )
    registry.register(
        "host.tasks.list",
        lambda args, runtime: store.list_tasks(),
        effects=("IO",),
    )
    registry.register(
        "host.tasks.create",
        lambda args, runtime: store.create_task(args[0]),
        effects=("IO", "State<Tasks>"),
    )
    registry.register(
        "host.tasks.set_completed",
        lambda args, runtime: store.set_completed(args[0], args[1]),
        effects=("IO", "State<Tasks>"),
    )
    registry.register(
        "host.tasks.delete",
        lambda args, runtime: store.delete_task(args[0]),
        effects=("IO", "State<Tasks>"),
    )
    registry.register("host.html.escape", lambda args, runtime: html.escape(args[0], quote=True))
    registry.register("host.text.int_to_text", lambda args, runtime: str(args[0]))
    return registry

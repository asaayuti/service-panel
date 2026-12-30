#!/usr/bin/env python3
"""Panel Layanan — web lokal untuk mengelola service systemd buatan sendiri."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import threading
import time
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
USER_UNIT_DIR = Path.home() / ".config" / "systemd" / "user"
SYSTEM_UNIT_DIR = Path("/etc/systemd/system")

UNIT_RE = re.compile(r"^[A-Za-z0-9_.@:-]+\.(service|timer)$")
SCOPES = {
    "user": {"dir": USER_UNIT_DIR, "systemctl": ["systemctl", "--user"]},
    "system": {"dir": SYSTEM_UNIT_DIR, "systemctl": ["systemctl"]},
}
ALLOWED_ACTIONS = {"up", "down", "start", "stop", "enable", "disable"}
NON_ENABLEABLE = {"static", "masked", "generated", "transient"}
SELF_UNIT = "service-panel.service"
ACTION_LOCK = threading.Lock()


def run_systemctl(
    scope: str, *args: str, timeout: int = 20
) -> subprocess.CompletedProcess:
    cmd = [*SCOPES[scope]["systemctl"], *args]
    return subprocess.run(cmd, text=True, capture_output=True, timeout=timeout)


def discover_unit_files(scope: str) -> list[str]:
    directory = SCOPES[scope]["dir"]
    if not directory.is_dir():
        return []
    names: set[str] = set()
    for pattern in ("*.service", "*.timer"):
        for path in directory.glob(pattern):
            if path.is_symlink() or not path.is_file():
                continue
            if scope == "user" and path.name == SELF_UNIT:
                continue
            if scope == "system" and path.name.startswith("snap."):
                continue
            if UNIT_RE.match(path.name):
                names.add(path.name)
    return sorted(names)


def parse_show_output(text: str) -> dict[str, dict[str, str]]:
    units: dict[str, dict[str, str]] = {}
    current: dict[str, str] = {}
    for line in text.splitlines():
        if not line.strip():
            if "Id" in current:
                units[current["Id"]] = current
            current = {}
            continue
        if "=" in line:
            key, value = line.split("=", 1)
            current[key] = value
    if "Id" in current:
        units[current["Id"]] = current
    return units


def sudo_available() -> bool:
    try:
        result = subprocess.run(
            ["sudo", "-n", "true"], text=True, capture_output=True, timeout=5
        )
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def list_services() -> dict:
    services: list[dict] = []
    system_actions = sudo_available()
    for scope in ("user", "system"):
        names = discover_unit_files(scope)
        props: dict[str, dict[str, str]] = {}
        if names:
            try:
                result = run_systemctl(
                    scope,
                    "show",
                    *names,
                    "-p",
                    "Id",
                    "-p",
                    "Description",
                    "-p",
                    "ActiveState",
                    "-p",
                    "SubState",
                    "-p",
                    "UnitFileState",
                    "-p",
                    "LoadState",
                    timeout=15,
                )
                props = parse_show_output(result.stdout)
            except (OSError, subprocess.SubprocessError):
                props = {}
        for name in names:
            info = props.get(name, {})
            active_state = info.get("ActiveState") or "inactive"
            unit_file_state = info.get("UnitFileState") or "static"
            active = active_state in {"active", "activating", "reloading"}
            enableable = unit_file_state not in NON_ENABLEABLE
            services.append(
                {
                    "name": name,
                    "scope": scope,
                    "type": "timer" if name.endswith(".timer") else "service",
                    "description": info.get("Description") or "Tanpa deskripsi",
                    "active": active,
                    "active_state": active_state,
                    "sub_state": info.get("SubState") or "",
                    "enabled": unit_file_state.startswith("enabled"),
                    "unit_file_state": unit_file_state,
                    "enableable": enableable,
                    "load_state": info.get("LoadState") or "loaded",
                    "actions_enabled": scope == "user" or system_actions,
                }
            )
    return {
        "services": services,
        "system_actions": system_actions,
        "updated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def perform_action(scope: str, name: str, action: str) -> tuple[bool, str]:
    if scope not in SCOPES:
        return False, "Scope tidak dikenal."
    if action not in ALLOWED_ACTIONS:
        return False, "Aksi tidak dikenal."
    if not UNIT_RE.match(name) or name not in discover_unit_files(scope):
        return False, "Unit bukan service buatan pengguna yang terdaftar."
    if scope == "system" and not sudo_available():
        return False, "Butuh akses sudo tanpa password untuk mengubah service sistem."

    with ACTION_LOCK:
        if action == "up":
            services = {item["name"]: item for item in list_services()["services"]}
            item = services.get(name)
            if item and item["enableable"] and not item["enabled"]:
                args = ("enable", "--now", name)
            else:
                args = ("start", name)
        elif action == "down":
            args = ("stop", name)
        else:
            args = (action, name)
        try:
            result = run_systemctl(scope, *args)
        except (OSError, subprocess.SubprocessError) as exc:
            return False, f"Gagal menjalankan systemctl: {exc}"

    output = (result.stdout or result.stderr or "").strip()
    if result.returncode != 0:
        return False, output or f"systemctl gagal (kode {result.returncode})."
    return True, output or "Berhasil."


class Handler(BaseHTTPRequestHandler):
    server_version = "ServicePanel/1.0"

    def log_message(self, fmt: str, *args) -> None:  # noqa: A003 - stdlib API
        timestamp = time.strftime("%H:%M:%S")
        print(f"[{timestamp}] {self.address_string()} {fmt % args}", flush=True)

    def _send_json(self, payload: dict, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, path: Path) -> None:
        if not path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        content_type = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".svg": "image/svg+xml",
        }.get(path.suffix, "application/octet-stream")
        body = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802 - stdlib API
        path = urlparse(self.path).path
        if path == "/api/services":
            self._send_json(list_services())
            return
        if path in ("/", "/index.html"):
            self._send_file(STATIC_DIR / "index.html")
            return
        if path in ("/style.css", "/app.js", "/favicon.svg"):
            self._send_file(STATIC_DIR / path.lstrip("/"))
            return
        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:  # noqa: N802 - stdlib API
        if urlparse(self.path).path != "/api/action":
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        content_type = self.headers.get("Content-Type", "").split(";")[0].strip()
        if content_type != "application/json":
            self._send_json(
                {"ok": False, "message": "Content-Type harus application/json."},
                HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
            )
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0 or length > 8192:
            self._send_json(
                {"ok": False, "message": "Body tidak valid."}, HTTPStatus.BAD_REQUEST
            )
            return
        try:
            payload = json.loads(self.rfile.read(length))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(
                {"ok": False, "message": "JSON tidak valid."}, HTTPStatus.BAD_REQUEST
            )
            return
        if not isinstance(payload, dict):
            self._send_json(
                {"ok": False, "message": "Payload tidak valid."}, HTTPStatus.BAD_REQUEST
            )
            return
        scope = payload.get("scope")
        name = payload.get("name")
        action = payload.get("action")
        if not all(isinstance(value, str) for value in (scope, name, action)):
            self._send_json(
                {"ok": False, "message": "Field scope, name, action wajib diisi."},
                HTTPStatus.BAD_REQUEST,
            )
            return
        ok, message = perform_action(scope, name, action)
        self._send_json(
            {"ok": ok, "message": message}, HTTPStatus.OK if ok else HTTPStatus.CONFLICT
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Panel Layanan web lokal")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8790)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Panel Layanan berjalan di http://{args.host}:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()

import json
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import server  # noqa: E402


class DiscoveryTests(unittest.TestCase):
    def test_discover_ignores_symlinks_and_other_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "foo.service").write_text("[Unit]\n")
            (directory / "bar.timer").write_text("[Unit]\n")
            (directory / "masked.service").symlink_to("/dev/null")
            (directory / "notes.txt").write_text("x")
            scope = {"dir": directory, "systemctl": ["systemctl", "--user"]}
            with mock.patch.dict(server.SCOPES, {"user": scope}):
                names = server.discover_unit_files("user")
        self.assertEqual(names, ["bar.timer", "foo.service"])

    def test_parse_show_output_reads_multiple_blocks(self):
        text = (
            "Id=foo.service\nActiveState=active\nUnitFileState=enabled\n\n"
            "Id=bar.timer\nActiveState=inactive\nUnitFileState=static\n"
        )
        parsed = server.parse_show_output(text)
        self.assertEqual(parsed["foo.service"]["ActiveState"], "active")
        self.assertEqual(parsed["bar.timer"]["UnitFileState"], "static")


class ActionValidationTests(unittest.TestCase):
    def test_rejects_unknown_scope_action_and_path_traversal(self):
        self.assertFalse(server.perform_action("root", "foo.service", "start")[0])
        self.assertFalse(server.perform_action("user", "foo.service", "rm")[0])
        self.assertFalse(server.perform_action("user", "../foo.service", "start")[0])
        self.assertFalse(server.perform_action("user", "foo.service;id", "start")[0])

    def test_rejects_unit_that_is_not_custom(self):
        with mock.patch.object(server, "discover_unit_files", return_value=[]):
            ok, message = server.perform_action("user", "foo.service", "start")
        self.assertFalse(ok)
        self.assertIn("bukan service", message)


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def url(self, path):
        return f"http://127.0.0.1:{self.port}{path}"

    def test_api_services_returns_json_shape(self):
        with mock.patch.object(
            server,
            "list_services",
            return_value={"services": [], "updated_at": "x"},
        ):
            with urlopen(self.url("/api/services")) as response:
                payload = json.loads(response.read())
        self.assertEqual(payload["services"], [])
        self.assertNotIn("system_actions", payload)

    def test_post_requires_json_content_type(self):
        request = Request(
            self.url("/api/action"),
            data=b"{}",
            method="POST",
            headers={"Content-Type": "text/plain"},
        )
        with self.assertRaises(HTTPError) as ctx:
            urlopen(request)
        self.assertEqual(ctx.exception.code, 415)

    def test_post_rejects_invalid_json(self):
        request = Request(
            self.url("/api/action"),
            data=b"bukan json",
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        with self.assertRaises(HTTPError) as ctx:
            urlopen(request)
        self.assertEqual(ctx.exception.code, 400)

    def test_static_index_is_served(self):
        with urlopen(self.url("/")) as response:
            body = response.read().decode()
        self.assertIn("Panel Layanan", body)
        self.assertIn('rel="icon"', body)
        self.assertIn("/favicon.svg", body)
        self.assertIn('id="theme-toggle"', body)
        self.assertIn("panel-theme", body)

    def test_favicon_is_served_as_svg(self):
        with urlopen(self.url("/favicon.svg")) as response:
            content_type = response.headers.get("Content-Type")
            body = response.read().decode()
        self.assertEqual(content_type, "image/svg+xml")
        self.assertIn("<svg", body)
        self.assertIn('rx="58"', body)


if __name__ == "__main__":
    unittest.main()

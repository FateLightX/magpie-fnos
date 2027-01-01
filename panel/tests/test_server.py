import importlib
import json
import os
import socket
import sys
import tempfile
import threading
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
APP_DIR = ROOT / "panel" / "app"
sys.path.insert(0, str(APP_DIR))
import server as srv  # noqa: E402


ENV_KEYS = [
    "PANEL_ALLOW_NO_AUTH",
    "PANEL_DATA_DIR",
    "PANEL_PORT",
    "PANEL_VERSION",
    "GATEWAY_PREFIX",
    "WWW_DIR",
    "SOCKET_PATH",
    "TRIM_APPDEST",
    "TRIM_PKGVAR",
    "TRIM_APPNAME",
    "TRIM_APPVER",
]


def unix_request(socket_path, method, path, headers=None):
    headers = headers or {}
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(4)
    sock.connect(str(socket_path))
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "Connection: close"]
    for key, value in headers.items():
        lines.append(f"{key}: {value}")
    sock.sendall(("\r\n".join(lines) + "\r\n\r\n").encode("utf-8"))
    chunks = []
    while True:
        chunk = sock.recv(65536)
        if not chunk:
            break
        chunks.append(chunk)
    sock.close()
    raw = b"".join(chunks)
    head, _, payload = raw.partition(b"\r\n\r\n")
    first = head.split(b"\r\n", 1)[0]
    status = int(first.split(b" ")[1])
    parsed_headers = {}
    for line in head.split(b"\r\n")[1:]:
        if b":" in line:
            key, value = line.split(b":", 1)
            parsed_headers[key.decode().strip().lower()] = value.decode().strip()
    return status, parsed_headers, payload


class PanelServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="magpie-panel-test-"))
        self.sock_path = self.tmp / "app.sock"
        self.saved = {key: os.environ.get(key) for key in ENV_KEYS}
        os.environ.update(
            {
                "PANEL_ALLOW_NO_AUTH": "0",
                "PANEL_DATA_DIR": str(self.tmp / "data"),
                "PANEL_PORT": "",
                "PANEL_VERSION": "1.0.13",
                "GATEWAY_PREFIX": "/app/magpie/panel",
                "WWW_DIR": str(APP_DIR / "www"),
                "SOCKET_PATH": str(self.sock_path),
                "TRIM_APPDEST": "",
                "TRIM_PKGVAR": "",
                "TRIM_APPNAME": "",
                "TRIM_APPVER": "1.0.13",
            }
        )
        importlib.reload(srv)

    def tearDown(self):
        for key, value in self.saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        try:
            self.sock_path.unlink()
        except OSError:
            pass

    def _start(self):
        server, bound = srv.make_server()
        self.assertEqual(bound, self.sock_path)
        thread = threading.Thread(
            target=server.serve_forever,
            kwargs={"poll_interval": 0.1},
            daemon=True,
        )
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.addCleanup(thread.join, 2)
        return server

    def test_health_prefix_auth_and_assets(self):
        self._start()

        status, _, body = unix_request(self.sock_path, "GET", "/api/health")
        self.assertEqual(status, 200)
        health = json.loads(body)
        self.assertTrue(health["ok"])
        self.assertEqual(health["name"], "magpie-panel")
        self.assertEqual(health["version"], "1.0.13")
        self.assertEqual(health["gateway_prefix"], "/app/magpie/panel")

        status, _, _ = unix_request(self.sock_path, "GET", "/api/status")
        self.assertEqual(status, 401)

        status, headers, body = unix_request(
            self.sock_path,
            "GET",
            "/app/magpie/panel/",
            headers={"Sec-Fetch-Dest": "iframe", "Sec-Fetch-Mode": "navigate"},
        )
        self.assertEqual(status, 200)
        self.assertIn(b"magpie", body)
        self.assertIn("text/html", headers.get("content-type", ""))

        status, _, body = unix_request(
            self.sock_path,
            "GET",
            "/app/magpie/panel/",
            headers={"Sec-Fetch-Dest": "document", "Sec-Fetch-Mode": "navigate"},
        )
        self.assertEqual(status, 403)
        self.assertIn(b"iframe", body)

        status, _, _ = unix_request(self.sock_path, "GET", "/app/magpie")
        self.assertEqual(status, 404)

        status, headers, _ = unix_request(
            self.sock_path, "GET", "/app/magpie/panel"
        )
        self.assertEqual(status, 308)
        self.assertEqual(headers.get("location"), "/app/magpie/panel/")

        status, _, _ = unix_request(
            self.sock_path,
            "GET",
            "/app/magpie/panel/assets/magpie-icon.png",
        )
        self.assertEqual(status, 200)

        status, _, _ = unix_request(
            self.sock_path,
            "GET",
            "/app/magpie/panel/../server.py",
        )
        self.assertIn(status, (400, 403))


if __name__ == "__main__":
    unittest.main()

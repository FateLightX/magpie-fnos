import importlib
import json
import os
import shutil
import socket
import socketserver
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
APP_DIR = ROOT / "panel" / "app"
sys.path.insert(0, str(APP_DIR))
import server as srv  # noqa: E402


ENV_KEYS = [
    "PANEL_MAGPIE_APP_DIR",
    "PANEL_MAGPIE_DATA_DIR",
    "PANEL_MAGPIE_BIN",
    "PANEL_MAGPIE_GATEWAY_URL",
    "PANEL_MAGPIE_WEB_PORT",
    "PANEL_BUN_BIN",
    "PANEL_PROC_ROOT",
    "PANEL_DATA_DIR",
    "PANEL_ALLOW_NO_AUTH",
    "PANEL_PORT",
    "PANEL_GITHUB_API",
    "PANEL_CPU_SAMPLE_WAIT",
    "PANEL_UPDATE_CACHE_SECONDS",
    "PANEL_UPDATE_MIN_INTERVAL",
    "PANEL_VERSION",
    "GATEWAY_PREFIX",
    "WWW_DIR",
    "SOCKET_PATH",
]


class FakeHandler(BaseHTTPRequestHandler):
    payload = {}
    hits = []

    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        type(self).hits.append(self.path)
        body = json.dumps(type(self).payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class SimpleHTTPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


def start_json_server(payload, handler_cls=None):
    cls = handler_cls or type("JsonHandler", (FakeHandler,), {"payload": payload, "hits": []})
    httpd = SimpleHTTPServer(("127.0.0.1", 0), cls)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd, cls, thread


def unix_request(socket_path, method, path, headers=None, body=b""):
    headers = headers or {}
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(4)
    sock.connect(str(socket_path))
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "Connection: close"]
    for key, value in headers.items():
        lines.append(f"{key}: {value}")
    if body:
        lines.append(f"Content-Length: {len(body)}")
    request = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body
    sock.sendall(request)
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


def make_elf(path, machine=0x3E, with_interp=False):
    header = bytearray(64)
    header[0:4] = b"\x7fELF"
    header[4] = 2
    header[5] = 1
    header[6] = 1
    struct.pack_into("<H", header, 16, 2)
    struct.pack_into("<H", header, 18, machine)
    struct.pack_into("<I", header, 20, 1)
    struct.pack_into("<Q", header, 32, 64)
    struct.pack_into("<H", header, 52, 64)
    struct.pack_into("<H", header, 54, 56)
    struct.pack_into("<H", header, 56, 1)
    ph = bytearray(56)
    struct.pack_into("<I", ph, 0, 3 if with_interp else 1)
    Path(path).write_bytes(bytes(header) + bytes(ph))


class BaseFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="magpie-panel-test-"))
        self.app_root = self.tmp / "magpie"
        self.target = self.app_root / "target"
        self.data_dir = self.tmp / "appdata"
        self.proc_root = self.tmp / "proc"
        self.panel_data = self.tmp / "panel-data"
        self.target.mkdir(parents=True)
        (self.data_dir / "home" / ".config" / "magpie").mkdir(parents=True)
        (self.proc_root / "43210").mkdir(parents=True)
        self.binary = self.target / "magpie"
        self.binary.write_text("#!/bin/sh\necho 'magpie 0.1.4405'\n", encoding="utf-8")
        self.binary.chmod(0o755)
        (self.app_root / "manifest").write_text(
            "appname = magpie\nversion = 0.1.4409\nplatform = x86\n"
            "service_port = 3430\ninstall_dep_apps = bunjs\n",
            encoding="utf-8",
        )
        (self.data_dir / "home" / ".config" / "magpie" / "gateway.json").write_text(
            json.dumps(
                {
                    "addr": "127.0.0.1:3425",
                    "pid": 43210,
                    "serves": "web",
                    "version": "0.1.4405",
                    "started": "2026-12-24T06:12:00Z",
                }
            ),
            encoding="utf-8",
        )
        (self.data_dir / "app.pid").write_text("43210\n", encoding="utf-8")
        fields = [
            "S", "1", "1", "1", "0", "-1", "4194560", "100", "0", "0", "0",
            "25", "10", "0", "0", "20", "0", "8", "0", "12345",
            "123456789", "4500", "0", "0",
        ]
        (self.proc_root / "43210" / "stat").write_text(
            "43210 (magpie) " + " ".join(fields) + "\n", encoding="utf-8"
        )
        (self.proc_root / "43210" / "status").write_text(
            "VmRSS:\t 182600 kB\nVmSize:\t 500000 kB\nVmHWM:\t 200000 kB\nThreads:\t 8\n",
            encoding="utf-8",
        )
        (self.proc_root / "43210" / "cmdline").write_bytes(
            (str(self.binary) + "\0web\0--addr\00.0.0.0:3430\0").encode("utf-8")
        )
        (self.proc_root / "uptime").write_text("100000.0 0.0\n", encoding="utf-8")
        (self.proc_root / "meminfo").write_text("MemTotal:       16384000 kB\n", encoding="utf-8")
        self.bun = self.tmp / "bun"
        self.bun.write_text("#!/bin/sh\necho '1.3.9'\n", encoding="utf-8")
        self.bun.chmod(0o755)
        self.web_server = socketserver.TCPServer(("127.0.0.1", 0), socketserver.BaseRequestHandler)
        self.web_port = self.web_server.server_address[1]
        self.web_thread = threading.Thread(target=self.web_server.serve_forever, daemon=True)
        self.web_thread.start()
        self.gateway_http, _, _ = start_json_server(
            {"name": "magpie", "version": "0.1.4405", "models": 3, "pid": 43210, "serves": "web"}
        )
        self.github_http, self.github_cls, _ = start_json_server({})
        self.env = {
            "PANEL_MAGPIE_APP_DIR": str(self.app_root),
            "PANEL_MAGPIE_DATA_DIR": str(self.data_dir),
            "PANEL_MAGPIE_BIN": str(self.binary),
            "PANEL_MAGPIE_GATEWAY_URL": f"http://127.0.0.1:{self.gateway_http.server_address[1]}",
            "PANEL_MAGPIE_WEB_PORT": str(self.web_port),
            "PANEL_BUN_BIN": str(self.bun),
            "PANEL_PROC_ROOT": str(self.proc_root),
            "PANEL_DATA_DIR": str(self.panel_data),
            "PANEL_ALLOW_NO_AUTH": "0",
            "PANEL_PORT": "",
            "PANEL_GITHUB_API": f"http://127.0.0.1:{self.github_http.server_address[1]}",
            "PANEL_CPU_SAMPLE_WAIT": "0.01",
            "PANEL_UPDATE_CACHE_SECONDS": "600",
            "PANEL_UPDATE_MIN_INTERVAL": "1",
            "PANEL_VERSION": "1.0.0",
            "GATEWAY_PREFIX": "/app/magpie-dashboard",
            "WWW_DIR": str(ROOT / "panel" / "app" / "www"),
            "SOCKET_PATH": str(self.tmp / "app.sock"),
        }
        self._saved_env = {key: os.environ.get(key) for key in ENV_KEYS}
        os.environ.update(self.env)
        self.srv = importlib.reload(srv)
        self.srv._reset_runtime_caches()

    def tearDown(self):
        try:
            self.web_server.shutdown()
            self.web_server.server_close()
        except Exception:
            pass
        try:
            self.gateway_http.shutdown()
            self.gateway_http.server_close()
        except Exception:
            pass
        try:
            self.github_http.shutdown()
            self.github_http.server_close()
        except Exception:
            pass
        for key, value in self._saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        importlib.reload(srv)
        shutil.rmtree(self.tmp, ignore_errors=True)


class PureFunctionTests(unittest.TestCase):
    def test_version_compare(self):
        self.assertTrue(srv.version_newer("v0.1.7875", "0.1.4405"))
        self.assertFalse(srv.version_newer("v0.1.4409", "0.1.4409"))
        self.assertTrue(srv.version_newer("0.1.4409", "0.1.4405"))
        self.assertIsNone(srv.version_newer(None, "0.1.1"))

    def test_parse_install_deps(self):
        self.assertEqual(srv.parse_install_deps("bunjs"), ["bunjs"])
        self.assertEqual(srv.parse_install_deps("nodejs_v26:bunjs"), ["nodejs_v26", "bunjs"])

    def test_elf_info(self):
        with tempfile.TemporaryDirectory() as tmp:
            static_path = Path(tmp) / "static"
            make_elf(static_path, 0x3E, with_interp=False)
            info = srv.read_elf_info(static_path)
            self.assertEqual(info["arch"], "x86_64")
            self.assertEqual(info["elf_class"], "ELF64")
            self.assertTrue(info["static"])
            dynamic_path = Path(tmp) / "dynamic"
            make_elf(dynamic_path, 0xB7, with_interp=True)
            info = srv.read_elf_info(dynamic_path)
            self.assertEqual(info["arch"], "arm64")
            self.assertFalse(info["static"])

    def test_proc_stat_parse(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = Path(tmp)
            (proc / "1").mkdir()
            (proc / "1" / "stat").write_text(
                "1 (mag pie) S 0 0 0 0 0 0 0 0 0 0 25 10 0 0 20 0 8 0 12345 999 4500 0\n",
                encoding="utf-8",
            )
            old = srv.PROC_ROOT
            srv.PROC_ROOT = proc
            try:
                stat = srv.read_proc_stat(1)
            finally:
                srv.PROC_ROOT = old
            self.assertEqual(stat["utime"], 25)
            self.assertEqual(stat["stime"], 10)
            self.assertEqual(stat["starttime"], 12345)
            self.assertEqual(stat["rss_pages"], 4500)


class StatusAndApiTests(BaseFixture):
    def _configure_github(self):
        releases = [
            {
                "tag_name": "v0.1.4409",
                "draft": False,
                "prerelease": False,
                "html_url": "https://github.com/YUNXI-fi/magpie-fnos/releases/tag/v0.1.4409",
                "published_at": "2026-11-25T06:36:19Z",
                "assets": [
                    {
                        "name": "magpie-0.1.4409-fnos-x86.fpk",
                        "browser_download_url": "https://example.invalid/magpie-x86.fpk",
                    },
                    {
                        "name": "magpie-0.1.4409-fnos-arm64.fpk",
                        "browser_download_url": "https://example.invalid/magpie-arm64.fpk",
                    },
                ],
            }
        ]
        upstream = {
            "tag_name": "v0.1.7875",
            "html_url": "https://github.com/yetone/magpie-releases/releases/tag/v0.1.7875",
            "published_at": "2026-12-27T20:25:25Z",
        }

        class GitHubHandler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def do_GET(self):
                parsed = urllib.parse.urlsplit(self.path)
                if parsed.path.endswith("/releases"):
                    body = json.dumps(releases).encode()
                elif parsed.path.endswith("/releases/latest"):
                    body = json.dumps(upstream).encode()
                else:
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.github_http.shutdown()
        self.github_http.server_close()
        self.github_http = SimpleHTTPServer(("127.0.0.1", 0), GitHubHandler)
        threading.Thread(target=self.github_http.serve_forever, daemon=True).start()
        os.environ["PANEL_GITHUB_API"] = f"http://127.0.0.1:{self.github_http.server_address[1]}"
        self.srv = importlib.reload(srv)
        self.srv._reset_runtime_caches()

    def test_collect_status(self):
        status = self.srv.collect_status()
        magpie = status["magpie"]
        self.assertEqual(magpie["health"], "healthy")
        self.assertEqual(magpie["pid"], 43210)
        self.assertEqual(magpie["version"], "0.1.4405")
        self.assertEqual(magpie["package_version"], "0.1.4409")
        self.assertEqual(magpie["models"], 3)
        self.assertEqual(magpie["memory_rss_bytes"], 182600 * 1024)
        self.assertAlmostEqual(magpie["memory_percent"], 1.11, places=2)
        self.assertTrue(magpie["web"]["reachable"])
        self.assertTrue(magpie["gateway"]["healthy"])
        self.assertEqual(magpie["arch"]["host"], "x86_64")
        self.assertEqual(magpie["arch"]["platform"], "x86")
        self.assertTrue(status["dependencies"]["bun"]["installed"])
        self.assertEqual(status["dependencies"]["bun"]["version"], "1.3.9")
        self.assertIn("bunjs", status["dependencies"]["declared"])
        self.assertEqual(magpie["started_at"], "2026-12-24T06:12:00Z")

    def test_check_updates(self):
        self._configure_github()
        update = self.srv.check_updates(force=True)
        self.assertTrue(update["ok"])
        self.assertEqual(update["upstream"]["latest"], "0.1.7875")
        self.assertTrue(update["upstream"]["has_update"])
        self.assertEqual(update["fnos"]["latest"], "0.1.4409")
        self.assertFalse(update["fnos"]["has_update"])
        self.assertEqual(update["fnos"]["asset_url"], "https://example.invalid/magpie-x86.fpk")
        self.assertIsNone(update["panel"]["latest"])
        self.assertFalse(update["panel"]["has_update"])

    def test_check_updates_panel_asset_not_mixed_with_main_package(self):
        releases = [
            {
                "tag_name": "v0.1.4409",
                "draft": False,
                "prerelease": False,
                "html_url": "https://github.com/YUNXI-fi/magpie-fnos/releases/tag/v0.1.4409",
                "published_at": "2026-11-25T06:36:19Z",
                "assets": [
                    {
                        "name": "magpie-0.1.4409-fnos-x86.fpk",
                        "browser_download_url": "https://example.invalid/magpie-x86.fpk",
                    },
                    {
                        "name": "magpie-0.1.4409-fnos-arm64.fpk",
                        "browser_download_url": "https://example.invalid/magpie-arm64.fpk",
                    },
                    {
                        "name": "magpie-dashboard-1.0.1-fnos-all.fpk",
                        "browser_download_url": "https://example.invalid/dashboard.fpk",
                    },
                ],
            }
        ]
        upstream = {
            "tag_name": "v0.1.7875",
            "html_url": "https://github.com/yetone/magpie-releases/releases/tag/v0.1.7875",
            "published_at": "2026-12-27T20:25:25Z",
        }

        class GitHubHandler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def do_GET(self):
                parsed = urllib.parse.urlsplit(self.path)
                if parsed.path.endswith("/releases"):
                    body = json.dumps(releases).encode()
                elif parsed.path.endswith("/releases/latest"):
                    body = json.dumps(upstream).encode()
                else:
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.github_http.shutdown()
        self.github_http.server_close()
        self.github_http = SimpleHTTPServer(("127.0.0.1", 0), GitHubHandler)
        threading.Thread(target=self.github_http.serve_forever, daemon=True).start()
        os.environ["PANEL_GITHUB_API"] = f"http://127.0.0.1:{self.github_http.server_address[1]}"
        self.srv = importlib.reload(srv)
        self.srv._reset_runtime_caches()
        update = self.srv.check_updates(force=True)
        self.assertEqual(update["fnos"]["asset_url"], "https://example.invalid/magpie-x86.fpk")
        self.assertEqual(update["panel"]["latest"], "1.0.1")
        self.assertTrue(update["panel"]["has_update"])
        self.assertEqual(update["panel"]["asset_url"], "https://example.invalid/dashboard.fpk")

    def test_panel_only_release_does_not_become_main_package_update(self):
        panel_releases = [
            {
                "tag_name": "v1.0.0",
                "draft": False,
                "prerelease": False,
                "html_url": "https://github.com/FateLightX/magpie-fnos/releases/tag/v1.0.0",
                "published_at": "2026-12-27T21:20:00Z",
                "assets": [
                    {
                        "name": "magpie-dashboard-1.0.0-fnos-all.fpk",
                        "browser_download_url": "https://example.invalid/dashboard-1.0.0.fpk",
                    }
                ],
            }
        ]
        original_releases = [
            {
                "tag_name": "v0.1.4409",
                "draft": False,
                "prerelease": False,
                "html_url": "https://github.com/YUNXI-fi/magpie-fnos/releases/tag/v0.1.4409",
                "published_at": "2026-11-25T06:36:19Z",
                "assets": [
                    {
                        "name": "magpie-0.1.4409-fnos-x86.fpk",
                        "browser_download_url": "https://example.invalid/original-x86.fpk",
                    }
                ],
            }
        ]
        upstream = {
            "tag_name": "v0.1.7875",
            "html_url": "https://github.com/yetone/magpie-releases/releases/tag/v0.1.7875",
            "published_at": "2026-12-27T20:25:25Z",
        }

        class GitHubHandler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def do_GET(self):
                parsed = urllib.parse.urlsplit(self.path)
                if parsed.path == "/repos/FateLightX/magpie-fnos/releases":
                    body = json.dumps(panel_releases).encode()
                elif parsed.path == "/repos/YUNXI-fi/magpie-fnos/releases":
                    body = json.dumps(original_releases).encode()
                elif parsed.path == "/repos/yetone/magpie-releases/releases/latest":
                    body = json.dumps(upstream).encode()
                else:
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.github_http.shutdown()
        self.github_http.server_close()
        self.github_http = SimpleHTTPServer(("127.0.0.1", 0), GitHubHandler)
        threading.Thread(target=self.github_http.serve_forever, daemon=True).start()
        os.environ["PANEL_GITHUB_API"] = f"http://127.0.0.1:{self.github_http.server_address[1]}"
        self.srv = importlib.reload(srv)
        self.srv._reset_runtime_caches()
        update = self.srv.check_updates(force=True)
        self.assertEqual(update["fnos"]["latest"], "0.1.4409")
        self.assertFalse(update["fnos"]["has_update"])
        self.assertEqual(update["fnos"]["asset_url"], "https://example.invalid/original-x86.fpk")
        self.assertEqual(update["panel"]["latest"], "1.0.0")
        self.assertFalse(update["panel"]["has_update"])
        self.assertEqual(update["panel"]["asset_url"], "https://example.invalid/dashboard-1.0.0.fpk")
        self.assertTrue(update["upstream"]["has_update"])

    def test_http_api_over_unix_socket(self):
        sock_path = Path(self.env["SOCKET_PATH"])
        server, bound = self.srv.make_server()
        self.assertEqual(bound, sock_path)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        thread.start()
        try:
            status, _, body = unix_request(sock_path, "GET", "/api/health")
            self.assertEqual(status, 200)
            self.assertTrue(json.loads(body)["ok"])

            status, _, body = unix_request(sock_path, "GET", "/api/status")
            self.assertEqual(status, 401)

            status, _, body = unix_request(
                sock_path,
                "GET",
                "/api/status",
                headers={"X-Trim-Userid": "1000"},
            )
            self.assertEqual(status, 200)
            payload = json.loads(body)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["status"]["magpie"]["version"], "0.1.4405")

            status, headers, body = unix_request(sock_path, "GET", "/app/magpie-dashboard/")
            self.assertEqual(status, 200)
            self.assertIn(b"magpie", body)
            self.assertIn("text/html", headers.get("content-type", ""))

            status, headers, _ = unix_request(sock_path, "GET", "/app/magpie-dashboard")
            self.assertEqual(status, 308)
            self.assertEqual(headers.get("location"), "/app/magpie-dashboard/")

            status, _, _ = unix_request(sock_path, "GET", "/app/magpie-dashboard/assets/magpie-icon.png")
            self.assertEqual(status, 200)

            status, _, _ = unix_request(sock_path, "GET", "/app/magpie-dashboard/../server.py")
            self.assertIn(status, (400, 403))

            status, _, body = unix_request(
                sock_path,
                "POST",
                "/app/magpie-dashboard/api/check-update",
                headers={"X-Trim-Userid": "1000", "Content-Type": "application/json"},
                body=b"{}",
            )
            self.assertEqual(status, 200)
            self.assertIn("update", json.loads(body))
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)
            try:
                sock_path.unlink()
            except OSError:
                pass


class LifecycleTests(BaseFixture):
    def test_cmd_main_start_status_stop(self):
        app_target = self.tmp / "installed" / "target"
        app_target.mkdir(parents=True)
        shutil.copytree(ROOT / "panel" / "app" / "www", app_target / "www")
        shutil.copy2(ROOT / "panel" / "app" / "server.py", app_target / "server.py")
        data_dir = self.tmp / "installed-data"
        sock = self.tmp / "installed.sock"
        env = os.environ.copy()
        env.update(self.env)
        env.update(
            {
                "TRIM_APPNAME": "magpie-dashboard",
                "TRIM_APPDEST": str(app_target),
                "TRIM_PKGVAR": str(data_dir),
                "TRIM_APPDEST_SOCK": str(sock),
                "TRIM_APPVER": "1.0.0",
                "PANEL_DATA_DIR": str(data_dir),
                "SOCKET_PATH": str(sock),
                "PANEL_ALLOW_NO_AUTH": "1",
                "PATH": os.environ.get("PATH", "") + ":/usr/bin:/bin",
            }
        )
        main_script = ROOT / "panel" / "cmd" / "main"
        start = subprocess.run(["bash", str(main_script), "start"], env=env, capture_output=True, text=True, timeout=20)
        self.assertEqual(start.returncode, 0, msg=start.stderr + start.stdout)
        try:
            status = subprocess.run(["bash", str(main_script), "status"], env=env, capture_output=True, text=True, timeout=10)
            self.assertEqual(status.returncode, 0, msg=status.stderr + status.stdout)
            code, _, body = unix_request(sock, "GET", "/api/health")
            self.assertEqual(code, 200)
            self.assertTrue(json.loads(body)["ok"])
            code, _, body = unix_request(sock, "GET", "/api/status")
            self.assertEqual(code, 200)
            self.assertTrue(json.loads(body)["ok"])
        finally:
            stop = subprocess.run(["bash", str(main_script), "stop"], env=env, capture_output=True, text=True, timeout=15)
            self.assertEqual(stop.returncode, 0, msg=stop.stderr + stop.stdout)
        status = subprocess.run(["bash", str(main_script), "status"], env=env, capture_output=True, text=True, timeout=10)
        self.assertEqual(status.returncode, 3)


class PackagingTests(unittest.TestCase):
    def test_manifest_and_ui_config(self):
        manifest = srv.parse_manifest(ROOT / "panel" / "manifest")
        self.assertEqual(manifest["appname"], "magpie-dashboard")
        self.assertEqual(manifest["version"], (ROOT / "panel" / "VERSION").read_text().strip())
        self.assertEqual(manifest["display_name"], "magpie")
        self.assertEqual(manifest["platform"], "all")
        self.assertEqual(manifest["micro_app"], "true")
        self.assertEqual(manifest["checkport"], "false")
        self.assertEqual(manifest["desktop_applaunchname"], "magpie-dashboard.main")
        ui = json.loads((ROOT / "panel" / "app" / "ui" / "config").read_text())
        self.assertEqual(list(ui[".url"].keys()), ["magpie-dashboard.main"])
        entry = ui[".url"]["magpie-dashboard.main"]
        self.assertEqual(entry["title"], "magpie")
        self.assertEqual(entry["gatewaySocket"], "app.sock")
        self.assertEqual(entry["gatewayPrefix"], "/app/magpie-dashboard")
        self.assertEqual(entry["url"], "/app/magpie-dashboard/")
        self.assertTrue(entry["microApp"])
        self.assertEqual(entry["port"], "")
        self.assertFalse((ROOT / "panel" / "manifest").read_text().count("install_dep_apps"))

    def test_original_packaging_unchanged(self):
        if shutil.which("git") is None or not (ROOT / ".git").exists():
            self.skipTest("git checkout not available")
        proc = subprocess.run(
            ["git", "diff", "--quiet", "HEAD", "--", "packaging"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, msg="original packaging directory must remain unchanged")

    def test_build_script_with_fake_fnpack(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            shutil.copytree(ROOT / "panel", project / "panel")
            fake = Path(tmp) / "fake-fnpack"
            fake.write_text(
                "#!/bin/bash\n"
                "set -euo pipefail\n"
                "app=$(sed -n 's/^appname[[:space:]]*=[[:space:]]*//p' manifest | head -1 | tr -d '[:space:]')\n"
                "tar -czf \"${app}.fpk\" manifest app cmd config ICON.PNG ICON_256.PNG\n",
                encoding="utf-8",
            )
            fake.chmod(0o755)
            env = os.environ.copy()
            env.update({"FNPACK": str(fake), "PKG_VERSION": "1.2.3"})
            proc = subprocess.run(
                ["bash", str(project / "panel" / "build.sh")],
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr + proc.stdout)
            out = project / "dist" / "fnos-all" / "magpie-dashboard-1.2.3-fnos-all.fpk"
            self.assertTrue(out.is_file())
            self.assertTrue((project / "dist" / "fnos-all" / "SHA256SUMS").is_file())
            listing = subprocess.run(["tar", "-tzf", str(out)], capture_output=True, text=True, check=True).stdout
            for name in ("manifest", "app/server.py", "app/www/index.html", "cmd/main", "config/privilege", "ICON.PNG"):
                self.assertIn(name, listing)
            manifest = subprocess.run(
                ["tar", "-xOzf", str(out), "manifest"], capture_output=True, text=True, check=True
            ).stdout
            self.assertIn("version               = 1.2.3", manifest)


if __name__ == "__main__":
    unittest.main()

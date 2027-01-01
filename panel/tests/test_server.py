import hashlib
import importlib
import json
import os
import re
import shutil
import socket
import socketserver
import struct
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import unittest
import urllib.parse
import http.server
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
    "PANEL_GITHUB_BASE",
    "PANEL_CPU_SAMPLE_WAIT",
    "PANEL_UPDATE_CACHE_SECONDS",
    "PANEL_UPDATE_MIN_INTERVAL",
    "PANEL_VERSION",
    "PANEL_FPK_REPO",
    "GATEWAY_PREFIX",
    "WWW_DIR",
    "SOCKET_PATH",
    "TRIM_APPDEST",
    "TRIM_PKGVAR",
    "TRIM_APPNAME",
    "TRIM_APPVER",
    "TRIM_APPDEST_SOCK",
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


def release(tag, published_at, assets):
    return {
        "tag_name": tag,
        "draft": False,
        "prerelease": False,
        "html_url": f"https://github.com/release-owner/magpie-fnos/releases/tag/{tag}",
        "published_at": published_at,
        "assets": [
            {"name": name, "browser_download_url": url}
            for name, url in assets
        ],
    }


def configure_github(test, panel_releases, original_releases=None, upstream=None):
    upstream = upstream or {
        "tag_name": "v0.1.7875",
        "html_url": "https://github.com/yetone/magpie-releases/releases/tag/v0.1.7875",
        "published_at": "2026-12-27T20:25:25Z",
    }
    stable_panel = [
        item for item in panel_releases
        if isinstance(item, dict) and not item.get("draft") and not item.get("prerelease")
    ]
    panel_tag = stable_panel[0].get("tag_name") if stable_panel else None
    upstream_tag = upstream.get("tag_name") or "v0.1.7875"
    assets_by_tag = {
        item.get("tag_name"): {
            asset.get("name")
            for asset in (item.get("assets") or [])
            if isinstance(asset, dict)
        }
        for item in stable_panel
    }

    class GitHubHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def _redirect_tag(self, repo, tag):
            self.send_response(302)
            self.send_header("Location", f"/{repo}/releases/tag/{tag}")
            self.end_headers()

        def do_GET(self):
            path = urllib.parse.urlsplit(self.path).path
            if path == "/release-owner/magpie-fnos/releases/latest" and panel_tag:
                self._redirect_tag("release-owner/magpie-fnos", panel_tag)
                return
            if path == "/yetone/magpie-releases/releases/latest":
                self._redirect_tag("yetone/magpie-releases", upstream_tag)
                return
            if "/releases/tag/" in path:
                body = b"ok"
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_response(404)
            self.end_headers()

        def do_HEAD(self):
            path = urllib.parse.urlsplit(self.path).path
            parts = path.split("/")
            if (
                len(parts) >= 2
                and path.startswith("/release-owner/magpie-fnos/releases/download/")
                and parts[-1] in assets_by_tag.get(parts[-2], set())
            ):
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self.send_response(404)
            self.end_headers()

        def do_POST(self):
            self.send_response(405)
            self.end_headers()

    try:
        test.github_http.shutdown()
        test.github_http.server_close()
    except Exception:
        pass
    test.github_http = SimpleHTTPServer(("127.0.0.1", 0), GitHubHandler)
    threading.Thread(target=test.github_http.serve_forever, daemon=True).start()
    os.environ["PANEL_GITHUB_BASE"] = f"http://127.0.0.1:{test.github_http.server_address[1]}"
    test.srv = importlib.reload(srv)
    test.srv._reset_runtime_caches()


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
            "appname = magpie\nversion = 1.0.8\nplatform = x86\n"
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
        self.github_http, _, _ = start_json_server({})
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
            "PANEL_GITHUB_BASE": f"http://127.0.0.1:{self.github_http.server_address[1]}",
            "PANEL_CPU_SAMPLE_WAIT": "0.01",
            "PANEL_UPDATE_CACHE_SECONDS": "600",
            "PANEL_UPDATE_MIN_INTERVAL": "1",
            "PANEL_VERSION": "1.0.8",
            "PANEL_FPK_REPO": "release-owner/magpie-fnos",
            "GATEWAY_PREFIX": "/app/magpie/panel",
            "WWW_DIR": str(ROOT / "panel" / "app" / "www"),
            "SOCKET_PATH": str(self.tmp / "app.sock"),
            "TRIM_APPDEST": "",
            "TRIM_PKGVAR": "",
            "TRIM_APPNAME": "",
            "TRIM_APPVER": "",
            "TRIM_APPDEST_SOCK": "",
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
        self.assertTrue(srv.version_newer("v1.0.2", "0.1.4409"))
        self.assertTrue(srv.version_newer("v0.1.7875", "0.1.4405"))
        self.assertFalse(srv.version_newer("v1.0.2", "1.0.2"))
        self.assertTrue(srv.version_newer("0.1.4409", "0.1.4405"))
        self.assertIsNone(srv.version_newer(None, "0.1.1"))

    def test_parse_install_deps(self):
        self.assertEqual(srv.parse_install_deps("bunjs"), ["bunjs"])
        self.assertEqual(srv.parse_install_deps("nodejs_v26:bunjs"), ["nodejs_v26", "bunjs"])

    def test_main_package_asset_detection(self):
        self.assertTrue(srv._is_main_package_asset("magpie-1.0.2-fnos-x86.fpk", "x86"))
        self.assertTrue(srv._is_main_package_asset("magpie-1.0.2-fnos-arm64.fpk", "arm"))
        self.assertFalse(srv._is_main_package_asset("magpie-dashboard-1.0.1-fnos-all.fpk", "x86"))
        self.assertEqual(srv._main_asset_version("magpie-1.0.2-fnos-x86.fpk"), "1.0.2")
        self.assertEqual(srv._current_arch_key("arm64", "x86_64"), "arm")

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

    def test_proc_matches_magpie_excludes_panel_server(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = Path(tmp)
            (proc / "1").mkdir()
            (proc / "2").mkdir()
            binary = Path("/var/apps/magpie/target/magpie")
            (proc / "1" / "cmdline").write_bytes(
                b"/usr/bin/python3\0/var/apps/magpie/target/panel/server.py\0"
            )
            (proc / "2" / "cmdline").write_bytes(
                b"/var/apps/magpie/target/magpie\0web\0--addr\00.0.0.0:3430\0"
            )
            old = srv.PROC_ROOT
            srv.PROC_ROOT = proc
            try:
                self.assertFalse(srv.proc_matches_magpie(1, binary))
                self.assertTrue(srv.proc_matches_magpie(2, binary))
            finally:
                srv.PROC_ROOT = old


class StatusAndApiTests(BaseFixture):
    def test_collect_status_merged_panel(self):
        status = self.srv.collect_status()
        panel = status["panel"]
        magpie = status["magpie"]
        self.assertEqual(panel["name"], "magpie-panel")
        self.assertEqual(panel["version"], "1.0.8")
        self.assertEqual(panel["gateway_prefix"], "/app/magpie/panel")
        self.assertEqual(magpie["health"], "healthy")
        self.assertEqual(magpie["pid"], 43210)
        self.assertEqual(magpie["version"], "0.1.4405")
        self.assertEqual(magpie["package_version"], "1.0.8")
        self.assertEqual(magpie["models"], 3)
        self.assertEqual(magpie["memory_rss_bytes"], 182600 * 1024)
        self.assertAlmostEqual(magpie["memory_percent"], 1.11, places=2)
        self.assertTrue(magpie["web"]["reachable"])
        self.assertTrue(magpie["gateway"]["healthy"])
        self.assertEqual(magpie["arch"]["host"], "x86_64")
        self.assertEqual(magpie["arch"]["platform"], "x86")
        self.assertEqual(magpie["paths"]["app_dir"], str(self.app_root))
        self.assertEqual(magpie["paths"]["data_dir"], str(self.data_dir))
        self.assertTrue(status["dependencies"]["bun"]["installed"])
        self.assertEqual(status["dependencies"]["bun"]["version"], "1.3.9")
        self.assertIn("bunjs", status["dependencies"]["declared"])
        self.assertEqual(magpie["started_at"], "2026-12-24T06:12:00Z")

    def test_read_current_versions(self):
        versions = self.srv.read_current_versions()
        self.assertEqual(versions["runtime"], "0.1.4405")
        self.assertEqual(versions["package"], "1.0.8")
        self.assertEqual(versions["panel"], "1.0.8")

    def test_collect_status_builds_lan_urls(self):
        gateway_json = self.data_dir / "home" / ".config" / "magpie" / "gateway.json"
        payload = json.loads(gateway_json.read_text(encoding="utf-8"))
        payload["addr"] = "[::]:3425"
        gateway_json.write_text(json.dumps(payload), encoding="utf-8")
        status = self.srv.collect_status()
        web = status["magpie"]["web"]
        gateway = status["magpie"]["gateway"]
        if web["lan_host"]:
            gateway_port = urllib.parse.urlsplit(self.env["PANEL_MAGPIE_GATEWAY_URL"]).port
            self.assertEqual(
                web["lan_url"],
                f"http://{web['lan_host']}:{web['port']}/",
            )
            self.assertEqual(
                gateway["lan_url"],
                f"http://{web['lan_host']}:{gateway_port}/",
            )
        else:
            self.assertIsNone(web["lan_url"])
            self.assertIsNone(gateway["lan_url"])

    def test_trim_paths_resolve_installed_layout(self):
        old_app = os.environ.pop("PANEL_MAGPIE_APP_DIR", None)
        old_data = os.environ.pop("PANEL_MAGPIE_DATA_DIR", None)
        old_bin = os.environ.pop("PANEL_MAGPIE_BIN", None)
        os.environ["TRIM_APPDEST"] = str(self.target)
        os.environ["TRIM_PKGVAR"] = str(self.data_dir)
        try:
            paths = self.srv.resolve_magpie_paths()
            self.assertEqual(paths["app_root"], self.app_root)
            self.assertEqual(paths["target"], self.target)
            self.assertEqual(paths["binary"], self.binary)
            self.assertEqual(paths["manifest"], self.app_root / "manifest")
            self.assertEqual(paths["data_dir"], self.data_dir)
        finally:
            for key, value in (
                ("PANEL_MAGPIE_APP_DIR", old_app),
                ("PANEL_MAGPIE_DATA_DIR", old_data),
                ("PANEL_MAGPIE_BIN", old_bin),
            ):
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
            os.environ["TRIM_APPDEST"] = ""
            os.environ["TRIM_PKGVAR"] = ""

    def test_check_updates_prefers_merged_main_package(self):
        panel_releases = [
            release(
                "v1.0.8",
                "2026-12-27T21:50:00Z",
                [
                    ("magpie-1.0.8-fnos-x86.fpk", "https://example.invalid/magpie-1.0.8-x86.fpk"),
                    ("magpie-1.0.8-fnos-arm64.fpk", "https://example.invalid/magpie-1.0.8-arm64.fpk"),
                ],
            ),
            release(
                "v1.0.1",
                "2026-12-27T21:35:35Z",
                [("magpie-dashboard-1.0.1-fnos-all.fpk", "https://example.invalid/dashboard-1.0.1.fpk")],
            ),
        ]
        original_releases = [
            release(
                "v0.1.4409",
                "2026-11-25T06:36:19Z",
                [("magpie-0.1.4409-fnos-x86.fpk", "https://example.invalid/original-x86.fpk")],
            )
        ]
        configure_github(self, panel_releases, original_releases)
        update = self.srv.check_updates(force=True)
        self.assertTrue(update["ok"])
        self.assertEqual(update["upstream"]["latest"], "0.1.7875")
        self.assertTrue(update["upstream"]["has_update"])
        self.assertEqual(update["fnos"]["latest"], "1.0.8")
        self.assertEqual(update["fnos"]["current"], "1.0.8")
        self.assertFalse(update["fnos"]["has_update"])
        self.assertEqual(update["fnos"]["repo"], "release-owner/magpie-fnos")
        self.assertEqual(
            update["fnos"]["release_url"],
            "https://github.com/release-owner/magpie-fnos/releases/tag/v1.0.8",
        )
        self.assertEqual(
            update["fnos"]["asset_url"],
            "https://github.com/release-owner/magpie-fnos/releases/download/v1.0.8/magpie-1.0.8-fnos-x86.fpk",
        )
        self.assertEqual(update["panel"]["latest"], "1.0.8")
        self.assertEqual(update["panel"]["current"], "1.0.8")
        self.assertFalse(update["panel"]["has_update"])
        self.assertEqual(update["panel"]["asset_url"], update["fnos"]["asset_url"])

    def test_check_updates_ignores_legacy_dashboard_only_release(self):
        panel_releases = [
            release(
                "v1.0.1",
                "2026-12-27T21:35:35Z",
                [("magpie-dashboard-1.0.1-fnos-all.fpk", "https://example.invalid/dashboard.fpk")],
            )
        ]
        original_releases = [
            release(
                "v0.1.4409",
                "2026-11-25T06:36:19Z",
                [("magpie-0.1.4409-fnos-x86.fpk", "https://example.invalid/original-x86.fpk")],
            )
        ]
        configure_github(self, panel_releases, original_releases)
        update = self.srv.check_updates(force=True)
        self.assertIsNone(update["fnos"]["latest"])
        self.assertIsNone(update["fnos"]["release_url"])
        self.assertIsNone(update["fnos"]["asset_url"])
        self.assertIsNone(update["panel"]["latest"])
        self.assertFalse(update["panel"]["has_update"])
        self.assertIsNone(update["panel"]["asset_url"])

    def test_load_update_cache_discards_old_repo_release_url(self):
        self.panel_data.mkdir(parents=True, exist_ok=True)
        cache_file = self.panel_data / "update-cache.json"
        cache_file.write_text(
            json.dumps(
                {
                    "checked_at": "2026-12-27T23:43:44Z",
                    "checked_at_epoch": 1798415024.0,
                    "ok": True,
                    "error": None,
                    "fnos": {
                        "latest": "0.1.4409",
                        "release_url": "https://github.com/YUNXI-fi/magpie-fnos/releases/tag/v0.1.4409",
                        "asset_url": "https://example.invalid/old.fpk",
                    },
                    "panel": {
                        "latest": "0.1.4409",
                        "release_url": "https://github.com/YUNXI-fi/magpie-fnos/releases/tag/v0.1.4409",
                    },
                }
            ),
            encoding="utf-8",
        )
        self.srv._update_cache = None
        self.srv._update_cache_loaded = False
        loaded = self.srv.load_update_cache()
        self.assertIsNone(loaded["fnos"]["latest"])
        self.assertIsNone(loaded["fnos"]["release_url"])
        self.assertIsNone(loaded["checked_at"])

    def test_http_api_over_unix_socket(self):
        sock_path = Path(self.env["SOCKET_PATH"])
        server, bound = self.srv.make_server()
        self.assertEqual(bound, sock_path)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        thread.start()
        try:
            status, _, body = unix_request(sock_path, "GET", "/api/health")
            self.assertEqual(status, 200)
            health = json.loads(body)
            self.assertTrue(health["ok"])
            self.assertEqual(health["name"], "magpie-panel")
            self.assertEqual(health["version"], "1.0.8")
            self.assertEqual(health["gateway_prefix"], "/app/magpie/panel")

            status, _, _ = unix_request(sock_path, "GET", "/api/status")
            self.assertEqual(status, 401)

            status, _, body = unix_request(
                sock_path,
                "GET",
                "/app/magpie/panel/api/status",
                headers={"X-Trim-Userid": "1000"},
            )
            self.assertEqual(status, 200)
            payload = json.loads(body)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["status"]["magpie"]["version"], "0.1.4405")
            self.assertEqual(payload["status"]["magpie"]["package_version"], "1.0.8")

            status, headers, body = unix_request(sock_path, "GET", "/app/magpie/panel/")
            self.assertEqual(status, 200)
            self.assertIn(b"magpie", body)
            self.assertIn("text/html", headers.get("content-type", ""))

            status, headers, _ = unix_request(sock_path, "GET", "/app/magpie/panel")
            self.assertEqual(status, 308)
            self.assertEqual(headers.get("location"), "/app/magpie/panel/")

            status, _, _ = unix_request(sock_path, "GET", "/app/magpie/panel/assets/magpie-icon.png")
            self.assertEqual(status, 200)

            status, _, _ = unix_request(sock_path, "GET", "/app/magpie/panel/../server.py")
            self.assertIn(status, (400, 403))

            status, _, body = unix_request(
                sock_path,
                "POST",
                "/app/magpie/panel/api/check-update",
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
    def _prepare_installed(self, service_port=None):
        installed = self.tmp / "installed"
        app_target = installed / "target"
        panel_dir = app_target / "panel"
        panel_dir.mkdir(parents=True)
        shutil.copytree(ROOT / "panel" / "app" / "www", panel_dir / "www")
        shutil.copy2(ROOT / "panel" / "app" / "server.py", panel_dir / "server.py")
        shutil.copy2(ROOT / "panel" / "app" / "web_proxy.py", panel_dir / "web_proxy.py")
        (installed / "manifest").write_text(
            "appname=magpie\nversion=1.0.8\ndisplay_name=magpie\nplatform=x86\n"
            "service_port=3430\ninstall_dep_apps=bunjs\n",
            encoding="utf-8",
        )
        if service_port is None:
            probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            probe.bind(("127.0.0.1", 0))
            service_port = probe.getsockname()[1]
            probe.close()
        fake_magpie = app_target / "magpie"
        fake_magpie.write_text(
            "#!/usr/bin/env python3\n"
            "import signal, socket, sys, time\n"
            "addr = sys.argv[sys.argv.index('--addr') + 1] if '--addr' in sys.argv else '0.0.0.0:3430'\n"
            "port = int(addr.rsplit(':', 1)[1])\n"
            "server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)\n"
            "server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)\n"
            "server.bind(('127.0.0.1', port))\n"
            "server.listen(5)\n"
            "signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))\n"
            "signal.signal(signal.SIGINT, lambda *_: sys.exit(0))\n"
            "while True:\n"
            "    time.sleep(0.2)\n",
            encoding="utf-8",
        )
        fake_magpie.chmod(0o755)
        data_dir = self.tmp / "installed-data"
        sock = self.tmp / "installed.sock"
        env = os.environ.copy()
        for key in ("PANEL_MAGPIE_APP_DIR", "PANEL_MAGPIE_DATA_DIR", "PANEL_MAGPIE_BIN"):
            env.pop(key, None)
        env.update(
            {
                "TRIM_APPNAME": "magpie",
                "TRIM_APPDEST": str(app_target),
                "TRIM_PKGVAR": str(data_dir),
                "TRIM_APPDEST_SOCK": str(sock),
                "TRIM_APPVER": "1.0.8",
                "TRIM_SERVICE_PORT": str(service_port),
                "MAGPIE_UPDATE_OFF": "1",
                "PANEL_DATA_DIR": str(data_dir),
                "SOCKET_PATH": str(sock),
                "PANEL_ALLOW_NO_AUTH": "1",
                "PATH": os.environ.get("PATH", "") + ":/usr/bin:/bin",
            }
        )
        return app_target, data_dir, sock, env, service_port

    def test_packaging_cmd_main_start_status_stop(self):
        _, data_dir, sock, env, _ = self._prepare_installed()
        main_script = ROOT / "packaging" / "cmd" / "main"
        start = subprocess.run(
            ["bash", str(main_script), "start"],
            env=env,
            capture_output=True,
            text=True,
            timeout=25,
        )
        self.assertEqual(start.returncode, 0, msg=start.stderr + start.stdout)
        try:
            status = subprocess.run(
                ["bash", str(main_script), "status"],
                env=env,
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(status.returncode, 0, msg=status.stderr + status.stdout)

            again = subprocess.run(
                ["bash", str(main_script), "start"],
                env=env,
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(again.returncode, 0, msg=again.stderr + again.stdout)

            self.assertTrue((data_dir / "app.pid").is_file())
            self.assertTrue((data_dir / "panel.pid").is_file())
            self.assertTrue((data_dir / "web-proxy.pid").is_file())
            self.assertTrue((Path(env["TRIM_APPDEST"]) / "web.sock").exists())
            code, _, body = unix_request(sock, "GET", "/api/health")
            self.assertEqual(code, 200)
            health = json.loads(body)
            self.assertEqual(health["name"], "magpie-panel")
            self.assertEqual(health["gateway_prefix"], "/app/magpie/panel")
            code, _, body = unix_request(sock, "GET", "/api/status")
            self.assertEqual(code, 200)
            payload = json.loads(body)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["status"]["panel"]["version"], "1.0.8")
            self.assertEqual(payload["status"]["magpie"]["package_version"], "1.0.8")
        finally:
            stop = subprocess.run(
                ["bash", str(main_script), "stop"],
                env=env,
                capture_output=True,
                text=True,
                timeout=20,
            )
            self.assertEqual(stop.returncode, 0, msg=stop.stderr + stop.stdout)
        status = subprocess.run(
            ["bash", str(main_script), "status"],
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(status.returncode, 3)

    def test_start_fails_when_service_port_is_occupied(self):
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        probe.bind(("127.0.0.1", 0))
        service_port = probe.getsockname()[1]
        probe.listen(1)
        try:
            _, data_dir, _, env, _ = self._prepare_installed(service_port)
            main_script = ROOT / "packaging" / "cmd" / "main"
            start = subprocess.run(
                ["bash", str(main_script), "start"],
                env=env,
                capture_output=True,
                text=True,
                timeout=20,
            )
            self.assertEqual(start.returncode, 1, msg=start.stderr + start.stdout)
            self.assertFalse((data_dir / "panel.pid").exists())
        finally:
            probe.close()

    def test_start_downloads_and_verifies_latest_magpie(self):
        asset_name = "magpie-cli-linux-amd64"
        asset_bytes = (
            "#!/usr/bin/env python3\n"
            "import signal, socket, sys, time\n"
            "addr = sys.argv[sys.argv.index('--addr') + 1] if '--addr' in sys.argv else '0.0.0.0:3430'\n"
            "port = int(addr.rsplit(':', 1)[1])\n"
            "server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)\n"
            "server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)\n"
            "server.bind(('127.0.0.1', port))\n"
            "server.listen(5)\n"
            "signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))\n"
            "signal.signal(signal.SIGINT, lambda *_: sys.exit(0))\n"
            "while True:\n"
            "    time.sleep(0.2)\n"
        ).encode("utf-8")
        sha = hashlib.sha256(asset_bytes).hexdigest()

        class RepoHandler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def do_GET(self):
                path = urllib.parse.urlsplit(self.path).path
                if path == "/releases/latest":
                    self.send_response(302)
                    self.send_header("Location", "/releases/tag/v1.2.3")
                    self.end_headers()
                    return
                if path == "/releases/tag/v1.2.3":
                    body = b"<html>release</html>"
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if path == f"/releases/download/v1.2.3/{asset_name}":
                    body = asset_bytes
                elif path == "/releases/download/v1.2.3/SHA256SUMS":
                    body = f"{sha}  {asset_name}\n".encode("utf-8")
                else:
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = SimpleHTTPServer(("127.0.0.1", 0), RepoHandler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        repo_url = f"http://127.0.0.1:{server.server_address[1]}"
        app_target, data_dir, _, env, _ = self._prepare_installed()
        (app_target / "magpie").unlink(missing_ok=True)
        env["MAGPIE_REPO"] = repo_url
        env["MAGPIE_UPDATE_OFF"] = ""
        try:
            start = subprocess.run(
                ["bash", str(ROOT / "packaging" / "cmd" / "main"), "start"],
                env=env,
                capture_output=True,
                text=True,
                timeout=25,
            )
            self.assertEqual(start.returncode, 0, msg=start.stderr + start.stdout)
            self.assertEqual((app_target / "magpie").read_bytes(), asset_bytes)
            self.assertEqual((data_dir / "magpie.version").read_text().strip(), "1.2.3")
            subprocess.run(
                ["bash", str(ROOT / "packaging" / "cmd" / "main"), "stop"],
                env=env,
                capture_output=True,
                text=True,
                timeout=20,
            )
        finally:
            server.shutdown()
            server.server_close()


class WebProxyTests(unittest.TestCase):
    def test_unix_socket_forwards_raw_tcp(self):
        class EchoHandler(socketserver.BaseRequestHandler):
            def handle(self):
                while True:
                    data = self.request.recv(65536)
                    if not data:
                        break
                    self.request.sendall(data)

        echo = SimpleHTTPServer(("127.0.0.1", 0), EchoHandler)
        threading.Thread(target=echo.serve_forever, daemon=True).start()
        with tempfile.TemporaryDirectory(prefix="magpie-web-proxy-test-") as tmp:
            socket_path = Path(tmp) / "web.sock"
            env = os.environ.copy()
            env.update(
                {
                    "WEB_PROXY_SOCKET": str(socket_path),
                    "WEB_PROXY_HOST": "127.0.0.1",
                    "WEB_PROXY_PORT": str(echo.server_address[1]),
                }
            )
            proc = subprocess.Popen(
                [sys.executable, str(ROOT / "panel" / "app" / "web_proxy.py")],
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            try:
                for _ in range(50):
                    if socket_path.exists():
                        break
                    time.sleep(0.1)
                self.assertTrue(socket_path.exists())
                client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                client.settimeout(3)
                client.connect(str(socket_path))
                client.sendall(b"hello-through-web-proxy")
                self.assertEqual(client.recv(65536), b"hello-through-web-proxy")
                client.close()
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)
                echo.shutdown()
                echo.server_close()


class PackagingTests(unittest.TestCase):
    def test_frontend_dom_references_match(self):
        html = (ROOT / "panel" / "app" / "www" / "index.html").read_text(encoding="utf-8")
        js = (ROOT / "panel" / "app" / "www" / "app.js").read_text(encoding="utf-8")
        ids = set(re.findall(r'id="([^"]+)"', html))
        refs = set(re.findall(r"\$\('([^']+)'\)", js))
        self.assertEqual(sorted(refs - ids), [])
        self.assertIn('id="packageVersion" hidden', html)
        self.assertNotIn(">fnOS 应用<", html)
        self.assertNotIn('class="eyebrow"', html)
        self.assertNotIn("fnos-mark", html)

    def test_manifest_and_ui_config(self):
        manifest = srv.parse_manifest(ROOT / "packaging" / "manifest")
        self.assertEqual(manifest["appname"], "magpie")
        self.assertEqual(manifest["version"], "1.0.8")
        self.assertEqual((ROOT / "packaging" / "VERSION").read_text().strip(), "1.0.8")
        self.assertEqual(manifest["display_name"], "magpie")
        self.assertEqual(manifest["platform"], "x86")
        self.assertEqual(manifest["service_port"], "3430")
        self.assertEqual(manifest["install_dep_apps"], "bunjs")
        self.assertEqual(manifest["micro_app"], "true")
        self.assertEqual(manifest["checkport"], "false")
        self.assertEqual(manifest["disable_authorization_path"], "true")
        self.assertEqual(manifest["desktop_applaunchname"], "magpie.panel")
        ui = json.loads((ROOT / "packaging" / "app" / "ui" / "config").read_text())
        self.assertEqual(list(ui[".url"].keys()), ["magpie.panel", "magpie.web"])
        entry = ui[".url"]["magpie.panel"]
        self.assertEqual(entry["title"], "magpie")
        self.assertEqual(entry["type"], "iframe")
        self.assertTrue(entry["microApp"])
        self.assertEqual(entry["port"], "")
        self.assertEqual(entry["gatewaySocket"], "app.sock")
        self.assertEqual(entry["gatewayPrefix"], "/app/magpie/panel")
        self.assertEqual(entry["url"], "/app/magpie/panel/")
        self.assertTrue(entry["allUsers"])
        web_entry = ui[".url"]["magpie.web"]
        self.assertEqual(web_entry["gatewaySocket"], "web.sock")
        self.assertEqual(web_entry["gatewayPrefix"], "/app/magpie")
        self.assertEqual(web_entry["url"], "/app/magpie/")
        self.assertTrue(web_entry["noDisplay"])

    def test_legacy_standalone_panel_package_is_removed(self):
        for relative in (
            "panel/manifest",
            "panel/VERSION",
            "panel/build.sh",
            "panel/cmd/main",
            "panel/app/ui/config",
        ):
            self.assertFalse((ROOT / relative).exists(), msg=relative)

    def test_icons_use_magpie_logo(self):
        def digest(path):
            return hashlib.sha256(path.read_bytes()).hexdigest()

        self.assertEqual(
            digest(ROOT / "packaging" / "ICON.PNG"),
            digest(ROOT / "packaging" / "app" / "ui" / "images" / "icon_64.png"),
        )
        self.assertEqual(
            digest(ROOT / "packaging" / "app" / "ui" / "images" / "icon_256.png"),
            digest(ROOT / "panel" / "app" / "www" / "assets" / "magpie-icon.png"),
        )
        self.assertEqual(
            digest(ROOT / "panel" / "app" / "www" / "assets" / "magpie-icon.png"),
            digest(ROOT / "preview" / "assets" / "magpie-icon.png"),
        )

    def test_build_script_with_fake_fnpack(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            project = tmp_path / "project"
            shutil.copytree(ROOT / "packaging", project / "packaging")
            shutil.copytree(ROOT / "panel" / "app", project / "panel" / "app")
            cache = tmp_path / "cache"
            cache.mkdir()
            fake = tmp_path / "fake-fnpack"
            fake.write_text(
                "#!/bin/bash\n"
                "set -euo pipefail\n"
                "app=$(sed -n 's/^appname[[:space:]]*=[[:space:]]*//p' manifest | head -1 | tr -d '[:space:]')\n"
                "(cd app && tar -czf ../app.tgz *)\n"
                "tar -czf \"${app}.fpk\" manifest app.tgz cmd config ICON.PNG ICON_256.PNG wizard\n",
                encoding="utf-8",
            )
            fake.chmod(0o755)
            env = os.environ.copy()
            env.update(
                {
                    "FNPACK": str(fake),
                    "MAGPIE_CACHE": str(cache),
                    "PKG_VERSION": "1.0.8",
                }
            )
            proc = subprocess.run(
                ["bash", str(project / "packaging" / "build.sh")],
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr + proc.stdout)
            x86 = project / "dist" / "fnos-x86" / "magpie-1.0.8-fnos-x86.fpk"
            arm = project / "dist" / "fnos-arm64" / "magpie-1.0.8-fnos-arm64.fpk"
            self.assertTrue(x86.is_file())
            self.assertTrue(arm.is_file())

            sums_path = project / "dist" / "SHA256SUMS"
            self.assertTrue(sums_path.is_file())
            sums = {}
            for line in sums_path.read_text(encoding="utf-8").splitlines():
                digest, name = line.split("  ", 1)
                sums[name] = digest
            self.assertEqual(
                sums["magpie-1.0.8-fnos-x86.fpk"],
                hashlib.sha256(x86.read_bytes()).hexdigest(),
            )
            self.assertEqual(
                sums["magpie-1.0.8-fnos-arm64.fpk"],
                hashlib.sha256(arm.read_bytes()).hexdigest(),
            )

            with tarfile.open(x86, "r:gz") as outer:
                names = outer.getnames()
                for expected in ("manifest", "app.tgz", "cmd/main", "config/privilege", "ICON.PNG"):
                    self.assertIn(expected, names)
                manifest = outer.extractfile("manifest").read().decode("utf-8")
                self.assertIn("version=1.0.8", manifest)
                self.assertIn("platform=x86", manifest)
                inner_bytes = outer.extractfile("app.tgz").read()

            inner_path = tmp_path / "app.tgz"
            inner_path.write_bytes(inner_bytes)
            with tarfile.open(inner_path, "r:gz") as inner:
                names = inner.getnames()
                for expected in (
                    "panel/server.py",
                    "panel/web_proxy.py",
                    "panel/www/index.html",
                    "panel/www/assets/magpie-icon.png",
                    "ui/config",
                    "ui/images/icon_64.png",
                ):
                    self.assertIn(expected, names)
                self.assertNotIn("magpie", names)
                self.assertNotIn("panel/manifest", names)
                self.assertFalse(any("tests" in name for name in names))
                self.assertFalse(any("__pycache__" in name for name in names))
            with tarfile.open(arm, "r:gz") as outer:
                manifest = outer.extractfile("manifest").read().decode("utf-8")
                self.assertIn("platform=arm", manifest)


if __name__ == "__main__":
    unittest.main()

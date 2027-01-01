import hashlib
import json
import os
import shutil
import socket
import subprocess
import tarfile
import tempfile
import threading
import time
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def parse_manifest(path):
    result = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            result[key.strip()] = value.strip()
    return result


def free_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def unix_get(socket_path, path, headers=None):
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(4)
    sock.connect(str(socket_path))
    lines = [f"GET {path} HTTP/1.1", "Host: localhost", "Connection: close"]
    for key, value in (headers or {}).items():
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
    head, _, body = raw.partition(b"\r\n\r\n")
    first = head.split(b"\r\n", 1)[0]
    return int(first.split(b" ")[1]), body


class PackagingTests(unittest.TestCase):
    def test_manifest_and_ui_have_single_fnOS_iframe_panel(self):
        manifest = parse_manifest(ROOT / "packaging" / "manifest")
        version = (ROOT / "packaging" / "VERSION").read_text().strip()
        self.assertEqual(manifest["appname"], "magpie")
        self.assertEqual(manifest["version"], version)
        self.assertEqual(version, "1.0.12")
        self.assertEqual(manifest["display_name"], "magpie")
        self.assertEqual(manifest["service_port"], "3430")
        self.assertEqual(manifest["desktop_applaunchname"], "magpie.panel")
        self.assertEqual(manifest["install_dep_apps"], "bunjs")
        self.assertEqual(manifest["micro_app"], "true")
        self.assertEqual(manifest["disable_authorization_path"], "true")

        ui = json.loads(
            (ROOT / "packaging" / "app" / "ui" / "config").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(list(ui[".url"].keys()), ["magpie.panel"])
        entry = ui[".url"]["magpie.panel"]
        self.assertEqual(entry["title"], "magpie")
        self.assertEqual(entry["type"], "iframe")
        self.assertTrue(entry["microApp"])
        self.assertEqual(entry["port"], "")
        self.assertEqual(entry["protocol"], "")
        self.assertEqual(entry["gatewaySocket"], "app.sock")
        self.assertEqual(entry["gatewayPrefix"], "/app/magpie/panel")
        self.assertEqual(entry["url"], "/app/magpie/panel/")
        self.assertTrue(entry["allUsers"])
        self.assertNotIn("magpie.web", ui[".url"])

    def test_panel_iframe_and_direct_port_without_web_proxy(self):
        main_path = ROOT / "packaging" / "cmd" / "main"
        main_text = main_path.read_text(encoding="utf-8")
        self.assertTrue(os.access(main_path, os.X_OK))
        self.assertIn("start_panel", main_text)
        self.assertIn("0.0.0.0:${PORT}", main_text)
        self.assertNotIn("start_web_proxy", main_text)
        self.assertNotIn("WEB_PROXY_SOCKET", main_text)
        self.assertTrue((ROOT / "panel" / "app" / "server.py").is_file())
        self.assertTrue((ROOT / "panel" / "app" / "www" / "index.html").is_file())
        self.assertFalse((ROOT / "panel" / "app" / "web_proxy.py").exists())

    def test_shell_build_produces_clean_fpk(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            shutil.copytree(ROOT / "packaging", project / "packaging")
            shutil.copytree(ROOT / "panel" / "app", project / "panel" / "app")
            fake = Path(tmp) / "fake-fnpack"
            fake.write_text(
                "#!/bin/bash\n"
                "set -euo pipefail\n"
                "app=$(sed -n 's/^appname[[:space:]]*=[[:space:]]*//p' manifest | head -1 | tr -d '[:space:]')\n"
                "if [ -d app ]; then (cd app && tar -czf ../app.tgz *) ; fi\n"
                "files=(manifest cmd config ICON.PNG ICON_256.PNG wizard)\n"
                "[ -f app.tgz ] && files+=(app.tgz)\n"
                "tar -czf \"${app}.fpk\" \"${files[@]}\"\n",
                encoding="utf-8",
            )
            fake.chmod(0o755)
            env = os.environ.copy()
            env.update({"FNPACK": str(fake), "MAGPIE_CACHE": str(Path(tmp) / "cache")})
            proc = subprocess.run(
                ["bash", str(project / "packaging" / "build.sh")],
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr + proc.stdout)
            x86 = project / "dist" / "fnos-x86" / "magpie-1.0.12-fnos-x86.fpk"
            arm = project / "dist" / "fnos-arm64" / "magpie-1.0.12-fnos-arm64.fpk"
            self.assertTrue(x86.is_file())
            self.assertTrue(arm.is_file())

            with tarfile.open(x86, "r:gz") as outer:
                manifest = outer.extractfile("manifest").read().decode("utf-8")
                self.assertIn("version=1.0.12", manifest)
                self.assertIn("platform=x86", manifest)
                names = outer.getnames()
                self.assertIn("cmd/main", names)
                inner_bytes = outer.extractfile("app.tgz").read()

            inner_path = Path(tmp) / "app.tgz"
            inner_path.write_bytes(inner_bytes)
            with tarfile.open(inner_path, "r:gz") as inner:
                inner_names = inner.getnames()
                self.assertIn("panel/server.py", inner_names)
                self.assertIn("panel/www/index.html", inner_names)
                self.assertIn("panel/www/assets/magpie-icon.png", inner_names)
                self.assertNotIn("panel/web_proxy.py", inner_names)
                self.assertFalse(any("tests" in name for name in inner_names))
                self.assertFalse(any(name == "magpie" for name in inner_names))
                ui_config = json.loads(
                    inner.extractfile("ui/config").read().decode("utf-8")
                )
                self.assertEqual(list(ui_config[".url"].keys()), ["magpie.panel"])

            sums = (project / "dist" / "SHA256SUMS").read_text(encoding="utf-8")
            self.assertIn(hashlib.sha256(x86.read_bytes()).hexdigest(), sums)
            self.assertIn(hashlib.sha256(arm.read_bytes()).hexdigest(), sums)


class LifecycleTests(unittest.TestCase):
    def _fake_magpie_script(self):
        return (
            "#!/usr/bin/env python3\n"
            "import signal, socket, sys, time\n"
            "addr = sys.argv[sys.argv.index('--addr') + 1] if '--addr' in sys.argv else '0.0.0.0:3430'\n"
            "port = int(addr.rsplit(':', 1)[1])\n"
            "server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)\n"
            "server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)\n"
            "server.bind(('0.0.0.0', port))\n"
            "server.listen(5)\n"
            "signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))\n"
            "signal.signal(signal.SIGINT, lambda *_: sys.exit(0))\n"
            "while True:\n"
            "    time.sleep(0.2)\n"
        ).encode("utf-8")

    def _run_cmd(self, main_script, env, action):
        return subprocess.run(
            ["bash", str(main_script), action],
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )

    def test_start_keeps_panel_iframe_and_cleans_legacy_web_proxy(self):
        asset_bytes = self._fake_magpie_script()
        sha = hashlib.sha256(asset_bytes).hexdigest()

        class RepoHandler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def do_GET(self):
                path = urllib.parse.urlsplit(self.path).path
                if path == "/releases/latest":
                    self.send_response(302)
                    self.send_header("Location", "/releases/tag/v9.9.9")
                    self.end_headers()
                    return
                if path == "/releases/tag/v9.9.9":
                    body = b"ok"
                elif path == "/releases/download/v9.9.9/magpie-cli-linux-amd64":
                    body = asset_bytes
                elif path == "/releases/download/v9.9.9/SHA256SUMS":
                    body = f"{sha}  magpie-cli-linux-amd64\n".encode("utf-8")
                else:
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = ThreadingHTTPServer(("127.0.0.1", 0), RepoHandler)
        threading.Thread(target=server.serve_forever, daemon=True).start()

        with tempfile.TemporaryDirectory(prefix="magpie-shell-test-") as tmp:
            root = Path(tmp)
            target = root / "target"
            data = root / "data"
            target.mkdir()
            data.mkdir()
            port = free_port()
            sock_path = target / "app.sock"

            panel_dir = target / "panel"
            panel_dir.mkdir(parents=True)
            shutil.copytree(ROOT / "panel" / "app" / "www", panel_dir / "www")
            shutil.copy2(ROOT / "panel" / "app" / "server.py", panel_dir / "server.py")

            legacy_proxy = panel_dir / "web_proxy.py"
            legacy_proxy.write_text("import time\ntime.sleep(300)\n", encoding="utf-8")
            proxy_proc = subprocess.Popen(["python3", str(legacy_proxy)])
            (data / "web-proxy.pid").write_text(f"{proxy_proc.pid}\n")
            (target / "web.sock").write_text("stale")

            env = os.environ.copy()
            env.update(
                {
                    "TRIM_APPNAME": "magpie",
                    "TRIM_APPDEST": str(target),
                    "TRIM_PKGVAR": str(data),
                    "TRIM_SERVICE_PORT": str(port),
                    "TRIM_APPVER": "1.0.12",
                    "TRIM_APPDEST_SOCK": str(sock_path),
                    "MAGPIE_REPO": f"http://127.0.0.1:{server.server_address[1]}",
                    "PATH": os.environ.get("PATH", "") + ":/usr/bin:/bin",
                }
            )
            main_script = ROOT / "packaging" / "cmd" / "main"
            try:
                start = self._run_cmd(main_script, env, "start")
                self.assertEqual(start.returncode, 0, msg=start.stderr + start.stdout)
                status = self._run_cmd(main_script, env, "status")
                self.assertEqual(status.returncode, 0, msg=status.stderr + status.stdout)

                self.assertEqual((target / "magpie").read_bytes(), asset_bytes)
                self.assertEqual((data / "magpie.version").read_text().strip(), "9.9.9")
                self.assertTrue((data / "panel.pid").is_file())
                self.assertTrue(sock_path.exists())
                self.assertFalse((target / "web.sock").exists())
                self.assertFalse((data / "web-proxy.pid").exists())

                code, body = unix_get(
                    sock_path, "/app/magpie/panel/api/health"
                )
                self.assertEqual(code, 200)
                health = json.loads(body)
                self.assertEqual(health["gateway_prefix"], "/app/magpie/panel")
                self.assertEqual(health["version"], "1.0.12")

                probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                probe.settimeout(1)
                try:
                    probe.connect(("127.0.0.1", port))
                finally:
                    probe.close()

                time.sleep(0.3)
                deadline = time.time() + 5
                while proxy_proc.poll() is None and time.time() < deadline:
                    time.sleep(0.1)
                self.assertIsNotNone(
                    proxy_proc.poll(),
                    msg="legacy web proxy should be stopped",
                )
            finally:
                self._run_cmd(main_script, env, "stop")
                if proxy_proc.poll() is None:
                    proxy_proc.terminate()
                    proxy_proc.wait(timeout=5)
                server.shutdown()
                server.server_close()

            status_after_stop = self._run_cmd(main_script, env, "stop")
            self.assertEqual(status_after_stop.returncode, 0)
            status_after_stop = self._run_cmd(main_script, env, "status")
            self.assertEqual(status_after_stop.returncode, 3)

    def test_existing_binary_starts_fast_while_update_waits(self):
        asset_bytes = self._fake_magpie_script()
        query_seen = threading.Event()

        class SlowHandler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def do_GET(self):
                query_seen.set()
                time.sleep(2.5)
                self.send_response(404)
                self.end_headers()

        server = ThreadingHTTPServer(("127.0.0.1", 0), SlowHandler)
        threading.Thread(target=server.serve_forever, daemon=True).start()

        with tempfile.TemporaryDirectory(prefix="magpie-fast-start-") as tmp:
            root = Path(tmp)
            target = root / "target"
            data = root / "data"
            target.mkdir()
            data.mkdir()
            port = free_port()
            sock_path = target / "app.sock"
            panel_dir = target / "panel"
            panel_dir.mkdir(parents=True)
            shutil.copytree(ROOT / "panel" / "app" / "www", panel_dir / "www")
            shutil.copy2(ROOT / "panel" / "app" / "server.py", panel_dir / "server.py")
            (target / "magpie").write_bytes(asset_bytes)
            (target / "magpie").chmod(0o755)
            (data / "magpie.version").write_text("9.9.8\n", encoding="utf-8")

            env = os.environ.copy()
            env.update(
                {
                    "TRIM_APPNAME": "magpie",
                    "TRIM_APPDEST": str(target),
                    "TRIM_PKGVAR": str(data),
                    "TRIM_SERVICE_PORT": str(port),
                    "TRIM_APPVER": "1.0.12",
                    "TRIM_APPDEST_SOCK": str(sock_path),
                    "MAGPIE_REPO": f"http://127.0.0.1:{server.server_address[1]}",
                    "PATH": os.environ.get("PATH", "") + ":/usr/bin:/bin",
                }
            )
            main_script = ROOT / "packaging" / "cmd" / "main"
            try:
                started = time.monotonic()
                start = self._run_cmd(main_script, env, "start")
                elapsed = time.monotonic() - started
                self.assertEqual(start.returncode, 0, msg=start.stderr + start.stdout)
                self.assertLess(elapsed, 1.5, msg=f"start took {elapsed:.2f}s")
                status = self._run_cmd(main_script, env, "status")
                self.assertEqual(status.returncode, 0, msg=status.stderr + status.stdout)
                self.assertTrue(query_seen.wait(1.5))
                lock = data / "bin" / "update.lock"
                deadline = time.time() + 6
                while lock.exists() and time.time() < deadline:
                    time.sleep(0.05)
                self.assertFalse(lock.exists(), msg="background update should finish")
            finally:
                self._run_cmd(main_script, env, "stop")
                server.shutdown()
                server.server_close()

    def test_background_update_caches_and_next_start_activates(self):
        new_bytes = self._fake_magpie_script()
        old_bytes = new_bytes + b"# old\n"
        sha = hashlib.sha256(new_bytes).hexdigest()

        class RepoHandler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def do_GET(self):
                path = urllib.parse.urlsplit(self.path).path
                if path == "/releases/latest":
                    self.send_response(302)
                    self.send_header("Location", "/releases/tag/v9.9.9")
                    self.end_headers()
                    return
                if path == "/releases/tag/v9.9.9":
                    body = b"ok"
                elif path == "/releases/download/v9.9.9/magpie-cli-linux-amd64":
                    body = new_bytes
                elif path == "/releases/download/v9.9.9/SHA256SUMS":
                    body = f"{sha}  magpie-cli-linux-amd64\n".encode("utf-8")
                else:
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = ThreadingHTTPServer(("127.0.0.1", 0), RepoHandler)
        threading.Thread(target=server.serve_forever, daemon=True).start()

        with tempfile.TemporaryDirectory(prefix="magpie-bg-update-") as tmp:
            root = Path(tmp)
            target = root / "target"
            data = root / "data"
            target.mkdir()
            data.mkdir()
            port = free_port()
            sock_path = target / "app.sock"
            panel_dir = target / "panel"
            panel_dir.mkdir(parents=True)
            shutil.copytree(ROOT / "panel" / "app" / "www", panel_dir / "www")
            shutil.copy2(ROOT / "panel" / "app" / "server.py", panel_dir / "server.py")
            (target / "magpie").write_bytes(old_bytes)
            (target / "magpie").chmod(0o755)
            (data / "magpie.version").write_text("9.9.8\n", encoding="utf-8")

            env = os.environ.copy()
            env.update(
                {
                    "TRIM_APPNAME": "magpie",
                    "TRIM_APPDEST": str(target),
                    "TRIM_PKGVAR": str(data),
                    "TRIM_SERVICE_PORT": str(port),
                    "TRIM_APPVER": "1.0.12",
                    "TRIM_APPDEST_SOCK": str(sock_path),
                    "MAGPIE_REPO": f"http://127.0.0.1:{server.server_address[1]}",
                    "PATH": os.environ.get("PATH", "") + ":/usr/bin:/bin",
                }
            )
            main_script = ROOT / "packaging" / "cmd" / "main"
            pointer = data / "bin" / "magpie-cli-linux-amd64.version"
            cached = data / "bin" / "magpie-cli-linux-amd64-9.9.9"
            try:
                start = self._run_cmd(main_script, env, "start")
                self.assertEqual(start.returncode, 0, msg=start.stderr + start.stdout)
                deadline = time.time() + 6
                while time.time() < deadline:
                    if (
                        pointer.is_file()
                        and pointer.read_text(encoding="utf-8").strip() == "9.9.9"
                        and cached.is_file()
                        and not (data / "bin" / "update.lock").exists()
                    ):
                        break
                    time.sleep(0.05)
                self.assertTrue(cached.is_file(), msg="background download should be cached")
                self.assertEqual((target / "magpie").read_bytes(), old_bytes)
                self.assertFalse((data / "bin" / "update.lock").exists())
                self._run_cmd(main_script, env, "stop")

                (target / "magpie").unlink()
                env["MAGPIE_UPDATE_OFF"] = "1"
                again = self._run_cmd(main_script, env, "start")
                self.assertEqual(again.returncode, 0, msg=again.stderr + again.stdout)
                status = self._run_cmd(main_script, env, "status")
                self.assertEqual(status.returncode, 0, msg=status.stderr + status.stdout)
                self.assertEqual((target / "magpie").read_bytes(), new_bytes)
                self.assertEqual(
                    (data / "magpie.version").read_text(encoding="utf-8").strip(),
                    "9.9.9",
                )
            finally:
                self._run_cmd(main_script, env, "stop")
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()

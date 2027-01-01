import hashlib
import json
import os
import shutil
import socket
import socketserver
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


class PackagingTests(unittest.TestCase):
    def test_manifest_and_ui_have_no_panel_or_gateway_entries(self):
        manifest = parse_manifest(ROOT / "packaging" / "manifest")
        version = (ROOT / "packaging" / "VERSION").read_text().strip()
        self.assertEqual(manifest["appname"], "magpie")
        self.assertEqual(manifest["version"], version)
        self.assertEqual(version, "1.0.9")
        self.assertEqual(manifest["display_name"], "magpie")
        self.assertEqual(manifest["service_port"], "3430")
        self.assertEqual(manifest["desktop_applaunchname"], "magpie.main")
        self.assertEqual(manifest["install_dep_apps"], "bunjs")
        self.assertNotIn("micro_app", manifest)
        self.assertNotIn("disable_authorization_path", manifest)

        ui = json.loads((ROOT / "packaging" / "app" / "ui" / "config").read_text(encoding="utf-8"))
        self.assertEqual(list(ui[".url"].keys()), ["magpie.main"])
        entry = ui[".url"]["magpie.main"]
        self.assertEqual(entry["type"], "iframe")
        self.assertEqual(entry["protocol"], "http")
        self.assertEqual(entry["port"], "3430")
        self.assertEqual(entry["url"], "/")
        self.assertNotIn("gatewaySocket", entry)
        self.assertNotIn("gatewayPrefix", entry)
        self.assertNotIn("microApp", entry)

    def test_panel_source_is_removed_and_cmd_has_no_panel(self):
        self.assertFalse((ROOT / "panel").exists())
        self.assertFalse((ROOT / "preview").exists())
        main_text = (ROOT / "packaging" / "cmd" / "main").read_text(encoding="utf-8")
        self.assertNotIn("/app/magpie", main_text)
        self.assertNotIn("start_panel", main_text)
        self.assertNotIn("start_web_proxy", main_text)
        self.assertIn("update_magpie", main_text)

    def test_shell_build_produces_clean_fpk(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            shutil.copytree(ROOT / "packaging", project / "packaging")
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
            x86 = project / "dist" / "fnos-x86" / "magpie-1.0.9-fnos-x86.fpk"
            arm = project / "dist" / "fnos-arm64" / "magpie-1.0.9-fnos-arm64.fpk"
            self.assertTrue(x86.is_file())
            self.assertTrue(arm.is_file())

            with tarfile.open(x86, "r:gz") as outer:
                manifest = outer.extractfile("manifest").read().decode("utf-8")
                self.assertIn("version=1.0.9", manifest)
                self.assertIn("platform=x86", manifest)
                self.assertNotIn("micro_app=", manifest)
                names = outer.getnames()
                self.assertIn("cmd/main", names)
                if "app.tgz" in names:
                    inner_bytes = outer.extractfile("app.tgz").read()
                    inner_path = Path(tmp) / "app.tgz"
                    inner_path.write_bytes(inner_bytes)
                    with tarfile.open(inner_path, "r:gz") as inner:
                        inner_names = inner.getnames()
                        self.assertFalse(any(name.startswith("panel") or name == "magpie" for name in inner_names))
                        ui_config = json.loads(inner.extractfile("ui/config").read().decode("utf-8"))
                        self.assertEqual(list(ui_config[".url"].keys()), ["magpie.main"])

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

    def test_start_downloads_latest_and_cleans_legacy_panel(self):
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

            # Simulate a running legacy panel and web proxy from an older version.
            legacy_panel_dir = target / "panel"
            legacy_panel_dir.mkdir(parents=True, exist_ok=True)
            legacy_panel = legacy_panel_dir / "server.py"
            legacy_panel.write_text("import time\ntime.sleep(300)\n", encoding="utf-8")
            panel_proc = subprocess.Popen(["python3", str(legacy_panel)])
            (data / "panel.pid").write_text(f"{panel_proc.pid}\n")
            (target / "app.sock").write_text("stale")
            (target / "web.sock").write_text("stale")

            env = os.environ.copy()
            env.update(
                {
                    "TRIM_APPNAME": "magpie",
                    "TRIM_APPDEST": str(target),
                    "TRIM_PKGVAR": str(data),
                    "TRIM_SERVICE_PORT": str(port),
                    "TRIM_APPVER": "1.0.9",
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
                self.assertFalse((target / "app.sock").exists())
                self.assertFalse((target / "web.sock").exists())
                self.assertFalse((data / "panel.pid").exists())
                self.assertFalse((data / "web-proxy.pid").exists())
                time.sleep(0.3)
                deadline = time.time() + 5
                while panel_proc.poll() is None and time.time() < deadline:
                    time.sleep(0.1)
                self.assertIsNotNone(panel_proc.poll(), msg="legacy panel process should be stopped")
            finally:
                self._run_cmd(main_script, env, "stop")
                if panel_proc.poll() is None:
                    panel_proc.terminate()
                    panel_proc.wait(timeout=5)
                server.shutdown()
                server.server_close()

            status_after_stop = self._run_cmd(main_script, env, "status")
            self.assertEqual(status_after_stop.returncode, 3)


if __name__ == "__main__":
    unittest.main()

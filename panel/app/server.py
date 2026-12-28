#!/usr/bin/env python3
"""magpie-panel: read-only fnOS control panel bundled in the magpie app."""

from __future__ import annotations

import concurrent.futures
import copy
import datetime as dt
import glob
import json
import mimetypes
import os
import platform
import re
import shutil
import signal
import socket
import socketserver
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple


PANEL_NAME = "magpie-panel"
DEFAULT_PANEL_VERSION = "1.0.6"
PANEL_VERSION = (os.environ.get("PANEL_VERSION") or DEFAULT_PANEL_VERSION).strip()


def _env_int(name: str, default: int, minimum: int, maximum: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return max(minimum, min(maximum, value))


def _env_float(name: str, default: float, minimum: float, maximum: float) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        return default
    return max(minimum, min(maximum, value))


GATEWAY_PREFIX = (os.environ.get("GATEWAY_PREFIX") or "/app/magpie/panel").strip().rstrip("/")
if not GATEWAY_PREFIX.startswith("/"):
    GATEWAY_PREFIX = "/" + GATEWAY_PREFIX
if not GATEWAY_PREFIX:
    GATEWAY_PREFIX = "/app/magpie/panel"

WWW_DIR = Path(os.environ.get("WWW_DIR") or (Path(__file__).resolve().parent / "www")).resolve()
SOCKET_PATH = os.environ.get("SOCKET_PATH", "").strip()
PANEL_DATA_DIR = Path(os.environ.get("PANEL_DATA_DIR") or "/tmp/magpie-panel")
PANEL_ALLOW_NO_AUTH = os.environ.get("PANEL_ALLOW_NO_AUTH", "").strip().lower() in {"1", "true", "yes", "on"}
PANEL_PORT = os.environ.get("PANEL_PORT", "").strip()
PANEL_CPU_SAMPLE_WAIT = _env_float("PANEL_CPU_SAMPLE_WAIT", 0.12, 0.0, 0.5)
UPDATE_CACHE_TTL = _env_int("PANEL_UPDATE_CACHE_SECONDS", 600, 30, 86400)
UPDATE_MIN_INTERVAL = _env_int("PANEL_UPDATE_MIN_INTERVAL", 5, 1, 3600)
GITHUB_API = (os.environ.get("PANEL_GITHUB_API") or "https://api.github.com").rstrip("/")
UPSTREAM_REPO = "yetone/magpie-releases"
FPK_REPO = (os.environ.get("PANEL_FPK_REPO") or "FateLightX/magpie-fnos").strip()
UPDATE_CACHE_FILE = PANEL_DATA_DIR / "update-cache.json"
PROC_ROOT = Path(os.environ.get("PANEL_PROC_ROOT") or "/proc")

_CLK_TCK = 100
_PAGE_SIZE = 4096
try:
    _CLK_TCK = int(os.sysconf("SC_CLK_TCK"))
except (AttributeError, OSError, ValueError):
    pass
try:
    _PAGE_SIZE = int(os.sysconf("SC_PAGE_SIZE"))
except (AttributeError, OSError, ValueError):
    pass

_cpu_lock = threading.Lock()
_cpu_cache: Dict[int, Tuple[float, int, int]] = {}
_version_lock = threading.Lock()
_version_cache: Dict[Tuple[str, int, int], Optional[str]] = {}
_bun_lock = threading.Lock()
_bun_cache: Dict[Tuple[str, int, int], Dict[str, Any]] = {}
_update_lock = threading.Lock()
_update_cache_lock = threading.Lock()
_update_cache: Optional[Dict[str, Any]] = None
_update_cache_loaded = False
_update_last_attempt = 0.0


def log(msg: str) -> None:
    stamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    sys.stderr.write(f"[{stamp}] {msg}\n")
    sys.stderr.flush()


def _utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def format_iso(value: dt.datetime) -> str:
    return value.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_iso(value: Any) -> Optional[dt.datetime]:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def parse_manifest(path: Path) -> Dict[str, str]:
    data: Dict[str, str] = {}
    try:
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            for raw in handle:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                if key:
                    data[key] = value.strip()
    except OSError:
        return {}
    return data


def parse_install_deps(value: str) -> List[str]:
    result: List[str] = []
    for item in re.split(r"[:,\s]+", value or ""):
        item = item.strip()
        if item and item not in result:
            result.append(item)
    return result


def parse_version(value: Any) -> Optional[Tuple[int, ...]]:
    if value is None:
        return None
    match = re.match(r"^\s*v?(\d+(?:\.\d+)*)", str(value))
    if not match:
        return None
    try:
        parts = [int(part) for part in match.group(1).split(".")]
    except ValueError:
        return None
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def version_newer(candidate: Any, current: Any) -> Optional[bool]:
    left = parse_version(candidate)
    right = parse_version(current)
    if left is None or right is None:
        return None
    length = max(len(left), len(right))
    left_padded = left + (0,) * (length - len(left))
    right_padded = right + (0,) * (length - len(right))
    return left_padded > right_padded


def resolve_magpie_paths() -> Dict[str, Path]:
    app_override = os.environ.get("PANEL_MAGPIE_APP_DIR", "").strip()
    trim_target = os.environ.get("TRIM_APPDEST", "").strip()
    if app_override:
        app_root = Path(app_override)
    elif trim_target:
        trim_path = Path(trim_target)
        app_root = trim_path.parent if trim_path.name == "target" else trim_path
    else:
        app_root = Path("/var/apps/magpie")
    target = app_root / "target"
    if (target / "magpie").exists() or not (app_root / "magpie").exists():
        app_target = target
    else:
        app_target = app_root

    binary_override = os.environ.get("PANEL_MAGPIE_BIN", "").strip()
    binary = Path(binary_override) if binary_override else app_target / "magpie"

    manifest = app_root / "manifest"
    if not manifest.exists():
        manifest = app_target / "manifest"

    data_override = (
        os.environ.get("PANEL_MAGPIE_DATA_DIR", "").strip()
        or os.environ.get("TRIM_PKGVAR", "").strip()
    )
    if data_override:
        data_dir = Path(data_override)
    else:
        var_link = app_root / "var"
        if var_link.exists():
            try:
                data_dir = var_link.resolve()
            except OSError:
                data_dir = var_link
        else:
            found = sorted(glob.glob("/vol*/@appdata/magpie"))
            data_dir = Path(found[0]) if found else Path("/vol1/@appdata/magpie")

    return {
        "app_root": app_root,
        "target": app_target,
        "binary": binary,
        "manifest": manifest,
        "data_dir": data_dir,
    }


def gateway_url() -> str:
    return (os.environ.get("PANEL_MAGPIE_GATEWAY_URL", "").strip() or "http://127.0.0.1:3425").rstrip("/")


def gateway_addr(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    return parsed.netloc or "127.0.0.1:3425"


def host_lan_ip() -> Optional[str]:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("1.1.1.1", 80))
            address = probe.getsockname()[0]
            if address and not address.startswith("127."):
                return address
    except OSError:
        pass
    try:
        for item in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            address = item[4][0]
            if address and not address.startswith("127."):
                return address
    except OSError:
        pass
    return None


def web_port(manifest: Dict[str, str]) -> int:
    raw = os.environ.get("PANEL_MAGPIE_WEB_PORT", "").strip() or manifest.get("service_port", "").strip() or "3430"
    try:
        port = int(raw)
    except ValueError:
        return 3430
    return port if 1 <= port <= 65535 else 3430


def read_gateway_json(data_dir: Path) -> Dict[str, Any]:
    candidates = [
        data_dir / "home" / ".config" / "magpie" / "gateway.json",
        data_dir / ".config" / "magpie" / "gateway.json",
    ]
    for path in candidates:
        try:
            raw = path.read_text(encoding="utf-8", errors="replace")
            obj = json.loads(raw)
            if isinstance(obj, dict):
                return obj
        except (OSError, ValueError):
            continue
    return {}


def read_pid_file(data_dir: Path) -> Optional[int]:
    try:
        raw = (data_dir / "app.pid").read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return None
    if not raw.isdigit():
        return None
    pid = int(raw)
    return pid if pid > 0 else None


def fetch_gateway_info(url: str) -> Optional[Dict[str, Any]]:
    request = urllib.request.Request(
        url.rstrip("/") + "/",
        headers={
            "Accept": "application/json",
            "User-Agent": f"magpie-panel/{PANEL_VERSION}",
        },
        method="GET",
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=1.5) as response:
            if getattr(response, "status", 200) != 200:
                return None
            raw = response.read(65536)
        obj = json.loads(raw.decode("utf-8", errors="replace"))
    except (OSError, ValueError, urllib.error.URLError):
        return None
    if isinstance(obj, dict) and obj.get("name") == "magpie":
        return obj
    return None


def pid_alive(pid: Optional[int]) -> bool:
    if not isinstance(pid, int) or pid <= 0:
        return False
    if PROC_ROOT != Path("/proc"):
        return (PROC_ROOT / str(pid) / "stat").exists()
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except OSError:
        return False


def read_proc_cmdline(pid: int) -> str:
    path = PROC_ROOT / str(pid) / "cmdline"
    try:
        raw = path.read_bytes()
    except OSError:
        return ""
    return " ".join(part.decode("utf-8", errors="replace") for part in raw.split(b"\0") if part)


def proc_matches_magpie(pid: int, binary: Path) -> bool:
    cmdline = read_proc_cmdline(pid)
    if not cmdline:
        return False
    if "panel/server.py" in cmdline:
        return False
    if str(binary) in cmdline:
        return True
    return re.search(r"(^|[/\s])magpie(?:\s|$)", cmdline) is not None


def find_magpie_pid(binary: Path) -> Optional[int]:
    try:
        entries = list(PROC_ROOT.iterdir())
    except OSError:
        return None
    candidates: List[int] = []
    for entry in entries:
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        if proc_matches_magpie(pid, binary):
            candidates.append(pid)
    return sorted(candidates)[0] if candidates else None


def read_proc_stat(pid: int) -> Optional[Dict[str, int]]:
    path = PROC_ROOT / str(pid) / "stat"
    try:
        raw = path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return None
    end = raw.rfind(")")
    if end < 0:
        return None
    fields = raw[end + 2 :].split()
    if len(fields) < 22:
        return None
    try:
        return {
            "utime": int(fields[11]),
            "stime": int(fields[12]),
            "num_threads": int(fields[17]),
            "starttime": int(fields[19]),
            "vsize": int(fields[20]),
            "rss_pages": int(fields[21]),
        }
    except (ValueError, IndexError):
        return None


def read_proc_status(pid: int) -> Dict[str, int]:
    path = PROC_ROOT / str(pid) / "status"
    result: Dict[str, int] = {}
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return result
    for line in lines:
        if ":" not in line:
            continue
        key, raw = line.split(":", 1)
        key = key.strip()
        parts = raw.strip().split()
        if not parts:
            continue
        try:
            if key in {"VmRSS", "VmSize", "VmHWM"} and len(parts) >= 2 and parts[1].lower() == "kb":
                result[key] = int(parts[0]) * 1024
            elif key in {"Threads", "VmRSS", "VmSize", "VmHWM"}:
                result[key] = int(parts[0])
        except ValueError:
            continue
    return result


def host_memory_total() -> Optional[int]:
    try:
        for line in (PROC_ROOT / "meminfo").read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("MemTotal:"):
                parts = line.split()
                if len(parts) >= 2:
                    return int(parts[1]) * 1024
    except (OSError, ValueError):
        pass
    try:
        return int(os.sysconf("SC_PHYS_PAGES")) * _PAGE_SIZE
    except (AttributeError, OSError, ValueError):
        return None


def host_uptime() -> Optional[float]:
    try:
        return float((PROC_ROOT / "uptime").read_text(encoding="utf-8", errors="replace").split()[0])
    except (OSError, ValueError, IndexError):
        return None


def process_started_at(stat: Dict[str, int]) -> Optional[dt.datetime]:
    uptime = host_uptime()
    if uptime is None:
        return None
    age = max(0.0, uptime - (stat["starttime"] / float(_CLK_TCK)))
    return _utc_now() - dt.timedelta(seconds=age)


def sample_cpu(pid: int) -> Tuple[Optional[float], Optional[float]]:
    stat = read_proc_stat(pid)
    if not stat:
        return None, None
    ticks = stat["utime"] + stat["stime"]
    starttime = stat.get("starttime", 0)
    total_seconds = round(ticks / float(_CLK_TCK), 2)
    now = time.monotonic()
    with _cpu_lock:
        previous = _cpu_cache.get(pid)

    if previous is not None and (
        previous[2] != starttime or now - previous[0] > 10.0 or ticks < previous[1]
    ):
        previous = None

    if previous is None and PANEL_CPU_SAMPLE_WAIT > 0:
        time.sleep(PANEL_CPU_SAMPLE_WAIT)
        second = read_proc_stat(pid)
        if not second:
            return None, total_seconds
        second_ticks = second["utime"] + second["stime"]
        second_now = time.monotonic()
        if second_now <= now:
            return None, total_seconds
        percent = max(0.0, (second_ticks - ticks) / float(_CLK_TCK) / (second_now - now) * 100.0)
        with _cpu_lock:
            _cpu_cache[pid] = (second_now, second_ticks, starttime)
        return round(percent, 2), round(second_ticks / float(_CLK_TCK), 2)

    if previous is None:
        with _cpu_lock:
            _cpu_cache[pid] = (now, ticks, starttime)
        return None, total_seconds

    previous_time, previous_ticks, _ = previous
    with _cpu_lock:
        _cpu_cache[pid] = (now, ticks, starttime)
    elapsed = now - previous_time
    if elapsed <= 0 or ticks < previous_ticks:
        return None, total_seconds
    percent = max(0.0, (ticks - previous_ticks) / float(_CLK_TCK) / elapsed * 100.0)
    return round(percent, 2), total_seconds


def binary_version(binary: Path) -> Optional[str]:
    try:
        stat = binary.stat()
    except OSError:
        return None
    if not os.access(binary, os.X_OK):
        return None
    key = (str(binary), stat.st_mtime_ns, stat.st_size)
    with _version_lock:
        if key in _version_cache:
            return _version_cache[key]
    version: Optional[str] = None
    env = {
        "PATH": "/usr/bin:/bin",
        "LANG": "C",
        "HOME": "/nonexistent",
        "XDG_CONFIG_HOME": "/nonexistent",
        "XDG_CACHE_HOME": "/nonexistent",
        "XDG_DATA_HOME": "/nonexistent",
    }
    try:
        result = subprocess.run(
            [str(binary), "--version"],
            capture_output=True,
            text=True,
            timeout=2,
            env=env,
            cwd="/",
        )
        output = (result.stdout or "") + "\n" + (result.stderr or "")
        match = re.search(r"magpie\s+([^\s]+)", output, re.IGNORECASE)
        if match:
            version = match.group(1).strip()
        elif output.strip():
            first = output.strip().splitlines()[0].strip()
            if len(first) <= 80:
                version = first
    except (OSError, subprocess.TimeoutExpired):
        version = None
    with _version_lock:
        _version_cache[key] = version
    return version


def read_elf_info(binary: Path) -> Dict[str, Any]:
    info: Dict[str, Any] = {"arch": None, "elf_class": None, "static": None}
    try:
        with binary.open("rb") as handle:
            header = handle.read(64)
            if len(header) < 52 or header[:4] != b"\x7fELF":
                return info
            elf_class = header[4]
            endian = "<" if header[5] == 1 else ">"
            machine = struct.unpack_from(endian + "H", header, 18)[0]
            info["arch"] = {
                0x3E: "x86_64",
                0xB7: "arm64",
                0x03: "x86",
                0x28: "arm",
            }.get(machine)
            info["elf_class"] = "ELF64" if elf_class == 2 else "ELF32" if elf_class == 1 else None
            if elf_class == 2:
                phoff = struct.unpack_from(endian + "Q", header, 32)[0]
                phentsize = struct.unpack_from(endian + "H", header, 54)[0]
                phnum = struct.unpack_from(endian + "H", header, 56)[0]
            else:
                phoff = struct.unpack_from(endian + "I", header, 28)[0]
                phentsize = struct.unpack_from(endian + "H", header, 42)[0]
                phnum = struct.unpack_from(endian + "H", header, 44)[0]
            if phoff <= 0 or phentsize < 4 or phnum <= 0 or phnum > 4096:
                return info
            handle.seek(phoff)
            table = handle.read(phnum * phentsize)
            has_interp = False
            for index in range(phnum):
                offset = index * phentsize
                if offset + 4 > len(table):
                    break
                if struct.unpack_from(endian + "I", table, offset)[0] == 3:
                    has_interp = True
                    break
            info["static"] = not has_interp
    except (OSError, struct.error):
        return info
    return info


def resolve_bun() -> Dict[str, Any]:
    candidates: List[Path] = []
    override = os.environ.get("PANEL_BUN_BIN", "").strip()
    if override:
        candidates.append(Path(override))
    candidates.append(Path("/var/apps/bunjs/target/bin/bun"))
    candidates.extend(Path(item) for item in sorted(glob.glob("/var/apps/*/target/bin/bun")))
    which = shutil.which("bun")
    if which:
        candidates.append(Path(which))

    seen = set()
    for candidate in candidates:
        text = str(candidate)
        if text in seen:
            continue
        seen.add(text)
        try:
            stat = candidate.stat()
        except OSError:
            continue
        if not os.access(candidate, os.X_OK):
            continue
        key = (text, stat.st_mtime_ns, stat.st_size)
        with _bun_lock:
            if key in _bun_cache:
                return dict(_bun_cache[key])
        version: Optional[str] = None
        try:
            result = subprocess.run(
                [text, "--version"],
                capture_output=True,
                text=True,
                timeout=2,
                env={"PATH": "/usr/bin:/bin", "LANG": "C", "HOME": "/nonexistent"},
                cwd="/",
            )
            output = (result.stdout or "").strip() or (result.stderr or "").strip()
            if output:
                version = output.splitlines()[0].strip()[:40]
        except (OSError, subprocess.TimeoutExpired):
            version = None
        resolved = {"installed": True, "path": text, "version": version}
        with _bun_lock:
            _bun_cache[key] = resolved
        return dict(resolved)
    return {"installed": False, "path": None, "version": None}


def host_arch() -> str:
    raw = (platform.machine() or "").strip().lower()
    if raw in {"x86_64", "amd64"}:
        return "x86_64"
    if raw in {"aarch64", "arm64"}:
        return "arm64"
    return raw or "unknown"


def arch_platform(host: str, elf_arch: Optional[str], manifest: Dict[str, str]) -> Optional[str]:
    declared = manifest.get("platform", "").strip()
    if declared:
        return declared
    if elf_arch:
        return {"x86_64": "x86", "x86": "x86", "arm64": "arm", "arm": "arm"}.get(elf_arch)
    return {"x86_64": "x86", "arm64": "arm"}.get(host)


def web_reachable(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.35):
            return True
    except OSError:
        return False


def read_current_versions() -> Dict[str, Optional[str]]:
    paths = resolve_magpie_paths()
    manifest = parse_manifest(paths["manifest"])
    package_version = manifest.get("version") or None
    gateway_info = fetch_gateway_info(gateway_url())
    gateway_json = read_gateway_json(paths["data_dir"])
    runtime_version = None
    if isinstance(gateway_info, dict):
        runtime_version = gateway_info.get("version") or None
    if not runtime_version and isinstance(gateway_json, dict):
        gw_pid = gateway_json.get("pid")
        if not isinstance(gw_pid, int) or pid_alive(gw_pid):
            runtime_version = gateway_json.get("version") or None
    if not runtime_version:
        runtime_version = binary_version(paths["binary"])
    return {
        "runtime": str(runtime_version) if runtime_version else None,
        "package": str(package_version) if package_version else None,
        "panel": PANEL_VERSION,
    }


def collect_status() -> Dict[str, Any]:
    paths = resolve_magpie_paths()
    manifest = parse_manifest(paths["manifest"])
    gw_url = gateway_url()
    gw_addr = gateway_addr(gw_url)
    gateway_info = fetch_gateway_info(gw_url)
    gateway_json = read_gateway_json(paths["data_dir"])
    lan_ip = host_lan_ip()
    if gateway_info is None and isinstance(gateway_json.get("addr"), str) and gateway_json["addr"].strip():
        gw_addr = gateway_json["addr"].strip()

    pid: Optional[int] = None
    if isinstance(gateway_info, dict) and isinstance(gateway_info.get("pid"), int):
        pid = gateway_info.get("pid")
    if pid is None and isinstance(gateway_json.get("pid"), int):
        pid = gateway_json.get("pid")
    if pid is None:
        pid = read_pid_file(paths["data_dir"])
    if pid is not None and not pid_alive(pid):
        pid = None
    if pid is not None:
        cmdline = read_proc_cmdline(pid)
        if cmdline and not proc_matches_magpie(pid, paths["binary"]):
            pid = None
    if pid is None:
        pid = find_magpie_pid(paths["binary"])

    gateway_json_matches = bool(gateway_json) and (pid is None or gateway_json.get("pid") == pid)
    running = pid_alive(pid) or gateway_info is not None
    if gateway_info is not None:
        health = "healthy"
    elif pid_alive(pid):
        health = "degraded"
    else:
        health = "stopped"

    runtime_version: Optional[str] = None
    if isinstance(gateway_info, dict) and gateway_info.get("version"):
        runtime_version = str(gateway_info["version"])
    elif gateway_json_matches and gateway_json.get("version"):
        runtime_version = str(gateway_json["version"])
    else:
        runtime_version = binary_version(paths["binary"])

    package_version = manifest.get("version") or None
    started_at: Optional[dt.datetime] = None
    if gateway_json_matches:
        started_at = parse_iso(gateway_json.get("started"))
    stat = read_proc_stat(pid) if pid is not None else None
    if started_at is None and stat is not None:
        started_at = process_started_at(stat)

    uptime_seconds: Optional[float] = None
    if started_at is not None:
        uptime_seconds = max(0.0, (_utc_now() - started_at).total_seconds())

    status_info: Dict[str, int] = {}
    cpu_percent: Optional[float] = None
    cpu_total_seconds: Optional[float] = None
    if pid is not None and pid_alive(pid):
        status_info = read_proc_status(pid)
        cpu_percent, cpu_total_seconds = sample_cpu(pid)

    rss_bytes: Optional[int] = status_info.get("VmRSS")
    if rss_bytes is None and stat is not None and stat.get("rss_pages", 0) > 0:
        rss_bytes = stat["rss_pages"] * _PAGE_SIZE
    vms_bytes = status_info.get("VmSize")
    if vms_bytes is None and stat is not None and stat.get("vsize", 0) > 0:
        vms_bytes = stat["vsize"]
    hwm_bytes = status_info.get("VmHWM")
    threads = status_info.get("Threads")
    if threads is None and stat is not None:
        threads = stat.get("num_threads")

    host_memory = host_memory_total()
    memory_percent = None
    if rss_bytes is not None and host_memory:
        memory_percent = round(rss_bytes / float(host_memory) * 100.0, 2)

    elf = read_elf_info(paths["binary"])
    arch_host = host_arch()
    platform_name = arch_platform(arch_host, elf.get("arch"), manifest)
    bun = resolve_bun()
    port = web_port(manifest)
    gateway_port = urllib.parse.urlsplit(gw_url).port or 3425
    gateway_listen_addr = str(gateway_json.get("addr") or "").strip().lower()
    gateway_lan_available = bool(
        lan_ip
        and (
            gateway_listen_addr.startswith("0.0.0.0:")
            or gateway_listen_addr.startswith("[::]:")
            or gateway_listen_addr.startswith(":::")
        )
    )
    web_addr = f"{lan_ip}:{port}" if lan_ip else f"0.0.0.0:{port}"
    web_lan_url = f"http://{lan_ip}:{port}/" if lan_ip else None
    gateway_lan_addr = f"{lan_ip}:{gateway_port}" if gateway_lan_available else None
    gateway_lan_url = f"http://{gateway_lan_addr}/" if gateway_lan_addr else None
    declared_deps = parse_install_deps(manifest.get("install_dep_apps", ""))

    models = None
    serves = None
    if isinstance(gateway_info, dict):
        if isinstance(gateway_info.get("models"), int):
            models = gateway_info.get("models")
        if gateway_info.get("serves"):
            serves = str(gateway_info.get("serves"))
    elif gateway_json_matches:
        if gateway_json.get("serves"):
            serves = str(gateway_json.get("serves"))

    update_view = finalize_update(load_update_cache(), {
        "runtime": runtime_version,
        "package": package_version,
        "panel": PANEL_VERSION,
    })

    return {
        "panel": {
            "name": PANEL_NAME,
            "version": PANEL_VERSION,
            "gateway_prefix": GATEWAY_PREFIX,
        },
        "magpie": {
            "running": running,
            "health": health,
            "pid": pid,
            "version": runtime_version,
            "package_version": package_version,
            "serves": serves,
            "models": models,
            "started_at": format_iso(started_at) if started_at else None,
            "uptime_seconds": round(uptime_seconds, 1) if uptime_seconds is not None else None,
            "cpu_percent": cpu_percent,
            "cpu_total_seconds": cpu_total_seconds,
            "memory_rss_bytes": rss_bytes,
            "memory_vms_bytes": vms_bytes,
            "memory_hwm_bytes": hwm_bytes,
            "memory_percent": memory_percent,
            "threads": threads,
            "host_cores": os.cpu_count() or 1,
            "host_memory_bytes": host_memory,
            "arch": {
                "host": arch_host,
                "binary": elf.get("arch"),
                "platform": platform_name,
                "elf_class": elf.get("elf_class"),
                "static": elf.get("static"),
            },
            "paths": {
                "app_dir": str(paths["app_root"]),
                "data_dir": str(paths["data_dir"]),
                "log_file": str(paths["data_dir"] / "service.log"),
                "log_name": "service.log",
                "binary": str(paths["binary"]),
                "manifest": str(paths["manifest"]),
            },
            "web": {
                "host": "0.0.0.0",
                "port": port,
                "addr": web_addr,
                "lan_host": lan_ip,
                "lan_url": web_lan_url,
                "reachable": web_reachable(port),
            },
            "gateway": {
                "url": gw_url,
                "addr": gw_addr,
                "lan_addr": gateway_lan_addr,
                "lan_url": gateway_lan_url,
                "healthy": gateway_info is not None,
            },
        },
        "dependencies": {
            "declared": declared_deps,
            "bun": bun,
            "binary": {
                "static": elf.get("static"),
                "arch": elf.get("arch"),
                "elf_class": elf.get("elf_class"),
            },
        },
        "update": update_view,
    }


def default_update_state() -> Dict[str, Any]:
    return {
        "checked_at": None,
        "checked_at_epoch": None,
        "ok": None,
        "error": None,
        "upstream": {"latest": None, "release_url": None, "published_at": None},
        "fnos": {"latest": None, "repo": FPK_REPO, "release_url": None, "published_at": None, "asset_url": None},
        "panel": {"latest": None, "repo": FPK_REPO, "release_url": None, "asset_url": None},
    }


def load_update_cache() -> Dict[str, Any]:
    global _update_cache, _update_cache_loaded
    with _update_cache_lock:
        if not _update_cache_loaded:
            try:
                raw = UPDATE_CACHE_FILE.read_text(encoding="utf-8", errors="replace")
                loaded = json.loads(raw)
                if isinstance(loaded, dict):
                    fnos = loaded.get("fnos")
                    if isinstance(fnos, dict):
                        release_url = fnos.get("release_url")
                        if release_url and f"/{FPK_REPO}/" not in str(release_url):
                            loaded["fnos"] = default_update_state()["fnos"]
                            loaded["panel"] = default_update_state()["panel"]
                            loaded["checked_at"] = None
                            loaded["checked_at_epoch"] = None
                    _update_cache = loaded
            except (OSError, ValueError):
                _update_cache = None
            _update_cache_loaded = True
        return copy.deepcopy(_update_cache) if isinstance(_update_cache, dict) else default_update_state()


def save_update_cache(data: Dict[str, Any]) -> None:
    global _update_cache
    with _update_cache_lock:
        _update_cache = copy.deepcopy(data)
        try:
            PANEL_DATA_DIR.mkdir(parents=True, exist_ok=True)
            temp = UPDATE_CACHE_FILE.with_suffix(".tmp")
            temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            try:
                os.chmod(temp, 0o600)
            except OSError:
                pass
            os.replace(temp, UPDATE_CACHE_FILE)
        except OSError as exc:
            log(f"update cache write failed: {exc}")


def finalize_update(cache: Dict[str, Any], current: Dict[str, Optional[str]]) -> Dict[str, Any]:
    result = copy.deepcopy(cache) if isinstance(cache, dict) else default_update_state()
    base = default_update_state()
    for key in ("upstream", "fnos", "panel"):
        merged = base[key]
        merged.update(result.get(key) or {})
        result[key] = merged
    for key, current_key in (("upstream", "runtime"), ("fnos", "package"), ("panel", "panel")):
        section = result[key]
        current_value = current.get(current_key)
        section["current"] = current_value
        section["has_update"] = version_newer(section.get("latest"), current_value)
    return result


def github_get(url: str) -> Any:
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"magpie-panel/{PANEL_VERSION}",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            raw = response.read(2_000_000)
            if getattr(response, "status", 200) != 200:
                raise RuntimeError(f"HTTP {getattr(response, 'status', '?')}")
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"GitHub HTTP {exc.code}") from exc
    except (OSError, urllib.error.URLError) as exc:
        raise RuntimeError(f"网络错误: {getattr(exc, 'reason', exc)}") from exc
    try:
        return json.loads(raw.decode("utf-8", errors="replace"))
    except ValueError as exc:
        raise RuntimeError("GitHub 返回非 JSON") from exc


def _release_tag(release: Any) -> Optional[str]:
    if not isinstance(release, dict):
        return None
    tag = release.get("tag_name")
    if not isinstance(tag, str) or not tag.strip():
        return None
    return tag.strip()


def _strip_v(tag: Optional[str]) -> Optional[str]:
    if not tag:
        return None
    return tag[1:] if tag[:1] in {"v", "V"} else tag


def _find_asset(release: Any, predicate: Callable[[str], bool]) -> Optional[Dict[str, Any]]:
    if not isinstance(release, dict):
        return None
    assets = release.get("assets")
    if not isinstance(assets, list):
        return None
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "")
        if name and predicate(name):
            return asset
    return None


def _current_arch_key(elf_arch: Optional[str], host: str) -> str:
    value = (elf_arch or host or "").lower()
    if value in {"x86_64", "amd64", "x86"}:
        return "x86"
    if value in {"arm64", "aarch64", "arm"}:
        return "arm"
    return "x86"


def _is_main_package_asset(name: str, arch_key: str) -> bool:
    lowered = name.lower()
    if not lowered.startswith("magpie-") or lowered.startswith("magpie-dashboard-"):
        return False
    if not lowered.endswith(".fpk"):
        return False
    if arch_key == "arm":
        return "arm64" in lowered
    return "x86" in lowered


def _main_asset_version(name: str) -> Optional[str]:
    match = re.match(r"^magpie-(\d+(?:\.\d+)*)-fnos-", name, re.IGNORECASE)
    return match.group(1) if match else None


def _fetch_update_data(current: Dict[str, Optional[str]]) -> Dict[str, Any]:
    paths = resolve_magpie_paths()
    elf = read_elf_info(paths["binary"])
    arch_key = _current_arch_key(elf.get("arch"), host_arch())
    now = _utc_now()
    data = default_update_state()
    data["checked_at"] = format_iso(now)
    data["checked_at_epoch"] = time.time()

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        panel_future = pool.submit(github_get, f"{GITHUB_API}/repos/{FPK_REPO}/releases?per_page=10")
        upstream_future = pool.submit(github_get, f"{GITHUB_API}/repos/{UPSTREAM_REPO}/releases/latest")
        errors: List[str] = []
        try:
            panel_releases = panel_future.result()
        except Exception as exc:
            panel_releases = None
            errors.append(f"发布仓库: {exc}")
        try:
            upstream_release = upstream_future.result()
        except Exception as exc:
            upstream_release = None
            errors.append(f"上游仓库: {exc}")

    if isinstance(upstream_release, dict):
        latest_upstream = _strip_v(_release_tag(upstream_release))
        data["upstream"] = {
            "latest": latest_upstream,
            "release_url": upstream_release.get("html_url") or (
                f"https://github.com/{UPSTREAM_REPO}/releases/latest"
            ),
            "published_at": upstream_release.get("published_at"),
        }

    def stable_releases(items: Any) -> List[Dict[str, Any]]:
        if not isinstance(items, list):
            return []
        return [
            release for release in items
            if isinstance(release, dict) and not release.get("draft") and not release.get("prerelease")
        ]

    # The panel is bundled inside the magpie fpk, so the fnOS app package and
    # panel component share the same release assets. Legacy panel-only
    # releases (magpie-dashboard-*.fpk) are ignored here.
    best_main: Optional[Tuple[Tuple[int, ...], str, Dict[str, Any], Dict[str, Any]]] = None
    for release in stable_releases(panel_releases):
        asset = _find_asset(release, lambda name: _is_main_package_asset(name, arch_key))
        if not asset:
            continue
        asset_name = str(asset.get("name") or "")
        asset_version = _main_asset_version(asset_name)
        if not asset_version:
            continue
        parsed = parse_version(asset_version)
        if parsed is None:
            continue
        published = str(release.get("published_at") or "")
        candidate = (parsed, published, release, asset)
        if best_main is None or candidate[:2] > best_main[:2]:
            best_main = candidate
    if best_main is not None:
        _, _, release, asset = best_main
        version = _main_asset_version(str(asset.get("name") or ""))
        data["fnos"] = {
            "latest": version,
            "repo": FPK_REPO,
            "release_url": release.get("html_url") or f"https://github.com/{FPK_REPO}/releases/latest",
            "published_at": release.get("published_at"),
            "asset_url": asset.get("browser_download_url"),
        }
        data["panel"] = {
            "latest": version,
            "repo": FPK_REPO,
            "release_url": data["fnos"]["release_url"],
            "asset_url": asset.get("browser_download_url"),
        }

    if errors:
        data["ok"] = False
        data["error"] = "；".join(errors)
    else:
        data["ok"] = True
        data["error"] = None
    return data


def check_updates(force: bool = True) -> Dict[str, Any]:
    global _update_last_attempt
    current = read_current_versions()
    cached = load_update_cache()
    now = time.time()
    cached_epoch = cached.get("checked_at_epoch")
    if isinstance(cached_epoch, (int, float)):
        if not force and now - cached_epoch < UPDATE_CACHE_TTL:
            return finalize_update(cached, current)
    with _update_lock:
        cached = load_update_cache()
        now = time.time()
        cached_epoch = cached.get("checked_at_epoch")
        if isinstance(cached_epoch, (int, float)):
            if not force and now - cached_epoch < UPDATE_CACHE_TTL:
                return finalize_update(cached, current)
            if force and _update_last_attempt and now - _update_last_attempt < UPDATE_MIN_INTERVAL:
                return finalize_update(cached, current)
        _update_last_attempt = now
        try:
            fetched = _fetch_update_data(current)
        except Exception as exc:
            fetched = cached if isinstance(cached, dict) and cached else default_update_state()
            fetched = copy.deepcopy(fetched)
            fetched["checked_at"] = format_iso(_utc_now())
            fetched["checked_at_epoch"] = time.time()
            fetched["ok"] = False
            fetched["error"] = str(exc)
        save_update_cache(fetched)
        return finalize_update(fetched, current)


def _reset_runtime_caches() -> None:
    global _update_cache, _update_cache_loaded, _update_last_attempt
    with _cpu_lock:
        _cpu_cache.clear()
    with _version_lock:
        _version_cache.clear()
    with _bun_lock:
        _bun_cache.clear()
    with _update_cache_lock:
        _update_cache = None
        _update_cache_loaded = False
    _update_last_attempt = 0.0


class ThreadingUnixHTTPServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 32

    def server_bind(self) -> None:
        self.socket.bind(self.server_address)
        self.server_name = "localhost"
        self.server_port = 0


class ThreadingTCPHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class PanelHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = f"MagpiePanel/{PANEL_VERSION}"
    sys_version = ""
    timeout = 15

    def address_string(self) -> str:
        return "unix"

    def log_message(self, fmt: str, *args: Any) -> None:
        if os.environ.get("PANEL_DEBUG", "").strip():
            sys.stderr.write(f"[http] {fmt % args}\n")
            sys.stderr.flush()

    def _send_bytes(
        self,
        status: int,
        body: bytes,
        content_type: str,
        cache_control: str = "no-store",
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache_control)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
            "script-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'",
        )
        self.send_header("Connection", "close")
        self.close_connection = True
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _send_json(self, status: int, payload: Dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self._send_bytes(status, body, "application/json; charset=utf-8", "no-store")

    def _send_error_json(self, status: int, message: str) -> None:
        self._send_json(status, {"ok": False, "error": message})

    def _authorized(self) -> bool:
        if PANEL_ALLOW_NO_AUTH:
            return True
        uid = (self.headers.get("X-Trim-Userid") or "").strip()
        if uid:
            return True
        self._send_error_json(401, "unauthorized")
        return False

    def _normalize_path(self) -> Optional[str]:
        parsed = urllib.parse.urlsplit(self.path)
        try:
            raw_path = urllib.parse.unquote(parsed.path or "/")
        except Exception:
            self._send_error_json(400, "bad request")
            return None
        if "\x00" in raw_path or "\\" in raw_path:
            self._send_error_json(400, "bad request")
            return None
        if GATEWAY_PREFIX and raw_path == GATEWAY_PREFIX:
            query = ("?" + parsed.query) if parsed.query else ""
            self.send_response(308)
            self.send_header("Location", GATEWAY_PREFIX + "/" + query)
            self.send_header("Content-Length", "0")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.close_connection = True
            self.end_headers()
            return None
        path = raw_path
        if GATEWAY_PREFIX and path.startswith(GATEWAY_PREFIX + "/"):
            path = path[len(GATEWAY_PREFIX):]
        if not path.startswith("/"):
            path = "/" + path
        if any(part == ".." for part in path.split("/")):
            self._send_error_json(400, "bad request")
            return None
        return path

    def _read_body(self, limit: int = 16384) -> Optional[bytes]:
        raw_length = self.headers.get("Content-Length")
        if not raw_length:
            return b""
        try:
            length = int(raw_length)
        except ValueError:
            self._send_error_json(400, "bad request")
            return None
        if length < 0 or length > limit:
            self._send_error_json(413, "request body too large")
            return None
        try:
            return self.rfile.read(length) if length else b""
        except OSError:
            return None

    def _serve_static(self, path: str) -> None:
        if self.command not in {"GET", "HEAD"}:
            self.send_response(405)
            self.send_header("Allow", "GET, HEAD")
            self.send_header("Content-Length", "0")
            self.send_header("Connection", "close")
            self.close_connection = True
            self.end_headers()
            return
        if path == "/":
            rel = "index.html"
        else:
            rel = path.lstrip("/")
        parts = Path(rel).parts
        if any(part in {"..", ""} for part in parts):
            self._send_error_json(400, "bad request")
            return
        try:
            target = (WWW_DIR / rel).resolve()
            target.relative_to(WWW_DIR)
        except (OSError, ValueError):
            self._send_error_json(403, "forbidden")
            return
        if target.is_dir():
            target = target / "index.html"
        if not target.is_file():
            self._send_error_json(404, "not found")
            return
        try:
            body = target.read_bytes()
        except OSError:
            self._send_error_json(404, "not found")
            return
        suffix = target.suffix.lower()
        content_type = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".json": "application/json; charset=utf-8",
            ".svg": "image/svg+xml",
            ".png": "image/png",
            ".ico": "image/x-icon",
        }.get(suffix)
        if not content_type:
            guessed, _ = mimetypes.guess_type(str(target))
            content_type = guessed or "application/octet-stream"
        cache = "no-cache" if target.name in {"index.html", "app.js", "app.css"} else "public, max-age=3600"
        self._send_bytes(200, body, content_type, cache)

    def do_GET(self) -> None:
        path = self._normalize_path()
        if path is None:
            return
        if path == "/api/health":
            self._send_json(
                200,
                {
                    "ok": True,
                    "name": PANEL_NAME,
                    "version": PANEL_VERSION,
                    "gateway_prefix": GATEWAY_PREFIX,
                },
            )
            return
        if path == "/api/status":
            if not self._authorized():
                return
            try:
                status = collect_status()
            except Exception as exc:
                log(f"collect_status failed: {exc}")
                self._send_error_json(500, "status collection failed")
                return
            self._send_json(200, {"ok": True, "status": status})
            return
        if path == "/api" or path.startswith("/api/"):
            if not self._authorized():
                return
            self._send_error_json(405, "method not allowed")
            return
        self._serve_static(path)

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_POST(self) -> None:
        path = self._normalize_path()
        if path is None:
            return
        if path == "/api/check-update":
            if not self._authorized():
                return
            body = self._read_body(16384)
            if body is None:
                return
            try:
                update = check_updates(force=True)
            except Exception as exc:
                log(f"check_updates failed: {exc}")
                self._send_error_json(500, "update check failed")
                return
            self._send_json(200, {"ok": bool(update.get("ok")), "update": update})
            return
        if path == "/api" or path.startswith("/api/"):
            if not self._authorized():
                return
            self._send_error_json(405, "method not allowed")
            return
        self._send_error_json(405, "method not allowed")

    def do_OPTIONS(self) -> None:
        self._send_error_json(405, "method not allowed")


def make_server() -> Tuple[socketserver.BaseServer, Optional[Path]]:
    if PANEL_PORT:
        try:
            port = int(PANEL_PORT)
        except ValueError as exc:
            raise RuntimeError(f"invalid PANEL_PORT: {PANEL_PORT}") from exc
        server = ThreadingTCPHTTPServer(("127.0.0.1", port), PanelHandler)
        return server, None
    if not SOCKET_PATH:
        raise RuntimeError("SOCKET_PATH is not set")
    sock_path = Path(SOCKET_PATH)
    sock_path.parent.mkdir(parents=True, exist_ok=True)
    if sock_path.exists() or sock_path.is_symlink():
        try:
            sock_path.unlink()
        except OSError:
            pass
    server = ThreadingUnixHTTPServer(str(sock_path), PanelHandler)
    return server, sock_path


def main() -> int:
    try:
        PANEL_DATA_DIR.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    load_update_cache()

    server: Optional[socketserver.BaseServer] = None
    sock_path: Optional[Path] = None
    last_error: Optional[Exception] = None
    for attempt in range(1, 11):
        try:
            server, sock_path = make_server()
            break
        except OSError as exc:
            last_error = exc
            log(f"listen attempt {attempt}/10 failed: {exc}")
            time.sleep(min(2.0, 0.25 * attempt))
    if server is None:
        log(f"failed to listen: {last_error}")
        return 1

    def _shutdown(_signum: int, _frame: Any) -> None:
        threading.Thread(target=server.shutdown, daemon=True).start()

    try:
        signal.signal(signal.SIGTERM, _shutdown)
        signal.signal(signal.SIGINT, _shutdown)
    except ValueError:
        pass

    target = f"unix:{sock_path}" if sock_path else f"tcp:127.0.0.1:{PANEL_PORT}"
    log(f"{PANEL_NAME} {PANEL_VERSION} listening on {target} prefix={GATEWAY_PREFIX}")
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            server.server_close()
        except Exception:
            pass
        if sock_path is not None:
            try:
                sock_path.unlink()
            except OSError:
                pass
    return 0


if __name__ == "__main__":
    sys.exit(main())

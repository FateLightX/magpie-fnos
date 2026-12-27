#!/usr/bin/env python3
"""Raw Unix-socket to TCP proxy for magpie's 3430 Web UI."""

from __future__ import annotations

import os
import select
import signal
import socket
import socketserver
import sys
import threading
from pathlib import Path


def log(message: str) -> None:
    sys.stderr.write(f"[web-proxy] {message}\n")
    sys.stderr.flush()


def env_port() -> int:
    raw = os.environ.get("WEB_PROXY_PORT", "3430").strip()
    try:
        port = int(raw)
    except ValueError:
        return 3430
    return port if 1 <= port <= 65535 else 3430


SOCKET_PATH = os.environ.get("WEB_PROXY_SOCKET", "").strip()
TARGET_HOST = os.environ.get("WEB_PROXY_HOST", "127.0.0.1").strip() or "127.0.0.1"
TARGET_PORT = env_port()


class ProxyHandler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        try:
            upstream = socket.create_connection((TARGET_HOST, TARGET_PORT), timeout=5)
        except OSError as exc:
            log(f"connect {TARGET_HOST}:{TARGET_PORT} failed: {exc}")
            return

        upstream.setblocking(False)
        self.request.setblocking(False)
        peers = {self.request: upstream, upstream: self.request}
        readable_sockets = [self.request, upstream]
        try:
            while readable_sockets:
                readable, _, exceptional = select.select(
                    readable_sockets, [], readable_sockets, 3600
                )
                if exceptional or not readable:
                    break
                for current in readable:
                    try:
                        data = current.recv(65536)
                    except OSError:
                        data = b""
                    other = peers[current]
                    if data:
                        try:
                            other.sendall(data)
                        except OSError:
                            return
                        continue
                    try:
                        other.shutdown(socket.SHUT_WR)
                    except OSError:
                        pass
                    readable_sockets.remove(current)
        finally:
            for current in (self.request, upstream):
                try:
                    current.close()
                except OSError:
                    pass


class ThreadingUnixProxyServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 64

    def server_bind(self) -> None:
        self.socket.bind(self.server_address)
        self.server_name = "localhost"
        self.server_port = 0


def main() -> int:
    if not SOCKET_PATH:
        log("WEB_PROXY_SOCKET is not set")
        return 1
    sock_path = Path(SOCKET_PATH)
    try:
        sock_path.parent.mkdir(parents=True, exist_ok=True)
        if sock_path.exists() or sock_path.is_symlink():
            sock_path.unlink()
    except OSError as exc:
        log(f"prepare socket failed: {exc}")
        return 1

    try:
        server = ThreadingUnixProxyServer(str(sock_path), ProxyHandler)
    except OSError as exc:
        log(f"listen failed: {exc}")
        return 1

    def _shutdown(_signum: int, _frame: object) -> None:
        threading.Thread(target=server.shutdown, daemon=True).start()

    try:
        signal.signal(signal.SIGTERM, _shutdown)
        signal.signal(signal.SIGINT, _shutdown)
    except ValueError:
        pass

    log(f"listening on {sock_path} -> {TARGET_HOST}:{TARGET_PORT}")
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            server.server_close()
        except OSError:
            pass
        try:
            sock_path.unlink()
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())

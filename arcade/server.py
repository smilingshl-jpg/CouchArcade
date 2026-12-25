"""The web server: serves the TV and phone pages and answers their requests."""

import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import __version__, netinfo, wifi, windows
from .room import POLL_HOLD
from .store import resource_dir

log = logging.getLogger("arcade")

MAX_BODY = 8 * 1024
MAX_ACTION = 64 * 1024          # a full drawing is about half of this
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".woff2": "font/woff2", ".svg": "image/svg+xml",
         ".png": "image/png", ".ico": "image/x-icon", ".txt": "text/plain; charset=utf-8"}
LOOPBACK = ("127.0.0.1", "::1", "::ffff:127.0.0.1")


class Handler(BaseHTTPRequestHandler):
    server_version = "CouchArcade/" + __version__

    def log_message(self, fmt, *args):   # keep the console quiet
        pass

    # ---- replies ----
    def send_bytes(self, code, body, content_type, cache="no-store"):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, data, code=200):
        self.send_bytes(code, json.dumps(data).encode("utf-8"), "application/json")

    def send_file(self, name):
        web = (resource_dir() / "web").resolve()
        path = (web / name).resolve()
        if web not in path.parents or not path.is_file():
            return self.send_json({"error": "not found"}, 404)
        kind = TYPES.get(path.suffix.lower(), "application/octet-stream")
        cache = "max-age=86400" if path.suffix == ".woff2" else "no-store"
        self.send_bytes(200, path.read_bytes(), kind, cache)

    def from_this_pc(self):
        return self.client_address[0] in LOOPBACK

    def asked_by_our_own_page(self):
        """On this PC, and by a page of ours: another site can't point its own name at this PC and look."""
        return self.from_this_pc() and self.headers.get("Host", "").rsplit(":", 1)[0] in ("127.0.0.1", "localhost")

    def read_json(self, limit=MAX_BODY):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None
        if length <= 0 or length > limit:
            return None
        try:
            data = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return None
        return data if isinstance(data, dict) else None

    # ---- routes ----
    def do_GET(self):
        try:
            self.route_get()
        except (BrokenPipeError, ConnectionError):
            pass
        except Exception:
            log.exception("GET failed")

    def do_POST(self):
        try:
            self.route_post()
        except (BrokenPipeError, ConnectionError):
            pass
        except Exception:
            log.exception("POST failed")

    def route_get(self):
        url = urlparse(self.path)
        query = parse_qs(url.query)
        room = self.server.room
        if url.path == "/":
            return self.send_file("phone.html")
        if url.path == "/tv":
            return self.send_file("tv.html")
        if url.path.startswith("/static/"):
            return self.send_file(url.path[len("/static/"):])
        if url.path == "/api/ping":
            return self.send_json({"app": "couch-arcade", "version": __version__})
        if url.path.startswith("/drawing/") and url.path.endswith(".svg"):
            image = room.drawings.get(url.path[len("/drawing/"):-len(".svg")])
            if image is None:
                return self.send_json({"error": "not found"}, 404)
            return self.send_bytes(200, image, "image/svg+xml", "private, max-age=3600")
        if url.path == "/qr.svg":
            return self.send_bytes(200, netinfo.qr_svg(f"http://{room.join}/"), "image/svg+xml")
        if url.path in ("/wifi.svg", "/api/wifi"):
            if not self.asked_by_our_own_page():
                return self.send_json({"error": "Only the PC can do that."}, 403)
            if url.path == "/api/wifi":
                return self.send_json({"name": room.wifi.name or wifi.current_name()})
            image = room.wifi.svg()
            return self.send_bytes(200, image, "image/svg+xml") if image else self.send_json({"error": "not found"}, 404)
        if url.path == "/api/state":
            try:
                version = int(query.get("v", ["0"])[0])
            except ValueError:
                version = 0
            hold = POLL_HOLD if query.get("wait", ["1"])[0] != "0" else 0
            if query.get("tv"):
                return self.send_json(room.poll(None, version, tv=True, hold=hold))
            state = room.poll(query.get("token", [""])[0], version, hold=hold)
            if state is None:
                return self.send_json({"error": "unknown"}, 410)
            return self.send_json(state)
        self.send_json({"error": "not found"}, 404)

    def route_post(self):
        url = urlparse(self.path)
        room = self.server.room
        # A custom header that a web page on another site cannot send without permission.
        if self.headers.get("X-Arcade") != "1":
            return self.send_json({"error": "bad request"}, 400)
        data = self.read_json(MAX_ACTION if url.path == "/api/action" else MAX_BODY)
        if data is None:
            return self.send_json({"error": "bad request"}, 400)
        if url.path == "/api/join":
            return self.send_json(room.join_player(data.get("name"), data.get("color"), bool(data.get("reclaim"))))
        if url.path == "/api/action":
            action_id = str(data.get("id", ""))[:64]
            if not action_id:
                return self.send_json({"error": "bad request"}, 400)
            result = room.action(str(data.get("token", "")), action_id, data.get("data"))
            if result is None:
                return self.send_json({"error": "unknown"}, 410)
            return self.send_json(result)
        if url.path == "/api/host":
            if not self.from_this_pc():
                return self.send_json({"error": "Only the PC can do that."}, 403)
            cmd = str(data.get("cmd", ""))
            if cmd == "allow_phones":
                return self.send_json(windows.allow_phones(self.server.port))
            if cmd == "shortcut":
                return self.send_json(windows.add_shortcut())
            result = room.host(cmd, data)
            if room.closing:
                threading.Thread(target=self.server.shutdown, daemon=True).start()
            return self.send_json(result)
        self.send_json({"error": "not found"}, 404)


class ArcadeServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, room, port, host="0.0.0.0"):
        super().__init__((host, port), Handler)
        self.room = room
        self.port = port
        self._stop = threading.Event()
        room.packaged = windows.packaged()
        room.set_hosts(netinfo.lan_addresses(), port)
        threading.Thread(target=self._ticker, daemon=True).start()

    def _ticker(self):
        count = 0
        while not self._stop.wait(0.2):
            try:
                self.room.tick()
                count += 1
                if count % 25 == 0:          # every 5 seconds: did the PC's address change?
                    self.room.set_hosts(netinfo.lan_addresses(), self.port)
            except Exception:
                log.exception("tick failed")

    def shutdown(self):
        self._stop.set()
        with self.room.lock:
            self.room.closing = True
            self.room.bump()
        super().shutdown()

"""The web server, tested over real HTTP on this computer."""

import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from unittest import mock

from arcade import netinfo
from arcade.room import Room
from arcade.server import ArcadeServer, Handler
from arcade.store import Store


def call(base, path, body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(base + path, data=data, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=10) as reply:
            return reply.status, reply.read(), reply.headers.get("Content-Type", "")
    except urllib.error.HTTPError as error:
        return error.code, error.read(), error.headers.get("Content-Type", "")


POST = {"Content-Type": "application/json", "X-Arcade": "1"}


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.room = Room(Store(tempfile.mkdtemp(prefix="arcade-test-")))
        cls.server = ArcadeServer(cls.room, netinfo.free_port(8190), host="127.0.0.1")
        cls.base = f"http://127.0.0.1:{cls.server.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def join(self, name):
        status, body, _ = call(self.base, "/api/join", {"name": name}, POST)
        self.assertEqual(status, 200)
        return json.loads(body)

    def test_pages_and_files(self):
        for path, kind in (("/", "text/html"), ("/tv", "text/html"), ("/static/style.css", "text/css"),
                           ("/static/phone.js", "text/javascript"), ("/static/fonts/bungee.woff2", "font/woff2")):
            status, body, content_type = call(self.base, path)
            self.assertEqual(status, 200, path)
            self.assertTrue(content_type.startswith(kind), path)
            self.assertGreater(len(body), 100)

    def test_cannot_read_files_outside_the_web_folder(self):
        for path in ("/static/../run.py", "/static/..%2Frun.py", "/static/%2e%2e/arcade/room.py", "/static/nothing.js"):
            self.assertEqual(call(self.base, path)[0], 404, path)

    def test_ping_and_qr(self):
        status, body, _ = call(self.base, "/api/ping")
        self.assertEqual(json.loads(body)["app"], "couch-arcade")
        status, body, content_type = call(self.base, "/qr.svg")
        self.assertEqual(status, 200)
        self.assertIn(b"<svg", body)
        self.assertTrue(content_type.startswith("image/svg"))

    def test_join_then_state(self):
        token = self.join("Web1")["token"]
        status, body, _ = call(self.base, f"/api/state?token={token}&v=0")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["me"]["name"], "Web1")

    def test_unknown_token_gets_410(self):
        self.assertEqual(call(self.base, "/api/state?token=nope&v=0")[0], 410)
        self.assertEqual(call(self.base, "/api/action", {"token": "nope", "id": "1", "data": {}}, POST)[0], 410)

    def test_drawings_are_served_and_a_big_one_gets_through(self):
        address = self.server.room.add_drawing([[1, 0, [10, 10, 20, 20]]])
        status, body, headers = call(self.base, address)
        self.assertEqual(status, 200)
        self.assertEqual(call(self.base, "/drawing/nope.svg")[0], 404)
        token = self.join("Artist")["token"]
        big = {"token": token, "id": "big", "data": {"kind": "draw", "key": "x", "value": [[0, 0, [123] * 7800]]}}
        self.assertEqual(call(self.base, "/api/action", big, POST)[0], 200)
        self.assertEqual(call(self.base, "/api/join", {"name": "x" * 9000}, POST)[0], 400)

    def test_posts_need_the_arcade_header_and_a_small_body(self):
        plain = {"Content-Type": "application/json"}
        self.assertEqual(call(self.base, "/api/join", {"name": "X"}, plain)[0], 400)
        self.assertEqual(call(self.base, "/api/host", {"cmd": "quit"}, plain)[0], 400)
        self.assertEqual(call(self.base, "/api/join", {"name": "X" * 20000}, POST)[0], 400)
        self.assertFalse(self.room.closing)

    def test_host_commands_only_from_this_pc(self):
        status, body, _ = call(self.base, "/api/host", {"cmd": "select", "game": "caption_battle"}, POST)
        self.assertEqual(status, 200)
        original = Handler.from_this_pc
        Handler.from_this_pc = lambda self: False          # pretend the request came from a phone
        try:
            status, body, _ = call(self.base, "/api/host", {"cmd": "quit"}, POST)
        finally:
            Handler.from_this_pc = original
        self.assertEqual(status, 403)
        self.assertFalse(self.room.closing)

    def test_wifi_code_is_only_for_pages_on_this_pc(self):
        self.assertEqual(call(self.base, "/wifi.svg")[0], 404)
        self.assertEqual(call(self.base, "/api/host", {"cmd": "wifi", "name": "Home", "password": "test-pass-1"}, POST)[0], 200)
        try:
            status, body, _ = call(self.base, "/wifi.svg")
            self.assertEqual(status, 200)
            self.assertIn(b"<svg", body)
            self.assertEqual(json.loads(call(self.base, "/api/wifi")[1]), {"name": "Home"})
            state = call(self.base, "/api/state?tv=1&v=0&wait=0")[1]        # phones can read this one
            self.assertGreater(json.loads(state)["wifi"], 0)
            self.assertNotIn(b"test-pass", state)
            self.assertNotIn(b"Home", state)
            for path in ("/wifi.svg", "/api/wifi"):
                self.assertEqual(call(self.base, path, headers={"Host": "evil.example:8090"})[0], 403)
                with mock.patch.object(Handler, "from_this_pc", return_value=False):
                    self.assertEqual(call(self.base, path)[0], 403)
        finally:
            call(self.base, "/api/host", {"cmd": "wifi_off"}, POST)
        self.assertEqual(call(self.base, "/wifi.svg")[0], 404)

    def test_waiting_request_returns_as_soon_as_something_changes(self):
        token = self.join("Web2")["token"]
        _, body, _ = call(self.base, f"/api/state?token={token}&v=0")
        version = json.loads(body)["v"]
        result = {}

        def waiter():
            started = time.time()
            _, reply, _ = call(self.base, f"/api/state?token={token}&v={version}")
            result["took"] = time.time() - started
            result["v"] = json.loads(reply)["v"]

        thread = threading.Thread(target=waiter)
        thread.start()
        time.sleep(0.5)
        self.join("Web3")                                   # something changes
        thread.join(timeout=8)
        self.assertLess(result["took"], 3.0)
        self.assertGreater(result["v"], version)


if __name__ == "__main__":
    unittest.main()

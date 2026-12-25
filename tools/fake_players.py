"""Join pretend phones to a running Couch Arcade and let them play.

Used for testing without real phones:

    python tools/fake_players.py --count 5              join 5 pretend players and play
    python tools/fake_players.py --count 8 --flaky      same, but phones keep dropping out
    python tools/fake_players.py --count 3 --start      also press Start (from the first phone)
    python tools/fake_players.py --game charades --start     pick the game first (only works on the PC itself)

Each pretend phone talks to the server exactly like the real phone page does.
"""

import argparse
import json
import random
import threading
import time
import urllib.error
import urllib.request

NAMES = ["Maya", "Alex", "Jordan", "Priya", "Leo", "Ana", "Sam", "Kai", "Noor", "Ben", "Zoe", "Omar",
         "Ivy", "Raj", "Tess", "Finn"]
JOKES = ["A very confident pigeon", "Tuesday", "My uncle's sandals", "Soup, but angry", "Free hugs",
         "It was the cat", "Seventeen spoons", "Not again", "Ask the goat", "Mostly glitter",
         "Sparkly", "Round", "Loud", "Grandma", "Crunchy", "Wobbly", "Friday", "Noodles"]


def request(base, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json", "X-Arcade": "1"} if body is not None else {}
    req = urllib.request.Request(base + path, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as reply:
            return reply.status, json.loads(reply.read())
    except urllib.error.HTTPError as error:
        return error.code, {}


class Phone(threading.Thread):
    def __init__(self, base, name, flaky, press_start, stop):
        super().__init__(daemon=True)
        self.base, self.name, self.flaky, self.press_start, self.stop = base, name, flaky, press_start, stop
        self.token = None
        self.sent = 0
        self.drops = 0
        self.rng = random.Random(name)

    def doodle(self):
        """A few wobbly lines, as the phone page sends them: [colour, width, [x, y, x, y, ...]]."""
        lines = []
        for _ in range(self.rng.randint(3, 9)):
            x, y, line = self.rng.randint(40, 360), self.rng.randint(40, 360), []
            for _ in range(self.rng.randint(2, 40)):
                line += [x, y]
                x, y = (min(400, max(0, v + self.rng.randint(-35, 35))) for v in (x, y))
            lines.append([self.rng.randint(0, 6), self.rng.randint(0, 1), line])
        return lines

    def act(self, data, sid=None):
        if sid:
            data["sid"] = sid
        action = {"id": f"{self.name}-{self.sent}-{self.rng.random()}", "token": self.token, "data": data}
        self.sent += 1
        tries = 2 if self.flaky and self.rng.random() < 0.3 else 1     # sometimes send it twice, like a retry
        for _ in range(tries):
            request(self.base, "/api/action", action)

    def run(self):
        status, data = request(self.base, "/api/join", {"name": self.name})
        if data.get("need") == "reclaim":
            status, data = request(self.base, "/api/join", {"name": self.name, "reclaim": True})
        self.token = data.get("token")
        if not self.token:
            print(f"{self.name}: could not join: {data}")
            return
        version = 0
        while not self.stop.is_set():
            if self.flaky and self.rng.random() < 0.04:                 # the phone "locks" for a while
                self.drops += 1
                time.sleep(self.rng.uniform(2, 12))
            status, state = request(self.base, f"/api/state?token={self.token}&v={version}")
            if status != 200:
                return
            version = state["v"]
            screen = state.get("screen") or {}
            if state.get("paused") or state.get("waiting"):
                continue
            time.sleep(self.rng.uniform(0.05, 0.4))
            if screen.get("type") == "text":
                self.act({"kind": "text", "key": screen["key"], "value": self.rng.choice(JOKES)}, state.get("sid"))
            elif screen.get("type") == "draw":
                self.act({"kind": "draw", "key": screen["key"], "value": self.doodle()}, state.get("sid"))
            elif screen.get("type") == "slider":
                value = self.rng.randint(0, 100)
                if screen.get("live"):
                    self.act({"kind": "drag", "key": screen["key"], "value": value // 2}, state.get("sid"))
                self.act({"kind": "slide", "key": screen["key"], "value": value}, state.get("sid"))
            elif screen.get("type") == "choice" and not screen.get("picked"):
                options = screen["options"]
                ids = [o["id"] for o in options]
                if ids == ["start"]:
                    if self.press_start:
                        self.act({"kind": "pick", "value": "start"})
                elif "again" in ids:
                    self.stop.set()                                      # the game is over
                else:
                    self.act({"kind": "pick", "key": screen.get("key"), "value": self.rng.choice(ids)}, state.get("sid"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8090")
    parser.add_argument("--count", type=int, default=4)
    parser.add_argument("--flaky", action="store_true", help="phones drop out and send things twice")
    parser.add_argument("--start", action="store_true", help="whichever phone is in charge presses Start")
    parser.add_argument("--game", help="pick this game first, for example same_wave")
    parser.add_argument("--minutes", type=float, default=30)
    args = parser.parse_args()

    if args.game:
        for body in ({"cmd": "select", "game": args.game}, {"cmd": "lobby"}):
            status, reply = request(args.url, "/api/host", body)
            if status != 200 or reply.get("error"):
                raise SystemExit(f"could not pick {args.game}: {status} {reply}")
    stop = threading.Event()
    phones = [Phone(args.url, NAMES[i % len(NAMES)] + ("" if i < len(NAMES) else str(i)), args.flaky,
                    args.start, stop) for i in range(args.count)]
    for phone in phones:
        phone.start()
        time.sleep(0.1)
    stop.wait(args.minutes * 60)
    finished = stop.is_set()
    stop.set()
    time.sleep(0.5)
    _, state = request(args.url, "/api/state?tv=1&v=0&wait=0")
    slide = state.get("slide") or {}
    print(json.dumps({"finished": finished, "screen": state.get("screen"), "title": slide.get("title"),
                      "scores": [(c["text"], c["sub"]) for c in slide.get("cards", [])],
                      "drops": sum(p.drops for p in phones), "leaders": state.get("leaders")}))


if __name__ == "__main__":
    main()

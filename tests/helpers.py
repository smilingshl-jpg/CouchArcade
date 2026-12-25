"""Shared test tools: a clock the test controls, and pretend players."""

import random
import tempfile

from arcade.room import Room
from arcade.store import Store


DOODLE = [[0, 0, [40, 60, 200, 220, 340, 80]], [1, 1, [120, 300]], [2, 0, [60, 340, 330, 350]]]


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class Party:
    """A room with pretend phones. Time only moves when the test says so."""

    def __init__(self, count=0, seed=7, folder=None):
        self.folder = folder or tempfile.mkdtemp(prefix="arcade-test-")
        self.clock = FakeClock()
        self.room = Room(Store(self.folder), clock=self.clock, rng=random.Random(seed))
        self.tokens = {}            # name -> token
        self.away = set()           # names whose phones are "off"
        self.counter = 0
        for i in range(count):
            self.join(f"P{i + 1}")

    def join(self, name, **kw):
        result = self.room.join_player(name, **kw)
        if "token" in result:
            self.tokens[result["name"]] = result["token"]
        return result

    def player(self, name):
        return self.room.by_token[self.tokens[name]]

    def pid(self, name):
        return self.player(name).id

    def view(self, name):
        return self.room.poll(self.tokens[name], 0, hold=0)

    def act(self, name, data, action_id=None):
        self.counter += 1
        return self.room.action(self.tokens[name], action_id or f"a{self.counter}", data)

    def run(self, seconds, step=0.2):
        """Move time forward. Phones that are not away keep checking in."""
        end = self.clock.now + seconds
        while self.clock.now < end - 1e-9:
            self.clock.now += step
            for name, token in self.tokens.items():
                if name not in self.away and token in self.room.by_token:
                    self.room.by_token[token].last_seen = self.clock.now
            self.room.tick()

    def start(self, game="caption_battle"):
        self.run(0.2)
        self.room.host("select", {"game": game})
        self.room.host("lobby")
        return self.room.host("start")

    def auto_play(self, limit=3000, text="funny", stop=None, mixed=False):
        """Every phone that is not away answers whatever it is asked, until the winner slide.

        With mixed, players pick different answers and type single words."""
        for _ in range(limit):
            slide = self.room.slide
            if self.room.screen != "game" or slide is None or slide.final:
                return
            if stop and stop(self.room):
                return
            for i, name in enumerate(self.tokens):
                if name in self.away:
                    continue
                screen = self.view(name)["screen"]
                if screen["type"] == "text":
                    self.act(name, {"kind": "text", "key": screen["key"], "value": f"{text}{'' if mixed else ' '}{name}"})
                elif screen["type"] == "choice" and not screen.get("picked"):
                    options = screen["options"]
                    self.act(name, {"kind": "pick", "key": screen["key"], "value": options[i % len(options) if mixed else 0]["id"]})
                elif screen["type"] == "draw":
                    self.act(name, {"kind": "draw", "key": screen["key"], "value": DOODLE})
                elif screen["type"] == "slider":
                    self.act(name, {"kind": "slide", "key": screen["key"], "value": 40})
            self.run(0.2)
        raise AssertionError("the game did not finish")

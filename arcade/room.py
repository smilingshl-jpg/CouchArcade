"""The room: who is playing, what the TV and phones show, and the slideshow engine."""

import logging
import random
import secrets
import threading
import time
from collections import deque

from . import drawing
from .games import GAMES, GAME_ORDER
from .games.base import choice, clean_text, wait
from .wifi import Wifi

log = logging.getLogger("arcade")

AWAY_AFTER = 6.0        # seconds without a request before a player counts as away
POLL_HOLD = 6.0         # how long a "what should I show?" request waits for news
GRACE_SECONDS = 6.0     # extra time, once per slide, when someone just dropped
RECENT_DROP = 20.0      # "just dropped" means seen within this many seconds
WAKE_SECONDS = 12.0     # time at the start of a slide for people to wake a phone that went to sleep
ASLEEP_FOR = 240.0      # a phone quiet for longer than this is not asleep, it has gone
END_PAUSE = 0.7         # short beat after the last answer before moving on
FORGET_AFTER = 300.0    # away this long outside a game: removed from the room
MAX_PLAYERS = 16
NAME_MAX = 12
PALETTE = ["#ffbd4a", "#5ad1c4", "#f28ab2", "#9db7ff", "#c6e27a", "#ff9f7a", "#d3a6ff", "#7fe0a1",
           "#ffd166", "#ff7a8a", "#7ad3ff", "#ffa3d1"]


class Player:
    def __init__(self, pid, name, color, token, now):
        self.id = pid
        self.name = name
        self.color = color
        self.token = token
        self.last_seen = now
        self.polls = 0                    # requests currently waiting for news
        self.seen = deque(maxlen=64)      # ids of actions already handled

    def connected(self, now):
        return self.polls > 0 or now - self.last_seen < AWAY_AFTER


class Room:
    def __init__(self, store, clock=time.monotonic, speed=1.0, rng=None):
        self.store = store
        self.clock = clock
        self.speed = speed                # tests use a small number to shorten every timer
        self.rng = rng or random.Random()
        self.lock = threading.Condition()
        self.version = 1
        self.closing = False
        self.packaged = False             # running as the exe: the TV offers a desktop icon

        self.players = {}                 # id -> Player, in join order
        self.by_token = {}
        self.next_id = 1

        self.screen = "cabinet"           # cabinet | lobby | game
        self.selected = GAME_ORDER[0]
        self.notice = ""
        self.join = ""                    # "192.168.1.20:8090"
        self.alts = []
        self.wifi = Wifi(store)

        self.game = None
        self.flow = None
        self.slide = None
        self.slide_id = 0
        self.run = secrets.token_hex(4)   # new for every game, so phones drop old half-typed answers
        self.remaining = None
        self.total = None
        self.end_in = None
        self.paused = False
        self.waiting = False
        self.drawings = {}                # unguessable id -> SVG image, for this game only
        self.used = {}                    # game id -> content already used this session

        self.last_tick = clock()
        self.last_conn = frozenset()
        self.tv_seen = clock()
        self.tv_polls = 0
        self.board = store.leaderboard()
        self.resume = None
        self._load_resume()

    # ------------------------------------------------------------------ helpers
    def bump(self):
        self.version += 1
        self.lock.notify_all()

    def player_name(self, pid):
        p = self.players.get(pid)
        return p.name if p else "Someone"

    def player_color(self, pid):
        p = self.players.get(pid)
        return p.color if p else "#b8b2c8"

    def is_connected(self, pid):
        p = self.players.get(pid)
        return bool(p and p.connected(self.clock()))

    def connected_ids(self):
        now = self.clock()
        return [p.id for p in self.players.values() if p.connected(now)]

    def vip_id(self):
        """The first connected player: their phone can press Start."""
        ids = self.connected_ids()
        return ids[0] if ids else None

    def is_vip(self, pid):
        return pid == self.vip_id()

    def take_unused(self, game_id, key, items, count):
        """Pick count items at random, avoiding ones already used this session."""
        used = self.used.setdefault((game_id, key), set())
        fresh = [i for i in range(len(items)) if i not in used]
        if len(fresh) < count:
            used.clear()
            fresh = list(range(len(items)))
        picked = self.rng.sample(fresh, count)
        used.update(picked)
        return [items[i] for i in picked]

    def add_drawing(self, strokes):
        """Keep a drawing for this game. Returns the address the screens load it from."""
        key = secrets.token_urlsafe(12)
        self.drawings[key] = drawing.svg(strokes)
        return f"/drawing/{key}.svg"

    def give_time(self, seconds):
        """Make sure at least this much time is left on the clock."""
        if self.remaining is not None and self.remaining < seconds * self.speed:
            self.remaining = seconds * self.speed

    def set_hosts(self, addresses, port):
        """Called at start and every few seconds, in case the PC's address changes."""
        with self.lock:
            hosts = [f"{a}:{port}" for a in addresses] or [f"127.0.0.1:{port}"]
            if hosts[0] != self.join:
                if self.join:
                    self.notice = "The PC's address changed. Scan the new code to get back in."
                self.join = hosts[0]
                self.alts = hosts[1:3]
                self.bump()

    # ------------------------------------------------------------------ joining
    def join_player(self, name, color=None, reclaim=False):
        name = clean_text(name, NAME_MAX)
        if not name:
            return {"error": "Type a name first."}
        with self.lock:
            now = self.clock()
            for p in self.players.values():
                if p.name.casefold() != name.casefold():
                    continue
                if p.connected(now):
                    return {"error": "That name is taken. Pick another."}
                if not reclaim:
                    return {"need": "reclaim", "name": p.name}
                self.by_token.pop(p.token, None)
                p.token = secrets.token_urlsafe(16)
                p.last_seen = now
                p.polls = 0
                self.by_token[p.token] = p
                self.bump()
                return {"token": p.token, "name": p.name, "color": p.color}
            if len(self.players) >= MAX_PLAYERS:
                return {"error": f"The room is full ({MAX_PLAYERS} players)."}
            if color not in PALETTE:
                taken = {p.color for p in self.players.values()}
                free = [c for c in PALETTE if c not in taken]
                color = free[0] if free else PALETTE[len(self.players) % len(PALETTE)]
            p = Player(self.next_id, name, color, secrets.token_urlsafe(16), now)
            self.next_id += 1
            self.players[p.id] = p
            self.by_token[p.token] = p
            if self.game:
                self.game.add_audience(p.id)      # joins the next game as a player
            self.bump()
            return {"token": p.token, "name": p.name, "color": p.color}

    def kick(self, pid):
        p = self.players.pop(pid, None)
        if p:
            self.by_token.pop(p.token, None)
            self.bump()

    # ------------------------------------------------------------------ requests
    def poll(self, token, version, tv=False, hold=POLL_HOLD):
        """Answer "what should I show?". Waits up to hold seconds if nothing changed."""
        with self.lock:
            player = None
            if tv:
                self.tv_polls += 1
                self.tv_seen = self.clock()
            else:
                player = self.by_token.get(token)
                if not player:
                    return None
                player.polls += 1
                player.last_seen = self.clock()
            try:
                if self.version == version and hold > 0:
                    self.lock.wait_for(lambda: self.version != version or self.closing, timeout=hold)
            finally:
                if tv:
                    self.tv_polls -= 1
                    self.tv_seen = self.clock()
                else:
                    player.polls = max(0, player.polls - 1)
                    player.last_seen = self.clock()
            if tv:
                return self.tv_state()
            if self.by_token.get(token) is not player:
                return None                     # the seat was taken back on another phone
            return self.phone_state(player)

    def action(self, token, action_id, data):
        with self.lock:
            player = self.by_token.get(token)
            if not player:
                return None
            player.last_seen = self.clock()
            if action_id in player.seen:
                return {"ok": True, "repeat": True}
            player.seen.append(action_id)
            if not isinstance(data, dict):
                return {"ok": True}
            kind, value = data.get("kind"), data.get("value")
            if self.screen == "game" and "sid" in data and data["sid"] != self.slide_id:
                return {"ok": True, "late": True}       # a tap meant for a slide that is already over
            try:
                if self.screen == "lobby":
                    if kind == "pick" and value == "start" and self.is_vip(player.id):
                        self.start_game(self.selected)
                elif self.screen == "game" and self.slide:
                    if self.slide.final:
                        if kind == "pick" and value in ("again", "menu") and self.is_vip(player.id):
                            self.finish(value)
                    elif self.slide.on_action:
                        self.slide.on_action(player, data)
            except Exception:
                log.exception("action failed")
            self.bump()
            return {"ok": True}

    def host(self, cmd, args=None):
        """Commands from the PC itself."""
        args = args or {}
        with self.lock:
            if cmd == "select" and args.get("game") in GAMES:
                self.selected = args["game"]
            elif cmd == "lobby" and self.screen == "cabinet" and GAMES[self.selected].ready:
                self.screen = "lobby"
            elif cmd == "back" and self.screen == "lobby":
                self.screen = "cabinet"
            elif cmd == "start" and self.screen == "lobby":
                error = self.start_game(self.selected)
                if error:
                    return {"error": error}
            elif cmd == "resume" and self.screen != "game" and self.resume:
                snap = self.resume
                error = self.start_game(snap["game"], progress=snap.get("progress"),
                                        playing=snap.get("playing"), audience=snap.get("audience"))
                if error:
                    return {"error": error}
            elif cmd == "skip" and self.screen == "game" and self.slide and not self.slide.final:
                self._advance()
            elif cmd == "pause" and self.screen == "game":
                self.paused = not self.paused
            elif cmd == "end" and self.screen == "game":
                self._leave_game("cabinet")
            elif cmd in ("again", "menu") and self.screen == "game" and self.slide and self.slide.final:
                self.finish(cmd)
            elif cmd == "kick":
                self.kick(args.get("id"))
            elif cmd == "reset_leaderboard":
                self.store.reset_leaderboard()
                self.board = self.store.leaderboard()
            elif cmd in ("wifi", "wifi_off"):
                reply = self.wifi.set(args.get("name"), args.get("password")) if cmd == "wifi" else self.wifi.forget()
                self.bump()
                return reply
            elif cmd == "dismiss":
                self.notice = ""
            elif cmd == "quit":
                self.closing = True
            self.bump()
            return {"ok": True}

    # ------------------------------------------------------------------ game control
    def start_game(self, game_id, progress=None, playing=None, audience=None):
        cls = GAMES.get(game_id)
        if not cls or not cls.ready:
            return "That game is not ready yet."
        connected = self.connected_ids()
        if playing is not None:                 # resuming: same seats as before
            players = [pid for pid in playing if pid in self.players]
            watchers = [pid for pid in self.players if pid not in players]
        else:
            away = [pid for pid in self.players if pid not in connected]
            order = connected + away
            players, watchers = order[:cls.max_players], order[cls.max_players:]
            if len(connected) < cls.min_players:
                return f"{cls.name} needs at least {cls.min_players} players."
        if len(players) < cls.min_players:
            return f"{cls.name} needs at least {cls.min_players} players."
        self.drawings = {}
        try:
            self.game = cls(self, players, watchers, self.rng, progress)
            self.flow = self.game.flow()
        except Exception:
            log.exception("could not start %s", game_id)
            self.game = self.flow = None
            return "That game could not start."
        self.selected = game_id
        self.run = secrets.token_hex(4)
        self.screen = "game"
        self.paused = self.waiting = False
        self.resume = None
        self.notice = ""
        self._advance()
        return None

    def finish(self, what):
        """From the winner slide: play the same game again, or go back to the cabinet."""
        game_id = self.game.id if self.game else self.selected
        self._leave_game("lobby")
        if what == "again":
            if self.start_game(game_id):
                self.screen = "lobby"
        else:
            self.screen = "cabinet"
        self.bump()

    def _leave_game(self, screen):
        self.game = self.flow = self.slide = None
        self.remaining = self.total = self.end_in = None
        self.paused = self.waiting = False
        self.screen = screen
        self.store.clear_resume()
        self.resume = None
        self.bump()

    def _advance(self):
        self.end_in = None
        try:
            slide = next(self.flow)
        except StopIteration:
            self._leave_game("cabinet")
            return
        except Exception:
            log.exception("game crashed")
            self._leave_game("cabinet")
            self.notice = "That game hit a problem and had to stop. Sorry!"
            return
        self.slide = slide
        self.slide_id += 1
        self.total = slide.seconds * self.speed if slide.seconds else None
        self.remaining = self.total
        self.bump()

    def record_game(self, winner_names):
        self.store.record_game(winner_names)
        self.store.clear_resume()
        self.board = self.store.leaderboard()

    # ------------------------------------------------------------------ resume after a crash
    def save_checkpoint(self, game):
        progress = dict(game.progress)
        progress["scores"] = {str(pid): score for pid, score in game.scores.items()}
        self.store.save_resume({
            "game": game.id, "progress": progress, "playing": game.players, "audience": game.audience,
            "next_id": self.next_id,
            "players": [{"id": p.id, "name": p.name, "color": p.color, "token": p.token}
                        for p in self.players.values()],
        })

    def _load_resume(self):
        snap = self.store.load_resume()
        if not snap or snap.get("game") not in GAMES:
            return
        now = self.clock()
        for row in snap.get("players", []):
            p = Player(int(row["id"]), row["name"], row["color"], row["token"], now)
            self.players[p.id] = p
            self.by_token[p.token] = p
        self.next_id = max([int(snap.get("next_id", 1))] + [pid + 1 for pid in self.players])
        self.resume = snap

    # ------------------------------------------------------------------ the clock
    def tick(self):
        """Runs a few times a second: timers, away players, moving to the next slide."""
        with self.lock:
            now = self.clock()
            dt = min(max(now - self.last_tick, 0.0), 1.0)
            self.last_tick = now
            conn = frozenset(self.connected_ids())
            if conn != self.last_conn:
                self.last_conn = conn
                self.bump()

            if self.screen != "game" or not self.slide:
                gone = [p.id for p in self.players.values()
                        if p.id not in conn and now - p.last_seen > FORGET_AFTER]
                for pid in gone:
                    self.kick(pid)
                return

            slide, game = self.slide, self.game
            if slide.final:
                return
            waiting = sum(1 for pid in game.players if pid in conn) < self._quorum()
            if waiting != self.waiting:
                self.waiting = waiting
                self.bump()
            if self.paused or self.waiting:
                return

            slide.age += dt
            if slide.need:
                # Someone whose phone only just dropped still counts, so they get a chance to come back.
                # So does a phone that fell asleep while its owner watched the TV, for a few seconds.
                patience = ASLEEP_FOR if slide.age < WAKE_SECONDS * self.speed else RECENT_DROP
                here = [pid for pid in slide.need if pid in conn or (
                    pid in self.players and now - self.players[pid].last_seen < patience)]
                if here and all(pid in slide.done for pid in here):
                    if self.end_in is None:
                        self.end_in = END_PAUSE * self.speed
                else:
                    self.end_in = None
            if self.end_in is not None:
                self.end_in -= dt
                if self.end_in <= 0:
                    self._advance()
                    return
            if self.remaining is not None:
                self.remaining -= dt
                if self.remaining <= 0:
                    dropped = any(pid not in slide.done and pid not in conn and pid in self.players
                                  and now - self.players[pid].last_seen < RECENT_DROP for pid in slide.need)
                    if dropped and not slide.graced:
                        slide.graced = True
                        self.remaining = GRACE_SECONDS * self.speed
                        self.bump()
                    else:
                        self._advance()

    def _quorum(self):
        """How many phones must be connected for the clock to run."""
        slide, game = self.slide, self.game
        if slide.quorum is not None:
            return slide.quorum
        if not slide.need:
            return 0                    # only watching the TV: phones are allowed to fall asleep
        return game.min_players if game.min_present is None else game.min_present

    def idle_for(self):
        """Seconds since the TV page or any phone was last heard from."""
        with self.lock:
            now = self.clock()
            if self.tv_polls > 0 or self.connected_ids():
                return 0.0
            return now - self.tv_seen

    # ------------------------------------------------------------------ what the screens show
    def _people(self):
        now = self.clock()
        vip = self.vip_id()
        return [{"id": p.id, "name": p.name, "color": p.color, "on": p.connected(now), "vip": p.id == vip}
                for p in self.players.values()]

    def tv_state(self):
        state = {
            "v": self.version, "screen": self.screen, "join": self.join, "alts": self.alts,
            "players": self._people(), "notice": self.notice, "closing": self.closing, "packaged": self.packaged,
            "paused": self.paused, "waiting": self.waiting,
            "games": [GAMES[g].tile() for g in GAME_ORDER], "selected": self.selected,
            "leaders": self.board["leaders"], "games_played": self.board["games_played"],
            "wifi": self.wifi.version,             # only says that there is a code, never what is in it
            "resume": GAMES[self.resume["game"]].name if self.resume and self.screen != "game" else None,
        }
        if self.screen == "lobby":
            cls = GAMES[self.selected]
            state["lobby"] = {"game": cls.tile(), "can_start": len(self.connected_ids()) >= cls.min_players}
        if self.screen == "game" and self.slide:
            try:
                view = self.slide.tv_view()
            except Exception:
                log.exception("tv view failed")
                view = {"title": "ONE MOMENT"}
            view.update({"id": self.slide_id, "remaining": self.remaining, "total": self.total,
                         "final": self.slide.final, "game": self.game.name})
            state["slide"] = view
        return state

    def phone_state(self, player):
        state = {"v": self.version, "screen": None, "sid": 0, "run": self.run, "remaining": None,
                 "paused": self.paused, "waiting": self.waiting, "closing": self.closing,
                 "me": {"name": player.name, "color": player.color}}
        if self.screen == "game" and self.slide:
            try:
                screen = self.slide.phone(player) if self.slide.phone else wait()
            except Exception:
                log.exception("phone view failed")
                screen = wait()
            state.update({"screen": screen, "sid": self.slide_id, "remaining": self.remaining})
        elif self.screen == "lobby":
            cls = GAMES[self.selected]
            enough = len(self.connected_ids()) >= cls.min_players
            if self.is_vip(player.id) and enough:
                state["screen"] = choice([("start", "START GAME")], title="Everyone in?",
                                         text="Your phone is in charge, so you can start the game.", label=cls.name.upper())
            elif enough:
                state["screen"] = wait("You're in!", "Waiting for the game to start.", cls.name.upper())
            else:
                state["screen"] = wait("You're in!", f"Waiting for more players. {cls.name} needs {cls.min_players}.",
                                       cls.name.upper())
        else:
            state["screen"] = wait("You're in!", "Someone is picking a game on the TV.", "COUCH ARCADE")
        return state

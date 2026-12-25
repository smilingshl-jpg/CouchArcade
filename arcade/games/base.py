"""Shared pieces every game is built from.

A game is a slideshow. Its flow() method yields one Slide at a time. The room shows
the slide on the TV and the matching screen on every phone, and asks for the next
slide when the timer runs out or everyone who has to act is done.
"""

import json

from ..drawing import COLORS, WIDTHS, clean_drawing
from ..store import resource_dir

AMBER, TEAL, PINK, MUTED = "#ffbd4a", "#5ad1c4", "#f28ab2", "#b8b2c8"
PLACES = ["1st", "2nd", "3rd", "4th", "5th", "6th", "7th", "8th", "9th", "10th",
          "11th", "12th", "13th", "14th", "15th", "16th"]


class Slide:
    def __init__(self, tv, seconds=None, phone=None, on_action=None, need=(), final=False, quorum=None):
        self.tv = tv                # dict, or a function returning one (for live updates)
        self.seconds = seconds      # None = no timer
        self.phone = phone          # function(player) -> phone screen dict
        self.on_action = on_action  # function(player, data)
        self.need = set(need)       # player ids who must act before the slide can end early
        self.done = set()           # player ids who have acted
        self.final = final          # the winner slide: waits for Play again / Back to games
        self.graced = False         # the timer was already extended once for a dropped player
        self.quorum = quorum        # connected phones needed to keep going (None = the game's minimum)
        self.age = 0.0              # seconds this slide has been running

    def tv_view(self):
        return dict(self.tv() if callable(self.tv) else self.tv)


# ---- phone screens ----
def wait(title="Look at the TV", text="", label=""):
    return {"type": "wait", "title": title, "text": text, "label": label}


def info(title, text="", label=""):
    return {"type": "info", "title": title, "text": text, "label": label}


def text_box(key, prompt, title="", label="", placeholder="", max_len=80, button="SEND", note="",
             problem="", meter=None, auto=False):
    """problem: why the last answer was not taken. meter: a scale to draw above the box.

    auto: the phone sends what is typed by itself just before time runs out."""
    return {"type": "text", "key": key, "title": title, "text": prompt, "label": label,
            "placeholder": placeholder, "max": max_len, "button": button, "note": note,
            "problem": problem, "meter": meter, "auto": auto}


def choice(options, title="", text="", label="", picked=None, note="", done="Vote locked in.",
           key=None, big="", cols=1, extra=()):
    """options: list of (id, label) or (id, label, player colour). big: one word shown huge. extra: quieter buttons underneath.

    key: for screens where every tap counts (Charades). The phone sends it back, so a double
    tap that arrives late can be told apart from a tap on the next word.
    """
    return {"type": "choice", "title": title, "text": text, "label": label, "note": note, "done": done,
            "picked": picked, "key": key, "big": big, "cols": cols,
            "options": [{"id": str(o[0]), "label": o[1], "color": o[2] if len(o) > 2 else ""} for o in options],
            "extra": [{"id": str(i), "label": lab} for i, lab in extra]}


def peek(word, hint="", label="YOUR ROLE", color=TEAL):
    """A secret card. It stays face down until its owner taps it."""
    return {"word": word, "hint": hint, "label": label, "color": color}


def with_peek(screen, card):
    return dict(screen, peek=card)


def slider(key, title, text="", label="", left="0%", right="100%", button="LOCK IN", unit="", live=False, note=""):
    """A dial from 0 to 100. live: the phone also reports while the finger is still moving."""
    return {"type": "slider", "key": key, "title": title, "text": text, "label": label, "left": left,
            "right": right, "button": button, "unit": unit, "live": live, "note": note}


def draw_pad(key, prompt, title="Draw this", label="", button="SEND DRAWING", note=""):
    """A pad to draw on. The phone sends the drawing by itself just before time runs out."""
    return {"type": "draw", "key": key, "title": title, "text": prompt, "label": label, "button": button, "note": note,
            "colors": COLORS, "widths": WIDTHS}


def drawing_value(data, key):
    """The drawing in an action from draw_pad(key), or None if it is something else."""
    return clean_drawing(data.get("value")) if data.get("kind") == "draw" and data.get("key") == key else None


def text_value(data, key, max_len):
    """The typed text in an action from text_box(key), or ""."""
    return clean_text(data.get("value"), max_len) if data.get("kind") == "text" and data.get("key") == key else ""


def picked(data, options):
    """Which of these ids was tapped, or None. For choice screens without a key."""
    if data.get("kind") != "pick":
        return None
    return next((option for option in options if str(option) == data.get("value")), None)


def slider_value(data, key, kind="slide"):
    """The 0-100 number in an action from slider(key), or None if it is something else."""
    value = data.get("value")
    if data.get("kind") != kind or data.get("key") != key or isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not 0 <= value <= 100:                       # also false for NaN
        return None
    return int(round(value))


def plural(count, word):
    return f"{count} {word}" + ("" if count == 1 else "s")


def clean_text(value, max_len):
    """Player-typed text: one line, no control characters, trimmed to max_len."""
    if not isinstance(value, str):
        return ""
    value = "".join(ch if ch.isprintable() else (" " if ch.isspace() else "") for ch in value)
    return " ".join(value.split())[:max_len].strip()


def load_content(game_id):
    path = resource_dir() / "content" / f"{game_id}.json"
    return json.loads(path.read_text(encoding="utf-8"))


class Game:
    id = ""
    name = ""
    mono = ""            # two letters on the cabinet tile
    badge = AMBER        # tile colour
    meta = ""            # "3-8 + audience"
    pitch = ""
    how = ()             # three short "how to play" steps
    min_players = 3
    max_players = 8
    min_present = None   # connected phones needed while playing (None = min_players)
    rest = "vote"        # what people past max_players do
    minutes = 15
    wave = 1
    ready = True

    def __init__(self, room, player_ids, audience_ids, rng, progress=None):
        self.room = room
        self.players = list(player_ids)
        self.audience = list(audience_ids)
        self.rng = rng
        self.progress = dict(progress or {})
        saved = self.progress.get("scores") or {}
        self.scores = {pid: int(saved.get(str(pid), 0)) for pid in self.players}
        self.content = load_content(self.id) if self.ready else {}

    @classmethod
    def tile(cls):
        return {"id": cls.id, "name": cls.name, "mono": cls.mono, "badge": cls.badge, "meta": cls.meta,
                "pitch": cls.pitch, "wave": cls.wave, "ready": cls.ready,
                "min": cls.min_players, "max": cls.max_players, "rest": cls.rest}

    def flow(self):
        raise NotImplementedError

    # ---- people ----
    def pname(self, pid):
        return self.room.player_name(pid)

    def names(self, pids):
        """"Maya", "Maya and Alex", "Maya, Alex and Leo"."""
        names = [self.pname(pid) for pid in pids]
        return " and ".join([", ".join(names[:-1]), names[-1]]) if len(names) > 1 else "".join(names)

    def pcolor(self, pid):
        return self.room.player_color(pid)

    def everyone(self):
        return self.players + self.audience

    def add_audience(self, pid):
        if pid not in self.players and pid not in self.audience:
            self.audience.append(pid)

    # ---- scores ----
    def award(self, pid, points):
        if pid in self.scores:
            self.scores[pid] += int(points)

    def ranking(self):
        order = {pid: i for i, pid in enumerate(self.players)}
        return sorted(self.players, key=lambda pid: (-self.scores[pid], order[pid]))

    def place_of(self, pid):
        """1-based place; players on the same score share a place."""
        return 1 + sum(1 for other in self.players if self.scores[other] > self.scores[pid])

    def amount(self, score):
        return f"{score:,} pts"

    def score_cards(self):
        cards = []
        for pid in self.ranking():
            place = self.place_of(pid)
            card = {"label": PLACES[place - 1], "text": self.pname(pid), "sub": self.amount(self.scores[pid]),
                    "color": self.pcolor(pid)}
            if place == 1 and self.scores[pid] > 0:
                card["ring"] = AMBER
            cards.append(card)
        return cards

    def status_cards(self, pids, done, doing="Writing..."):
        cards = []
        for pid in pids:
            if pid in done:
                state = "Done"
            elif self.room.is_connected(pid):
                state = doing
            else:
                state = "Away"
            cards.append({"label": self.pname(pid), "text": state, "color": self.pcolor(pid),
                          "dim": state == "Away"})
        return cards

    def cols(self, count=None):
        """Columns for face cards: one per player, or `count` of them."""
        count = count or len(self.players)
        return count if count <= 3 else 4 if count in (4, 7, 8) else 3 if count <= 6 else 5 if count <= 10 else 6

    def grid(self, count):
        """How many columns suit this many cards."""
        if count <= 6:
            return max(count, 1)
        return 4 if count <= 8 else 6

    def your_score(self, player):
        if player.id not in self.scores:
            return info("Scores", "You are in the audience. Your votes still count.")
        return info(self.amount(self.scores[player.id]), f"You are {PLACES[self.place_of(player.id) - 1]}.", "SCORES")

    # ---- games where players take turns ----
    def turns(self, rounds=1, most=None):
        """Yield (number, total, pid) for each turn, saving a resume point before every one."""
        order = self.progress.get("order")
        if not order:
            order = []
            for _ in range(rounds):
                lap = list(self.players)
                self.rng.shuffle(lap)
                if order and len(lap) > 1 and lap[0] == order[-1]:    # nobody goes twice in a row
                    lap.append(lap.pop(0))
                order += lap
            order = order[:most]
        for i in range(int(self.progress.get("turn", 0)), len(order)):
            self.checkpoint(turn=i, order=order)
            yield i + 1, len(order), order[i]

    def turn_passes(self, tag, pid):
        name = self.pname(pid)
        return Slide({"tag": tag, "title": "TURN PASSES", "body": f"{name} is away, so the next player goes."},
                     seconds=4, phone=lambda p: wait("Turn passes", f"{name} is away.", tag))

    # ---- slides every game uses ----
    def checkpoint(self, **progress):
        self.progress = dict(progress)
        self.room.save_checkpoint(self)

    def how_to_play(self):
        cards = [{"label": str(i + 1), "text": step, "color": AMBER} for i, step in enumerate(self.how)]
        return Slide(
            {"tag": f"{self.name.upper()} · ABOUT {self.minutes} MIN", "title": "HOW TO PLAY", "cards": cards, "cols": 3,
             "footer": "Space on the PC skips this."},
            seconds=10,
            phone=lambda p: wait("Get ready", "The rules are on the TV.", self.name.upper()))

    def scores_slide(self, tag, footer="", seconds=8):
        return Slide(
            {"tag": tag, "title": "SCORES", "cards": self.score_cards(), "cols": self.grid(len(self.players)), "footer": footer},
            seconds=seconds, phone=self.your_score)

    def what_next(self, title, text=""):
        """The winner screen on the phone that is in charge."""
        return choice([("again", "PLAY AGAIN"), ("menu", "BACK TO GAMES")], title=title.title(), label="GAME OVER",
                      text=f"{text} Your phone is in charge, so you choose what happens next.".strip())

    def team_finale(self, title, body, winners, cards, cols, text, color=AMBER, mood="", footer=""):
        """For games where a side wins, not a score. text(pid) is the line on each player's phone."""
        self.room.record_game([self.pname(pid) for pid in winners if pid in self.room.players])

        def phone(player):
            line = ""
            if player.id in self.players:
                line = ("You won! " if player.id in winners else "You lost. ") + text(player.id)
            if self.room.is_vip(player.id):
                return self.what_next(title, line)
            return info(title.title(), line or "Thanks for watching.", "GAME OVER")

        return Slide({"tag": "GAME OVER", "title": title, "color": color, "mood": mood, "body": body, "cards": cards,
                      "cols": cols, "footer": footer or "The winning side gets +1 win each on the Most Wins board."},
                     phone=phone, final=True)

    def finale(self):
        """Record the win, then show the winner until the PC or first phone chooses what next."""
        top = max(self.scores.values(), default=0)
        winners = [pid for pid in self.players if self.scores[pid] == top] if top > 0 else []
        names = [self.pname(pid) for pid in winners]
        self.room.record_game(names)
        if not names:
            title, body = "NO WINNER", "Nobody scored this time"
        elif len(names) == 1:
            title, body = f"{names[0].upper()} WINS", f"+1 win for {names[0]} on the Most Wins board"
        else:
            title = " AND ".join(n.upper() for n in names) + " TIE" if len(names) == 2 else f"{len(names)}-WAY TIE"
            body = "+1 win each on the Most Wins board"

        def phone(player):
            if self.room.is_vip(player.id):
                return self.what_next(title)
            if player.id in self.scores:
                return info(title.title(), f"You finished {PLACES[self.place_of(player.id) - 1]} with "
                                           f"{self.amount(self.scores[player.id])}.", "GAME OVER")
            return info(title.title(), "Thanks for voting.", "GAME OVER")

        yield Slide(
            {"tag": "GAME OVER", "title": title, "body": body, "bodyLabel": "LEADERBOARD", "cards": self.score_cards(),
             "cols": self.grid(len(self.players)), "footer": "Play again or go back to the games."},
            phone=phone, final=True)

"""Shared pieces every game is built from.

A game is a slideshow. Its flow() method yields one Slide at a time. The room shows
the slide on the TV and the matching screen on every phone, and asks for the next
slide when the timer runs out or everyone who has to act is done.
"""

import json

from ..store import resource_dir

AMBER, TEAL, PINK, MUTED = "#ffbd4a", "#5ad1c4", "#f28ab2", "#b8b2c8"
PLACES = ["1st", "2nd", "3rd", "4th", "5th", "6th", "7th", "8th", "9th", "10th",
          "11th", "12th", "13th", "14th", "15th", "16th"]


class Slide:
    def __init__(self, tv, seconds=None, phone=None, on_action=None, need=(), final=False):
        self.tv = tv                # dict, or a function returning one (for live updates)
        self.seconds = seconds      # None = no timer
        self.phone = phone          # function(player) -> phone screen dict
        self.on_action = on_action  # function(player, data)
        self.need = set(need)       # player ids who must act before the slide can end early
        self.done = set()           # player ids who have acted
        self.final = final          # the winner slide: waits for Play again / Back to games
        self.graced = False         # the timer was already extended once for a dropped player

    def tv_view(self):
        return dict(self.tv() if callable(self.tv) else self.tv)


# ---- phone screens ----
def wait(title="Look at the TV", text="", label=""):
    return {"type": "wait", "title": title, "text": text, "label": label}


def info(title, text="", label=""):
    return {"type": "info", "title": title, "text": text, "label": label}


def text_box(key, prompt, title="", label="", placeholder="", max_len=80, button="SEND", note=""):
    return {"type": "text", "key": key, "title": title, "text": prompt, "label": label,
            "placeholder": placeholder, "max": max_len, "button": button, "note": note}


def choice(options, title="", text="", label="", picked=None, note=""):
    """options: list of (id, label)."""
    return {"type": "choice", "title": title, "text": text, "label": label, "note": note,
            "picked": picked, "options": [{"id": str(i), "label": lab} for i, lab in options]}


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
                "min": cls.min_players, "max": cls.max_players}

    def flow(self):
        raise NotImplementedError

    # ---- people ----
    def pname(self, pid):
        return self.room.player_name(pid)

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

    def score_cards(self):
        cards = []
        for pid in self.ranking():
            place = self.place_of(pid)
            card = {"label": PLACES[place - 1], "text": self.pname(pid), "sub": f"{self.scores[pid]:,} pts",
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

    def grid(self, count):
        """How many columns suit this many cards."""
        if count <= 6:
            return max(count, 1)
        return 4 if count <= 8 else 6

    def your_score(self, player):
        if player.id not in self.scores:
            return info("Scores", "You are in the audience. Your votes still count.")
        return info(f"{self.scores[player.id]:,} points", f"You are {PLACES[self.place_of(player.id) - 1]}.", "SCORES")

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
            title = " AND ".join(n.upper() for n in names) + " TIE"
            body = "+1 win each on the Most Wins board"

        def phone(player):
            if self.room.is_vip(player.id):
                return choice([("again", "PLAY AGAIN"), ("menu", "BACK TO GAMES")], title=title.title(),
                              text="Your phone is in charge, so you choose what happens next.", label="GAME OVER")
            if player.id in self.scores:
                return info(title.title(), f"You finished {PLACES[self.place_of(player.id) - 1]} with "
                                           f"{self.scores[player.id]:,} points.", "GAME OVER")
            return info(title.title(), "Thanks for voting.", "GAME OVER")

        yield Slide(
            {"tag": "GAME OVER", "title": title, "body": body, "bodyLabel": "LEADERBOARD", "cards": self.score_cards(),
             "cols": self.grid(len(self.players)), "footer": "Play again or go back to the games."},
            phone=phone, final=True)

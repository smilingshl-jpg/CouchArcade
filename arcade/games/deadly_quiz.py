"""Deadly Quiz: trivia in a haunted museum. Get it wrong and you play for your life in the cellar."""

from .base import AMBER, TEAL, Game, Slide, choice, info, picked, plural, wait

QUESTIONS = 6
RIGHT_POINTS = 50
ALIVE_POINTS = 200              # head start for whoever is not a ghost
STEP_POINTS = 100
DOOR = 1400                     # points needed to reach the way out
MAX_ROUNDS = 7
SYMBOLS = ["★", "●", "▲", "■", "♥", "♦"]
LOCK_LENGTH = 5
SUMS_NEEDED = 5
RED = "#ff7a8a"
CELLAR = ["cups", "lock", "sums", "bats"]


def cup_count(poisoners):
    """Always at least two clean cups, even if everybody poisons a different one."""
    return max(4, poisoners + 2)


def make_sum(rng):
    """(question, right answer, four options)."""
    a, b = rng.randint(3, 19), rng.randint(3, 19)
    if rng.random() < 0.5:
        a, b = max(a, b) + 1, min(a, b)
        text, right = f"{a} − {b}", a - b
    else:
        text, right = f"{a} + {b}", a + b
    near = [n for n in range(max(0, right - 6), right + 7) if n != right]
    options = [right] + rng.sample(near, 3)
    rng.shuffle(options)
    return text, right, options


class DeadlyQuiz(Game):
    id = "deadly_quiz"
    name = "Deadly Quiz"
    mono = "DQ"
    badge = RED
    meta = "3–8 players"
    pitch = "You are locked in a haunted museum. Wrong answers send you to the cellar to play for your life."
    how = ("Answer each question on your phone. Right answers keep you safe.",
           "Get it wrong and you play a short game in the cellar. Lose it and you become a ghost.",
           "Then everyone races for the way out. Ghosts start further back, but they can still win.")
    min_players = 3
    max_players = 8
    min_present = 2
    rest = "watch"
    minutes = 12
    wave = 2

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self.question = int(self.progress.get("question", 1))
        self.round = int(self.progress.get("round", 0))         # rounds of the race already played
        self.ghosts = list(self.progress.get("ghosts", []))
        self.cellar = list(self.progress.get("cellar", []))     # the cellar games still to come

    def save(self):
        self.checkpoint(question=self.question, round=self.round, ghosts=list(self.ghosts), cellar=list(self.cellar))

    def here(self):
        return [pid for pid in self.players if pid in self.room.players]

    def faces(self, pids, note, ring=None):
        return [{"face": self.pcolor(pid), "text": self.pname(pid), "sub": note(pid), "ring": (ring or {}).get(pid, "")}
                for pid in pids]

    def flow(self):
        if self.question == 1 and not self.progress:
            yield self.how_to_play()
        while self.question <= QUESTIONS:
            self.save()
            yield from self.play_question()
            self.question += 1
        self.save()
        yield from self.way_out()
        yield from self.finale()

    # ---- a question ----
    def play_question(self):
        tag = f"ROOM {self.question} OF {QUESTIONS}"
        row = self.room.take_unused(self.id, "questions", self.content["questions"], 1)[0]
        options = [row["answer"]] + list(row["wrong"])
        self.rng.shuffle(options)
        picks = {}

        def phone(player):
            if player.id not in self.players:
                return wait("Look at the TV", "You are watching this one. You play in the next game.", tag)
            return choice([(i, text) for i, text in enumerate(options)], title=row["ask"], label=tag,
                          picked=str(picks[player.id]) if player.id in picks else None, done="",
                          note="You can change your answer until everyone is done.")

        def action(player, data):
            pick = picked(data, range(len(options)))
            if player.id in self.players and pick is not None:
                picks[player.id] = pick
                slide.done.add(player.id)

        cards = [{"label": "ABCD"[i], "text": text, "color": AMBER} for i, text in enumerate(options)]
        slide = Slide(lambda: {"tag": tag, "title": "THE HOST ASKS...", "color": RED, "mood": "haunt", "body": row["ask"],
                               "cards": cards, "cols": 2, "ticks": True,
                               "footer": f"{len(picks)} of {len(self.here())} answered."},
                      seconds=25, phone=phone, on_action=action, need=self.players)
        yield slide

        right = options.index(row["answer"])
        players = self.here()
        winners = [pid for pid in players if picks.get(pid) == right]
        victims = [pid for pid in players if pid not in winners and pid not in self.ghosts]
        for pid in winners:
            self.award(pid, RIGHT_POINTS)
        shown = []
        for i, text in enumerate(options):
            who = [pid for pid in players if picks.get(pid) == i]
            shown.append({"label": "ABCD"[i], "text": text, "color": TEAL if i == right else AMBER, "dim": i != right,
                          "ring": TEAL if i == right else "", "sub": self.names(who) or "Nobody"})
        if victims:
            footer = f"{self.names(victims)} must go down to the cellar..."
        elif len(self.ghosts) >= len(players):
            footer = "Only ghosts are left. The museum is very quiet."
        else:
            footer = "Everyone alive got it right. The host is not amused."

        def result_phone(player):
            if player.id not in self.players:
                return wait("Look at the TV", "", tag)
            if player.id in winners:
                return info("Right!", f"+{RIGHT_POINTS} points.", tag)
            if player.id in self.ghosts:
                return info("Wrong", "You are already a ghost, so nothing worse can happen.", tag)
            return info("Uh oh", "Down to the cellar you go...", tag)

        yield Slide({"tag": tag, "title": f"IT WAS {row['answer'].upper()}", "color": TEAL, "mood": "haunt", "body": row["ask"],
                     "cards": shown, "cols": 2, "footer": footer}, seconds=8, phone=result_phone)
        if victims:
            yield from self.go_down(victims)

    # ---- the cellar ----
    def go_down(self, victims):
        if not self.cellar:
            self.cellar = list(CELLAR)
            self.rng.shuffle(self.cellar)
        game = self.cellar.pop()
        survivors, story = set(), {}            # story: what happened to each victim, for the TV
        yield from getattr(self, "cellar_" + game)([v for v in victims if v in self.room.players], survivors, story)
        lost = [pid for pid in victims if pid not in survivors]
        self.ghosts += lost
        tag = "THE CELLAR"

        def phone(player):
            if player.id in lost:
                return info("You're a ghost", "Keep answering. Ghosts can still win.", tag)
            if player.id in survivors:
                return info("You live!", "Back up the stairs, quickly.", tag)
            return wait("Look at the TV", "", tag)

        title = "EVERYBODY LIVES" if not lost else f"{self.pname(lost[0]).upper()} IS A GHOST" if len(lost) == 1 else f"{len(lost)} NEW GHOSTS"
        yield Slide({"tag": tag, "title": title, "color": RED if lost else TEAL, "mood": "haunt",
                     "cards": self.faces(victims, lambda pid: story.get(pid, "Did nothing"),
                                         ring={pid: RED if pid in lost else TEAL for pid in victims}),
                     "cols": self.cols(len(victims)),
                     "footer": "Ghosts keep answering, and they can still win." if lost else "The host sighs."},
                    seconds=8, phone=phone)

    def others_wait(self, player, victims, text="They are playing for their lives. Look at the TV."):
        return wait("You are safe", text, "THE CELLAR") if player.id in self.players else wait("Look at the TV", "", "THE CELLAR")

    def cellar_cups(self, victims, survivors, story):
        tag = "THE CELLAR: POISONED CUPS"
        pourers = [pid for pid in self.here() if pid not in victims]
        cups = list(range(1, cup_count(len(pourers)) + 1))
        poison, drinks = {}, {}

        def pour_phone(player):
            if player.id in pourers:
                return choice([(cup, f"Cup {cup}") for cup in cups], title="Pick a cup to poison", label="THE CELLAR", cols=2,
                              picked=str(poison[player.id]) if player.id in poison else None, done="", note="Keep it secret.")
            return self.others_wait(player, victims) if player.id not in victims else wait(
                "Something smells odd", "The others are pouring poison. Watch their faces.", "THE CELLAR")

        def pour_action(player, data):
            cup = picked(data, cups)
            if player.id in pourers and cup:
                poison[player.id] = cup
                pour.done.add(player.id)

        if pourers:
            pour = Slide(lambda: {"tag": tag, "title": "POUR THE POISON", "color": RED, "mood": "haunt",
                                  "body": f"{self.names(pourers)}: each of you secretly poisons one cup.",
                                  "cards": [{"text": f"Cup {cup}"} for cup in cups], "cols": min(len(cups), 5),
                                  "footer": f"{len(poison)} of {len(pourers)} have poured."},
                         seconds=18, phone=pour_phone, on_action=pour_action, need=pourers)
            yield pour
        bad = set(poison.values()) or set(self.rng.sample(cups, 2))         # nobody poured: the host does it

        def drink_phone(player):
            if player.id not in victims:
                return self.others_wait(player, victims)
            return choice([(cup, f"Cup {cup}") for cup in cups], title="Pick a cup to drink", label="THE CELLAR", cols=2,
                          picked=str(drinks[player.id]) if player.id in drinks else None, done="",
                          text="At least one is poisoned. At least two are clean.")

        def drink_action(player, data):
            cup = picked(data, cups)
            if player.id in victims and cup:
                drinks[player.id] = cup
                drink.done.add(player.id)

        drink = Slide(lambda: {"tag": tag, "title": "PICK A CUP", "color": RED, "mood": "haunt",
                               "body": f"{self.names(victims)}: drink one. Choose well.",
                               "cards": [{"text": f"Cup {cup}"} for cup in cups], "cols": min(len(cups), 5), "ticks": True,
                               "footer": "No drink at all counts as a lost game."},
                      seconds=20, phone=drink_phone, on_action=drink_action, need=victims)
        yield drink
        for pid, cup in drinks.items():
            story[pid] = f"Cup {cup}: " + ("poison!" if cup in bad else "clean")
            if cup not in bad:
                survivors.add(pid)

    def cellar_lock(self, victims, survivors, story):
        tag = "THE CELLAR: THE LOCK"
        code = [self.rng.choice(SYMBOLS) for _ in range(LOCK_LENGTH)]
        yield Slide({"tag": tag, "title": "REMEMBER THIS", "color": RED, "mood": "haunt",
                     "body": f"{self.names(victims)}: this row opens the door.",
                     "cards": [{"text": mark, "glyph": True} for mark in code], "cols": LOCK_LENGTH, "ticks": True},
                    seconds=6, phone=lambda p: wait("Look at the TV!", "Remember the row.", "THE CELLAR") if p.id in victims
                    else self.others_wait(p, victims))
        typed = {pid: 0 for pid in victims}

        def phone(player):
            pid = player.id
            if pid not in victims:
                return self.others_wait(player, victims)
            if pid in slide.done:
                return wait("It opens!" if pid in survivors else "Click. Wrong one.", "Look at the TV.", "THE CELLAR")
            return choice([(mark, mark) for mark in SYMBOLS], title=f"Symbol {typed[pid] + 1} of {LOCK_LENGTH}", label="THE CELLAR",
                          cols=2, key=str(typed[pid]), done="", big=" ".join(code[:typed[pid]] + ["_"] * (LOCK_LENGTH - typed[pid])))

        def action(player, data):
            pid = player.id
            if pid not in victims or pid in slide.done or data.get("key") != str(typed[pid]) or data.get("value") not in SYMBOLS:
                return
            if data["value"] != code[typed[pid]]:
                story[pid] = f"Wrong at symbol {typed[pid] + 1}"
                slide.done.add(pid)
                return
            typed[pid] += 1
            if typed[pid] == LOCK_LENGTH:
                story[pid] = "Opened the lock"
                survivors.add(pid)
                slide.done.add(pid)

        slide = Slide(lambda: {"tag": tag, "title": "OPEN THE LOCK", "color": RED, "mood": "haunt", "ticks": True,
                               "body": "Tap the symbols in order. One mistake and it is over.",
                               "cards": self.faces(victims, lambda pid: "Opened" if pid in survivors else "Failed" if pid in slide.done
                                                   else f"{typed[pid]} of {LOCK_LENGTH}"), "cols": self.cols(len(victims))},
                      seconds=20, phone=phone, on_action=action, need=victims)
        yield slide
        for pid in victims:
            if pid not in slide.done:
                story[pid] = "Too slow"

    def cellar_sums(self, victims, survivors, story):
        tag = "THE CELLAR: QUICK SUMS"
        now = {pid: make_sum(self.rng) for pid in victims}
        step = {pid: 0 for pid in victims}
        right = {pid: 0 for pid in victims}

        def phone(player):
            pid = player.id
            if pid not in victims:
                return self.others_wait(player, victims)
            if pid in slide.done:
                return wait("Phew!", "You made it. Look at the TV.", "THE CELLAR")
            text, _, options = now[pid]
            return choice([(n, str(n)) for n in options], title=f"{right[pid]} of {SUMS_NEEDED}", big=text, label="THE CELLAR",
                          cols=2, key=str(step[pid]), done="")

        def action(player, data):
            pid = player.id
            if pid not in victims or pid in slide.done or data.get("key") != str(step[pid]):
                return
            pick = picked(data, now[pid][2])
            if pick is None:
                return
            # A wrong answer takes one away, so tapping at random gets you nowhere.
            right[pid] = right[pid] + 1 if pick == now[pid][1] else max(0, right[pid] - 1)
            step[pid] += 1
            now[pid] = make_sum(self.rng)
            if right[pid] >= SUMS_NEEDED:
                survivors.add(pid)
                slide.done.add(pid)

        slide = Slide(lambda: {"tag": tag, "title": "QUICK SUMS", "color": RED, "mood": "haunt", "ticks": True,
                               "body": f"{self.names(victims)}: get to {SUMS_NEEDED} before time runs out. A wrong answer takes one away.",
                               "cards": self.faces(victims, lambda pid: f"{right[pid]} of {SUMS_NEEDED}"),
                               "cols": self.cols(len(victims))},
                      seconds=25, phone=phone, on_action=action, need=victims)
        yield slide
        for pid in victims:
            story[pid] = f"Got to {right[pid]} of {SUMS_NEEDED}"

    def cellar_bats(self, victims, survivors, story):
        tag = "THE CELLAR: BATS"
        count = self.rng.randint(9, 19)
        yield Slide({"tag": tag, "title": "COUNT THE BATS", "color": RED, "mood": "haunt", "swarm": count, "ticks": True,
                     "footer": f"{self.names(victims)}: how many are there?"},
                    seconds=7, phone=lambda p: wait("Look at the TV!", "Count the bats.", "THE CELLAR") if p.id in victims
                    else self.others_wait(p, victims, "Count along, but don't help them."))
        options = sorted([count] + self.rng.sample([count + d for d in (-3, -2, -1, 1, 2, 3)], 3))
        guess = {}

        def phone(player):
            if player.id not in victims:
                return self.others_wait(player, victims, "Don't help them.")
            return choice([(n, str(n)) for n in options], title="How many bats were there?", label="THE CELLAR", cols=2,
                          picked=str(guess[player.id]) if player.id in guess else None, done="")

        def action(player, data):
            number = picked(data, options)
            if player.id in victims and number is not None:
                guess[player.id] = number
                slide.done.add(player.id)

        slide = Slide(lambda: {"tag": tag, "title": "HOW MANY BATS?", "color": RED, "mood": "haunt", "ticks": True,
                               "body": "They are gone. How many were there?",
                               "cards": self.faces(victims, lambda pid: "Answered" if pid in guess else "Thinking..."),
                               "cols": self.cols(len(victims))},
                      seconds=15, phone=phone, on_action=action, need=victims)
        yield slide
        for pid, number in guess.items():
            story[pid] = f"Said {number}. There were {count}"
            if number == count:
                survivors.add(pid)

    # ---- the race for the door ----
    def track(self):
        """One card per player, with a bar that fills up on the way to the door."""
        return [dict(card, bar=min(100, round(self.scores[pid] * 100 / DOOR)))
                for card, pid in zip(self.faces(self.players, self.standing), self.players)]

    def standing(self, pid):
        return f"{'Ghost' if pid in self.ghosts else 'Alive'} · {self.amount(self.scores[pid])}"

    def way_out(self):
        tag = "THE WAY OUT"
        if self.round == 0:
            for pid in self.players:
                if pid not in self.ghosts:
                    self.award(pid, ALIVE_POINTS)
            self.round = 1
            self.save()
            yield Slide({"tag": tag, "title": "RUN FOR THE DOOR", "color": AMBER, "mood": "haunt",
                         "body": f"Does it belong? Every right answer is a step. The living start {ALIVE_POINTS} points ahead.",
                         "cards": self.track(), "cols": self.cols(),
                         "footer": "Furthest along when somebody reaches the door wins."},
                        seconds=12, phone=lambda p: wait("Run!", "You will see three things. Does each one belong? Tap yes or no.", tag))
        while self.round <= MAX_ROUNDS and max(self.scores.values()) < DOOR:
            yield from self.race_round(tag)
            self.round += 1
            self.save()

    def race_round(self, tag):
        group = self.room.take_unused(self.id, "groups", self.content["groups"], 1)[0]
        yes = self.rng.randint(1, 2)
        items = [(text, True) for text in self.rng.sample(group["yes"], yes)]
        items += [(text, False) for text in self.rng.sample(group["no"], 3 - yes)]
        self.rng.shuffle(items)
        answers = {pid: [] for pid in self.players}

        def phone(player):
            given = answers.get(player.id)
            if given is None:
                return wait("Look at the TV", "", tag)
            if len(given) == len(items):
                return wait("Done", "Look at the TV.", tag)
            return choice([("yes", "YES"), ("no", "NO")], title=group["ask"], big=items[len(given)][0], label=tag, cols=2,
                          key=str(len(given)), done="", note=f"{len(given) + 1} of {len(items)}")

        def action(player, data):
            given = answers.get(player.id)
            if given is None or len(given) == len(items) or data.get("key") != str(len(given)):
                return
            pick = picked(data, ["yes", "no"])
            if pick:
                given.append(pick == "yes")
                if len(given) == len(items):
                    slide.done.add(player.id)

        slide = Slide(lambda: {"tag": tag, "title": "DOES IT BELONG?", "color": AMBER, "mood": "haunt", "ticks": True,
                               "body": group["ask"],
                               "cards": self.faces(self.players, lambda pid: "Done" if pid in slide.done else "Running..."),
                               "cols": self.cols(), "footer": "Three things on your phone. Tap yes or no for each."},
                      seconds=18, phone=phone, on_action=action, need=self.players)
        yield slide
        gained = {pid: STEP_POINTS * sum(said == truth for said, (_, truth) in zip(answers[pid], items)) for pid in self.players}
        for pid, points in gained.items():
            self.award(pid, points)

        def result_phone(player):
            if player.id not in gained:
                return wait("Look at the TV", "", tag)
            return info(f"+{plural(gained[player.id] // STEP_POINTS, 'step')}", self.standing(player.id), tag)

        yield Slide({"tag": tag, "title": "THE DOOR IS CLOSE" if max(self.scores.values()) < DOOR else "SOMEONE IS OUT!",
                     "color": TEAL, "mood": "haunt", "bodyLabel": group["ask"].upper(),
                     "body": " · ".join(f"{text}: {'yes' if truth else 'no'}" for text, truth in items),
                     "cards": self.track(), "cols": self.cols()}, seconds=9, phone=result_phone)

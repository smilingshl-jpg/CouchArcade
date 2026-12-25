"""Same Wave: one player sees a hidden spot on a scale and gives a clue, everyone else tries to land on it."""

from .base import AMBER, PINK, TEAL, Game, Slide, clean_text, info, slider, slider_value, text_box, wait

BANDS = ((3, 400, PINK), (9, 300, AMBER), (15, 200, TEAL))     # within this far: points, colour
CLUE_MAX = 60
MOST_TURNS = 8


def closeness_points(guess, target):
    off = abs(guess - target)
    return next((points for reach, points, _ in BANDS if off <= reach), 0)


def zones(target):
    """The coloured target, widest first, cut off at the ends of the scale."""
    return [{"from": max(0, target - reach), "to": min(100, target + reach), "color": color}
            for reach, _, color in reversed(BANDS)]


class SameWave(Game):
    id = "same_wave"
    name = "Same Wave"
    mono = "SW"
    badge = "#7ad3ff"
    meta = "3–16 players"
    pitch = "One player sees a hidden spot on a scale and gives a clue. Everyone else tries to land on it."
    how = ("One player sees a hidden target on a scale and writes a clue.",
           "Everyone else drags a dial to where they think it is.",
           "Closer is more points. The clue-giver scores when the room does.")
    min_players = 3
    max_players = 16
    minutes = 15

    def flow(self):
        if "turn" not in self.progress:
            yield self.how_to_play()
        rounds = 2 if len(self.players) <= 4 else 1
        for number, total, giver in self.turns(rounds, MOST_TURNS):
            tag = f"TURN {number} OF {total}"
            if self.room.is_connected(giver):
                yield from self.play_turn(tag, giver)
            else:
                yield self.turn_passes(tag, giver)
            if number % 3 == 0 and number < total:
                yield self.scores_slide(f"AFTER TURN {number} OF {total}")
        yield from self.finale()

    def play_turn(self, tag, giver):
        name = self.pname(giver)
        left, right = self.room.take_unused(self.id, "scales", self.content["scales"], 1)[0]
        target = self.rng.randint(5, 95)
        scale = {"left": left.upper(), "right": right.upper()}
        clue = {}

        def clue_phone(player):
            if player.id != giver:
                return wait(f"{name} is thinking", f"The scale goes from {left} to {right}.", tag)
            if clue:
                return wait("Clue sent", "Look at the TV.", tag)
            return text_box("sw-clue", f"Think of something that sits right here between {left} and {right}.",
                            title="Give a clue for this spot", label=tag, placeholder="Your clue", max_len=CLUE_MAX,
                            button="SEND CLUE", note="No numbers. Only your phone shows the target.",
                            meter={**scale, "zones": zones(target), "target": target})

        def clue_action(player, data):
            if player.id != giver or clue or data.get("kind") != "text" or data.get("key") != "sw-clue":
                return
            text = clean_text(data.get("value"), CLUE_MAX)
            if text:
                clue["text"] = text
                think.done.add(giver)

        think = Slide({"tag": f"{tag} · {name.upper()} GIVES THE CLUE", "title": f"{name.upper()} IS THINKING...",
                       "meter": {**scale, "caption": f"Only {name} can see where the target is"},
                       "footer": "Get ready to guess."},
                      seconds=60, phone=clue_phone, on_action=clue_action, need=[giver])
        yield think
        if not clue:
            yield Slide({"tag": tag, "title": "NO CLUE", "body": f"{name} ran out of time, so the next player goes."},
                        seconds=4, phone=lambda p: wait("No clue", "On to the next player.", tag))
            return

        # ---- everyone guesses ----
        base = {"tag": tag, "bodyLabel": f"{name.upper()}'S CLUE", "body": f"“{clue['text']}”"}
        guessers = [pid for pid in self.everyone() if pid != giver]
        guesses = {}

        def guess_phone(player):
            if player.id == giver:
                return wait("Shh!", "Don't give anything away.", tag)
            if player.id in guesses:
                return wait("Locked in", "Look at the TV.", tag)
            return slider("sw", "Drag to your guess", f"“{clue['text']}”", tag, scale["left"], scale["right"])

        def guess_action(player, data):
            value = slider_value(data, "sw")
            if value is not None and player.id != giver and player.id not in guesses:
                guesses[player.id] = value
                guess.done.add(player.id)

        guess = Slide(lambda: {**base, "title": "WHERE IS IT?",
                               "meter": {**scale, "caption": f"{len(guesses)} of {len(guessers)} guesses in"},
                               "footer": "Guesses stay hidden until everyone is done."},
                      seconds=40, phone=guess_phone, on_action=guess_action, need=guessers)
        yield guess

        # ---- reveal ----
        points = {pid: closeness_points(value, target) for pid, value in guesses.items()}
        for pid, won in points.items():
            self.award(pid, won)
        average = int(round(sum(points.values()) / len(points), -1)) if points else 0
        self.award(giver, average)
        best = max(points.values(), default=0)
        title = {400: "BULLSEYE!", 300: "SO CLOSE", 200: "NOT BAD"}.get(best, "WAY OFF" if points else "NO GUESSES")
        groups = []
        for amount in (400, 300, 200):
            who = [pid for pid in points if points[pid] == amount]
            if who:
                groups.append(f"{self.names(who)} +{amount}")
        groups.append(f"{name} gets the room average: +{average}")

        def reveal_phone(player):
            if player.id == giver:
                return info(f"+{average} points", "The room's average for your clue.", tag)
            if player.id not in points:
                return wait("Look at the TV", "You did not guess in time.", tag)
            off = abs(guesses[player.id] - target)
            text = "Right in the middle!" if off <= 3 else f"You were {off} away."
            return info(f"+{points[player.id]} points", text, tag)

        marks = [{"pos": value, "initial": self.pname(pid)[:1].upper(), "color": self.pcolor(pid), "name": self.pname(pid)}
                 for pid, value in guesses.items()]
        yield Slide({**base, "title": title, "color": TEAL if best else PINK,
                     "meter": {**scale, "zones": zones(target), "target": target, "markers": marks,
                               "caption": " · ".join(groups)}},
                    seconds=10, phone=reveal_phone)

"""Charades: one player acts out words, everyone shouts guesses, the actor taps who got it."""

from .base import PINK, TEAL, Game, Slide, choice, info, plural, wait

ACTOR_POINTS = 100
GUESSER_POINTS = 100
TURN_SECONDS = 60
READY_SECONDS = 30


class Charades(Game):
    id = "charades"
    name = "Charades"
    mono = "CH"
    badge = "#ff9ed8"
    meta = "3–16 players"
    pitch = "Act out the word on your phone without talking. The room shouts guesses, and you tap whoever gets it."
    how = ("Your phone shows a word. Act it out. No talking, no pointing at things.",
           "Everyone else shouts guesses out loud.",
           "Tap the name of whoever got it. You both score, then the next word comes up.")
    min_players = 3
    max_players = 16
    min_present = 1          # only the actor needs a phone, so the others may lock theirs
    rest = "watch"
    minutes = 15

    def flow(self):
        if "turn" not in self.progress:
            yield self.how_to_play()
        rounds = 2 if len(self.players) <= 5 else 1
        for number, total, actor in self.turns(rounds):
            yield from self.play_turn(number, total, actor)
            if number % 3 == 0 and number < total:
                yield self.scores_slide(f"AFTER TURN {number} OF {total}")
        yield from self.finale()

    def play_turn(self, number, total, actor):
        name = self.pname(actor)
        tag = f"TURN {number} OF {total}"
        if actor not in self.room.players:                      # removed from the room
            yield self.turn_passes(tag, actor)
            return

        # ---- get ready ----
        def ready_phone(player):
            if player.id == actor:
                return choice([("go", "START")], title="You're up!", label=tag, done="",
                              text="Stand where everyone can see you. Keep the screen facing you.")
            return wait(f"{name} is up", "Get ready to shout guesses.", tag)

        def ready_action(player, data):
            if player.id == actor and data.get("kind") == "pick" and data.get("value") == "go":
                ready.done.add(actor)

        ready = Slide({"tag": tag, "title": f"{name.upper()}, YOU'RE UP", "bodyLabel": "ACT IT OUT",
                       "body": f"{TURN_SECONDS} seconds. No talking, no sounds, no pointing at things.",
                       "footer": f"{name}: tap START on your phone. If you are away, the turn passes."},
                      seconds=READY_SECONDS, phone=ready_phone, on_action=ready_action, need=[actor], quorum=0)
        yield ready
        if actor not in ready.done and not self.room.is_connected(actor):
            yield self.turn_passes(tag, actor)
            return

        # ---- acting ----
        guessers = [pid for pid in self.players if pid != actor]
        log = []                    # (word, guesser pid or None for a skip)
        state = {"step": 0, "word": self.next_word()}

        def act_phone(player):
            if player.id != actor:
                return wait("Shout your guess!", f"{name} is acting. Say it out loud, there is nothing to tap.", tag)
            category, word = state["word"]
            extra = [("skip", "SKIP")]
            if any(pid for _, pid in log):
                extra.append(("undo", "UNDO LAST"))
            return choice([(pid, self.pname(pid)) for pid in guessers], big=word, label=category.upper(),
                          text="Who got it?", cols=2, extra=extra, key=str(state["step"]), done="")

        def act_action(player, data):
            # key is the step number: a second tap for a word already scored is ignored.
            if player.id != actor or data.get("kind") != "pick" or data.get("key") != str(state["step"]):
                return
            value = data.get("value")
            if value == "undo":
                for i in range(len(log) - 1, -1, -1):
                    pid = log[i][1]
                    if pid:
                        self.award(pid, -GUESSER_POINTS)
                        self.award(actor, -ACTOR_POINTS)
                        log[i] = (log[i][0], None)
                        state["step"] += 1
                        break
                return
            if value == "skip":
                log.append((state["word"][1], None))
            elif value in {str(pid) for pid in guessers}:
                self.award(int(value), GUESSER_POINTS)
                self.award(actor, ACTOR_POINTS)
                log.append((state["word"][1], int(value)))
            else:
                return
            state["step"] += 1
            state["word"] = self.next_word()

        def got():
            return [(word, pid) for word, pid in log if pid]

        def cards(limit):
            return [{"label": self.pname(pid), "text": word, "color": self.pcolor(pid)} for word, pid in got()][-limit:]

        # need is never marked done, so the clock always runs out in full, but a dropped actor gets extra time.
        yield Slide(lambda: {"tag": tag, "title": f"{name.upper()} IS ACTING", "bodyLabel": "CATEGORY",
                             "body": state["word"][0], "cards": cards(8), "cols": 4, "compact": True, "ticks": True,
                             "footer": f"{plural(len(got()), 'word')} so far. Shout your guesses!"},
                    seconds=TURN_SECONDS, phone=act_phone, on_action=act_action, need=[actor], quorum=0)

        # ---- recap ----
        gained = {}
        for _, pid in got():
            gained[pid] = gained.get(pid, 0) + GUESSER_POINTS
        count = len(got())
        gained[actor] = count * ACTOR_POINTS
        missed = [word for word, pid in log if not pid] + [state["word"][1]]
        recap = cards(8) + [{"label": "Missed", "text": word, "dim": True} for word in missed[:8]]

        def recap_phone(player):
            if player.id == actor:
                return info(f"+{gained[actor]:,} points", f"You acted out {plural(count, 'word')}.", tag)
            if gained.get(player.id):
                return info(f"+{gained[player.id]:,} points",
                            f"You guessed {plural(gained[player.id] // GUESSER_POINTS, 'word')}.", tag)
            return wait("Time's up", "See the words on the TV.", tag)

        yield Slide({"tag": tag, "title": "TIME'S UP", "color": TEAL if count else PINK,
                     "bodyLabel": f"{name.upper()} ACTED OUT", "body": plural(count, "word"),
                     "cards": recap, "cols": 4, "compact": True,
                     "footer": f"{name} gets +{gained[actor]:,}. Everyone who guessed gets +{GUESSER_POINTS} a word."},
                    seconds=8, phone=recap_phone)

    def next_word(self):
        """(category, word), not used yet tonight."""
        words = [(category, word) for category, items in self.content["words"].items() for word in items]
        return self.room.take_unused(self.id, "words", words, 1)[0]

"""Odd One Out: everyone gets the secret word except one faker, who has to bluff."""

from .base import AMBER, PINK, TEAL, Game, Slide, choice, clean_text, info, plural, text_box, wait

ROUNDS = 3
CATCH_POINTS = 200
ESCAPE_POINTS = 500
STEAL_POINTS = 300
CLUE_MAX = 18
FAKER_NOTE = "YOU ARE THE FAKER"


def caught(votes, faker):
    """True if the faker got more votes than anybody else. A tie lets them slip away."""
    tally = {}
    for target in votes.values():
        tally[target] = tally.get(target, 0) + 1
    most = tally.get(faker, 0)
    return most > 0 and all(count < most for pid, count in tally.items() if pid != faker)


def clue_problem(clue, word):
    """Why a clue is not allowed, or ""."""
    if " " in clue:
        return "One word only."
    a, b = clue.casefold(), word.casefold()
    if a in b.split() or b in a or (len(a) >= 4 and a in b):
        return "Too close to the secret word. Pick another clue."
    return ""


class OddOneOut(Game):
    id = "odd_one_out"
    name = "Odd One Out"
    mono = "OO"
    badge = TEAL
    meta = "4–10 players"
    pitch = "Everyone gets the same secret word, except one faker who has to bluff along."
    how = ("Everyone sees a secret word, except one faker.",
           "Each player gives a one-word clue. The faker bluffs.",
           "Talk it over, then vote for who is faking.")
    min_players = 4
    max_players = 10
    rest = "watch"
    minutes = 12

    def flow(self):
        start = int(self.progress.get("round", 1))
        if start <= 1:
            yield self.how_to_play()
        for rnd in range(start, ROUNDS + 1):
            self.checkpoint(round=rnd, fakers=self.progress.get("fakers", []))
            yield from self.play_round(rnd)
            if rnd < ROUNDS:
                yield self.scores_slide(f"AFTER ROUND {rnd} OF {ROUNDS}")
        yield from self.finale()

    def pick_faker(self):
        """A connected player, and not someone who was already the faker if that can be helped."""
        here = [pid for pid in self.players if self.room.is_connected(pid)] or self.players
        been = self.progress.setdefault("fakers", [])
        fresh = [pid for pid in here if pid not in been]
        faker = self.rng.choice(fresh or here)
        been.append(faker)
        return faker

    def play_round(self, rnd):
        tag = f"ROUND {rnd} OF {ROUNDS}"
        topic = self.room.take_unused(self.id, "sets", self.content["sets"], 1)[0]
        category, words = topic["category"], topic["words"]
        word = self.rng.choice(words)
        faker = self.pick_faker()
        base = {"tag": tag, "bodyLabel": "CATEGORY", "body": category}
        clues, problems = {}, {}

        # ---- roles ----
        def role_phone(player):
            if player.id not in self.players:
                return wait("Look at the TV", "You play in the next game.", tag)
            if player.id in roles.done:
                return wait("Keep it secret", "Waiting for the others to look.", tag)
            if player.id == faker:
                return choice([("ok", "GOT IT")], title="Hide your screen", big=FAKER_NOTE, label=tag, done="",
                              text=f"The category is: {category}. Give a clue that fits in and don't get caught.")
            return choice([("ok", "GOT IT")], title="The secret word is", big=word, label=tag, done="",
                          text="One player does not know it. Hide your screen.")

        def role_action(player, data):
            if player.id in self.players and data.get("kind") == "pick":
                roles.done.add(player.id)

        roles = Slide(lambda: {**base, "title": "LOOK AT YOUR PHONE",
                               "cards": self.status_cards(self.players, roles.done, "Looking..."),
                               "cols": self.grid(len(self.players)),
                               "footer": "One of you is the faker."},
                      seconds=25, phone=role_phone, on_action=role_action, need=self.players)
        yield roles

        # ---- clues ----
        def clue_phone(player):
            if player.id not in self.players:
                return wait("Look at the TV", "", tag)
            if player.id in clues:
                return wait("Clue sent", "Look at the TV.", tag)
            hint = (f"You are the faker. The category is: {category}." if player.id == faker
                    else f"The word is {word}. Show you know it, but don't give it away.")
            return text_box(f"oo-{rnd}", hint, title="Your one-word clue", label=tag, placeholder="One word",
                            max_len=CLUE_MAX, problem=problems.get(player.id, ""))

        def clue_action(player, data):
            if player.id not in self.players or player.id in clues:
                return
            if data.get("kind") != "text" or data.get("key") != f"oo-{rnd}":
                return
            clue = clean_text(data.get("value"), CLUE_MAX)
            if not clue:
                return
            # The faker is only told about spaces: "too close" would give the word away.
            problem = ("One word only." if " " in clue else "") if player.id == faker else clue_problem(clue, word)
            if problem:
                problems[player.id] = problem
                return
            clues[player.id] = clue
            clue_slide.done.add(player.id)

        clue_slide = Slide(lambda: {**base, "title": "ONE-WORD CLUE",
                                    "cards": self.status_cards(self.players, clue_slide.done, "Thinking..."),
                                    "cols": self.grid(len(self.players)),
                                    "footer": "Clues stay hidden until everyone is done."},
                           seconds=45, phone=clue_phone, on_action=clue_action, need=self.players)
        yield clue_slide

        # ---- talk, then vote ----
        cols = min(5, self.grid(len(self.players)))
        clue_cards = [{"label": self.pname(pid), "text": clues.get(pid, "No clue"), "color": self.pcolor(pid),
                       "dim": pid not in clues} for pid in self.players]

        def talk_phone(player):
            if player.id not in self.players:
                return wait("Look at the TV", "", tag)
            if player.id in talk.done:
                return wait("Ready to vote", "Waiting for the others.", tag)
            reminder = "You are the faker. Act natural." if player.id == faker else f"The word is {word}."
            return choice([("vote", "READY TO VOTE")], title="Who is faking?", label=tag, done="",
                          text=f"Talk it over out loud. {reminder}")

        def talk_action(player, data):
            if player.id in self.players and data.get("kind") == "pick":
                talk.done.add(player.id)

        talk = Slide(lambda: {**base, "title": "WHO IS FAKING?", "cards": clue_cards, "cols": cols,
                              "footer": f"Talk it over out loud. {len(talk.done)} of {len(self.players)} ready to vote."},
                     seconds=75, phone=talk_phone, on_action=talk_action, need=self.players, quorum=0)
        yield talk

        votes = {}

        def vote_phone(player):
            if player.id not in self.players:
                return wait("Look at the TV", "", tag)
            return choice([(pid, self.pname(pid)) for pid in self.players if pid != player.id],
                          title="Who is the faker?", label=tag, cols=2,
                          picked=str(votes[player.id]) if player.id in votes else None,
                          note="You can change your vote until the timer ends.")

        def vote_action(player, data):
            if player.id not in self.players or data.get("kind") != "pick":
                return
            target = next((pid for pid in self.players if str(pid) == data.get("value")), None)
            if target is not None and target != player.id:
                votes[player.id] = target
                vote.done.add(player.id)

        vote = Slide(lambda: {**base, "title": "VOTE", "cards": clue_cards, "cols": cols,
                              "footer": f"{len(votes)} of {len(self.players)} votes in."},
                     seconds=25, phone=vote_phone, on_action=vote_action, need=self.players)
        yield vote

        # ---- reveal ----
        found = caught(votes, faker)
        tally = {pid: sum(1 for v in votes.values() if v == pid) for pid in self.players}
        name = self.pname(faker)
        reveal = []
        for card, pid in zip(clue_cards, self.players):
            card = dict(card, sub=plural(tally[pid], "vote"))
            if pid == faker:
                card.update(ring=PINK, sub=card["sub"] + " · THE FAKER", dim=False)
            reveal.append(card)
        yield Slide({**base, "title": f"CAUGHT: {name.upper()}" if found else f"IT WAS {name.upper()}!",
                     "color": PINK, "cards": reveal, "cols": cols,
                     "footer": "One last chance for the faker..." if found else "The faker got away with it."},
                    seconds=7, phone=lambda p: wait("Look at the TV", "", tag))

        # ---- the faker's last chance ----
        guess = {}
        if found:
            options = list(words)
            self.rng.shuffle(options)

            def guess_phone(player):
                if player.id != faker:
                    return wait("Look at the TV", f"{name} is guessing the word.", tag)
                return choice([(w, w) for w in options], title="Guess the word to steal points", label=tag, cols=2,
                              picked=guess.get("word"), done="")

            def guess_action(player, data):
                if player.id == faker and data.get("kind") == "pick" and data.get("value") in options and not guess:
                    guess["word"] = data["value"]
                    last.done.add(faker)

            last = Slide({"tag": tag, "title": f"LAST CHANCE, {name.upper()}", "bodyLabel": "WHAT WAS THE WORD?",
                          "body": f"{name} picks one of these", "cards": [{"text": w} for w in options], "cols": 3,
                          "footer": f"Right guess: +{STEAL_POINTS} for {name}."},
                         seconds=20, phone=guess_phone, on_action=guess_action, need=[faker], quorum=0)
            yield last

        # ---- result ----
        stolen = found and guess.get("word") == word
        gained = {pid: 0 for pid in self.players}
        if found:
            for pid in self.players:
                if pid != faker:
                    gained[pid] = CATCH_POINTS
            gained[faker] = STEAL_POINTS if stolen else 0
        else:
            gained[faker] = ESCAPE_POINTS
        for pid, points in gained.items():
            self.award(pid, points)
        if not found:
            body = f"{name} fooled the room"
        elif stolen:
            body = f"{name} guessed it and steals {STEAL_POINTS} points"
        elif guess:
            body = f"{name} guessed {guess['word']}. The group wins the round"
        else:
            body = "No guess. The group wins the round"

        def result_phone(player):
            if player.id not in gained:
                return wait(f"The word was {word}", "", tag)
            if player.id == faker:
                text = "You got away with it!" if not found else ("You stole it!" if stolen else "They got you.")
            else:
                text = "You caught the faker." if found else f"{name} was the faker."
            return info(f"+{gained[player.id]:,} points", text, tag)

        yield Slide({"tag": tag, "title": f"THE WORD WAS {word.upper()}", "color": TEAL, "body": body,
                     "cards": [{"label": self.pname(pid), "text": f"+{gained[pid]:,}", "color": self.pcolor(pid),
                                "ring": AMBER if gained[pid] else ""} for pid in self.players], "cols": cols},
                    seconds=8, phone=result_phone)

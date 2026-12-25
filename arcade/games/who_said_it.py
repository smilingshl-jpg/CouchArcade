"""Who Said It?: everyone answers a personal question, then guesses who wrote each answer."""

from .base import AMBER, Game, Slide, choice, clean_text, info, plural, text_box, wait

RIGHT_POINTS = 300
FOOL_POINTS = 100
ANSWER_MAX = 70


class WhoSaidIt(Game):
    id = "who_said_it"
    name = "Who Said It?"
    mono = "WS"
    badge = "#f28ab2"
    meta = "3–10 players"
    pitch = "Answer a question about yourself. Then guess which friend wrote each answer."
    how = ("Everyone answers the same question in secret.",
           "Each answer comes up with no name on it.",
           "Guess who wrote it. Fool people with your own answer for extra points.")
    min_players = 3
    max_players = 10
    rest = "watch"
    minutes = 15

    def flow(self):
        start = int(self.progress.get("question", 1))
        if start <= 1:
            yield self.how_to_play()
        total = 3 if len(self.players) <= 6 else 2
        for number in range(start, total + 1):
            self.checkpoint(question=number)
            yield from self.play_question(number, total)
            if number < total:
                yield self.scores_slide(f"AFTER QUESTION {number} OF {total}")
        yield from self.finale()

    def play_question(self, number, total):
        tag = f"QUESTION {number} OF {total}"
        question = self.room.take_unused(self.id, "questions", self.content["questions"], 1)[0]
        key = f"ws-{number}"
        answers = {}

        def write_phone(player):
            if player.id not in self.players:
                return wait("Players are writing", "You play in the next game.", tag)
            if player.id in answers:
                return wait("Answer sent", "Look at the TV.", tag)
            return text_box(key, question, title="Your answer", label=tag, placeholder="Be honest. Or don't.",
                            max_len=ANSWER_MAX, note="Nobody sees your name until the reveal.")

        def write_action(player, data):
            if player.id not in self.players or player.id in answers:
                return
            if data.get("kind") != "text" or data.get("key") != key:
                return
            text = clean_text(data.get("value"), ANSWER_MAX)
            if text:
                answers[player.id] = text
                write.done.add(player.id)

        write = Slide(lambda: {"tag": tag, "title": "ANSWER IN SECRET", "bodyLabel": "THE QUESTION", "body": question,
                               "cards": self.status_cards(self.players, write.done), "cols": self.grid(len(self.players)),
                               "footer": "Moves on when everyone is done."},
                      seconds=60, phone=write_phone, on_action=write_action, need=self.players)
        yield write

        if len(answers) < 2:
            yield Slide({"tag": tag, "title": "TOO QUIET", "bodyLabel": "THE QUESTION", "body": question,
                         "footer": "Not enough answers to guess from. On to the next one."},
                        seconds=5, phone=lambda p: wait("Too quiet", "Not enough answers this time.", tag))
            return
        order = list(answers)
        self.rng.shuffle(order)
        for i, writer in enumerate(order, 1):
            yield from self.guess_one(f"QUESTION {number} · ANSWER {i} OF {len(order)}", question, writer,
                                      answers[writer])

    def guess_one(self, tag, question, writer, answer):
        guesses = {}
        base = {"tag": tag, "bodyLabel": question, "body": f"“{answer}”"}
        cols = min(5, self.grid(len(self.players)))

        def guess_phone(player):
            if player.id not in self.players:
                return wait("Who wrote this?", "Say your guess out loud.", tag)
            note = ("This one is yours! Pick anyone, so nobody notices." if player.id == writer
                    else "Your own name is left out.")
            return choice([(pid, self.pname(pid)) for pid in self.players if pid != player.id], title="Who wrote it?",
                          text=f"“{answer}”", label=tag, cols=2, note=note, done="Guess locked in.",
                          picked=str(guesses[player.id]) if player.id in guesses else None)

        def guess_action(player, data):
            if player.id not in self.players or data.get("kind") != "pick":
                return
            target = next((pid for pid in self.players if str(pid) == data.get("value")), None)
            if target is not None and target != player.id:
                guesses[player.id] = target
                slide.done.add(player.id)

        # The writer has to tap too, so nobody can tell who wrote it from who is waiting.
        slide = Slide(lambda: {**base, "title": "WHO WROTE THIS?",
                               "cards": [{"label": self.pname(pid), "text": "Guessed" if pid in guesses else "?",
                                          "color": self.pcolor(pid)} for pid in self.players],
                               "cols": cols, "footer": f"{len(guesses)} of {len(self.players)} guesses in."},
                      seconds=25, phone=guess_phone, on_action=guess_action, need=self.players)
        yield slide

        real = {pid: target for pid, target in guesses.items() if pid != writer}
        right = [pid for pid, target in real.items() if target == writer]
        fooled = len(real) - len(right)
        for pid in right:
            self.award(pid, RIGHT_POINTS)
        self.award(writer, fooled * FOOL_POINTS)
        name = self.pname(writer)
        cards = []
        for pid in self.players:
            count = sum(1 for target in real.values() if target == pid)
            card = {"label": self.pname(pid), "text": plural(count, "guess").replace("guesss", "guesses"),
                    "color": self.pcolor(pid)}
            if pid == writer:
                card.update(ring=AMBER, sub=f"WROTE IT · +{fooled * FOOL_POINTS}")
            elif pid in right:
                card.update(sub=f"Got it right · +{RIGHT_POINTS}")
            cards.append(card)

        def reveal_phone(player):
            if player.id == writer:
                return info(f"+{fooled * FOOL_POINTS} points", f"You fooled {plural(fooled, 'person').replace('persons', 'people')}.", tag)
            if player.id in right:
                return info(f"+{RIGHT_POINTS} points", f"Yes, it was {name}.", tag)
            if player.id in real:
                return info("+0 points", f"It was {name}, not {self.pname(real[player.id])}.", tag)
            return wait(f"It was {name}", "", tag)

        yield Slide({**base, "title": f"IT WAS {name.upper()}", "cards": cards, "cols": cols,
                     "footer": f"{RIGHT_POINTS} for a right guess. {FOOL_POINTS} to the writer for each person fooled."},
                    seconds=7, phone=reveal_phone)

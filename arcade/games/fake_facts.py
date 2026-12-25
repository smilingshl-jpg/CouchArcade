"""Fake Facts: a strange true fact with a blank. Everyone writes a lie, then hunts for the truth."""

import re
from difflib import SequenceMatcher

from .base import AMBER, PINK, TEAL, Game, Slide, choice, clean_text, info, text_box, wait

TRUTH_POINTS = 500
FOOL_POINTS = 250
LIE_MAX = 40
LEAST_CHOICES = 4
BLANK = "________"
LETTERS = "ABCDEFGHIJKLMNOP"


def plain(text):
    """An answer without capitals, punctuation or a leading a/an/the, for comparing."""
    text = re.sub(r"[^\w\s]", "", text.casefold())
    words = text.split()
    if len(words) > 1 and words[0] in ("a", "an", "the"):
        words = words[1:]
    return " ".join(words)


def is_truth(text, fact):
    """True if a typed answer is the real one, or a near miss like a typo."""
    typed = plain(text)
    for real in [fact["answer"]] + fact.get("also", []):
        real = plain(real)
        if typed == real:
            return True
        # Typos only count for words. "14" and "24" look alike but are different answers.
        if len(real) >= 5 and not any(c.isdigit() for c in typed + real) and SequenceMatcher(None, typed, real).ratio() >= 0.85:
            return True
    return False


class FakeFacts(Game):
    id = "fake_facts"
    name = "Fake Facts"
    mono = "FF"
    badge = "#9db7ff"
    meta = "3–8 + audience"
    pitch = "A strange true fact with a blank. Write a fake answer that fools everyone, and find the real one."
    how = ("A true fact comes up with a word missing.",
           "Write a fake answer that sounds real.",
           "Find the truth among the lies. Score for that, and for everyone you fool.")
    min_players = 3
    max_players = 8
    minutes = 15

    def flow(self):
        start = int(self.progress.get("round", 1))
        if start <= 1:
            yield self.how_to_play()
        for rnd in range(start, 4):
            self.checkpoint(round=rnd)
            count = 3 if rnd < 3 else 1
            if rnd > 1:
                title = "DOUBLE POINTS" if rnd == 2 else "TRIPLE POINTS"
                yield Slide({"tag": "ROUND 2" if rnd == 2 else "FINAL FACT", "title": title,
                             "bodyLabel": "THREE MORE FACTS" if rnd == 2 else "ONE LAST FACT",
                             "body": f"{TRUTH_POINTS * rnd:,} for the truth, {FOOL_POINTS * rnd} for each person you fool."},
                            seconds=5, phone=lambda p: wait(title.capitalize(), "Look at the TV.", "FAKE FACTS"))
            facts = self.room.take_unused(self.id, "facts", self.content["facts"], count)
            for i, fact in enumerate(facts, 1):
                tag = f"ROUND {rnd} · FACT {i} OF {count}" if rnd < 3 else "FINAL FACT"
                yield from self.play_fact(tag, f"ff-{rnd}-{i}", fact, rnd)
            if rnd < 3:
                yield self.scores_slide(f"AFTER ROUND {rnd}")
        yield from self.finale()

    def play_fact(self, tag, key, fact, multiplier):
        blanked = fact["text"].replace("____", BLANK)
        base = {"tag": tag, "bodyLabel": "TRUE FACT", "body": blanked}
        lies, problems = {}, {}

        yield Slide({**base, "title": "FILL IN THE BLANK", "footer": "Think of a lie people will believe."},
                    seconds=5, phone=lambda p: wait("Look at the TV", "Read the fact.", tag))

        # ---- write a lie ----
        def write_phone(player):
            if player.id not in self.players:
                return wait("Players are writing lies", "You get to guess in a moment.", tag)
            if player.id in lies:
                return wait("Lie saved", "Look at the TV.", tag)
            return text_box(key, blanked, title="Make up a believable answer", label=tag, placeholder="Your lie",
                            max_len=LIE_MAX, problem=problems.get(player.id, ""))

        def write_action(player, data):
            if player.id not in self.players or player.id in lies:
                return
            if data.get("kind") != "text" or data.get("key") != key:
                return
            text = clean_text(data.get("value"), LIE_MAX)
            if not plain(text):
                return
            if is_truth(text, fact):
                problems[player.id] = "That's the truth, or very close! Write a lie instead."
                return
            lies[player.id] = text
            write.done.add(player.id)

        write = Slide(lambda: {**base, "title": "WRITE A LIE", "cards": self.status_cards(self.players, write.done),
                               "cols": self.grid(len(self.players)), "footer": "Moves on when everyone is done."},
                      seconds=60, phone=write_phone, on_action=write_action, need=self.players)
        yield write

        # ---- pick the truth ----
        options = [{"text": fact["answer"], "authors": [], "true": True}]
        for pid, text in lies.items():                      # the same lie twice becomes one choice
            same = next((o for o in options if plain(o["text"]) == plain(text)), None)
            if same:
                same["authors"].append(pid)
            else:
                options.append({"text": text, "authors": [pid], "true": False})
        for text in fact["decoys"]:                         # the game adds lies if players wrote too few
            if len(options) >= LEAST_CHOICES:
                break
            if all(plain(o["text"]) != plain(text) for o in options):
                options.append({"text": text, "authors": [], "true": False})
        self.rng.shuffle(options)
        for i, option in enumerate(options):
            option["show"] = option["text"].upper()         # capitals would give the real one away
            option["letter"] = LETTERS[i]
        cards = [{"label": o["letter"], "text": o["show"], "color": AMBER} for o in options]
        cols = 2 if len(options) <= 4 else 3
        picks = {}
        voters = self.everyone()

        def pick_phone(player):
            return choice([(i, o["show"]) for i, o in enumerate(options) if player.id not in o["authors"]],
                          title="Tap the real answer", text=blanked, label=tag,
                          picked=str(picks[player.id]) if player.id in picks else None,
                          done="Answer locked in.", note="Your own lie is left out." if player.id in lies else "")

        def pick_action(player, data):
            if data.get("kind") != "pick":
                return
            index = next((i for i in range(len(options)) if str(i) == data.get("value")), None)
            if index is not None and player.id not in options[index]["authors"]:
                picks[player.id] = index
                pick.done.add(player.id)

        pick = Slide(lambda: {**base, "title": "WHICH ONE IS TRUE?", "cards": cards, "cols": cols, "compact": True,
                              "footer": f"{len(picks)} of {len(voters)} answers in."},
                     seconds=35, phone=pick_phone, on_action=pick_action, need=voters)
        yield pick

        # ---- the lies that worked, then the truth ----
        def who(index):
            return [pid for pid, i in picks.items() if i == index]

        gained = {}
        fooling = [i for i, o in enumerate(options) if not o["true"] and who(i)]
        for i in sorted(fooling, key=lambda i: len(who(i))):
            option, fooled = options[i], who(i)
            points = FOOL_POINTS * multiplier * len(fooled)
            for pid in option["authors"]:
                self.award(pid, points)
                gained[pid] = gained.get(pid, 0) + points
            writer = f"Written by {self.names(option['authors'])}" if option["authors"] else "The game made this one up"
            lie_cards = [{"label": self.pname(pid), "text": f"+{points:,}", "sub": "Wrote the lie", "color": self.pcolor(pid),
                          "ring": AMBER} for pid in option["authors"]]
            lie_cards += [{"label": self.pname(pid), "text": "Fooled", "color": self.pcolor(pid)} for pid in fooled]

            def lie_phone(player, authors=tuple(option["authors"]), fooled=tuple(fooled), points=points, writer=writer):
                if player.id in authors:
                    return info(f"+{points:,} points", f"You fooled {self.names(fooled)}.", tag)
                if player.id in fooled:
                    return info("Fooled!", f"{writer}.", tag)
                return wait("Look at the TV", "", tag)

            yield Slide({"tag": tag, "title": "A LIE!", "color": PINK, "bodyLabel": writer.upper(), "body": option["show"],
                         "cards": lie_cards, "cols": self.grid(len(lie_cards)), "compact": len(lie_cards) > 6},
                        seconds=5, phone=lie_phone)

        right = who(next(i for i, o in enumerate(options) if o["true"]))
        points = TRUTH_POINTS * multiplier
        for pid in right:
            self.award(pid, points)
            gained[pid] = gained.get(pid, 0) + points

        def truth_phone(player):
            if player.id in right:
                return info(f"+{points:,} points" if player.id in self.scores else "You got it!", "You found the truth.", tag)
            return wait("The truth", fact["text"].replace("____", fact["answer"]), tag)

        yield Slide({"tag": tag, "title": "THE TRUTH", "color": TEAL, "bodyLabel": "TRUE FACT",
                     "body": fact["text"].replace("____", fact["answer"].upper()),
                     "cards": [{"label": self.pname(pid), "text": "Got it", "color": self.pcolor(pid),
                                "sub": f"+{points:,}" if pid in self.scores else ""} for pid in right],
                     "cols": self.grid(len(right)), "compact": len(right) > 6,
                     "footer": "" if right else "Nobody found it!"},
                    seconds=8, phone=truth_phone)

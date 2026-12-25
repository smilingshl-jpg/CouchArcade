"""Deadly Quiz: questions, the four cellar games, ghosts and the race for the door."""

import random
import unittest

from arcade.games.base import load_content
from arcade.games.deadly_quiz import CELLAR, DOOR, LOCK_LENGTH, SUMS_NEEDED, cup_count, make_sum
from tests.helpers import Party


class ContentTests(unittest.TestCase):
    def test_questions(self):
        rows = load_content("deadly_quiz")["questions"]
        self.assertGreaterEqual(len(rows), 50)
        self.assertEqual(len({r["ask"] for r in rows}), len(rows))
        for row in rows:
            self.assertEqual(len({row["answer"], *row["wrong"]}), 4, row["ask"])
            self.assertTrue(row["source"].startswith("https://en.wikipedia.org/wiki/"))

    def test_groups(self):
        groups = load_content("deadly_quiz")["groups"]
        self.assertGreaterEqual(len(groups), 14)
        for group in groups:
            self.assertGreaterEqual(min(len(group["yes"]), len(group["no"])), 5)
            self.assertFalse(set(group["yes"]) & set(group["no"]))


class RuleTests(unittest.TestCase):
    def test_there_is_always_a_clean_cup(self):
        for pourers in range(8):
            self.assertGreaterEqual(cup_count(pourers) - pourers, 2)

    def test_sums(self):
        rng = random.Random(3)
        for _ in range(500):
            text, right, options = make_sum(rng)
            self.assertEqual(eval(text.replace("−", "-")), right)
            self.assertEqual(len(set(options)), 4)
            self.assertIn(right, options)
            self.assertGreaterEqual(min(options), 0)


class QuizParty(Party):
    def __init__(self, count, cellar):
        super().__init__(count)
        self.start("deadly_quiz")
        self.game = self.room.game
        self.game.cellar = [cellar] * 6
        self.skip()

    def skip(self):
        self.room.host("skip")

    def tv(self):
        return self.room.tv_state()["slide"]

    def options(self, name):
        return {o["label"]: o["id"] for o in self.view(name)["screen"]["options"]}

    def answer(self, *right):
        """These players get the question right, everyone else gets it wrong. Ends on the answer slide."""
        row = next(q for q in self.game.content["questions"] if q["ask"] == self.tv()["body"])
        for name in self.tokens:
            self.act(name, {"kind": "pick", "value": self.options(name)[row["answer"] if name in right else row["wrong"][0]]})
        self.run(1.2)

    def ghosts(self):
        return {self.room.player_name(pid) for pid in self.game.ghosts}


class CellarTests(unittest.TestCase):
    def test_all_right_means_no_cellar(self):
        party = QuizParty(3, "bats")
        party.answer("P1", "P2", "P3")
        self.assertIn("got it right", party.tv()["footer"])
        party.skip()
        self.assertEqual(party.tv()["tag"], "ROOM 2 OF 6")
        self.assertEqual(set(party.game.scores.values()), {50})

    def test_cups(self):
        party = QuizParty(4, "cups")
        party.answer("P1", "P2")
        party.skip()
        self.assertEqual(party.tv()["title"], "POUR THE POISON")
        for name in ("P1", "P2"):
            party.act(name, {"kind": "pick", "value": "3"})
        self.assertNotIn("options", party.view("P3")["screen"])
        party.run(1)
        party.act("P1", {"kind": "pick", "value": "1"})                 # only the victims drink
        party.act("P3", {"kind": "pick", "value": "3"})
        party.act("P4", {"kind": "pick", "value": "2"})
        party.run(1)
        self.assertEqual(party.tv()["title"], "P3 IS A GHOST")
        self.assertEqual(party.ghosts(), {"P3"})

    def test_cups_when_nobody_can_pour(self):
        party = QuizParty(3, "cups")
        party.answer()
        party.skip()
        self.assertEqual(party.tv()["title"], "PICK A CUP")
        party.skip()
        self.assertEqual(party.tv()["title"], "3 NEW GHOSTS")

    def test_lock(self):
        party = QuizParty(4, "lock")
        party.answer("P1")
        party.skip()
        code = [c["text"] for c in party.tv()["cards"]]
        party.skip()
        for i, mark in enumerate(code):
            party.act("P2", {"kind": "pick", "key": str(i), "value": mark})
            party.act("P2", {"kind": "pick", "key": str(i), "value": mark})         # a double tap changes nothing
        wrong = next(o for o in party.options("P3") if o != code[0])
        party.act("P3", {"kind": "pick", "key": "0", "value": wrong})
        party.skip()
        self.assertEqual(party.ghosts(), {"P3", "P4"})
        self.assertEqual(LOCK_LENGTH, len(code))

    def test_sums(self):
        party = QuizParty(3, "sums")
        party.answer("P1")
        party.skip()
        for i in range(SUMS_NEEDED + 1):
            screen = party.view("P2")["screen"]
            right = str(eval(screen["big"].replace("−", "-")))
            value = right if i else next(o["id"] for o in screen["options"] if o["id"] != right)     # the first one is wrong
            party.act("P2", {"kind": "pick", "key": screen["key"], "value": value})
        party.skip()
        self.assertEqual(party.ghosts(), {"P3"})

    def test_a_wrong_sum_takes_one_away(self):
        party = QuizParty(3, "sums")
        party.answer("P1")
        party.skip()
        seen = []
        for good in (True, True, False, True):
            screen = party.view("P2")["screen"]
            seen.append(screen["title"])
            right = str(eval(screen["big"].replace("−", "-")))
            value = right if good else next(o["id"] for o in screen["options"] if o["id"] != right)
            party.act("P2", {"kind": "pick", "key": screen["key"], "value": value})
        seen.append(party.view("P2")["screen"]["title"])
        self.assertEqual([title[0] for title in seen], ["0", "1", "2", "1", "2"])

    def test_bats(self):
        party = QuizParty(4, "bats")
        party.answer("P1")
        party.skip()
        count = party.tv()["swarm"]
        party.skip()
        self.assertNotIn(str(count), str(party.tv()))
        party.act("P2", {"kind": "pick", "value": str(count)})
        party.act("P3", {"kind": "pick", "value": next(o for o in party.options("P3") if o != str(count))})
        party.skip()
        self.assertEqual(party.ghosts(), {"P3", "P4"})

    def test_ghosts_do_not_go_down_again(self):
        party = QuizParty(3, "bats")
        party.answer("P1")
        for _ in range(4):
            party.skip()
        self.assertEqual(party.tv()["tag"], "ROOM 2 OF 6")
        self.assertEqual(party.ghosts(), {"P2", "P3"})
        party.answer("P1", "P2")
        party.skip()
        self.assertEqual(party.tv()["tag"], "ROOM 3 OF 6")
        self.assertEqual(party.game.scores[party.pid("P2")], 50)


class RaceTests(unittest.TestCase):
    def test_a_ghost_can_win_the_race(self):
        party = QuizParty(3, "bats")
        party.answer("P1", "P3")
        for _ in range(4):
            party.skip()
        for _ in range(5):
            party.answer("P1", "P2", "P3")
            party.skip()
        self.assertEqual(party.tv()["title"], "RUN FOR THE DOOR")
        self.assertEqual(party.game.scores, {party.pid("P1"): 500, party.pid("P2"): 250, party.pid("P3"): 500})
        party.skip()
        while party.tv()["title"] == "DOES IT BELONG?":
            group = next(g for g in party.game.content["groups"] if g["ask"] == party.tv()["body"])
            for _ in range(3):
                screen = party.view("P2")["screen"]
                party.act("P2", {"kind": "pick", "key": screen["key"], "value": "yes" if screen["big"] in group["yes"] else "no"})
            party.skip()
            party.skip()
        self.assertEqual(party.tv()["title"], "P2 WINS")
        self.assertGreaterEqual(party.game.scores[party.pid("P2")], DOOR)

    def test_resume_in_the_race(self):
        party = Party(4)
        party.start("deadly_quiz")
        party.auto_play(mixed=True, stop=lambda room: getattr(room.game, "round", 0) == 2)
        again = Party(folder=party.folder)
        again.tokens = dict(party.tokens)
        again.run(0.2)
        self.assertEqual(again.room.host("resume"), {"ok": True})
        self.assertEqual((again.room.game.scores, again.room.game.ghosts, again.room.game.round),
                         (party.room.game.scores, party.room.game.ghosts, 2))
        self.assertEqual(again.room.slide.tv_view()["title"], "DOES IT BELONG?")

    def test_full_games(self):
        seen = set()
        for count, seed in ((3, 1), (5, 2), (8, 3), (8, 4)):
            party = Party(count, seed=seed)
            party.start("deadly_quiz")
            party.auto_play(mixed=True, stop=lambda room: seen.add(room.slide.tv_view()["tag"]))
            self.assertTrue(party.room.slide.final)
        self.assertEqual(sum(1 for tag in seen if tag.startswith("THE CELLAR:")), len(CELLAR))

    def test_sleeping_phones_do_not_stop_it(self):
        party = Party(5)
        party.start("deadly_quiz")
        party.away = {"P3", "P4", "P5"}
        party.auto_play(limit=8000)
        self.assertTrue(party.room.slide.final)


if __name__ == "__main__":
    unittest.main()

"""Traitor Ship and the drawing pad it introduced."""

import json
import unittest

from arcade import drawing
from arcade.games.base import load_content
from arcade.games.traitor_ship import CREW, NOBODY, TRAITOR, thrown_out, traitor_count
from tests.helpers import DOODLE, Party


class DrawingTests(unittest.TestCase):
    def test_good_drawings(self):
        self.assertEqual(drawing.clean_drawing(DOODLE), DOODLE)
        image = drawing.svg(DOODLE).decode()
        self.assertEqual(image.count("<path"), 3)
        self.assertIn("M120 300h.01", image)

    def test_bad_drawings(self):
        for bad in (None, [], "x", [[0, 0, []]], [[0, 0, [1]]], [[9, 0, [1, 2]]], [[0, 5, [1, 2]]], [[0, 0, [1, 401]]],
                    [[0, 0, [1, -1]]], [[True, 0, [1, 2]]], [[0, 0, ["1", 2]]], [[0, 0, [1.5, 2]]], [[0, 0]],
                    [[0, 0, [1, 2]]] * 601, [[0, 0, [1, 2] * 4001]], [["red\"/><script>", 0, [1, 2]]]):
            self.assertIsNone(drawing.clean_drawing(bad), str(bad)[:60])

    def test_the_biggest_drawing_fits_in_a_request(self):
        from arcade.server import MAX_ACTION
        full = [[7, 1, [400, 400] * (drawing.MAX_POINTS // 590)] for _ in range(590)]
        self.assertIsNotNone(drawing.clean_drawing(full))
        self.assertLess(len(json.dumps(full)), MAX_ACTION - 1000)


class ShipParty(Party):
    def __init__(self, roles, kinds=("write",) * 5):
        """roles: "TCCC" makes P1 the traitor."""
        super().__init__(len(roles))
        self.start("traitor_ship")
        self.game = self.room.game

        def deal():
            self.game.roles = {self.pid(f"P{i + 1}"): TRAITOR if r == "T" else CREW for i, r in enumerate(roles)}
            self.game.kinds = list(kinds)
        self.game.deal = deal
        self.skip(2)

    def skip(self, times=1):
        for _ in range(times):
            self.room.host("skip")

    def tv(self):
        return self.room.tv_state()["slide"]

    def vote(self, **votes):
        for name, target in votes.items():
            self.act(name, {"kind": "pick", "value": target if target == NOBODY else str(self.pid(target))})
        self.skip()


class ShipTests(unittest.TestCase):
    def test_rules(self):
        self.assertEqual([traitor_count(n) for n in (4, 6, 7, 10)], [1, 1, 2, 2])
        self.assertEqual(thrown_out({1: 9, 2: 9, 3: 9}, 5), 9)
        self.assertIsNone(thrown_out({1: 9, 2: 9}, 4))
        self.assertIsNone(thrown_out({1: NOBODY, 2: NOBODY, 3: NOBODY}, 3))

    def test_content(self):
        content = load_content("traitor_ship")
        for kind, size in (("write", 2), ("dial", 4), ("draw", 2)):
            rows = content[kind]
            self.assertGreaterEqual(len(rows), 10)
            self.assertEqual(len({row[0] for row in rows}), len(rows))
            for row in rows:
                self.assertEqual(len(row), size)
                self.assertNotEqual(row[0], row[1])

    def test_only_the_traitor_gets_the_other_question(self):
        party = ShipParty("TCCC")
        asked = [party.view(f"P{i}")["screen"]["text"] for i in (1, 2, 3, 4)]
        self.assertNotEqual(asked[0], asked[1])
        self.assertEqual(asked[1:], [asked[1]] * 3)
        self.assertNotIn(asked[1], json.dumps(party.tv()))          # the traitor watches the TV too
        self.assertNotIn(asked[0], json.dumps(party.tv()))
        party.skip()
        self.assertEqual(party.tv()["body"], asked[1])
        self.assertNotIn(asked[0], json.dumps(party.tv()))
        for name in ("P2", "P3"):
            self.assertNotIn("TRAITOR", json.dumps(party.view(name)))

    def test_the_crew_wins_by_finding_the_traitor(self):
        party = ShipParty("TCCC")
        party.skip(2)                       # test 1 has no vote
        self.assertEqual(party.tv()["tag"], "TEST 2 OF 5")
        party.skip(2)
        party.vote(P2="P1", P3="P1", P4="P1", P1="P2")
        self.assertEqual((party.tv()["title"], party.tv()["body"]), ("P1 IS OUT", "They were a TRAITOR"))
        party.skip()
        self.assertEqual(party.tv()["title"], "THE CREW WINS")
        self.assertEqual({row["name"] for row in party.room.board["leaders"]}, {"P2", "P3", "P4"})

    def test_the_traitor_wins_by_lasting(self):
        party = ShipParty("TCCCC")
        party.skip(2)
        for _ in range(4):
            party.skip(2)
            party.vote(P2="P1", P3="P1", P4=NOBODY)
            self.assertEqual(party.tv()["title"], "NOBODY GOES OUT")
            party.skip()
        self.assertEqual(party.tv()["title"], "THE TRAITOR WINS")

    def test_losing_too_many_crew_ends_it(self):
        party = ShipParty("TCCC")
        party.skip(2)
        for loser in ("P2", "P3"):
            party.skip(2)
            party.vote(**{name: loser for name in ("P1", "P2", "P3", "P4") if name != loser})
            self.assertIn("loyal CREW", party.tv()["body"])
            party.skip()
        self.assertEqual(party.tv()["title"], "THE TRAITOR WINS")

    def test_drawings_reach_the_tv(self):
        party = ShipParty("TCCC", kinds=("draw", "dial", "write", "draw", "dial"))
        for name in ("P1", "P2", "P3"):
            party.act(name, {"kind": "draw", "key": "ts-1", "value": DOODLE})
        party.act("P4", {"kind": "draw", "key": "ts-1", "value": [["bad"]]})
        self.assertEqual(party.view("P4")["screen"]["type"], "draw")
        party.skip()
        cards = party.tv()["cards"]
        self.assertEqual(len({c["img"] for c in cards if "img" in c}), 3)
        self.assertEqual(cards[3]["text"], "No answer")
        self.assertIn(cards[0]["img"][len("/drawing/"):-4], party.room.drawings)

    def test_resume(self):
        party = ShipParty("TCCCCCT")
        party.skip(2)
        party.skip(2)
        party.vote(**{f"P{i}": "P3" for i in (1, 2, 4, 5, 6)})
        again = Party(folder=party.folder)
        again.tokens = dict(party.tokens)
        again.run(0.2)
        self.assertEqual(again.room.host("resume"), {"ok": True})
        new, old = again.room.game, party.game
        self.assertEqual((new.roles, new.living(), new.test, new.kinds), (old.roles, old.living(), 3, old.kinds))
        again.auto_play(mixed=True)
        self.assertIn("WIN", again.room.slide.tv_view()["title"])

    def test_full_games(self):
        for count, seed in ((4, 1), (6, 2), (10, 3)):
            party = Party(count, seed=seed)
            party.start("traitor_ship")
            party.auto_play(mixed=True)
            self.assertIn("WIN", party.room.slide.tv_view()["title"])


if __name__ == "__main__":
    unittest.main()

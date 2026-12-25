"""Charades rules: turns, scoring, double taps, undo, sleeping phones, keeping the word secret."""

import json
import unittest

from arcade.games.charades import READY_SECONDS, TURN_SECONDS
from tests.helpers import Party


class CharadesTests(unittest.TestCase):
    def begin(self, count=4):
        party = Party(count)
        self.assertEqual(party.start("charades"), {"ok": True})
        party.run(11)                                   # how to play
        actor = party.room.player_name(next(iter(party.room.slide.need)))
        return party, actor

    def acting(self, count=4):
        party, actor = self.begin(count)
        party.act(actor, {"kind": "pick", "value": "go"})
        party.run(1.2)
        self.assertIn("IS ACTING", party.room.slide.tv_view()["title"])
        return party, actor

    def tap(self, party, actor, value, key=None):
        screen = party.view(actor)["screen"]
        party.act(actor, {"kind": "pick", "value": str(value), "key": screen["key"] if key is None else key})

    def test_actor_and_guesser_both_score_and_a_new_word_comes_up(self):
        party, actor = self.acting()
        guesser = next(n for n in party.tokens if n != actor)
        first = party.view(actor)["screen"]
        self.tap(party, actor, party.pid(guesser))
        self.assertEqual(party.room.game.scores[party.pid(actor)], 100)
        self.assertEqual(party.room.game.scores[party.pid(guesser)], 100)
        self.assertNotEqual(party.view(actor)["screen"]["big"], first["big"])

    def test_a_late_double_tap_does_not_score_the_next_word(self):
        party, actor = self.acting()
        guesser = next(n for n in party.tokens if n != actor)
        key = party.view(actor)["screen"]["key"]
        self.tap(party, actor, party.pid(guesser), key)
        self.tap(party, actor, party.pid(guesser), key)
        self.assertEqual(party.room.game.scores[party.pid(guesser)], 100)

    def test_skip_scores_nothing_and_undo_takes_points_back(self):
        party, actor = self.acting()
        guesser = next(n for n in party.tokens if n != actor)
        self.tap(party, actor, "skip")
        self.assertEqual(sum(party.room.game.scores.values()), 0)
        self.tap(party, actor, party.pid(guesser))
        self.tap(party, actor, "skip")
        self.tap(party, actor, "undo")
        self.assertEqual(sum(party.room.game.scores.values()), 0)

    def test_only_the_actor_can_award_and_not_to_themselves(self):
        party, actor = self.acting()
        other = next(n for n in party.tokens if n != actor)
        key = party.view(actor)["screen"]["key"]
        party.act(other, {"kind": "pick", "value": str(party.pid(other)), "key": key})
        self.tap(party, actor, party.pid(actor))
        self.assertEqual(sum(party.room.game.scores.values()), 0)

    def test_nobody_else_can_see_the_word(self):
        party, actor = self.acting()
        word = party.view(actor)["screen"]["big"]
        self.assertNotIn(word, json.dumps(party.room.tv_state()))
        for name in party.tokens:
            if name != actor:
                self.assertNotIn(word, json.dumps(party.view(name)))

    def test_guessers_phones_may_fall_asleep(self):
        party, actor = self.acting(3)
        party.away = {n for n in party.tokens if n != actor}
        party.run(TURN_SECONDS / 2)
        self.assertFalse(party.room.waiting)
        self.assertIn("IS ACTING", party.room.slide.tv_view()["title"])
        party.run(TURN_SECONDS / 2 + 1)
        self.assertEqual(party.room.slide.tv_view()["title"], "TIME'S UP")

    def test_an_away_actor_loses_the_turn(self):
        party, actor = self.begin()
        party.away = {actor}
        party.run(READY_SECONDS)
        self.assertEqual(party.room.slide.tv_view()["title"], "TURN PASSES")

    def test_full_games(self):
        for count in (3, 6, 16):
            with self.subTest(players=count):
                party = Party(count)
                party.start("charades")
                party.auto_play(limit=12000)
                self.assertTrue(party.room.slide.final)
                self.assertGreater(max(party.room.game.scores.values()), 0)

    def test_resume_keeps_the_turn_order_and_scores(self):
        party = Party(4)
        party.start("charades")
        party.auto_play(limit=12000, stop=lambda room: room.game.progress.get("turn") == 2)
        order, scores = party.room.game.progress["order"], dict(party.room.game.scores)
        again = Party(0, folder=party.folder)
        again.tokens = dict(party.tokens)
        again.room.host("resume")
        self.assertEqual(again.room.game.progress["order"], order)
        self.assertEqual(again.room.game.progress["turn"], 2)
        self.assertEqual(again.room.game.scores, scores)


if __name__ == "__main__":
    unittest.main()

"""Caption Battle rules: who writes what, scoring, missing answers, full games, resume."""

import unittest

from arcade.games.caption_battle import FINAL_VOTE_POINTS, face_off_points, pair_up
from arcade.room import AWAY_AFTER
from tests.helpers import Party


class PairingTests(unittest.TestCase):
    def test_every_prompt_has_two_different_writers(self):
        for n in range(3, 9):
            players = list(range(100, 100 + n))
            assigned, writers = pair_up(players)
            self.assertEqual(len(writers), n)
            for pid in players:
                self.assertEqual(len(set(assigned[pid])), 2)
            for pair in writers.values():
                self.assertEqual(len(pair), 2)
                self.assertNotEqual(pair[0], pair[1])


class ScoringTests(unittest.TestCase):
    def test_points_per_vote(self):
        self.assertEqual(face_off_points(3, 1, 1), (300, 100, False, False))

    def test_round_two_doubles(self):
        self.assertEqual(face_off_points(3, 1, 2), (600, 200, False, False))

    def test_clean_sweep_bonus(self):
        self.assertEqual(face_off_points(4, 0, 1), (650, 0, True, False))
        self.assertEqual(face_off_points(0, 2, 2), (0, 900, False, True))

    def test_single_vote_is_not_a_sweep(self):
        self.assertEqual(face_off_points(1, 0, 1), (100, 0, False, False))

    def test_no_votes(self):
        self.assertEqual(face_off_points(0, 0, 1), (0, 0, False, False))


class FullGameTests(unittest.TestCase):
    def play(self, count, extra_audience=0):
        party = Party(count)
        self.assertEqual(party.start(), {"ok": True})
        for i in range(extra_audience):
            party.join(f"Fan{i + 1}")
        party.auto_play()
        return party

    def test_games_of_every_size_finish_with_a_winner(self):
        for count in (3, 4, 5, 8):
            with self.subTest(players=count):
                party = self.play(count)
                room = party.room
                self.assertTrue(room.slide.final)
                self.assertEqual(len(room.game.scores), count)
                self.assertGreater(max(room.game.scores.values()), 0)
                board = room.store.leaderboard()
                self.assertEqual(board["games_played"], 1)
                self.assertGreaterEqual(len(board["leaders"]), 1)

    def test_more_than_eight_join_extra_people_vote_as_audience(self):
        party = Party(11)
        party.start()
        game = party.room.game
        self.assertEqual(len(game.players), 8)
        self.assertEqual(len(game.audience), 3)
        party.auto_play()
        self.assertTrue(party.room.slide.final)
        self.assertEqual(set(game.scores), set(game.players))        # audience never scores

    def test_audience_votes_count(self):
        party = Party(3)
        party.start()
        party.join("Fan")
        party.auto_play(stop=lambda room: room.slide.tv_view().get("title") == "VOTE NOW")
        slide = party.room.slide
        self.assertEqual(party.view("Fan")["screen"]["type"], "choice")
        party.act("Fan", {"kind": "pick", "value": "B"})
        self.assertIn(party.pid("Fan"), slide.done)

    def test_play_again_starts_a_new_game(self):
        party = self.play(3)
        party.room.host("again")
        self.assertEqual(party.room.screen, "game")
        self.assertEqual(max(party.room.game.scores.values()), 0)
        party.auto_play()
        self.assertEqual(party.room.store.leaderboard()["games_played"], 2)


class WritingTests(unittest.TestCase):
    def test_writers_cannot_vote_on_their_own_face_off(self):
        party = Party(4)
        party.start()
        party.auto_play(stop=lambda room: room.slide.tv_view().get("title") == "VOTE NOW")
        kinds = sorted(party.view(name)["screen"]["type"] for name in party.tokens)
        self.assertEqual(kinds, ["choice", "choice", "wait", "wait"])
        writer = next(name for name in party.tokens if party.view(name)["screen"]["type"] == "wait")
        party.act(writer, {"kind": "pick", "value": "A"})
        self.assertNotIn(party.pid(writer), party.room.slide.done)

    def test_answer_is_trimmed_and_wrong_key_ignored(self):
        party = Party(3)
        party.start()
        party.room.host("skip")                                # past "how to play"
        screen = party.view("P1")["screen"]
        self.assertEqual(screen["type"], "text")
        party.act("P1", {"kind": "text", "key": "wrong", "value": "nope"})
        self.assertEqual(party.view("P1")["screen"]["key"], screen["key"])
        party.act("P1", {"kind": "text", "key": screen["key"], "value": "   "})
        self.assertEqual(party.view("P1")["screen"]["key"], screen["key"])
        party.act("P1", {"kind": "text", "key": screen["key"], "value": "x" * 300})
        second = party.view("P1")["screen"]
        self.assertNotEqual(second["key"], screen["key"])
        self.assertEqual(second["label"], "PROMPT 2 OF 2")

    def test_missing_answers_become_safety_answers(self):
        party = Party(4)
        party.start()
        party.away.add("P3")                                   # P3's phone is off the whole game
        party.run(AWAY_AFTER + 1)
        party.auto_play(stop=lambda room: room.slide.tv_view().get("title") == "FACE-OFF")
        cards = party.room.slide.tv_view()["cards"]
        self.assertTrue(all(card["text"] for card in cards))
        party.auto_play()
        self.assertTrue(party.room.slide.final)
        self.assertEqual(party.room.game.scores[party.pid("P3")], 0)     # safety answers never score

    def test_final_round_cannot_vote_for_yourself(self):
        party = Party(3)
        party.start()
        party.auto_play(stop=lambda room: room.slide.tv_view().get("title") == "PICK YOUR FAVOURITE")
        me = party.pid("P1")
        options = [o["id"] for o in party.view("P1")["screen"]["options"]]
        self.assertNotIn(str(me), options)
        self.assertEqual(len(options), 2)
        before = dict(party.room.game.scores)
        party.act("P1", {"kind": "pick", "value": str(me)})    # trying anyway does nothing
        self.assertNotIn(me, party.room.slide.done)
        party.act("P1", {"kind": "pick", "value": options[0]})
        party.act("P2", {"kind": "pick", "value": str(me)})
        party.act("P3", {"kind": "pick", "value": str(me)})
        party.run(1.0)
        self.assertEqual(party.room.game.scores[me] - before[me], 2 * FINAL_VOTE_POINTS)


class ResumeTests(unittest.TestCase):
    def test_game_resumes_from_the_last_round_after_a_restart(self):
        party = Party(4)
        party.start()
        party.auto_play(stop=lambda room: room.slide.tv_view().get("title") == "DOUBLE POINTS")
        scores = dict(party.room.game.scores)
        self.assertGreater(sum(scores.values()), 0)

        again = Party(folder=party.folder)                       # the program starts again
        again.tokens = dict(party.tokens)                        # phones still hold their tokens
        room = again.room
        self.assertEqual(len(room.players), 4)
        self.assertEqual(room.tv_state()["resume"], "Caption Battle")
        self.assertEqual(again.view("P1")["me"]["name"], "P1")
        again.run(0.2)
        room.host("resume")
        self.assertEqual(room.screen, "game")
        self.assertEqual(room.game.scores, scores)
        self.assertEqual(room.slide.tv_view()["title"], "DOUBLE POINTS")
        again.auto_play()
        self.assertTrue(room.slide.final)
        self.assertIsNone(room.store.load_resume())

    def test_finished_game_is_not_offered_for_resume(self):
        party = Party(3)
        party.start()
        party.auto_play()
        self.assertIsNone(Party(folder=party.folder).room.tv_state()["resume"])


if __name__ == "__main__":
    unittest.main()

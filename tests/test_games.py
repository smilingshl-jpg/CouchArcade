"""Rules and full games for the rest of the first set."""

import json
import unittest

from arcade.games import GAMES
from arcade.games.fake_facts import is_truth, plain
from arcade.games.odd_one_out import caught, clue_problem
from arcade.games.room_poll import guess_points
from arcade.games.same_wave import closeness_points, zones
from arcade.games.split_the_room import split_points
from tests.helpers import Party

NEW = ["who_said_it", "odd_one_out", "split_the_room", "room_poll", "same_wave", "fake_facts"]


def title(party):
    return party.room.slide.tv_view()["title"]


def play_until(party, wanted, limit=4000):
    """Let every phone play until a slide whose title contains wanted."""
    party.auto_play(limit=limit, mixed=True, stop=lambda room: wanted in room.slide.tv_view()["title"])
    if wanted not in title(party):
        raise AssertionError(f"never saw {wanted}, ended on {title(party)}")


class RuleTests(unittest.TestCase):
    def test_split(self):
        self.assertEqual([split_points(*v) for v in ((3, 3), (3, 2), (4, 0), (1, 0), (0, 0))], [1000, 800, 0, 0, 0])

    def test_poll(self):
        self.assertEqual([guess_points(40, 67), guess_points(50, 50), guess_points(0, 100)], [460, 1000, 0])

    def test_wave(self):
        self.assertEqual([closeness_points(50 + d, 50) for d in (0, 3, 4, 9, 10, 15, 16)], [400, 400, 300, 300, 200, 200, 0])
        for target in (0, 5, 95, 100):
            for zone in zones(target):
                self.assertTrue(0 <= zone["from"] < zone["to"] <= 100)

    def test_faker_is_caught_only_with_the_most_votes(self):
        self.assertTrue(caught({1: 9, 2: 9, 3: 1}, 9))
        self.assertFalse(caught({1: 9, 2: 3}, 9))
        self.assertFalse(caught({}, 9))
        self.assertFalse(caught({1: 2, 2: 1, 3: 1}, 9))

    def test_clues(self):
        self.assertEqual(clue_problem("Cheesy", "Pizza"), "")
        for clue in ("pizza", "pizzas", "two words"):
            self.assertNotEqual(clue_problem(clue, "Pizza"), "", clue)
        self.assertNotEqual(clue_problem("hot", "Hot dog"), "")

    def test_truth_check(self):
        fact = {"answer": "wallpaper", "also": ["wall paper"]}
        for typed in ("Wallpaper", "a wallpaper!", "WALL PAPER", "wallpapr"):
            self.assertTrue(is_truth(typed, fact), typed)
        for typed in ("paper", "curtains"):
            self.assertFalse(is_truth(typed, fact), typed)
        self.assertFalse(is_truth("28 minutes", {"answer": "38 minutes"}))
        self.assertEqual(plain("The  Great-Emu!"), "greatemu")


class ContentTests(unittest.TestCase):
    def content(self, game):
        from arcade.games.base import load_content
        return load_content(game)

    def test_facts(self):
        facts = self.content("fake_facts")["facts"]
        self.assertGreaterEqual(len(facts), 40)
        self.assertEqual(len({f["text"] for f in facts}), len(facts))
        for f in facts:
            self.assertEqual(f["text"].count("____"), 1, f)
            self.assertTrue(f["source"].startswith("https://"), f)
            self.assertGreaterEqual(len(f["decoys"]), 3, f)
            for decoy in f["decoys"]:
                self.assertFalse(is_truth(decoy, f), f)

    def test_enough_for_the_biggest_room(self):
        self.assertGreaterEqual(len(self.content("split_the_room")["starts"]), 32)
        for scale in self.content("same_wave")["scales"]:
            self.assertEqual(len(scale), 2)


class FullGameTests(unittest.TestCase):
    def finish(self, game, count, extra=0):
        party = Party(count)
        self.assertEqual(party.start(game), {"ok": True}, game)
        for i in range(extra):
            party.join(f"Fan{i}")
        party.auto_play(limit=12000, mixed=True)
        self.assertTrue(party.room.slide.final, game)
        self.assertEqual(party.room.store.leaderboard()["games_played"], 1)
        return party

    def test_smallest_and_biggest(self):
        for game in NEW:
            for count in (GAMES[game].min_players, GAMES[game].max_players):
                with self.subTest(game=game, players=count):
                    party = self.finish(game, count)
                    self.assertGreater(max(party.room.game.scores.values()), 0)

    def test_with_people_watching(self):
        for game in NEW:
            with self.subTest(game=game):
                party = self.finish(game, GAMES[game].min_players, extra=2)
                self.assertEqual(len(party.room.game.scores), GAMES[game].min_players)

    def test_a_silent_player_never_stops_the_game(self):
        for game in NEW:
            with self.subTest(game=game):
                party = Party(GAMES[game].min_players + 1)
                party.start(game)
                party.away = {"P1"}
                party.auto_play(limit=12000, mixed=True)
                self.assertTrue(party.room.slide.final)

    def test_nobody_answers_anything(self):
        for game in NEW + ["caption_battle", "charades"]:
            with self.subTest(game=game):
                party = Party(GAMES[game].min_players)
                party.start(game)
                for _ in range(400):
                    party.run(20, step=1.0)
                    if party.room.slide is None or party.room.slide.final:
                        break
                self.assertEqual(party.room.notice, "")
                self.assertTrue(party.room.slide and party.room.slide.final, game)

    def test_resume_in_the_middle(self):
        for game in NEW:
            with self.subTest(game=game):
                party = Party(GAMES[game].min_players + 1)
                party.start(game)
                step = {"who_said_it": "question", "odd_one_out": "round", "split_the_room": "round",
                        "fake_facts": "round"}.get(game, "turn")
                party.auto_play(limit=12000, mixed=True, stop=lambda room: room.game.progress.get(step) == 2)
                scores = dict(party.room.game.scores)
                again = Party(0, folder=party.folder)
                again.tokens = dict(party.tokens)
                self.assertEqual(again.room.host("resume"), {"ok": True})
                self.assertEqual(again.room.game.progress[step], 2)
                self.assertEqual(again.room.game.scores, scores)
                again.auto_play(limit=12000, mixed=True)
                self.assertTrue(again.room.slide.final)


class SecretTests(unittest.TestCase):
    def test_faker_and_word_stay_off_other_screens(self):
        party = Party(5)
        party.start("odd_one_out")
        play_until(party, "LOOK AT YOUR PHONE")
        screens = {name: party.view(name)["screen"]["big"] for name in party.tokens}
        fakers = [n for n, big in screens.items() if big == "YOU ARE THE FAKER"]
        self.assertEqual(len(fakers), 1)
        word = next(big for big in screens.values() if big != "YOU ARE THE FAKER")
        for stop in ("LOOK AT YOUR PHONE", "ONE-WORD CLUE", "WHO IS FAKING?", "VOTE"):
            play_until(party, stop)
            tv = json.dumps(party.room.tv_state())
            self.assertNotIn(word, tv, stop)
            self.assertNotIn("faker is", tv.lower())
            self.assertNotIn(word, json.dumps(party.view(fakers[0])), stop)
            for name in party.tokens:
                if name not in fakers:
                    self.assertNotIn("You are the faker", json.dumps(party.view(name)), stop)

    def test_the_faker_is_not_told_the_word_by_the_clue_check(self):
        party = Party(4)
        party.start("odd_one_out")
        play_until(party, "LOOK AT YOUR PHONE")
        screens = {name: party.view(name)["screen"]["big"] for name in party.tokens}
        faker = next(n for n, big in screens.items() if big == "YOU ARE THE FAKER")
        word = next(big for big in screens.values() if big != "YOU ARE THE FAKER").split()[0]
        play_until(party, "ONE-WORD CLUE")
        party.act(faker, {"kind": "text", "key": "oo-1", "value": word})
        self.assertEqual(party.view(faker)["screen"]["type"], "wait")

    def test_target_is_only_on_the_clue_givers_phone(self):
        party = Party(4)
        party.start("same_wave")
        play_until(party, "IS THINKING")
        giver = party.room.player_name(next(iter(party.room.slide.need)))
        self.assertIn("target", party.view(giver)["screen"]["meter"])
        for stop in ("IS THINKING", "WHERE IS IT?"):
            play_until(party, stop)
            self.assertNotIn('"target"', json.dumps(party.room.tv_state()))
            for name in party.tokens:
                if name != giver:
                    self.assertNotIn('"target"', json.dumps(party.view(name)))

    def test_writer_is_hidden_until_the_reveal(self):
        party = Party(4)
        party.start("who_said_it")
        play_until(party, "WHO WROTE THIS?")
        self.assertNotIn("WROTE IT", json.dumps(party.room.tv_state()))
        types = {party.view(name)["screen"]["type"] for name in party.tokens}
        self.assertEqual(types, {"choice"})          # the writer's phone looks busy too


class FakeFactsTests(unittest.TestCase):
    def test_truth_is_refused_and_own_lie_is_hidden(self):
        party = Party(3)
        party.start("fake_facts")
        play_until(party, "WRITE A LIE")
        blanked = party.view("P1")["screen"]["text"]
        fact = next(f for f in party.room.game.content["facts"] if f["text"].replace("____", "________") == blanked)
        key = party.view("P1")["screen"]["key"]
        party.act("P1", {"kind": "text", "key": key, "value": fact["answer"]})
        self.assertIn("truth", party.view("P1")["screen"]["problem"])
        for name, lie in (("P1", "Zebra juice"), ("P2", "zebra juice!"), ("P3", "Nothing at all")):
            party.act(name, {"kind": "text", "key": key, "value": lie})
        party.run(1.2)
        self.assertEqual(title(party), "WHICH ONE IS TRUE?")
        texts = [c["text"] for c in party.room.slide.tv_view()["cards"]]
        self.assertEqual(texts.count("ZEBRA JUICE"), 1)
        self.assertEqual(len(texts), 4)
        for name in ("P1", "P2"):
            labels = [o["label"] for o in party.view(name)["screen"]["options"]]
            self.assertNotIn("ZEBRA JUICE", labels)
        pick = next(o["id"] for o in party.view("P3")["screen"]["options"] if o["label"] == "ZEBRA JUICE")
        party.act("P3", {"kind": "pick", "value": pick})
        for name in ("P1", "P2"):
            right = next(o["id"] for o in party.view(name)["screen"]["options"] if o["label"] == fact["answer"].upper())
            party.act(name, {"kind": "pick", "value": right})
        party.run(1.2)
        party.run(5)
        scores = party.room.game.scores
        self.assertEqual([scores[party.pid(n)] for n in ("P1", "P2", "P3")], [750, 750, 0])


class LateTapTests(unittest.TestCase):
    def test_a_tap_for_an_old_slide_is_ignored(self):
        party = Party(4)
        party.start("room_poll")
        play_until(party, "ANSWER IN SECRET")
        old = party.view("P1")["sid"]
        party.room.host("skip")
        party.act("P1", {"kind": "pick", "value": "yes", "sid": old})
        party.act("P1", {"kind": "slide", "key": "rp", "value": 10, "sid": old})
        self.assertFalse(party.room.slide.done)

    def test_silly_dial_values_are_ignored(self):
        party = Party(4)
        party.start("room_poll")
        play_until(party, "WHAT PERCENT")
        guesser = party.room.player_name(next(iter(party.room.slide.need)))
        for value in (-1, 101, "50", None, True, float("nan"), [5]):
            party.act(guesser, {"kind": "slide", "key": "rp", "value": value})
        self.assertFalse(party.room.slide.done)
        party.act(guesser, {"kind": "drag", "key": "rp", "value": 71})
        self.assertIn("71%", party.room.slide.tv_view()["meter"]["caption"])


if __name__ == "__main__":
    unittest.main()

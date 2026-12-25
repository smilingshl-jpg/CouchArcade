"""The shared app: joining, dropping out and coming back, timers, pause, resume, leaderboard."""

import tempfile
import unittest
from unittest import mock

from arcade.games import GAMES
from arcade.games.base import Game, Slide, clean_text, wait
from arcade.room import AWAY_AFTER, MAX_PLAYERS, PALETTE
from arcade.store import Store
from tests.helpers import Party


class JoinTests(unittest.TestCase):
    def test_join_gives_token_and_colour(self):
        party = Party()
        result = party.join("Maya")
        self.assertIn("token", result)
        self.assertIn(result["color"], PALETTE)
        self.assertEqual(party.view("Maya")["me"]["name"], "Maya")

    def test_name_is_cleaned_and_limited(self):
        party = Party()
        self.assertEqual(party.join("   ")["error"], "Type a name first.")
        result = party.join("  A very long name indeed  ")
        self.assertEqual(result["name"], "A very long")
        self.assertEqual(clean_text("a\x00b\n\tc   d", 80), "ab c d")

    def test_same_name_while_connected_is_refused(self):
        party = Party(1)
        self.assertIn("taken", party.room.join_player("p1")["error"])

    def test_away_player_can_take_seat_back_by_name(self):
        party = Party(3)
        old_token, pid = party.tokens["P2"], party.pid("P2")
        party.away.add("P2")
        party.run(AWAY_AFTER + 1)
        self.assertEqual(party.room.join_player("p2"), {"need": "reclaim", "name": "P2"})
        result = party.room.join_player("p2", reclaim=True)
        self.assertNotEqual(result["token"], old_token)
        self.assertEqual(party.room.by_token[result["token"]].id, pid)        # same seat
        self.assertIsNone(party.room.poll(old_token, 0, hold=0))              # old phone is out
        self.assertEqual(len(party.room.players), 3)

    def test_room_is_full_at_sixteen(self):
        party = Party(MAX_PLAYERS)
        self.assertIn("full", party.join("Extra")["error"])

    def test_unknown_token(self):
        party = Party(1)
        self.assertIsNone(party.room.poll("nope", 0, hold=0))
        self.assertIsNone(party.room.action("nope", "x", {"kind": "pick"}))

    def test_long_away_player_is_removed_outside_a_game(self):
        party = Party(2)
        party.away.add("P2")
        party.run(301, step=1.0)
        self.assertEqual([p.name for p in party.room.players.values()], ["P1"])


class TinyGame(Game):
    """A two-slide game used to test the engine itself."""
    id = "caption_battle"       # borrows real content so it can load
    name = "Tiny"
    min_players = 2
    max_players = 4

    def flow(self):
        answers = {}

        def act(player, data):
            answers[player.id] = data.get("value")
            slide.done.add(player.id)

        slide = Slide({"title": "ANSWER"}, seconds=30, phone=lambda p: wait(), on_action=act, need=self.players)
        yield slide
        self.answers = answers
        for pid in answers:
            self.award(pid, 100)
        yield Slide({"title": "AFTER"}, seconds=5)
        yield from self.finale()


def tiny_party(count):
    party = Party(count)
    party.run(0.2)
    room = party.room
    room.game = TinyGame(room, list(room.players), [], room.rng)
    room.flow = room.game.flow()
    room.screen = "game"
    with room.lock:
        room._advance()
    return party


class EngineTests(unittest.TestCase):
    def test_slide_ends_early_when_everyone_is_done(self):
        party = tiny_party(3)
        for name in party.tokens:
            party.act(name, {"kind": "pick", "value": "x"})
        party.run(1.0)
        self.assertEqual(party.room.slide.tv_view()["title"], "AFTER")

    def test_slide_waits_for_timer_when_someone_has_not_answered(self):
        party = tiny_party(3)
        party.act("P1", {"kind": "pick", "value": "x"})
        party.run(20)
        self.assertEqual(party.room.slide.tv_view()["title"], "ANSWER")
        party.run(11)
        self.assertEqual(party.room.slide.tv_view()["title"], "AFTER")

    def test_away_player_does_not_hold_the_room_up(self):
        party = tiny_party(3)
        party.away.add("P3")
        party.act("P1", {"kind": "pick", "value": "x"})
        party.act("P2", {"kind": "pick", "value": "x"})
        party.run(10)                       # P3 only just dropped: the room gives them a moment
        self.assertEqual(party.room.slide.tv_view()["title"], "ANSWER")
        party.run(12)                       # gone for 20 seconds: carry on without them
        self.assertEqual(party.room.slide.tv_view()["title"], "AFTER")

    def test_timer_gets_one_grace_extension_for_a_recent_drop(self):
        party = tiny_party(3)
        party.act("P1", {"kind": "pick", "value": "x"})
        party.act("P2", {"kind": "pick", "value": "x"})
        party.run(22)                       # P3 still connected, not answered
        party.away.add("P3")                # drops 8 seconds before the end
        party.run(8.4)
        slide = party.room.slide
        self.assertEqual(slide.tv_view()["title"], "ANSWER")
        self.assertTrue(slide.graced)
        party.run(7)                        # the extension is only given once
        self.assertEqual(party.room.slide.tv_view()["title"], "AFTER")

    def test_dropped_player_can_come_back_and_answer(self):
        party = tiny_party(3)
        party.away.add("P3")
        party.run(AWAY_AFTER + 2)
        self.assertFalse(party.room.is_connected(party.pid("P3")))
        party.away.discard("P3")
        party.run(0.4)
        party.act("P3", {"kind": "pick", "value": "back"})
        self.assertEqual(party.room.slide.done, {party.pid("P3")})

    def test_game_waits_when_too_few_players_are_connected(self):
        party = tiny_party(2)
        party.away.add("P2")
        party.run(AWAY_AFTER + 1)
        self.assertTrue(party.room.waiting)
        before = party.room.remaining
        party.run(60)                       # the timer is frozen
        self.assertEqual(party.room.remaining, before)
        self.assertEqual(party.room.slide.tv_view()["title"], "ANSWER")
        party.away.discard("P2")
        party.run(0.4)
        self.assertFalse(party.room.waiting)

    def test_pause_freezes_the_timer_and_skip_moves_on(self):
        party = tiny_party(2)
        party.room.host("pause")
        before = party.room.remaining
        party.run(50)
        self.assertEqual(party.room.remaining, before)
        party.room.host("pause")
        party.room.host("skip")
        self.assertEqual(party.room.slide.tv_view()["title"], "AFTER")

    def test_same_action_id_is_only_counted_once(self):
        party = tiny_party(2)
        party.act("P1", {"kind": "pick", "value": "first"}, action_id="same")
        party.act("P1", {"kind": "pick", "value": "second"}, action_id="other")
        result = party.act("P1", {"kind": "pick", "value": "first"}, action_id="same")   # a retry
        self.assertTrue(result["repeat"])
        party.act("P2", {"kind": "pick", "value": "x"})
        party.run(1.0)
        self.assertEqual(party.room.game.answers[party.pid("P1")], "second")

    def test_winner_gets_a_win_and_ties_share(self):
        party = tiny_party(3)
        party.act("P1", {"kind": "pick", "value": "x"})
        party.act("P2", {"kind": "pick", "value": "x"})
        party.run(40)
        self.assertTrue(party.room.slide.final)
        board = party.room.store.leaderboard()
        self.assertEqual({row["name"]: row["wins"] for row in board["leaders"]}, {"P1": 1, "P2": 1})
        self.assertEqual(board["games_played"], 1)
        self.assertEqual(party.room.tv_state()["leaders"], board["leaders"])

    def test_final_slide_waits_then_back_to_games(self):
        party = tiny_party(2)
        party.act("P1", {"kind": "pick", "value": "x"})
        party.run(200)
        self.assertTrue(party.room.slide.final)
        self.assertEqual(party.view("P1")["screen"]["type"], "choice")      # first phone chooses
        self.assertEqual(party.view("P2")["screen"]["type"], "info")
        party.act("P2", {"kind": "pick", "value": "menu"})                   # not the first phone: ignored
        self.assertEqual(party.room.screen, "game")
        party.act("P1", {"kind": "pick", "value": "menu"})
        self.assertEqual(party.room.screen, "cabinet")

    def test_someone_joining_mid_game_watches_as_audience(self):
        party = tiny_party(2)
        party.join("Late")
        self.assertIn(party.pid("Late"), party.room.game.audience)
        self.assertNotIn(party.pid("Late"), party.room.game.players)

    def test_address_change_shows_a_notice(self):
        party = Party(1)
        party.room.set_hosts(["10.0.0.5"], 8090)
        self.assertEqual(party.room.tv_state()["join"], "10.0.0.5:8090")
        self.assertEqual(party.room.notice, "")
        party.room.set_hosts(["10.0.0.9", "192.168.1.4"], 8090)
        state = party.room.tv_state()
        self.assertEqual(state["join"], "10.0.0.9:8090")
        self.assertEqual(state["alts"], ["192.168.1.4:8090"])
        self.assertIn("address changed", state["notice"])


class HostTests(unittest.TestCase):
    def test_start_needs_enough_players(self):
        party = Party(2)
        self.assertIn("at least 3", party.start()["error"])
        self.assertEqual(party.room.screen, "lobby")

    def test_coming_soon_game_cannot_open(self):
        party = Party(3)
        party.room.host("select", {"game": "charades"})
        with mock.patch.object(GAMES["charades"], "ready", False):
            party.room.host("lobby")
        self.assertEqual(party.room.screen, "cabinet")

    def test_first_phone_can_start_from_the_lobby(self):
        party = Party(3)
        party.run(0.2)
        party.room.host("lobby")
        self.assertEqual(party.view("P1")["screen"]["options"][0]["id"], "start")
        self.assertEqual(party.view("P2")["screen"]["type"], "wait")
        party.act("P2", {"kind": "pick", "value": "start"})
        self.assertEqual(party.room.screen, "lobby")
        party.act("P1", {"kind": "pick", "value": "start"})
        self.assertEqual(party.room.screen, "game")

    def test_kick_and_end_game(self):
        party = Party(4)
        party.start()
        party.room.host("kick", {"id": party.pid("P4")})
        self.assertEqual(len(party.room.players), 3)
        party.room.host("end")
        self.assertEqual(party.room.screen, "cabinet")
        self.assertIsNone(party.room.game)


class StoreTests(unittest.TestCase):
    def test_wins_ignore_capitals_and_can_be_reset(self):
        store = Store(tempfile.mkdtemp(prefix="arcade-test-"))
        store.record_game(["Maya"])
        store.record_game(["maya", "Leo"])
        store.record_game([])
        board = store.leaderboard()
        self.assertEqual([(r["name"], r["wins"]) for r in board["leaders"]], [("maya", 2), ("Leo", 1)])
        self.assertEqual(board["games_played"], 3)
        store.reset_leaderboard()
        self.assertEqual(store.leaderboard(), {"leaders": [], "games_played": 0})

    def test_broken_file_does_not_crash(self):
        store = Store(tempfile.mkdtemp(prefix="arcade-test-"))
        store.wins_file.write_text("{not json", encoding="utf-8")
        self.assertEqual(store.leaderboard()["leaders"], [])
        store.resume_file.write_text("[]", encoding="utf-8")
        self.assertIsNone(store.load_resume())


if __name__ == "__main__":
    unittest.main()

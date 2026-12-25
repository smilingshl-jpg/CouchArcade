"""Sketch Chain and Art Auction."""

import json
import unittest

from arcade.games.art_auction import FIRST_BID_SECONDS, START_MONEY, STEP, VALUES, drawings_each
from arcade.games.base import load_content
from arcade.games.sketch_chain import kind_of
from tests.helpers import DOODLE, Party


class GameParty(Party):
    def __init__(self, count, game, **kw):
        super().__init__(count, **kw)
        self.start(game)
        self.game = self.room.game
        self.skip()

    def skip(self):
        self.room.host("skip")

    def tv(self):
        return self.room.tv_state()["slide"]

    def say(self, name, text):
        self.act(name, {"kind": "text", "key": self.view(name)["screen"]["key"], "value": text})

    def draw(self, name):
        self.act(name, {"kind": "draw", "key": self.view(name)["screen"]["key"], "value": DOODLE})

    def resumed(self):
        again = Party(folder=self.folder)
        again.tokens = dict(self.tokens)
        again.run(0.2)
        assert again.room.host("resume") == {"ok": True}
        return again


class SketchTests(unittest.TestCase):
    def test_order_of_pages(self):
        self.assertEqual([kind_of(i) for i in range(6)], ["write", "draw", "guess", "draw", "guess", "draw"])
        self.assertGreaterEqual(len(load_content("sketch_chain")["ideas"]), 30)

    def test_everyone_gets_a_different_chain_and_never_their_own(self):
        party = GameParty(6, "sketch_chain")
        held = {name: [] for name in party.tokens}
        for name in party.tokens:
            party.say(name, f"sentence by {name}")
        party.run(1.2)
        texts = {name: party.view(name)["screen"]["text"] for name in party.tokens}
        self.assertEqual(len(set(texts.values())), 6)
        for name, text in texts.items():
            self.assertNotEqual(text, f"sentence by {name}")
        party.auto_play(mixed=True, stop=lambda room: "CHAIN" in room.slide.tv_view()["tag"])
        for chain in party.game.chains:
            self.assertEqual(len({page["by"] for page in chain}), 6)
        self.assertEqual(held, {name: [] for name in party.tokens})

    def test_missing_pages_do_not_break_a_chain(self):
        party = GameParty(4, "sketch_chain")
        party.say("P1", "A cow on a bus")
        party.skip()                                    # three people wrote nothing
        self.assertTrue(all(chain[0]["text"] for chain in party.game.chains))
        party.draw("P2")
        party.skip()
        texts = [party.view(name)["screen"] for name in party.tokens]
        self.assertEqual(sum("img" in screen for screen in texts), 1)
        self.assertEqual(sum("got lost" in screen["text"] for screen in texts), 3)
        party.skip()                                    # nobody described anything
        self.assertEqual({party.view(name)["screen"]["type"] for name in party.tokens}, {"draw"})
        party.auto_play(mixed=True)
        self.assertTrue(party.room.slide.final)

    def test_votes(self):
        party = GameParty(4, "sketch_chain")
        party.auto_play(mixed=True, stop=lambda room: "FAVOURITE" in room.slide.tv_view()["title"])
        chain = party.game.chains[0]
        voter, target = party.room.player_name(chain[0]["by"]), chain[1]["by"]
        options = [o["id"] for o in party.view(voter)["screen"]["options"]]
        self.assertEqual(sorted(options), ["1", "2", "3"])          # not their own page
        party.act(voter, {"kind": "pick", "value": "0"})
        party.act(voter, {"kind": "pick", "value": "1"})
        party.skip()
        self.assertEqual(party.game.scores[target], 100)
        self.assertEqual(sum(party.game.scores.values()), 100)

    def test_resume_keeps_the_drawings(self):
        party = GameParty(4, "sketch_chain")
        party.auto_play(mixed=True, stop=lambda room: room.game.step == 2)
        again = party.resumed()
        self.assertEqual(again.room.game.chains, party.game.chains)
        screen = again.view("P1")["screen"]
        self.assertIn(screen["img"][len("/drawing/"):-4], again.room.drawings)
        again.auto_play(mixed=True)
        self.assertTrue(again.room.slide.final)

    def test_full_games(self):
        for count in (5, 10):
            party = GameParty(count, "sketch_chain")
            party.auto_play(mixed=True, limit=8000)
            self.assertTrue(party.room.slide.final)


class AuctionTests(unittest.TestCase):
    def at_the_auction(self, count=3):
        party = GameParty(count, "art_auction")
        for _ in range(drawings_each(count)):
            for name in party.tokens:
                party.draw(name)
            party.run(1.2)
        self.assertTrue(party.tv()["tag"].startswith("LOT 1"), party.tv()["tag"])
        artist = party.room.player_name(party.game.art[0]["by"])
        return party, artist, [name for name in party.tokens if name != artist]

    def bid(self, party, name, key=None):
        price = party.game.room.slide.tv_view()["body"]
        shown = "0" if price.startswith("Starts") else price.split(" ")[0].strip("$").replace(",", "")
        party.act(name, {"kind": "pick", "value": "bid", "key": key or shown})

    def test_enough_values_and_prompts(self):
        self.assertEqual([drawings_each(n) for n in (3, 5, 6, 8)], [2, 2, 1, 1])
        self.assertGreaterEqual(len(VALUES), 10)
        prompts = load_content("art_auction")["prompts"]
        self.assertEqual(len(set(prompts)), len(prompts))
        self.assertGreaterEqual(len(prompts), 50)

    def test_bidding(self):
        party, artist, (a, b) = self.at_the_auction()
        self.bid(party, artist)
        self.assertEqual(party.tv()["body"], "Starts at $100")
        self.bid(party, a)
        self.bid(party, a)                                          # already winning
        self.assertEqual(party.tv()["body"], f"$100 · {a}")
        self.bid(party, b, key="0")                                 # tapped the old price, just too late
        self.assertEqual(party.tv()["body"], f"$100 · {a}")
        self.bid(party, b)
        party.skip()
        self.assertEqual(party.tv()["title"], f"SOLD TO {b}")
        money = party.game.money
        self.assertEqual((money[party.pid(b)], money[party.pid(artist)], money[party.pid(a)]),
                         (START_MONEY - 200, START_MONEY + 100, START_MONEY))

    def test_a_late_bid_adds_time(self):
        party, _, (a, b) = self.at_the_auction()
        party.run(FIRST_BID_SECONDS - 1)
        self.bid(party, a)
        party.run(4)
        self.assertTrue(party.tv()["tag"].startswith("LOT 1"))
        self.assertEqual(party.tv()["title"], party.game.art[0]["prompt"].upper())
        party.run(3)
        self.assertEqual(party.tv()["title"], f"SOLD TO {a}")

    def test_nobody_can_spend_more_than_they_have(self):
        party, _, (a, b) = self.at_the_auction()
        for i in range(60):
            self.bid(party, (a, b)[i % 2])
        party.skip()
        self.assertGreaterEqual(min(party.game.money.values()), 0)
        self.assertEqual(party.game.art[0]["paid"], START_MONEY)

    def test_tips_are_secret_and_never_your_own(self):
        party, artist, others = self.at_the_auction(4)
        for pid, tips in party.game.tips.items():
            self.assertEqual(len(tips), 2)
            for i in tips:
                self.assertNotEqual(party.game.art[i]["by"], pid)
        value = f"${party.game.art[0]['value']:,}"
        self.assertNotIn(value, json.dumps(party.tv(), ensure_ascii=False))
        for name in party.tokens:
            told = 0 in party.game.tips[party.pid(name)]
            self.assertEqual(party.view(name)["screen"].get("peek", {}).get("word") == value, told)

    def test_score_is_money_plus_real_value(self):
        party, artist, (a, b) = self.at_the_auction()
        worth = party.game.art[0]["value"]
        self.bid(party, a)
        while not party.room.slide.final:
            party.skip()
        self.assertEqual(party.game.scores[party.pid(a)], START_MONEY - STEP + worth)
        self.assertEqual(party.game.scores[party.pid(artist)], START_MONEY + STEP // 2)
        self.assertIn("$", party.tv()["cards"][0]["sub"])

    def test_no_drawings_at_all(self):
        party = GameParty(3, "art_auction")
        party.skip()
        party.skip()
        self.assertEqual(party.tv()["title"], "NO WINNER")

    def test_resume(self):
        party, _, (a, b) = self.at_the_auction()
        self.bid(party, a)
        party.skip()
        party.skip()
        again = party.resumed()
        new, old = again.room.game, party.game
        self.assertEqual((new.art, new.money, new.tips, new.lot), (old.art, old.money, old.tips, 1))
        again.auto_play(mixed=True)
        self.assertTrue(again.room.slide.final)

    def test_full_games(self):
        for count in (3, 5, 8):
            party = GameParty(count, "art_auction")
            party.auto_play(mixed=True, limit=8000)
            self.assertTrue(party.room.slide.final)


if __name__ == "__main__":
    unittest.main()

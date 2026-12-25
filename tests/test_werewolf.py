"""Werewolf: rules, secrets, dropped phones and full games."""

import json
import unittest

from arcade.games.werewolf import DOCTOR, NOBODY, SEER, VILLAGER, WOLF, most_votes, wolf_count
from tests.helpers import Party


class WolfParty(Party):
    """Players P1, P2... with roles the test picks: "WWSDVV" makes P1 and P2 wolves, P3 the seer and so on."""

    def __init__(self, roles, **kw):
        super().__init__(len(roles), **kw)
        self.start("werewolf")
        letters = {"W": WOLF, "S": SEER, "D": DOCTOR, "V": VILLAGER}
        self.game = self.room.game
        self.game.deal = lambda: setattr(self.game, "roles", {
            self.pid(f"P{i + 1}"): letters[letter] for i, letter in enumerate(roles)})
        self.skip()                                     # how to play
        self.skip()                                     # look at your role

    def skip(self):
        self.room.host("skip")

    def tv(self):
        return self.room.tv_state()["slide"]

    def pick(self, name, target):
        value = target if target in (NOBODY, "ok", "vote") else str(self.pid(target))
        return self.act(name, {"kind": "pick", "value": value})

    def night(self, **picks):
        """P1="P5" means P1 taps P5. Then the night ends and the TV shows the morning."""
        for name, target in picks.items():
            self.pick(name, target)
        self.skip()

    def day(self, **votes):
        """From the morning news to the result of the vote."""
        self.skip()
        self.skip()
        for name, target in votes.items():
            self.pick(name, target)
        self.skip()


class RuleTests(unittest.TestCase):
    def test_wolf_count(self):
        self.assertEqual([wolf_count(n) for n in (6, 7, 11, 12, 16)], [1, 2, 2, 3, 3])

    def test_most_votes(self):
        self.assertEqual(most_votes({1: 5, 2: 5, 3: 1}), 5)
        self.assertIsNone(most_votes({1: 5, 2: 1}))
        self.assertIsNone(most_votes({}))
        self.assertEqual(most_votes({1: NOBODY, 2: NOBODY, 3: 1}), NOBODY)

    def test_deal(self):
        for count in (6, 9, 16):
            party = Party(count)
            party.start("werewolf")
            party.room.host("skip")
            roles = list(party.room.game.roles.values())
            self.assertEqual((roles.count(WOLF), roles.count(SEER), roles.count(DOCTOR)), (wolf_count(count), 1, 1))


class NightTests(unittest.TestCase):
    def test_nobody_is_taken_on_the_first_night(self):
        party = WolfParty("WWSDVVV")
        party.night(P1="P5", P2="P5")
        self.assertEqual(party.tv()["title"], "THE SUN COMES UP")
        self.assertEqual(len(party.game.living()), 7)

    def second_night(self, roles="WWSDVVVV"):
        party = WolfParty(roles)
        party.night()
        party.day()                                     # nobody votes, so nobody goes
        self.assertEqual(party.tv()["title"], "NOBODY IS OUT")
        party.skip()
        self.assertEqual(party.tv()["tag"], "NIGHT 2")
        return party

    def test_the_pack_takes_someone(self):
        party = self.second_night()
        party.night(P1="P5", P2="P5", P4="P6")
        self.assertEqual(party.tv()["title"], "P5 IS GONE")
        self.assertIn("villager", party.tv()["body"])

    def test_the_doctor_saves_but_not_twice_in_a_row(self):
        party = self.second_night()
        party.night(P1="P5", P2="P5", P4="P5")
        self.assertEqual(party.tv()["title"], "EVERYONE IS SAFE")
        party.day()
        party.skip()
        self.assertNotIn(str(party.pid("P5")), [o["id"] for o in party.view("P4")["screen"]["options"]])
        party.pick("P4", "P5")                          # a cheating phone tries it anyway
        party.night(P1="P5", P2="P5")
        self.assertEqual(party.tv()["title"], "P5 IS GONE")

    def test_the_night_waits_for_the_pack_to_agree(self):
        party = self.second_night()
        for name in ("P3", "P4", "P5", "P6", "P7", "P8"):
            party.pick(name, "P1")
        party.pick("P1", "P5")
        party.pick("P2", "P6")
        party.run(3)
        self.assertEqual(party.tv()["tag"], "NIGHT 2")
        self.assertEqual({c["sub"] for c in party.tv()["cards"]}, {"Done"})     # the TV must not show who is arguing
        self.assertIn("P2 picked P6", party.view("P1")["screen"]["peek"]["hint"])
        party.pick("P2", "P5")
        party.run(2)
        self.assertEqual(party.tv()["title"], "P5 IS GONE")

    def test_a_split_pack_still_takes_one_of_the_two(self):
        party = self.second_night()
        party.night(P1="P5", P2="P6")
        self.assertIn(party.tv()["title"], ("P5 IS GONE", "P6 IS GONE"))

    def test_sleepy_wolves_cannot_stall_the_game(self):
        party = self.second_night()
        party.night()
        self.assertTrue(party.tv()["title"].endswith("IS GONE"))
        self.assertEqual(len(party.game.pack()), 2)

    def test_the_pack_cannot_take_each_other(self):
        party = self.second_night()
        party.pick("P1", "P2")
        party.night(P2="P5")
        self.assertEqual(party.tv()["title"], "P5 IS GONE")

    def test_the_seer_learns_one_person_a_night(self):
        party = WolfParty("WWSDVVV")
        party.pick("P3", "P5")
        self.assertNotIn("P5 is", party.view("P3")["screen"]["peek"]["hint"])
        party.night(P3="P1")                            # changed their mind: only the last tap counts
        self.assertEqual(party.view("P3")["screen"]["peek"]["hint"], "P1 is a WEREWOLF.")


class DayTests(unittest.TestCase):
    def test_voting_out_the_last_wolf_wins_it(self):
        party = WolfParty("WSDVVV")
        party.night(P4="P1")
        party.day(P2="P1", P3="P1", P4="P5", P1="P5", P5="P1")
        self.assertEqual((party.tv()["title"], party.tv()["body"]), ("P1 IS OUT", "They were a WEREWOLF"))
        party.skip()
        self.assertEqual(party.tv()["title"], "THE VILLAGE WINS")
        self.assertIn("Sharpest nose: P4", party.tv()["footer"])
        self.assertEqual({row["name"] for row in party.room.board["leaders"]}, {"P2", "P3", "P4", "P5", "P6"})
        self.assertIn("You lost", party.view("P1")["screen"]["text"])
        party.act("P1", {"kind": "pick", "value": "again"})
        self.assertEqual(party.room.game.id, "werewolf")
        self.assertEqual(party.room.game.roles, {})

    def test_wolves_win_when_they_match_the_rest(self):
        party = WolfParty("WWSDVVV")
        party.night()
        party.day(P1="P3", P2="P3", P4="P3")
        party.skip()
        party.night(P1="P4", P2="P4")
        self.assertIsNone(party.game.winner())
        party.day(P1="P5", P2="P5", P6="P5")
        party.skip()
        self.assertEqual(party.tv()["title"], "THE WEREWOLVES WIN")
        self.assertEqual({row["name"] for row in party.room.board["leaders"]}, {"P1", "P2"})

    def test_a_tie_or_nobody_keeps_everyone(self):
        party = WolfParty("WWSDVVV")
        party.night()
        party.day(P1="P3", P2="P4")
        self.assertEqual(party.tv()["body"], "The vote was a tie")
        party = WolfParty("WWSDVVV")
        party.night()
        party.day(P1=NOBODY, P2=NOBODY, P3="P1")
        self.assertEqual(party.tv()["body"], "The village chose to wait")
        self.assertEqual(len(party.game.living()), 7)

    def test_people_who_are_out_cannot_vote(self):
        party = WolfParty("WWSDVVVV")
        party.night()
        party.day(P1="P8", P2="P8", P3="P8")
        party.skip()
        self.assertEqual(party.view("P8")["screen"]["type"], "wait")
        party.pick("P8", "P1")
        party.night(P1="P7", P2="P7")
        party.day(P8="P1")
        self.assertEqual(party.tv()["body"], "No votes were cast")


class SecretTests(unittest.TestCase):
    def visible(self, party, viewers):
        """Everything these phones and the TV show, except each phone's own secret card."""
        shown = [party.room.tv_state()["slide"]]
        for name in viewers:
            screen = dict(party.view(name)["screen"])
            screen.pop("peek", None)
            shown.append(screen)
        return json.dumps(shown)

    def test_no_screen_gives_a_role_away(self):
        """Swap two people's roles: nobody else's screen, and nothing on the TV, may change."""
        party = WolfParty("WSDVVVV")                    # one wolf, so no pack to keep informed
        party.join("Late")
        others = ["P2", "P3", "P5", "P6", "P7", "Late"]
        a, b = party.pid("P1"), party.pid("P4")
        tags = set()
        for _ in range(12):
            if len(party.game.living()) < 7:                # people who are out do see the roles
                break
            tags.add(party.tv()["title"])
            roles = party.game.roles
            before = self.visible(party, others)
            secrets = [party.view(n)["screen"].get("peek") for n in others]
            party.game.roles = {**roles, a: roles[b], b: roles[a]}
            self.assertEqual(self.visible(party, others), before)
            self.assertEqual([party.view(n)["screen"].get("peek") for n in others], secrets)
            party.game.roles = roles
            self.assertNotIn("peek", party.view("Late")["screen"])
            if party.tv()["title"] == "THE VILLAGE SLEEPS":
                self.assertEqual(party.view("P1")["screen"]["title"], party.view("P4")["screen"]["title"])
                self.assertEqual(party.view("P1")["screen"]["note"], party.view("P2")["screen"]["note"])
                for name in ("P1", "P5"):
                    party.pick(name, "P2" if party.game.night > 1 else "P6")
                party.pick("P2", "P5")
                party.pick("P3", "P2" if party.game.night > 1 else "P6")   # saved, so nobody is shown to be anything
            party.skip()
        self.assertGreaterEqual(len(tags), 6)

    def test_only_people_who_are_out_see_every_role(self):
        party = WolfParty("WWSDVVVV")
        party.night()
        party.day(P1="P8", P2="P8", P3="P8")
        party.skip()
        self.assertIn("P1: Werewolf", party.view("P8")["screen"]["peek"]["hint"])
        party.join("Late")
        for name in ("P1", "P3", "P5", "Late"):
            self.assertNotIn(": Werewolf", json.dumps(party.view(name)))


class DropTests(unittest.TestCase):
    def test_sleeping_phones_do_not_stop_the_game(self):
        party = WolfParty("WSDVVV")
        party.away = {"P2", "P3", "P4", "P5", "P6"}
        party.run(60)
        self.assertFalse(party.room.waiting)
        self.assertNotEqual(party.tv()["tag"], "NIGHT 1")

    def test_removing_the_last_wolf_ends_the_game(self):
        party = WolfParty("WSDVVV")
        party.room.host("kick", {"id": party.pid("P1")})
        party.skip()
        party.skip()
        self.assertEqual(party.tv()["title"], "THE VILLAGE WINS")
        self.assertNotIn("Someone", [row["name"] for row in party.room.board["leaders"]])

    def test_resume_keeps_everything(self):
        for stop_at in ("P5 IS GONE", "NIGHT 3"):
            party = WolfParty("WWSDVVVVV")
            party.night(P3="P1")
            party.day()
            party.skip()
            party.night(P1="P5", P2="P5", P4="P6", P3="P2")
            if stop_at == "NIGHT 3":
                party.day(P1="P7", P2="P7")
                party.skip()
            self.assertIn(stop_at, (party.tv()["title"], party.tv()["tag"]))
            again = Party(folder=party.folder)
            again.tokens = dict(party.tokens)
            again.run(0.2)
            self.assertEqual(again.room.host("resume"), {"ok": True})
            new, old = again.room.game, party.game
            self.assertIn(stop_at, (again.room.tv_state()["slide"]["title"], again.room.tv_state()["slide"]["tag"]))
            self.assertEqual((new.roles, new.living(), new.night, new.last_save, new.checks, new.noses),
                             (old.roles, old.living(), old.night, old.last_save, old.checks, old.noses))
            again.auto_play(mixed=True)
            self.assertIn("WIN", again.room.slide.tv_view()["title"])


class FullGameTests(unittest.TestCase):
    def test_plays_to_the_end(self):
        for count, seed in ((6, 1), (7, 2), (11, 3), (16, 4), (16, 5)):
            with self.subTest(count=count):
                party = Party(count, seed=seed)
                party.start("werewolf")
                party.auto_play(mixed=True, limit=6000)
                self.assertIn("WIN", party.room.slide.tv_view()["title"])

    def test_plays_to_the_end_when_nobody_taps(self):
        party = Party(8)
        party.start("werewolf")
        party.run(3600, step=0.5)
        self.assertIn("WIN", party.room.slide.tv_view()["title"])


if __name__ == "__main__":
    unittest.main()

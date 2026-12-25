"""Traitor Ship: everyone answers the same question, except the traitors, whose question is a bit different."""

from .base import (AMBER, PINK, TEAL, Slide, choice, draw_pad, drawing_value, peek, picked, plural, slider, slider_value,
                   text_box, text_value, wait, with_peek)
from .secret import SecretGame

CREW, TRAITOR = "crew", "traitor"
ROLE_NAME = {CREW: "Crew", TRAITOR: "Traitor"}
RED = "#ff7a8a"
TESTS = 5
ANSWER_MAX = 40
ANSWER_SECONDS = {"write": 45, "dial": 25, "draw": 70}
TASK = {"write": "WRITE YOUR ANSWER", "dial": "SET YOUR DIAL", "draw": "DRAW IT"}
NOBODY = "nobody"


def traitor_count(players):
    return 1 if players <= 6 else 2


def thrown_out(votes, aboard):
    """The one person more than half of the people aboard picked, or None."""
    for target in set(votes.values()):
        if target != NOBODY and sum(1 for v in votes.values() if v == target) * 2 > aboard:
            return target
    return None


class TraitorShip(SecretGame):
    id = "traitor_ship"
    name = "Traitor Ship"
    mono = "TS"
    badge = "#7fe0a1"
    meta = "4–10 players"
    pitch = "Everyone aboard answers the same question. The traitors get a slightly different one. Spot them in time."
    how = ("You are the crew of a spaceship, but someone aboard is a traitor.",
           "Each test asks everyone the same question. A traitor's question is a little different, so the answers may look odd.",
           "Talk it over and vote. More than half must agree to throw someone out of the airlock.")
    min_players = 4
    max_players = 10
    min_present = 2
    rest = "watch"
    minutes = 15
    wave = 2
    role_name = ROLE_NAME

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self.test = int(self.progress.get("test", 0))          # 0 = still looking at the roles
        self.kinds = list(self.progress.get("kinds", []))

    def save(self, test):
        self.test = test
        self.save_sides(test=test, kinds=list(self.kinds))

    def winner(self):
        """The side that has won, or None while the game is still open."""
        traitors = len(self.on_side(TRAITOR))
        crew = len(self.living()) - traitors
        if not traitors:
            return CREW
        return TRAITOR if traitors >= crew or self.test > TESTS else None

    def deal(self):
        order = list(self.players)
        self.rng.shuffle(order)
        count = traitor_count(len(order))
        self.roles = {pid: TRAITOR if i < count else CREW for i, pid in enumerate(order)}
        kinds = ["write", "dial", "draw"]
        self.rng.shuffle(kinds)
        self.kinds = (kinds * 2)[:TESTS]                        # never the same kind twice in a row

    def role_card(self, pid):
        if self.roles[pid] == CREW:
            return peek("CREW", "The whole crew gets the same question. A traitor gets a slightly different one.",
                        "YOU ARE", TEAL)
        others = [p for p in self.players if p != pid and self.roles[p] == TRAITOR]
        team = f" The other traitor is {self.names(others)}." if others else ""
        return peek("TRAITOR", f"Your question is a bit different from the crew's. Blend in.{team}", "YOU ARE", RED)

    # ---- the game ----
    def flow(self):
        if not self.roles:
            yield self.how_to_play()
            self.deal()
            self.save(0)
        if self.test == 0:
            count = len(self.on_side(TRAITOR))
            yield self.look_slide("WELCOME ABOARD", f"{plural(count, 'traitor')} on this ship. Everyone else is crew.",
                                  "space", "#7fe0a1")
            self.save(1)
        while not self.winner():
            yield from self.play_test()
        yield self.ending()

    def play_test(self):
        number, kind = self.test, self.kinds[self.test - 1]
        tag = f"TEST {number} OF {TESTS}"
        question = self.room.take_unused(self.id, kind, self.content[kind], 1)[0]
        asked = {CREW: question[0], TRAITOR: question[1]}
        key = f"ts-{number}"
        answers = {}

        # ---- answer in secret ----
        def answering(pid):
            prompt = asked[self.roles[pid]]
            if pid in answers:
                screen = wait("Sent", "Waiting for the others.", tag)
            elif kind == "write":
                screen = text_box(key, prompt, label=tag, placeholder="Your answer", max_len=ANSWER_MAX, auto=True)
            elif kind == "dial":
                screen = slider(key, prompt, label=tag, left=question[2], right=question[3])
            else:
                screen = draw_pad(key, prompt, label=tag)
            return with_peek(screen, self.role_card(pid))

        def answer_action(player, data):
            pid = player.id
            if pid not in self.living() or pid in answers:
                return
            if kind == "write":
                answer = text_value(data, key, ANSWER_MAX) or None
            elif kind == "dial":
                answer = slider_value(data, key)
            else:
                answer = drawing_value(data, key)
            if answer is not None:
                answers[pid] = answer
                slide.done.add(pid)

        slide = Slide(lambda: {"tag": tag, "title": TASK[kind], "mood": "space", "color": "#7fe0a1",
                               "body": "Your question is on your phone. Don't read it out loud.",
                               "cards": self.faces(lambda pid: "Done" if pid in answers else "Answering..."),
                               "cols": self.cols(), "footer": "Not everyone aboard has the same question."},
                      seconds=ANSWER_SECONDS[kind], phone=lambda p: self.screen_for(p, tag, answering),
                      on_action=answer_action, need=self.living())
        yield slide

        # ---- show the answers and talk ----
        aboard = self.living()
        cards, markers = [], []
        for pid in aboard:
            card = {"label": self.pname(pid), "color": self.pcolor(pid)}
            if pid not in answers:
                card.update(text="No answer", dim=True)
            elif kind == "draw":
                card["img"] = self.room.add_drawing(answers[pid])
            elif kind == "dial":
                card["text"] = str(answers[pid])
                markers.append({"pos": answers[pid], "initial": self.pname(pid)[:1].upper(), "name": self.pname(pid),
                                "color": self.pcolor(pid)})
            else:
                card["text"] = answers[pid]
            cards.append(card)
        cols = min(len(cards), 5) if kind != "write" else min(len(cards), 3 if len(cards) < 7 else 4)
        shown = {"tag": tag, "mood": "space", "bodyLabel": "THE CREW WAS ASKED" if kind != "draw" else "THE CREW HAD TO DRAW",
                 "body": asked[CREW], "cards": cards, "cols": cols, "compact": True}
        if kind == "dial":
            shown["meter"] = {"left": question[2], "right": question[3], "markers": markers}
        voting = number > 1

        def talking(pid):
            if pid in talk.done:
                screen = wait("Ready", "Waiting for the others.", tag)
            else:
                screen = choice([("ok", "READY TO VOTE" if voting else "READY")], title="Whose answer looks odd?", label=tag,
                                done="", text="Talk it over out loud. Ask people to explain their answer.")
            return with_peek(screen, self.role_card(pid))

        def talk_action(player, data):
            if player.id in self.living() and picked(data, ["ok"]):
                talk.done.add(player.id)

        talk = Slide(lambda: {**shown, "title": "WHOSE ANSWER LOOKS ODD?", "color": AMBER,
                              "footer": ("Talk it over, then vote. " if voting else "Talk it over. The first vote comes after test 2. ")
                              + f"{len(talk.done)} of {len(aboard)} ready."},
                     seconds=75 if voting else 40, phone=lambda p: self.screen_for(p, tag, talking), on_action=talk_action,
                     need=aboard)
        yield talk
        if not voting:
            self.save(number + 1)
            return

        # ---- the airlock ----
        votes = {}

        def targets(pid):
            return [p for p in self.living() if p != pid] + [NOBODY]

        def vote_screen(pid):
            options = [(t, "Nobody" if t == NOBODY else self.pname(t), "" if t == NOBODY else self.pcolor(t)) for t in targets(pid)]
            return with_peek(choice(options, title="Who goes out of the airlock?", label=tag, cols=2, done="",
                                    picked=str(votes[pid]) if pid in votes else None,
                                    note="More than half must pick the same person. You can change your vote until it ends."),
                             self.role_card(pid))

        def vote_action(player, data):
            if player.id in self.living():
                target = picked(data, targets(player.id))
                if target is not None:
                    votes[player.id] = target
                    vote.done.add(player.id)

        vote = Slide(lambda: {**shown, "title": "THE AIRLOCK VOTE", "color": RED,
                              "footer": f"{len(votes)} of {len(self.living())} votes in. More than half must pick the same person."},
                     seconds=30, phone=lambda p: self.screen_for(p, tag, vote_screen), on_action=vote_action, need=self.living())
        yield vote

        voters = self.living()
        votes = {pid: to for pid, to in votes.items() if pid in voters and (to in voters or to == NOBODY)}
        out = thrown_out(votes, len(voters))
        result = []
        for pid in voters:
            to = votes.get(pid)
            said = "Didn't vote" if to is None else "Voted nobody" if to == NOBODY else f"Voted {self.pname(to)}"
            result.append({"face": self.pcolor(pid), "text": self.pname(pid), "sub": said, "ring": PINK if pid == out else ""})
        if out:
            self.alive.remove(out)
            bad = self.roles[out] == TRAITOR
            title, color = f"{self.pname(out).upper()} IS OUT", TEAL if bad else PINK
            body = "They were a TRAITOR" if bad else "They were loyal CREW. Oops"
        else:
            title, color, body = "NOBODY GOES OUT", AMBER, "Not enough of you agreed"
        self.save(number + 1)

        def phone(player):
            if player.id == out:
                return self.out_screen(tag, "Whoosh! You're out")
            return self.screen_for(player, tag, lambda pid: with_peek(
                wait(title.title(), "See the votes on the TV.", tag), self.role_card(pid)))

        yield Slide({"tag": tag, "title": title, "color": color, "mood": "space", "body": body, "cards": result, "cols": self.cols(),
                     "footer": "" if number == TESTS else f"{plural(TESTS - number, 'test')} left before the ship lands."},
                    seconds=9, phone=phone)

    def ending(self):
        crew = self.winner() == CREW
        traitors = [pid for pid in self.players if self.roles[pid] == TRAITOR]
        winners = [pid for pid in self.players if (self.roles[pid] == CREW) == crew]
        many = len(traitors) > 1
        return self.team_finale(
            "THE CREW WINS" if crew else "THE TRAITORS WIN" if many else "THE TRAITOR WINS",
            ("The ship is safe. " if crew else "The ship is lost. ") + ("The traitors were " if many else "The traitor was ")
            + self.names(traitors) + ".",
            winners, self.final_faces(winners), self.cols(), color=TEAL if crew else RED, mood="space",
            text=lambda pid: "You were loyal crew." if self.roles[pid] == CREW else "You were a traitor.")

"""Split the Room: finish a "would you...?" so the vote lands as close to 50/50 as possible."""

from .base import PINK, TEAL, Game, Slide, choice, clean_text, info, text_box, wait

MOST_POINTS = 1000
ENDING_MAX = 70


def split_points(yes, no):
    """1,000 for an even split, 0 if everyone agrees. One vote on its own is not a split."""
    total = yes + no
    if total < 2:
        return 0
    return int(round(MOST_POINTS * (1 - abs(yes - no) / total), -1))


class SplitTheRoom(Game):
    id = "split_the_room"
    name = "Split the Room"
    mono = "SR"
    badge = "#c6e27a"
    meta = "3–16 players"
    pitch = "Finish a \"would you...?\" so the room splits as close to 50/50 as you can."
    how = ("Finish your own \"would you...?\" with a catch.",
           "Everyone else votes yes or no.",
           "The closer the vote is to half and half, the more you score.")
    min_players = 3
    max_players = 16
    minutes = 12

    def flow(self):
        start = int(self.progress.get("round", 1))
        if start <= 1:
            yield self.how_to_play()
        rounds = 2 if len(self.players) <= 8 else 1
        for rnd in range(start, rounds + 1):
            self.checkpoint(round=rnd)
            yield from self.play_round(rnd, rounds)
            if rnd < rounds:
                yield self.scores_slide(f"AFTER ROUND {rnd} OF {rounds}")
        yield from self.finale()

    def play_round(self, rnd, rounds):
        tag = f"ROUND {rnd} OF {rounds}"
        starts = dict(zip(self.players, self.room.take_unused(self.id, "starts", self.content["starts"], len(self.players))))
        key = f"sr-{rnd}"
        endings = {}

        def write_phone(player):
            if player.id not in starts:
                return wait("Players are writing", "You get to vote in a moment.", tag)
            if player.id in endings:
                return wait("Sent", "Look at the TV.", tag)
            return text_box(key, f"{starts[player.id]} ________", title="Make it a hard choice", label=tag,
                            placeholder="...what's the catch?", max_len=ENDING_MAX,
                            note="Too good or too bad and everyone votes the same way.")

        def write_action(player, data):
            if player.id not in starts or player.id in endings:
                return
            if data.get("kind") != "text" or data.get("key") != key:
                return
            text = clean_text(data.get("value"), ENDING_MAX)
            if text:
                endings[player.id] = text
                write.done.add(player.id)

        write = Slide(lambda: {"tag": tag, "title": "FILL THE BLANK", "cards": self.status_cards(self.players, write.done),
                               "cols": self.grid(len(self.players)), "footer": "Each player gets a different start."},
                      seconds=75, phone=write_phone, on_action=write_action, need=self.players)
        yield write

        order = list(endings)
        self.rng.shuffle(order)
        if not order:
            yield Slide({"tag": tag, "title": "NOBODY WROTE ONE", "body": "On we go."}, seconds=4,
                        phone=lambda p: wait("Nobody wrote one", "", tag))
        for i, writer in enumerate(order, 1):
            text = f"{starts[writer]} {endings[writer]}"
            if text[-1] not in ".!?":
                text += "."
            yield from self.vote_one(f"ROUND {rnd} · {i} OF {len(order)}", writer, text)

    def vote_one(self, tag, writer, text):
        name = self.pname(writer)
        base = {"tag": tag, "bodyLabel": f"{name.upper()}'S DEAL", "body": text}
        votes = {}
        voters = [pid for pid in self.everyone() if pid != writer]

        def vote_phone(player):
            if player.id == writer:
                return wait("This one is yours", "Hope they can't agree.", tag)
            return choice([("yes", "YES"), ("no", "NO")], title="Would you take the deal?", text=text, label=tag, cols=2,
                          picked=votes.get(player.id), note="You can change your vote until the timer ends.")

        def vote_action(player, data):
            if player.id != writer and data.get("kind") == "pick" and data.get("value") in ("yes", "no"):
                votes[player.id] = data["value"]
                vote.done.add(player.id)

        vote = Slide(lambda: {**base, "title": "WOULD YOU?",
                              "footer": f"{len(votes)} of {len(voters)} votes in. {name} can't vote on this one."},
                     seconds=25, phone=vote_phone, on_action=vote_action, need=voters)
        yield vote

        yes = sum(1 for v in votes.values() if v == "yes")
        no = len(votes) - yes
        points = split_points(yes, no)
        self.award(writer, points)
        percent = round(100 * yes / len(votes)) if votes else 50
        if len(votes) < 2:
            title, caption = "NOT ENOUGH VOTES", "No points this time"
        else:
            title = ("DEAD EVEN!" if points == MOST_POINTS else "ALMOST EVEN" if points >= 600
                     else "LOPSIDED" if points else "EVERYONE AGREES")
            caption = f"{percent} / {100 - percent} split · {name} scores {points:,} of a possible 1,000"

        def reveal_phone(player):
            if player.id == writer:
                return info(f"+{points:,} points", f"The room split {yes} to {no}.", tag)
            return wait(f"{yes} yes, {no} no", "", tag)

        slide = {**base, "title": title, "color": TEAL if points >= 600 else PINK}
        slide["meter"] = {"left": f"YES {yes}", "right": f"NO {no}", "caption": caption}
        if votes:
            slide["meter"]["fill"] = percent
        yield Slide(slide, seconds=7, phone=reveal_phone)

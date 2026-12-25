"""Room Poll: a secret yes/no question, one player guesses the percent, the rest bet higher or lower."""

from .base import TEAL, Game, Slide, choice, info, slider, slider_value, wait

BET_POINTS = 200
MOST_TURNS = 8


def guess_points(guess, real):
    """1,000 for spot on, 20 less for every point off."""
    return max(0, 1000 - 20 * abs(guess - real))


class RoomPoll(Game):
    id = "room_poll"
    name = "Room Poll"
    mono = "RP"
    badge = "#ff9f7a"
    meta = "4–16 players"
    pitch = "Everyone answers a secret yes/no. One player guesses what percent of the room said yes."
    how = ("Everyone answers a yes or no question in secret.",
           "One player guesses what percent said yes.",
           "Everyone else bets if the real number is higher or lower.")
    min_players = 4
    max_players = 16
    minutes = 12

    def flow(self):
        if "turn" not in self.progress:
            yield self.how_to_play()
        for number, total, guesser in self.turns(1, MOST_TURNS):
            tag = f"TURN {number} OF {total}"
            if self.room.is_connected(guesser):
                yield from self.play_turn(tag, guesser)
            else:
                yield self.turn_passes(tag, guesser)
            if number % 3 == 0 and number < total:
                yield self.scores_slide(f"AFTER TURN {number} OF {total}")
        yield from self.finale()

    def play_turn(self, tag, guesser):
        name = self.pname(guesser)
        question = self.room.take_unused(self.id, "questions", self.content["questions"], 1)[0]
        base = {"tag": tag, "bodyLabel": "THE QUESTION", "body": question}
        people = self.everyone()
        answers = {}

        def answer_phone(player):
            return choice([("yes", "YES"), ("no", "NO")], title="Be honest", text=question, label=tag, cols=2,
                          picked=answers.get(player.id), done="Answer saved.",
                          note="Nobody ever sees who answered what, only the total.")

        def answer_action(player, data):
            if data.get("kind") == "pick" and data.get("value") in ("yes", "no"):
                answers[player.id] = data["value"]
                ask.done.add(player.id)

        ask = Slide(lambda: {**base, "tag": f"{tag} · {name.upper()} GUESSES", "title": "ANSWER IN SECRET",
                             "cards": self.status_cards(people, ask.done, "Thinking..."), "cols": self.grid(len(people)),
                             "compact": True, "footer": "Nobody ever sees who answered what, only the total."},
                    seconds=20, phone=answer_phone, on_action=answer_action, need=people)
        yield ask

        if len(answers) < 2:
            yield Slide({**base, "title": "TOO QUIET", "footer": "Not enough answers. On to the next one."},
                        seconds=4, phone=lambda p: wait("Too quiet", "", tag))
            return
        real = round(100 * sum(1 for a in answers.values() if a == "yes") / len(answers))

        # ---- the guess ----
        live = {"value": 50}
        locked = {}

        def mark():
            return [{"pos": live["value"], "initial": name[:1].upper(), "color": self.pcolor(guesser), "name": name}]

        def guess_phone(player):
            if player.id != guesser:
                return wait(f"{name} is guessing", "Get ready to bet.", tag)
            if locked:
                return wait("Locked in", "Look at the TV.", tag)
            return slider("rp", "What percent said yes?", question, tag, unit="%", live=True)

        def guess_action(player, data):
            if player.id != guesser or locked:
                return
            moving = slider_value(data, "rp", "drag")
            if moving is not None:
                live["value"] = moving
            final = slider_value(data, "rp")
            if final is not None:
                live["value"] = locked["value"] = final
                guess.done.add(guesser)

        guess = Slide(lambda: {**base, "title": f"{name.upper()}, WHAT PERCENT SAID YES?",
                               "meter": {"left": "0%", "right": "100%", "markers": mark(),
                                         "caption": f"{name}'s guess: {live['value']}%"},
                               "footer": f"{len(answers)} people answered."},
                      seconds=30, phone=guess_phone, on_action=guess_action, need=[guesser])
        yield guess
        value = live["value"]           # out of time: wherever the dial was left counts

        # ---- the bets ----
        bettors = [pid for pid in people if pid != guesser]
        bets = {}

        def bet_phone(player):
            if player.id == guesser:
                return wait("Fingers crossed", f"You said {value}%.", tag)
            return choice([("higher", "HIGHER"), ("lower", "LOWER")], title=f"Is the real number higher or lower than {value}%?",
                          label=tag, cols=2, picked=bets.get(player.id), done="Bet placed.")

        def bet_action(player, data):
            if player.id != guesser and data.get("kind") == "pick" and data.get("value") in ("higher", "lower"):
                bets[player.id] = data["value"]
                bet.done.add(player.id)

        bet = Slide(lambda: {**base, "bodyLabel": f"{name.upper()} SAYS {value}%", "title": "HIGHER OR LOWER?",
                             "meter": {"left": "0%", "right": "100%", "markers": mark(), "caption": f"Guess locked at {value}%"},
                             "footer": f"{len(bets)} of {len(bettors)} bets in."},
                    seconds=20, phone=bet_phone, on_action=bet_action, need=bettors)
        yield bet

        # ---- the answer ----
        points = guess_points(value, real)
        self.award(guesser, points)
        side = "higher" if real > value else "lower" if real < value else ""
        winners = [pid for pid in bettors if side and bets.get(pid) == side]
        for pid in winners:
            self.award(pid, BET_POINTS)
        paid = [pid for pid in winners if pid in self.scores]
        off = "spot on" if real == value else f"{abs(real - value)} off"
        caption = f"{name} was {off}: +{points:,}"
        if side:
            caption += f" · {side.title()} was right" + (f": {self.names(paid)} +{BET_POINTS}" if paid else "")

        def reveal_phone(player):
            if player.id == guesser:
                return info(f"+{points:,} points", f"You said {value}%. It was {real}%.", tag)
            if player.id not in bets:
                return wait(f"{real}% said yes", "", tag)
            won = player.id in winners
            if player.id not in self.scores:
                return wait("You were right!" if won else "Not this time", f"It was {real}%.", tag)
            return info(f"+{BET_POINTS if won else 0} points", f"You bet {bets[player.id]}. It was {real}%.", tag)

        yield Slide({**base, "title": f"{real}% SAID YES", "color": TEAL,
                     "meter": {"left": "0%", "right": "100%", "fill": real, "markers": mark(), "caption": caption}},
                    seconds=8, phone=reveal_phone)

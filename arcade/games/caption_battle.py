"""Caption Battle: write funny answers, two go head to head, the room votes."""

from .base import AMBER, TEAL, Game, Slide, choice, clean_text, info, text_box, wait

VOTE_POINTS = 100
SWEEP_BONUS = 250
FINAL_VOTE_POINTS = 300
ANSWER_MAX = 80
LETTERS = "ABCDEFGHIJKLMNOP"


def pair_up(player_ids):
    """Give every player two prompts so that every prompt has exactly two writers.

    Returns (assigned, writers): assigned[pid] = [prompt numbers], writers[k] = [pid, pid].
    Player i gets prompts i and i+1, wrapping round at the end.
    """
    n = len(player_ids)
    assigned = {pid: [i, (i + 1) % n] for i, pid in enumerate(player_ids)}
    writers = {k: [] for k in range(n)}
    for pid in player_ids:
        for k in assigned[pid]:
            writers[k].append(pid)
    return assigned, writers


def face_off_points(votes_a, votes_b, multiplier):
    """Points for the two answers: (points_a, points_b, sweep_a, sweep_b)."""
    points_a = votes_a * VOTE_POINTS * multiplier
    points_b = votes_b * VOTE_POINTS * multiplier
    total = votes_a + votes_b
    sweep_a = total >= 2 and votes_b == 0
    sweep_b = total >= 2 and votes_a == 0
    if sweep_a:
        points_a += SWEEP_BONUS * multiplier
    if sweep_b:
        points_b += SWEEP_BONUS * multiplier
    return points_a, points_b, sweep_a, sweep_b


class CaptionBattle(Game):
    id = "caption_battle"
    name = "Caption Battle"
    mono = "CB"
    badge = AMBER
    meta = "3–8 + audience"
    pitch = "Write the funniest answer to a silly prompt. Two answers go head to head and the room votes."
    how = ("Answer two silly prompts on your phone.",
           "Two answers face off. Vote for the funnier one.",
           "Every vote is points. Round 2 counts double.")
    min_players = 3
    max_players = 8
    minutes = 15

    def flow(self):
        start = int(self.progress.get("round", 1))
        if start <= 1:
            yield self.how_to_play()
        for rnd in (1, 2):
            if rnd < start:
                continue
            self.checkpoint(round=rnd)
            if rnd == 2:
                yield Slide({"tag": "ROUND 2", "title": "DOUBLE POINTS", "bodyLabel": "EVERY VOTE IS NOW WORTH 200",
                             "body": "New prompts. Same again: write, face off, vote."},
                            seconds=5, phone=lambda p: wait("Round 2", "Double points this time.", "CAPTION BATTLE"))
            yield from self.play_round(rnd)
            yield self.scores_slide(f"AFTER ROUND {rnd}", "Round 2 is worth double." if rnd == 1 else "One final round to go.")
        self.checkpoint(round=3)
        yield from self.final_round()
        yield from self.finale()

    # ------------------------------------------------------------------ rounds 1 and 2
    def safety(self):
        return self.rng.choice(self.content["safety"])

    def play_round(self, rnd):
        writers_list = list(self.players)
        n = len(writers_list)
        prompts = self.room.take_unused(self.id, "prompts", self.content["prompts"], n)
        assigned, writers = pair_up(writers_list)
        answers = {k: {} for k in range(n)}          # prompt number -> {pid: text}

        def todo(pid):
            return [k for k in assigned.get(pid, []) if pid not in answers[k]]

        def write_phone(player):
            if player.id not in assigned:
                return wait("Players are writing", "You get to vote in a moment.", f"ROUND {rnd}")
            left = todo(player.id)
            if not left:
                return wait("Done!", "Look at the TV.", f"ROUND {rnd}")
            k = left[0]
            return text_box(f"cb-{rnd}-{k}", prompts[k], label=f"PROMPT {3 - len(left)} OF 2",
                            placeholder="Type something funny...", max_len=ANSWER_MAX,
                            note="Leave it empty and you get a safety answer.")

        def write_action(player, data):
            left = todo(player.id)
            if data.get("kind") != "text" or not left:
                return
            k = left[0]
            if data.get("key") != f"cb-{rnd}-{k}":
                return
            text = clean_text(data.get("value"), ANSWER_MAX)
            if not text:
                return
            answers[k][player.id] = text
            if not todo(player.id):
                write_slide.done.add(player.id)

        write_slide = Slide(
            lambda: {"tag": f"ROUND {rnd}", "title": "ANSWER ON YOUR PHONES",
                     "cards": self.status_cards(writers_list, write_slide.done), "cols": self.grid(n),
                     "footer": "Two prompts each. Moves on when everyone is done."},
            seconds=90, phone=write_phone, on_action=write_action, need=writers_list)
        yield write_slide

        safe = set()                                 # (prompt number, pid) pairs that got a safety answer
        for k in range(n):
            for pid in writers[k]:
                if pid not in answers[k]:
                    answers[k][pid] = self.safety()
                    safe.add((k, pid))

        multiplier = rnd
        order = list(range(n))
        self.rng.shuffle(order)
        for number, k in enumerate(order, 1):
            pair = list(writers[k])
            self.rng.shuffle(pair)
            unwritten = {pid for pid in pair if (k, pid) in safe}
            yield from self.face_off(rnd, number, n, prompts[k], pair, answers[k], multiplier, unwritten)

    def face_off(self, rnd, number, count, prompt, pair, answers, multiplier, unwritten=()):
        a, b = pair
        tag = f"ROUND {rnd} · FACE-OFF {number} OF {count}"
        cards = [{"label": "A", "text": answers[a], "color": AMBER}, {"label": "B", "text": answers[b], "color": TEAL}]
        base = {"tag": tag, "bodyLabel": "THE PROMPT", "body": prompt, "cols": 2}

        yield Slide({**base, "title": "FACE-OFF", "cards": cards, "stagger": True,
                     "footer": "Read them both. Voting opens in a moment."},
                    seconds=5, phone=lambda p: wait("Face-off", "Read the two answers on the TV.", tag))

        votes = {}                                   # voter pid -> "A" or "B"
        voters = [pid for pid in self.everyone() if pid not in pair]

        def vote_phone(player):
            if player.id in pair:
                return wait("Sit tight", "The room is judging your answer.", tag)
            return choice([("A", answers[a]), ("B", answers[b])], title="Which is funnier?", text=prompt, label=tag,
                          picked=votes.get(player.id), note="You can change your vote until the timer ends.")

        def vote_action(player, data):
            if player.id in pair or data.get("kind") != "pick" or data.get("value") not in ("A", "B"):
                return
            votes[player.id] = data["value"]
            vote_slide.done.add(player.id)

        vote_slide = Slide(
            lambda: {**base, "title": "VOTE NOW", "cards": cards,
                     "footer": f"{len(votes)} of {len(voters)} votes in. The two writers can't vote."},
            seconds=20, phone=vote_phone, on_action=vote_action, need=voters)
        yield vote_slide

        votes_a = sum(1 for v in votes.values() if v == "A")
        votes_b = len(votes) - votes_a
        points_a, points_b, sweep_a, sweep_b = face_off_points(votes_a, votes_b, multiplier)
        if a in unwritten:                           # a safety answer never scores
            points_a, sweep_a = 0, False
        if b in unwritten:
            points_b, sweep_b = 0, False
        self.award(a, points_a)
        self.award(b, points_b)
        gained = {a: points_a, b: points_b}

        if votes_a == votes_b:
            title = "NO VOTES" if not votes else "IT'S A TIE"
        else:
            title = f"{self.pname(a if votes_a > votes_b else b).upper()} TAKES IT"

        def result_card(letter, pid, count_, points, sweep, color):
            sub = f"{count_} vote{'' if count_ == 1 else 's'} · +{points:,}"
            if sweep:
                sub += " · CLEAN SWEEP"
            if pid in unwritten:
                sub = f"{count_} vote{'' if count_ == 1 else 's'} · safety answer, no points"
            card = {"label": f"{letter} · by {self.pname(pid)}", "text": answers[pid], "sub": sub, "color": color}
            if points and points >= max(points_a, points_b):
                card["ring"] = color
            return card

        def reveal_phone(player):
            if player.id in gained:
                swept = (player.id == a and sweep_a) or (player.id == b and sweep_b)
                mine = votes_a if player.id == a else votes_b
                if player.id in unwritten:
                    note = "Safety answers don't score. Write your own next time!"
                elif swept:
                    note = "Clean sweep! Everyone picked yours."
                elif mine:
                    note = f"{mine} vote{'' if mine == 1 else 's'} for your answer."
                else:
                    note = "No votes this time. Shake it off."
                return info(f"+{gained[player.id]:,} points", note, tag)
            return wait("Votes are in", "See who wrote what on the TV.", tag)

        yield Slide({**base, "title": title,
                     "cards": [result_card("A", a, votes_a, points_a, sweep_a, AMBER),
                               result_card("B", b, votes_b, points_b, sweep_b, TEAL)]},
                    seconds=7, phone=reveal_phone)

    # ------------------------------------------------------------------ final round
    def final_round(self):
        writers_list = list(self.players)
        prompt = self.room.take_unused(self.id, "final", self.content["final"], 1)[0]
        answers = {}

        def write_phone(player):
            if player.id not in writers_list:
                return wait("Players are writing", "You get to vote in a moment.", "FINAL ROUND")
            if player.id in answers:
                return wait("Done!", "Look at the TV.", "FINAL ROUND")
            return text_box("cb-final", prompt, label="FINAL ROUND", placeholder="Make it count...", max_len=ANSWER_MAX)

        def write_action(player, data):
            if player.id not in writers_list or player.id in answers:
                return
            if data.get("kind") != "text" or data.get("key") != "cb-final":
                return
            text = clean_text(data.get("value"), ANSWER_MAX)
            if text:
                answers[player.id] = text
                write_slide.done.add(player.id)

        write_slide = Slide(
            lambda: {"tag": "FINAL ROUND", "title": "ONE PROMPT FOR EVERYONE", "bodyLabel": "THE PROMPT", "body": prompt,
                     "cards": self.status_cards(writers_list, write_slide.done), "cols": self.grid(len(writers_list)),
                     "footer": "Every vote in the final is worth 300."},
            seconds=60, phone=write_phone, on_action=write_action, need=writers_list)
        yield write_slide

        unwritten = {pid for pid in writers_list if pid not in answers}
        for pid in unwritten:
            answers[pid] = self.safety()
        order = list(writers_list)
        self.rng.shuffle(order)
        letter = {pid: LETTERS[i] for i, pid in enumerate(order)}
        cols = 2 if len(order) <= 4 else (3 if len(order) <= 6 else 4)
        votes = {}                                   # voter pid -> writer pid
        voters = self.everyone()

        def vote_phone(player):
            options = [(pid, f"{letter[pid]}  {answers[pid]}") for pid in order if pid != player.id]
            return choice(options, title="Tap your favourite", text=prompt, label="FINAL ROUND",
                          picked=str(votes[player.id]) if player.id in votes else None,
                          note="Your own answer is left out.")

        def vote_action(player, data):
            if data.get("kind") != "pick":
                return
            try:
                target = int(data.get("value"))
            except (TypeError, ValueError):
                return
            if target in answers and target != player.id:
                votes[player.id] = target
                vote_slide.done.add(player.id)

        vote_slide = Slide(
            lambda: {"tag": "FINAL ROUND", "title": "PICK YOUR FAVOURITE", "bodyLabel": "THE PROMPT", "body": prompt,
                     "cards": [{"label": letter[pid], "text": answers[pid], "color": AMBER} for pid in order],
                     "cols": cols, "compact": True, "footer": f"{len(votes)} of {len(voters)} votes in."},
            seconds=30, phone=vote_phone, on_action=vote_action, need=voters)
        yield vote_slide

        tally = {pid: 0 for pid in order}
        for target in votes.values():
            tally[target] += 1
        best = max(tally.values(), default=0)
        cards = []
        for pid in order:
            points = 0 if pid in unwritten else tally[pid] * FINAL_VOTE_POINTS
            self.award(pid, points)
            sub = f"{tally[pid]} vote{'' if tally[pid] == 1 else 's'} · "
            sub += "safety answer, no points" if pid in unwritten else f"+{points:,}"
            card = {"label": f"{letter[pid]} · by {self.pname(pid)}", "text": answers[pid], "sub": sub,
                    "color": self.pcolor(pid)}
            if best and tally[pid] == best:
                card["ring"] = AMBER
            cards.append(card)

        def reveal_phone(player):
            if player.id in unwritten:
                return info("+0 points", "Safety answers don't score.", "FINAL ROUND")
            if player.id in tally:
                return info(f"+{tally[player.id] * FINAL_VOTE_POINTS:,} points",
                            f"{tally[player.id]} vote{'' if tally[player.id] == 1 else 's'} for your answer.", "FINAL ROUND")
            return wait("Votes are in", "", "FINAL ROUND")

        yield Slide({"tag": "FINAL ROUND", "title": "THE ROOM HAS SPOKEN", "bodyLabel": "THE PROMPT", "body": prompt,
                     "cards": cards, "cols": cols, "compact": True},
                    seconds=10, phone=reveal_phone)

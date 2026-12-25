"""Werewolf: secret roles, nights and days. The PC is the narrator, so nobody sits out."""

from .base import AMBER, PINK, TEAL, Game, Slide, choice, peek, plural, wait, with_peek

WOLF, SEER, DOCTOR, VILLAGER = "wolf", "seer", "doctor", "villager"
ROLE_NAME = {WOLF: "Werewolf", SEER: "Seer", DOCTOR: "Doctor", VILLAGER: "Villager"}
ROLE_COLOR = {WOLF: "#ff7a8a", SEER: "#d3a6ff", DOCTOR: "#9db7ff", VILLAGER: TEAL}
MOON = "#d3a6ff"
NIGHT_SECONDS = 40
TALK_SECONDS = 120
VOTE_SECONDS = 30
NOBODY = "nobody"


def wolf_count(players):
    """Checked with a few thousand pretend games: both sides win often enough."""
    return 1 if players <= 6 else 2 if players <= 11 else 3


def most_votes(votes):
    """The one choice with more votes than any other, or None for a tie or no votes."""
    tally = {}
    for target in votes.values():
        tally[target] = tally.get(target, 0) + 1
    top = max(tally.values(), default=0)
    leaders = [target for target, count in tally.items() if count == top]
    return leaders[0] if len(leaders) == 1 else None


class Werewolf(Game):
    id = "werewolf"
    name = "Werewolf"
    mono = "WF"
    badge = MOON
    meta = "6–16 players"
    pitch = "Secret roles on every phone. Werewolves strike at night, the village hunts them by day."
    how = ("Your phone gives you a secret role. Don't let anyone see it.",
           "At night everyone taps a name. Werewolves pick a victim, the seer checks someone, the doctor protects someone.",
           "By day, talk it over and vote someone out. Get every werewolf before they outnumber you.")
    min_players = 6
    max_players = 16
    min_present = 1             # people who are out may put their phones away
    rest = "watch"
    minutes = 20
    wave = 2

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        saved = self.progress
        self.roles = {int(pid): role for pid, role in saved.get("roles", {}).items()}
        self.alive = list(saved.get("alive", self.players))
        self.night = int(saved.get("night", 1))
        self.phase = saved.get("phase", "roles")
        self.last_save = saved.get("last_save")                         # who the doctor protected last night
        self.checks = [tuple(row) for row in saved.get("checks", [])]   # what the seer knows: (pid, is a wolf)
        self.news = saved.get("news") or {}
        self.noses = {int(pid): list(row) for pid, row in saved.get("noses", {}).items()}   # villagers' night guesses

    def save(self, phase):
        self.phase = phase
        self.checkpoint(roles={str(pid): role for pid, role in self.roles.items()}, alive=list(self.alive),
                        night=self.night, phase=phase, last_save=self.last_save, checks=list(self.checks),
                        news=self.news, noses={str(pid): list(row) for pid, row in self.noses.items()})

    # ---- who is who ----
    def living(self):
        return [pid for pid in self.alive if pid in self.room.players]      # removed from the room counts as out

    def pack(self):
        return [pid for pid in self.living() if self.roles[pid] == WOLF]

    def winner(self):
        """The side that has won, or None while the game is still open."""
        wolves, everyone = len(self.pack()), len(self.living())
        if not wolves:
            return "village"
        return "wolves" if wolves >= everyone - wolves else None

    def deal(self):
        order = list(self.players)
        self.rng.shuffle(order)
        roles = [WOLF] * wolf_count(len(order)) + [SEER, DOCTOR]
        self.roles = {pid: roles[i] if i < len(roles) else VILLAGER for i, pid in enumerate(order)}

    # ---- the secret card on the phone ----
    def role_card(self, pid, extra=""):
        role = self.roles[pid]
        if role == WOLF:
            pack = [p for p in self.players if p != pid and self.roles[p] == WOLF]
            hint = f"Your pack: {self.names(pack)}." if pack else "You hunt alone."
        elif role == SEER:
            hint = " ".join(f"{self.pname(p)} is {'a WEREWOLF' if bad else 'not a werewolf'}." for p, bad in self.checks)
            hint = hint or "Each night you find out if one person is a werewolf."
        elif role == DOCTOR:
            hint = "Each night you protect one person. Not the same person twice in a row."
        else:
            hint = "No special power. Watch, listen and vote."
        return peek(ROLE_NAME[role].upper(), f"{hint} {extra}".strip(), "YOUR ROLE", ROLE_COLOR[role])

    def out_screen(self, tag, title="You're out"):
        """People who are out may know everything. They are asked to keep it to themselves."""
        roles = ", ".join(f"{self.pname(pid)}: {ROLE_NAME[self.roles[pid]]}" for pid in self.players)
        return with_peek(wait(title, "Keep a straight face and don't give anything away.", tag),
                         peek("WHO IS WHO", roles + ".", "ONLY FOR YOU", AMBER))

    def screen_for(self, player, tag, living):
        """living(pid) makes the screen for someone still in the game."""
        if player.id not in self.roles:
            return wait("Look at the TV", "You are watching this one. You play in the next game.", tag)
        if player.id not in self.living():
            return self.out_screen(tag)
        return living(player.id)

    def faces(self, note, ring=None):
        """One card per player. note(pid) is the small line under a living player's name."""
        cards, living = [], self.living()
        for pid in self.players:
            here = pid in living
            cards.append({"face": self.pcolor(pid), "text": self.pname(pid), "dim": not here,
                          "sub": note(pid) if here else f"Out · {ROLE_NAME[self.roles[pid]]}",
                          "ring": (ring or {}).get(pid, "")})
        return cards

    def cols(self):
        count = len(self.players)
        return 3 if count <= 6 else 4 if count <= 8 else 5 if count <= 10 else 6

    # ---- the game ----
    def flow(self):
        if self.phase == "roles":
            if not self.roles:
                yield self.how_to_play()
                self.deal()
                self.save("roles")
            yield self.roles_slide()
            self.save("night")
        while not self.winner():
            if self.phase == "night":
                yield from self.play_night()
            yield self.dawn()
            if self.winner():
                break
            yield from self.play_day()
        yield self.ending()

    def roles_slide(self):
        tag = "SECRET ROLES"

        def living(pid):
            if pid in slide.done:
                screen = wait("Keep it secret", "Waiting for the others to look. You can peek again any time.", tag)
            else:
                screen = choice([("ok", "GOT IT")], title="Tap the card to see your role", label=tag, done="",
                                text="Hold your phone so nobody else can see it.")
            return with_peek(screen, self.role_card(pid))

        def action(player, data):
            if player.id in self.living() and data.get("kind") == "pick":
                slide.done.add(player.id)

        wolves = plural(len(self.pack()), "werewolf").replace("werewolfs", "werewolves")
        slide = Slide(lambda: {"tag": tag, "title": "LOOK AT YOUR PHONE", "mood": "night", "color": MOON,
                               "body": f"{wolves}, one seer, one doctor. Everyone else is a villager.",
                               "cards": self.faces(lambda pid: "Ready" if pid in slide.done else "Looking..."),
                               "cols": self.cols(), "footer": "Hold your phone close. Nobody else may see your role."},
                      seconds=40, phone=lambda p: self.screen_for(p, tag, living), on_action=action, need=self.living())
        return slide

    # ---- night ----
    def night_targets(self, pid):
        living, role = self.living(), self.roles[pid]
        if role == WOLF:
            return [p for p in living if self.roles[p] != WOLF]
        if role == DOCTOR:
            return [p for p in living if p != self.last_save]
        others = [p for p in living if p != pid]
        if role == SEER:
            known = {p for p, _ in self.checks}
            return [p for p in others if p not in known] or others
        return others

    def night_job(self, pid, picks):
        role = self.roles[pid]
        if role == WOLF:
            if self.night == 1:
                return "Nobody is taken on the first night. Tap any name."
            pack = [p for p in self.pack() if p != pid]
            told = [f"{self.pname(p)} picked {self.pname(picks[p])}." for p in pack if p in picks]
            return " ".join(["Tap who to take tonight."] + (["Agree with your pack."] if pack else []) + told)
        if role == SEER:
            return "Tap who to check. You find out in the morning."
        if role == DOCTOR:
            return "Tap who to protect tonight." if self.night > 1 else "Nobody is taken tonight. Tap any name."
        return "Tap who seems most suspicious, so you look as busy as everyone else."

    def play_night(self):
        tag = f"NIGHT {self.night}"
        picks = {}

        # Every phone shows the same words. What the tap does is only on the secret card.
        def living(pid):
            options = [(p, self.pname(p), self.pcolor(p)) for p in self.night_targets(pid)]
            screen = choice(options, title="Tap a name", label=tag, cols=2, done="",
                            picked=str(picks[pid]) if pid in picks else None,
                            note="Everyone taps, so nobody stands out. You can change it until the night ends.")
            return with_peek(screen, self.role_card(pid, self.night_job(pid, picks)))

        def action(player, data):
            pid = player.id
            if pid not in self.living() or data.get("kind") != "pick":
                return
            target = next((p for p in self.night_targets(pid) if str(p) == data.get("value")), None)
            if target is None:
                return
            picks[pid] = target
            slide.done.add(pid)
            # The night only ends early once the pack agrees.
            pack = [p for p in self.pack() if p in picks]
            if self.night > 1 and len({picks[p] for p in pack}) > 1:
                slide.done.difference_update(pack)
            else:
                slide.done.update(pack)

        # The TV counts taps, not slide.done: that would show who is still arguing, and so who the wolves are.
        slide = Slide(lambda: {"tag": tag, "title": "THE VILLAGE SLEEPS", "mood": "night", "color": MOON,
                               "body": "Everyone, look at your phone and tap a name. No talking.",
                               "cards": self.faces(lambda pid: "Done" if pid in picks else "Still choosing"),
                               "cols": self.cols(),
                               "footer": f"{sum(1 for p in self.living() if p in picks)} of {len(self.living())} phones done."},
                      seconds=NIGHT_SECONDS, phone=lambda p: self.screen_for(p, tag, living), on_action=action,
                      need=self.living())
        yield slide
        self.settle_night(picks)
        self.save("day")

    def settle_night(self, picks):
        living, pack = self.living(), self.pack()
        self.news = {"kind": "quiet"}
        for pid in living:
            target = picks.get(pid)
            if target not in living:
                continue
            bad = self.roles[target] == WOLF
            if self.roles[pid] == SEER and target not in [p for p, _ in self.checks]:
                self.checks.append((target, bad))
            elif self.roles[pid] == VILLAGER:
                row = self.noses.setdefault(pid, [0, 0])
                row[0] += int(bad)
                row[1] += 1
        saved = next((picks[p] for p in living if self.roles[p] == DOCTOR and p in picks), None)
        self.last_save = saved
        if self.night == 1:
            return
        prey = [p for p in living if p not in pack]
        wanted = [picks[p] for p in pack if picks.get(p) in prey]
        if wanted:                          # the most picked, by lot when the pack could not agree
            top = max(wanted.count(p) for p in wanted)
            victim = self.rng.choice(sorted({p for p in wanted if wanted.count(p) == top}))
        elif prey:                          # no wolf tapped anything: the night still has to end somehow
            victim = self.rng.choice(prey)
        else:
            return
        if victim == saved:
            self.news = {"kind": "saved", "line": self.rng.choice(self.content["saved"])}
        else:
            self.alive.remove(victim)
            line = self.rng.choice(self.content["taken"]).replace("{name}", self.pname(victim))
            self.news = {"kind": "taken", "who": victim, "line": line}

    def dawn(self):
        tag = f"DAY {self.night}"
        kind, victim = self.news.get("kind"), self.news.get("who")
        if kind == "taken":
            role = ROLE_NAME[self.roles[victim]].lower()
            title, color, body = f"{self.pname(victim).upper()} IS GONE", PINK, f"{self.news['line']} They were a {role}."
        elif kind == "saved":
            title, color, body = "EVERYONE IS SAFE", TEAL, self.news["line"]
        else:
            title, color, body = "THE SUN COMES UP", AMBER, self.content["quiet"]

        def phone(player):
            if player.id == victim:
                return self.out_screen(tag, "They got you!")
            return self.screen_for(player, tag, lambda pid: with_peek(
                wait("Good morning", "The news is on the TV. If you found something out, it is on your card.", tag),
                self.role_card(pid)))

        return Slide({"tag": tag, "title": title, "color": color, "body": body,
                      "cards": self.faces(lambda pid: "Safe", ring={victim: PINK}), "cols": self.cols()},
                     seconds=10, phone=phone)

    # ---- day ----
    def play_day(self):
        tag = f"DAY {self.night}"
        wolves = len(self.pack())
        left = "1 werewolf is still out there." if wolves == 1 else f"{wolves} werewolves are still out there."

        def talking(pid):
            if pid in talk.done:
                screen = wait("Ready to vote", "Waiting for the others.", tag)
            else:
                screen = choice([("vote", "READY TO VOTE")], title="Who is hiding a tail?", label=tag, done="",
                                text="Talk it over out loud. You may say anything, true or not.")
            return with_peek(screen, self.role_card(pid))

        def talk_action(player, data):
            if player.id in self.living() and data.get("kind") == "pick":
                talk.done.add(player.id)

        talk = Slide(lambda: {"tag": tag, "title": "WHO IS HIDING A TAIL?", "body": f"Talk it over out loud. {left}",
                              "cards": self.faces(lambda pid: "Ready to vote" if pid in talk.done else "Talking"),
                              "cols": self.cols(), "footer": "The vote starts when everyone is ready, or when time runs out."},
                     seconds=TALK_SECONDS, phone=lambda p: self.screen_for(p, tag, talking), on_action=talk_action,
                     need=self.living())
        yield talk

        votes = {}

        def vote_options(pid):
            return [(p, self.pname(p), self.pcolor(p)) for p in self.living() if p != pid] + [(NOBODY, "Nobody")]

        def voting(pid):
            return with_peek(choice(vote_options(pid), title="Who should go?", label=tag, cols=2, done="",
                                    picked=str(votes[pid]) if pid in votes else None,
                                    note="You can change your vote until the vote ends. A tie means nobody goes."),
                             self.role_card(pid))

        def vote_action(player, data):
            if player.id not in self.living() or data.get("kind") != "pick":
                return
            target = next((o[0] for o in vote_options(player.id) if str(o[0]) == data.get("value")), None)
            if target is not None:
                votes[player.id] = target
                vote.done.add(player.id)

        vote = Slide(lambda: {"tag": tag, "title": "TIME TO VOTE", "body": "Vote on your phone. Most votes is out.",
                              "cards": self.faces(lambda pid: "Voted" if pid in votes else "Choosing..."),
                              "cols": self.cols(), "footer": "The village wins when every werewolf is out."},
                     seconds=VOTE_SECONDS, phone=lambda p: self.screen_for(p, tag, voting), on_action=vote_action,
                     need=self.living())
        yield vote

        # ---- result ----
        voters = self.living()
        votes = {pid: to for pid, to in votes.items() if pid in voters and (to in voters or to == NOBODY)}
        out = most_votes(votes)
        cards = []
        for pid in voters:
            to = votes.get(pid)
            said = "Didn't vote" if to is None else "Voted nobody" if to == NOBODY else f"Voted {self.pname(to)}"
            cards.append({"face": self.pcolor(pid), "text": self.pname(pid), "sub": said, "ring": PINK if pid == out else ""})
        if out in voters:
            self.alive.remove(out)
            title, body = f"{self.pname(out).upper()} IS OUT", f"They were a {ROLE_NAME[self.roles[out]].upper()}"
            color = TEAL if self.roles[out] == WOLF else PINK
        else:
            title, color = "NOBODY IS OUT", AMBER
            body = "The village chose to wait" if out == NOBODY else "The vote was a tie" if votes else "No votes were cast"
        self.night += 1
        self.save("night")

        def phone(player):
            if player.id == out:
                return self.out_screen(tag, "They voted you out")
            return self.screen_for(player, tag, lambda pid: with_peek(
                wait(title.title(), "See the votes on the TV.", tag), self.role_card(pid)))

        yield Slide({"tag": tag, "title": title, "color": color, "body": body, "cards": cards, "cols": self.cols()},
                    seconds=10, phone=phone)

    # ---- the end ----
    def ending(self):
        village = self.winner() != "wolves"
        winners = [pid for pid in self.players if (self.roles[pid] == WOLF) != village]
        living = self.living()
        cards = [{"face": self.pcolor(pid), "text": self.pname(pid), "dim": pid not in living,
                  "sub": ROLE_NAME[self.roles[pid]] + ("" if pid in living else " · out"),
                  "ring": AMBER if pid in winners else ""} for pid in self.players]
        best = max(self.noses.items(), key=lambda kv: (kv[1][0], -kv[1][1]), default=None)
        footer = ""
        if best and best[1][0]:
            footer = f"Sharpest nose: {self.pname(best[0])} suspected a werewolf on {best[1][0]} of {plural(best[1][1], 'night')}."
        wolves = [pid for pid in self.players if self.roles[pid] == WOLF]
        many = len(wolves) > 1
        return self.team_finale(
            "THE VILLAGE WINS" if village else "THE WEREWOLVES WIN" if many else "THE WEREWOLF WINS",
            ("Every werewolf is out. " if village else "There was no one left to stop them. ")
            + ("The werewolves were " if many else "The werewolf was ") + self.names(wolves) + ".",
            winners, cards, self.cols(), color=TEAL if village else "#ff7a8a", mood="" if village else "night", footer=footer,
            text=lambda pid: f"You were {'the' if self.roles[pid] in (SEER, DOCTOR) else 'a'} {ROLE_NAME[self.roles[pid]].lower()}.")

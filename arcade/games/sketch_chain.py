"""Sketch Chain: write a sentence, the next person draws it, the next one describes the drawing, and so on."""

from .base import AMBER, PINK, TEAL, Game, Slide, choice, draw_pad, drawing_value, info, picked, plural, text_box, text_value, wait

MAX_PAGES = 6
TEXT_MAX = 70
VOTE_POINTS = 100
SECONDS = {"write": 60, "draw": 80, "guess": 45}
TASK = {"write": "WRITE A SILLY SENTENCE", "draw": "DRAW IT", "guess": "WHAT IS THIS?"}
GOLD = "#ffd166"


def kind_of(step):
    return "write" if step == 0 else "draw" if step % 2 else "guess"


class SketchChain(Game):
    id = "sketch_chain"
    name = "Sketch Chain"
    mono = "SC"
    badge = GOLD
    meta = "4–10 players"
    pitch = "Write a silly sentence. The next person draws it, the next describes the drawing. Watch it all go wrong."
    how = ("Everyone writes a silly sentence, then passes it on.",
           "Next you draw someone's sentence, then describe someone's drawing, and so on.",
           "At the end every chain is shown on the TV. Vote for your favourite page.")
    min_players = 4
    max_players = 10
    min_present = 2
    rest = "vote"
    minutes = 15
    wave = 2

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self.order = list(self.progress.get("order", []))
        self.step = int(self.progress.get("step", 0))
        self.chains = [[dict(page) for page in chain] for chain in self.progress.get("chains", [])]
        self.shown = int(self.progress.get("shown", 0))
        self.images = {}                                    # (chain, page) -> address of the drawing

    def save(self):
        self.checkpoint(order=list(self.order), step=self.step, shown=self.shown,
                        chains=[[dict(page) for page in chain] for chain in self.chains])

    def pages(self):
        return min(len(self.players), MAX_PAGES)

    def image(self, chain, page):
        if (chain, page) not in self.images:
            self.images[chain, page] = self.room.add_drawing(self.chains[chain][page]["strokes"])
        return self.images[chain, page]

    def last_text(self, chain):
        return next(page["text"] for page in reversed(self.chains[chain]) if page.get("text"))

    def flow(self):
        if not self.order:
            yield self.how_to_play()
            self.order = list(self.players)
            self.rng.shuffle(self.order)
            self.chains = [[] for _ in self.order]
        while self.step < self.pages():
            self.save()
            yield self.make_pages()
            self.fill_gaps()
            self.step += 1
        while self.shown < len(self.chains):
            self.save()
            yield from self.show_chain(self.shown)
            self.shown += 1
        yield from self.finale()

    # ---- writing and drawing, all at the same time ----
    def make_pages(self):
        step, kind = self.step, kind_of(self.step)
        tag = f"PAGE {step + 1} OF {self.pages()}"
        key = f"sc-{step}"
        count = len(self.order)
        mine = {pid: (i - step) % count for i, pid in enumerate(self.order)}       # which chain each player holds now
        ideas = self.room.take_unused(self.id, "ideas", self.content["ideas"], count) if kind == "write" else []

        def phone(player):
            pid = player.id
            if pid not in mine:
                return wait("Look at the TV", "You can vote for your favourites later.", tag)
            if pid in slide.done:
                return wait("Passed on!", "Waiting for the others.", tag)
            chain = mine[pid]
            if kind == "write":
                return text_box(key, "Write a silly sentence for someone to draw.", label=tag, placeholder=ideas[chain],
                                max_len=TEXT_MAX, button="PASS IT ON", auto=True)
            if kind == "draw":
                return draw_pad(key, self.last_text(chain), label=tag, button="PASS IT ON", note="No words or letters!")
            if self.chains[chain][-1].get("strokes"):
                screen = text_box(key, "Describe this drawing in one sentence.", label=tag, placeholder="It looks like...",
                                  max_len=TEXT_MAX, button="PASS IT ON", auto=True)
                return dict(screen, img=self.image(chain, step - 1))
            return text_box(key, "The drawing got lost! Write any silly sentence.", label=tag, max_len=TEXT_MAX,
                            button="PASS IT ON", auto=True)

        def action(player, data):
            pid = player.id
            if pid not in mine or pid in slide.done:
                return
            page = {"by": pid, "kind": kind}
            if kind == "draw":
                page["strokes"] = drawing_value(data, key)
            else:
                page["text"] = text_value(data, key, TEXT_MAX)
            if page.get("strokes") or page.get("text"):
                self.chains[mine[pid]].append(page)
                slide.done.add(pid)

        def faces():
            return [{"face": self.pcolor(pid), "text": self.pname(pid), "dim": pid not in self.room.players,
                     "sub": "Done" if pid in slide.done else ("Drawing..." if kind == "draw" else "Writing...")}
                    for pid in self.players]

        slide = Slide(lambda: {"tag": tag, "title": TASK[kind], "color": GOLD, "cards": faces(), "cols": self.cols(),
                               "body": {"write": "The next person has to draw it.", "draw": "The sentence is on your phone. No words or letters!",
                                        "guess": "Describe the drawing on your phone. The next person draws what you write."}[kind],
                               "footer": f"{len(slide.done)} of {len(self.players)} done. No peeking at other phones."},
                      seconds=SECONDS[kind], phone=phone, on_action=action, need=self.players)
        return slide

    def fill_gaps(self):
        """Someone ran out of time or left: the chain goes on without their page."""
        for i, chain in enumerate(self.chains):
            if len(chain) == self.step:
                page = {"by": self.order[(i + self.step) % len(self.order)], "kind": kind_of(self.step), "lost": True}
                if self.step == 0:
                    page["text"] = self.room.take_unused(self.id, "ideas", self.content["ideas"], 1)[0]
                chain.append(page)

    # ---- the big reveal ----
    def page_title(self, page):
        name = self.pname(page["by"]).upper()
        if page["kind"] == "write":
            return f"{name}'S CHAIN STARTS" if not page.get("lost") else "THIS CHAIN STARTS"
        return f"{name} DREW" if page["kind"] == "draw" else f"{name} THOUGHT IT WAS"

    def show_chain(self, number):
        chain = self.chains[number]
        real = [i for i, page in enumerate(chain) if page.get("text") or page.get("strokes")]
        tag = f"CHAIN {number + 1} OF {len(self.chains)}"
        for i in real:
            page = chain[i]
            view = {"tag": tag, "title": self.page_title(page), "color": GOLD}
            if page.get("strokes"):
                view["img"] = self.image(number, i)
            else:
                view["body"] = page["text"]
            yield Slide(view, seconds=6 if page.get("strokes") else 5, phone=lambda p: wait("Look at the TV", "Here it comes...", tag))

        # ---- favourite page ----
        votes = {}

        def options(pid):
            return [i for i in real if chain[i]["by"] != pid and not chain[i].get("lost")]

        def name_of(i):
            return f"{self.pname(chain[i]['by'])}'s {'drawing' if chain[i]['kind'] == 'draw' else 'sentence'}"

        def cards(tally=None):
            top = max(tally.values(), default=0) if tally else 0
            made = []
            for i in real:
                card = {"label": self.pname(chain[i]["by"]), "color": self.pcolor(chain[i]["by"])}
                if chain[i].get("lost"):
                    card = {"label": "Couch Arcade"}
                if chain[i].get("strokes"):
                    card["img"] = self.image(number, i)
                else:
                    card["text"] = chain[i]["text"]
                if tally is not None:
                    card["sub"] = plural(tally.get(i, 0), "vote")
                    card["ring"] = AMBER if top and tally.get(i) == top else ""
                made.append(card)
            return made

        def phone(player):
            mine = options(player.id)
            if not mine:
                return wait("Look at the TV", "", tag)
            return choice([(i, name_of(i), self.pcolor(chain[i]["by"])) for i in mine], title="Your favourite page?", label=tag,
                          picked=str(votes[player.id]) if player.id in votes else None, done="")

        def action(player, data):
            pick = picked(data, options(player.id))
            if pick is not None:
                votes[player.id] = pick
                vote.done.add(player.id)

        voters = [pid for pid in self.players if options(pid)]
        vote = Slide(lambda: {"tag": tag, "title": "PICK YOUR FAVOURITE", "color": GOLD, "cards": cards(), "cols": min(len(real), 3),
                              "footer": f"{len(votes)} votes in. {VOTE_POINTS} points for every vote."},
                     seconds=25, phone=phone, on_action=action, need=voters)
        yield vote
        tally, gained = {}, {}
        for pick in votes.values():
            tally[pick] = tally.get(pick, 0) + 1
        for i, count in tally.items():
            gained[chain[i]["by"]] = gained.get(chain[i]["by"], 0) + count * VOTE_POINTS
        for pid, points in gained.items():
            self.award(pid, points)
        yield Slide({"tag": tag, "title": "THE VOTES ARE IN" if votes else "NO VOTES", "color": TEAL if votes else PINK,
                     "cards": cards(tally), "cols": min(len(real), 3)}, seconds=6,
                    phone=lambda p: info(f"+{gained[p.id]:,} points", "Somebody loved your page.", tag) if gained.get(p.id)
                    else wait("Look at the TV", "", tag))

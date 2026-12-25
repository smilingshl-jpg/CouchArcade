"""Art Auction: draw something, then bid on everyone's art. Only a few people know what each piece is really worth."""

from .base import (AMBER, MUTED, PINK, TEAL, Game, Slide, choice, draw_pad, drawing_value, info, peek, picked, plural, wait,
                   with_peek)

START_MONEY = 2000
STEP = 100
VALUES = list(range(200, 1600, 100))        # what a drawing can really be worth
TIPS = 2                                    # how many real values each player is told
FIRST_BID_SECONDS = 15
NEXT_BID_SECONDS = 6
ROSE = "#ffa3d1"


def drawings_each(players):
    return 2 if players <= 5 else 1


class ArtAuction(Game):
    id = "art_auction"
    name = "Art Auction"
    mono = "AA"
    badge = ROSE
    meta = "3–8 players"
    pitch = "Draw something silly, then bid on everybody's art. Some of it is worth a fortune, and only a few people know which."
    how = (f"Draw what your phone says. Every drawing gets a secret value from ${VALUES[0]} to ${VALUES[-1]:,}.",
           f"Your phone tells you the real value of {TIPS} drawings. Tap BID to buy. The artist gets half the price.",
           "Bluff, push the price up, or stay quiet. Money plus the real value of your art decides who wins.")
    min_players = 3
    max_players = 8
    min_present = 2
    rest = "watch"
    minutes = 12
    wave = 2

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        saved = self.progress
        self.round = int(saved.get("round", 0))                 # drawing rounds finished
        self.prompts = {int(pid): list(row) for pid, row in saved.get("prompts", {}).items()}
        self.art = [dict(piece) for piece in saved.get("art", [])]
        self.money = {pid: int(saved.get("money", {}).get(str(pid), START_MONEY)) for pid in self.players}
        self.tips = {int(pid): list(row) for pid, row in saved.get("tips", {}).items()}
        self.lot = int(saved.get("lot", 0))
        self.images = {}

    def save(self):
        self.checkpoint(round=self.round, prompts={str(pid): row for pid, row in self.prompts.items()},
                        art=[dict(piece) for piece in self.art], money={str(pid): cash for pid, cash in self.money.items()},
                        tips={str(pid): row for pid, row in self.tips.items()}, lot=self.lot)

    def amount(self, score):
        return f"${score:,}"

    def image(self, number):
        if number not in self.images:
            self.images[number] = self.room.add_drawing(self.art[number]["strokes"])
        return self.images[number]

    def flow(self):
        each = drawings_each(len(self.players))
        if not self.prompts:
            yield self.how_to_play()
            dealt = self.room.take_unused(self.id, "prompts", self.content["prompts"], each * len(self.players))
            self.prompts = {pid: dealt[i * each:(i + 1) * each] for i, pid in enumerate(self.players)}
        while self.round < each:
            self.save()
            yield self.draw_slide(self.round, each)
            self.round += 1
        if not self.tips:
            self.price_the_art()
        while self.lot < len(self.art):
            self.save()
            yield from self.sell(self.lot)
        if self.art:
            yield self.true_values()
        for pid in self.players:
            self.scores[pid] = self.money[pid] + sum(p["value"] for p in self.art if p.get("owner") == pid) if self.art else 0
        yield from self.finale()

    # ---- drawing ----
    def draw_slide(self, number, each):
        tag = f"DRAWING {number + 1} OF {each}" if each > 1 else "TIME TO DRAW"
        key = f"aa-{number}"

        def phone(player):
            if player.id not in self.players:
                return wait("Look at the TV", "You are watching this one. You play in the next game.", tag)
            if player.id in slide.done:
                return wait("Hung on the wall", "Waiting for the other artists.", tag)
            return draw_pad(key, self.prompts[player.id][number], label=tag)

        def action(player, data):
            strokes = drawing_value(data, key)
            if player.id in self.players and player.id not in slide.done and strokes:
                self.art.append({"by": player.id, "prompt": self.prompts[player.id][number], "strokes": strokes})
                slide.done.add(player.id)

        slide = Slide(lambda: {"tag": tag, "title": "MAKE SOME ART", "color": ROSE,
                               "body": "Draw what your phone says. Good or bad, somebody will buy it.",
                               "cards": [{"face": self.pcolor(pid), "text": self.pname(pid),
                                          "sub": "Done" if pid in slide.done else "Drawing..."} for pid in self.players],
                               "cols": self.cols(), "footer": f"{len(slide.done)} of {len(self.players)} done."},
                      seconds=80, phone=phone, on_action=action, need=self.players)
        return slide

    def price_the_art(self):
        """Hidden values, a shuffled order, and who is told what."""
        self.rng.shuffle(self.art)
        for piece, value in zip(self.art, self.rng.sample(VALUES, len(self.art))):
            piece["value"] = value
        for pid in self.players:
            others = [i for i, piece in enumerate(self.art) if piece["by"] != pid]
            self.tips[pid] = self.rng.sample(others, min(TIPS, len(others)))

    # ---- one auction ----
    def sell(self, number):
        piece = self.art[number]
        artist = piece["by"]
        tag = f"LOT {number + 1} OF {len(self.art)} · BY {self.pname(artist).upper()}"
        name = piece["prompt"]
        sale = {"price": 0, "leader": None}

        def tip_card(pid):
            if number in self.tips.get(pid, []):
                return peek(self.amount(piece["value"]), "That is what it is really worth. Keep it quiet.", "INSIDER TIP", AMBER)
            later = sum(1 for i in self.tips.get(pid, []) if i > number)
            return peek("NO TIP", "You don't know what this one is worth." + (
                f" You have a tip for {plural(later, 'drawing')} still to come." if later else ""), "INSIDER TIP", MUTED)

        def phone(player):
            pid, price, bid = player.id, sale["price"], sale["price"] + STEP
            if pid not in self.players:
                return dict(wait(name, "You are watching this one.", tag), img=self.image(number))
            cash = f"You have {self.amount(self.money[pid])}."
            if pid == artist:
                screen = wait("Your drawing!", f"You get half the price. Talk it up! {cash}", tag)
            elif pid == sale["leader"]:
                screen = wait(f"You're winning at {self.amount(price)}", f"If nobody bids more, it is yours. {cash}", tag)
            elif self.money[pid] < bid:
                screen = wait("Too rich for you", f"The next bid is {self.amount(bid)}. {cash}", tag)
            else:
                screen = choice([("bid", f"BID {self.amount(bid)}")], title=name, text=cash, label=tag, key=str(price), done="")
            screen = dict(screen, img=self.image(number))
            return screen if pid == artist else with_peek(screen, tip_card(pid))

        def action(player, data):
            # key is the price the player saw, so two taps at once never bid twice.
            pid, bid = player.id, sale["price"] + STEP
            if pid not in self.players or pid in (artist, sale["leader"]) or self.money[pid] < bid:
                return
            if picked(data, ["bid"]) and data.get("key") == str(sale["price"]):
                sale.update(price=bid, leader=pid)
                self.room.give_time(NEXT_BID_SECONDS)

        yield Slide(lambda: {"tag": tag, "title": name.upper(), "color": ROSE, "img": self.image(number), "ticks": True,
                             "bodyLabel": "HIGHEST BID" if sale["leader"] else "NO BIDS YET",
                             "body": f"{self.amount(sale['price'])} · {self.pname(sale['leader'])}" if sale["leader"]
                             else f"Starts at {self.amount(STEP)}",
                             "footer": f"Tap BID on your phone. {self.pname(artist)} gets half the price."},
                    seconds=FIRST_BID_SECONDS, phone=phone, on_action=action)

        buyer, price = sale["leader"], sale["price"]
        if buyer:
            self.money[buyer] -= price
            self.money[artist] += price // 2
            piece.update(owner=buyer, paid=price)
        self.lot = number + 1
        self.save()

        def sold_phone(player):
            if player.id not in self.players:
                return wait("Sold!" if buyer else "Not sold", "", tag)
            cash = f"You have {self.amount(self.money[player.id])}."
            if buyer and player.id == buyer:
                return info("It's yours!", f"You paid {self.amount(price)}. {cash}", tag)
            if buyer and player.id == artist:
                return info(f"+{self.amount(price // 2)}", f"Half the price goes to the artist. {cash}", tag)
            return wait("Sold!" if buyer else "Not sold", cash, tag)

        yield Slide({"tag": tag, "title": f"SOLD TO {self.pname(buyer).upper()}" if buyer else "NOBODY WANTED IT",
                     "color": TEAL if buyer else PINK, "img": self.image(number),
                     "body": f"{name}, for {self.amount(price)}" if buyer else name}, seconds=5, phone=sold_phone)

    def true_values(self):
        cards = []
        for i, piece in enumerate(self.art):
            owner = piece.get("owner")
            good = owner and piece["value"] >= piece["paid"]
            cards.append({"img": self.image(i), "text": f"Worth {self.amount(piece['value'])}",
                          "sub": f"{self.pname(owner)} paid {self.amount(piece['paid'])}" if owner else "Not sold",
                          "ring": "" if not owner else TEAL if good else PINK})

        def phone(player):
            if player.id not in self.players:
                return wait("Look at the TV", "", "TRUE VALUES")
            mine = [p for p in self.art if p.get("owner") == player.id]
            worth = sum(p["value"] for p in mine)
            return info(self.amount(self.money[player.id] + worth),
                        f"{self.amount(self.money[player.id])} in money, and {plural(len(mine), 'drawing')} worth "
                        f"{self.amount(worth)}.", "TRUE VALUES")

        return Slide({"tag": "TRUE VALUES", "title": "WHAT WAS IT REALLY WORTH?", "color": ROSE, "cards": cards,
                      "cols": min(5, max(3, (len(cards) + 1) // 2)),
                      "footer": "Your money plus the real value of your art is your score."}, seconds=14, phone=phone)

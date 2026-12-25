"""What Werewolf and Traitor Ship share: secret roles, people who are out, and faces on the TV."""

from .base import AMBER, Game, Slide, choice, peek, wait, with_peek


class SecretGame(Game):
    role_name = {}              # role id -> what players read
    out_text = "Keep a straight face and don't give anything away."

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self.roles = {int(pid): role for pid, role in self.progress.get("roles", {}).items()}
        self.alive = list(self.progress.get("alive", self.players))

    def save_sides(self, **more):
        self.checkpoint(roles={str(pid): role for pid, role in self.roles.items()}, alive=list(self.alive), **more)

    def living(self):
        return [pid for pid in self.alive if pid in self.room.players]      # removed from the room counts as out

    def on_side(self, role):
        return [pid for pid in self.living() if self.roles[pid] == role]

    def out_screen(self, tag, title="You're out"):
        """People who are out may know everything. They are asked to keep it to themselves."""
        roles = ", ".join(f"{self.pname(pid)}: {self.role_name[self.roles[pid]]}" for pid in self.players)
        return with_peek(wait(title, self.out_text, tag), peek("WHO IS WHO", roles + ".", "ONLY FOR YOU", AMBER))

    def screen_for(self, player, tag, living):
        """living(pid) makes the screen for someone still in the game."""
        if player.id not in self.roles:
            return wait("Look at the TV", "You are watching this one. You play in the next game.", tag)
        if player.id not in self.living():
            return self.out_screen(tag)
        return living(player.id)

    def role_card(self, pid):
        """The secret card that stays on this player's phone all game."""
        raise NotImplementedError

    def look_slide(self, tag, body, mood, color):
        """Everyone looks at their role and taps GOT IT."""
        def living(pid):
            if pid in slide.done:
                screen = wait("Keep it secret", "Waiting for the others to look. You can peek again any time.", tag)
            else:
                screen = choice([("ok", "GOT IT")], title="Tap the card to see who you are", label=tag, done="",
                                text="Hold your phone so nobody else can see it.")
            return with_peek(screen, self.role_card(pid))

        def action(player, data):
            if player.id in self.living() and data.get("kind") == "pick":
                slide.done.add(player.id)

        slide = Slide(lambda: {"tag": tag, "title": "LOOK AT YOUR PHONE", "mood": mood, "color": color, "body": body,
                               "cards": self.faces(lambda pid: "Ready" if pid in slide.done else "Looking..."),
                               "cols": self.cols(), "footer": "Hold your phone close. Nobody else may see your card."},
                      seconds=40, phone=lambda p: self.screen_for(p, tag, living), on_action=action, need=self.living())
        return slide

    def faces(self, note, ring=None):
        """One card per player. note(pid) is the small line under a living player's name."""
        cards, living = [], self.living()
        for pid in self.players:
            here = pid in living
            cards.append({"face": self.pcolor(pid), "text": self.pname(pid), "dim": not here,
                          "sub": note(pid) if here else f"Out · {self.role_name[self.roles[pid]]}",
                          "ring": (ring or {}).get(pid, "")})
        return cards

    def final_faces(self, winners):
        living = self.living()
        return [{"face": self.pcolor(pid), "text": self.pname(pid), "dim": pid not in living,
                 "sub": self.role_name[self.roles[pid]] + ("" if pid in living else " · out"),
                 "ring": AMBER if pid in winners else ""} for pid in self.players]

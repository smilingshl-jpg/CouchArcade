"""The list of games on the cabinet. Games not built yet show as "coming soon"."""

from .base import Game
from .caption_battle import CaptionBattle
from .charades import Charades


def coming_soon(game_id, name, mono, badge, meta, pitch, wave=1, low=3, high=8):
    return type(f"Soon_{game_id}", (Game,), {
        "id": game_id, "name": name, "mono": mono, "badge": badge, "meta": meta, "pitch": pitch,
        "wave": wave, "ready": False, "min_players": low, "max_players": high})


_ALL = [
    CaptionBattle,
    Charades,
    coming_soon("fake_facts", "Fake Facts", "FF", "#9db7ff", "3–8 + audience",
                "A strange true fact with a blank. Write a fake answer that fools everyone, and find the real one."),
    coming_soon("who_said_it", "Who Said It?", "WS", "#f28ab2", "3–10 players",
                "Answer a question about yourself. Then guess which friend wrote each answer.", high=10),
    coming_soon("odd_one_out", "Odd One Out", "OO", "#5ad1c4", "4–10 players",
                "Everyone gets the same secret word, except one faker who has to bluff along.", low=4, high=10),
    coming_soon("split_the_room", "Split the Room", "SR", "#c6e27a", "3–16 players",
                "Finish a \"would you...?\" so the room splits as close to 50/50 as you can.", high=16),
    coming_soon("room_poll", "Room Poll", "RP", "#ff9f7a", "4–16 players",
                "Everyone answers a secret yes/no. One player guesses what percent of the room said yes.", low=4, high=16),
    coming_soon("same_wave", "Same Wave", "SW", "#7ad3ff", "3–16 players",
                "One player sees a hidden spot on a scale and gives a clue. Everyone else tries to land on it.", high=16),
    coming_soon("werewolf", "Werewolf", "WF", "#d3a6ff", "6–16 players",
                "Secret roles on every phone. Werewolves strike at night, the village hunts them by day.", 2, 6, 16),
    coming_soon("traitor_ship", "Traitor Ship", "TS", "#7fe0a1", "4–10 players",
                "Hidden traitors on a spaceship get slightly different questions. Spot them in time.", 2, 4, 10),
    coming_soon("deadly_quiz", "Deadly Quiz", "DQ", "#ff7a8a", "3–8 players",
                "Trivia with a spooky host. Get it wrong and play a minigame to survive.", 2),
    coming_soon("sketch_chain", "Sketch Chain", "SC", "#ffd166", "4–10 players",
                "Write a silly sentence, the next person draws it, the next describes the drawing.", 2, 4, 10),
    coming_soon("art_auction", "Art Auction", "AA", "#ffa3d1", "3–8 players",
                "Everyone draws two things, then the drawings are auctioned. Richest player wins.", 2),
]

GAMES = {cls.id: cls for cls in _ALL}
GAME_ORDER = [cls.id for cls in _ALL]

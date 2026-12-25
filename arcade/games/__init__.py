"""The list of games on the cabinet. Games not built yet show as "coming soon"."""

from .base import Game
from .caption_battle import CaptionBattle
from .charades import Charades
from .fake_facts import FakeFacts
from .odd_one_out import OddOneOut
from .room_poll import RoomPoll
from .same_wave import SameWave
from .split_the_room import SplitTheRoom
from .who_said_it import WhoSaidIt


def coming_soon(game_id, name, mono, badge, meta, pitch, wave=1, low=3, high=8):
    return type(f"Soon_{game_id}", (Game,), {
        "id": game_id, "name": name, "mono": mono, "badge": badge, "meta": meta, "pitch": pitch,
        "wave": wave, "ready": False, "min_players": low, "max_players": high})


_ALL = [
    CaptionBattle,
    Charades,
    FakeFacts,
    WhoSaidIt,
    OddOneOut,
    SplitTheRoom,
    RoomPoll,
    SameWave,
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

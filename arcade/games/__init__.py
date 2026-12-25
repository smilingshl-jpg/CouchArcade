"""The list of games on the cabinet, in the order they are shown."""

from .art_auction import ArtAuction
from .caption_battle import CaptionBattle
from .charades import Charades
from .deadly_quiz import DeadlyQuiz
from .fake_facts import FakeFacts
from .odd_one_out import OddOneOut
from .room_poll import RoomPoll
from .same_wave import SameWave
from .sketch_chain import SketchChain
from .split_the_room import SplitTheRoom
from .traitor_ship import TraitorShip
from .werewolf import Werewolf
from .who_said_it import WhoSaidIt


_ALL = [
    CaptionBattle,
    Charades,
    FakeFacts,
    WhoSaidIt,
    OddOneOut,
    SplitTheRoom,
    RoomPoll,
    SameWave,
    Werewolf,
    TraitorShip,
    DeadlyQuiz,
    SketchChain,
    ArtAuction,
]

GAMES = {cls.id: cls for cls in _ALL}
GAME_ORDER = [cls.id for cls in _ALL]

# Couch Arcade

Party games for a group. The PC shows the game on the TV, and everyone plays on their
phone's browser. Nothing to install on phones.

## Play

1. Run `dist\CouchArcade.exe` on the PC. The TV screen opens full screen in its own window.
2. The first time, Windows may ask about the firewall. Tick **both** boxes (Private and
   Public) and press Allow. Many home Wi-Fi networks are set to Public in Windows, so
   ticking only Private can keep phones out.
3. Everyone scans the QR code on the TV with their phone camera (phones must be on the same
   Wi-Fi as the PC) and types a name. The code is on the game list, so people can join
   before you pick a game.
4. Pick a game and press PLAY.
5. Press START on the PC, or on the first phone that joined.

**Guests not on your Wi-Fi?** Press **Add Wi-Fi** once and type your Wi-Fi password. The TV
then shows two codes: one that puts a phone on the Wi-Fi, and one that joins the game. The
password is locked with your Windows account and stays on this PC.

Keys on the PC: **J** shows the codes full screen at any time, even in the middle of a game.
During a game, **Space** skips a slide, **P** pauses, **M** turns the countdown beeps off. **Desktop icon** on the game list puts a shortcut on the desktop.
**Quit** closes the program. The PC will not go to sleep while the program is open.

## Moving it to another PC

Copy `CouchArcade.exe`. It is one file and needs nothing installed (Windows 10 or 11).
Windows may show a blue "unknown publisher" box, because the exe is not signed.

## A phone can't connect?

Press **Phone can't connect?** next to the QR code. In short:

- The phone must be on the same Wi-Fi. Not mobile data, and not a guest network.
- Type the address shown under the QR code into the phone's browser.
- If someone pressed Cancel on the Windows firewall question, press **Let phones through
  the firewall** and say Yes. It only lets in devices on your own network, only for this
  program.
- No Wi-Fi? Turn on Mobile hotspot in the Windows settings and connect the phones to it.

## Games

| Game | Players | What you do |
|---|---|---|
| Caption Battle | 3 to 8, others vote | Write funny answers, two go head to head |
| Charades | 3 to 16 | Act out the word on your phone, everyone shouts |
| Fake Facts | 3 to 8, others guess | Write a fake answer, find the true one |
| Who Said It? | 3 to 10 | Guess which friend wrote each answer |
| Odd One Out | 4 to 10 | Everyone knows the word except one faker |
| Split the Room | 3 to 16 | Finish a "would you...?" that splits the vote |
| Room Poll | 4 to 16 | Guess what percent of the room said yes |
| Same Wave | 3 to 16 | Give a clue for a hidden spot on a scale |
| Werewolf | 6 to 16 | Secret roles: wolves strike at night, the village votes by day |
| Traitor Ship | 4 to 10 | Traitors get a slightly different question. Spot them |
| Deadly Quiz | 3 to 8 | Trivia in a haunted museum. Wrong answers send you to the cellar |
| Sketch Chain | 4 to 10 | Write it, draw it, describe it, pass it on |
| Art Auction | 3 to 8 | Draw something silly, then bid on everybody's art |

Each Fake Facts entry in `content/fake_facts.json` names the Wikipedia article it came
from and the words in that article that back it up.

## If a phone drops out

- A phone that locks or loses Wi-Fi shows "Reconnecting..." and gets back in by itself.
- A dropped player keeps their seat and score. The room waits about 20 seconds for them,
  then carries on.
- New phone, or the saved seat is lost? Join with the same name and choose
  "Take my seat back".
- If the program closes mid-game, start it again within 10 minutes and press
  "Resume last game". It restarts from the beginning of the round that was being played.

## Where things are saved

`%LOCALAPPDATA%\CouchArcade`: the Most Wins board (`wins.json`), the resume file and a log.

## For development

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python run.py                      # run from source
powershell -ExecutionPolicy Bypass -File tools\test.ps1      # all tests, side by side
powershell -ExecutionPolicy Bypass -File tools\build.ps1     # tests, then builds the exe
```

Test without real phones (pretend phones join and play):

```
.venv\Scripts\python run.py --port 8195 --no-open --stay --speed 0.05 --home some\temp\folder
.venv\Scripts\python tools\fake_players.py --url http://127.0.0.1:8195 --game same_wave --count 8 --start --flaky
```

How it is built: `arcade/server.py` (web server), `arcade/room.py` (players, timers,
reconnects, the slideshow engine), `arcade/games/` (one file per game; a game is a
function that yields one slide at a time), `content/` (prompts), `web/` (TV and phone
pages). The plan and the mockups are in `docs/`.

Fonts: Bungee and Rubik, SIL Open Font License (see `web/fonts/LICENSE.txt`).

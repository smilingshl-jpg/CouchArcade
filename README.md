# Couch Arcade

Party games for a group. The PC shows the game on the TV, and everyone plays on their
phone's browser. Nothing to install on phones.

## Play

1. Run `dist\CouchArcade.exe` on the PC. The TV screen opens full screen.
2. The first time, Windows asks to allow it through the firewall. Say yes (Private networks).
3. Pick a game and press PLAY. A QR code appears.
4. Everyone scans the QR code with their phone camera (phones must be on the same Wi-Fi
   as the PC) and types a name.
5. Press START on the PC, or on the first phone that joined.

On the PC during a game: **Space** skips a slide, **P** pauses. The Quit button on the
game list closes the program.

## Games

Ready now: **Caption Battle** (3 to 8 players, extra people vote as audience).
The other tiles say "Coming soon".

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
.venv\Scripts\python -m unittest discover -s tests -t .
powershell -ExecutionPolicy Bypass -File tools\build.ps1     # tests, then builds the exe
```

Test without real phones (pretend phones join and play):

```
.venv\Scripts\python run.py --port 8195 --no-open --stay --speed 0.05 --home some\temp\folder
.venv\Scripts\python tools\fake_players.py --url http://127.0.0.1:8195 --count 8 --start --flaky
```

How it is built: `arcade/server.py` (web server), `arcade/room.py` (players, timers,
reconnects, the slideshow engine), `arcade/games/` (one file per game; a game is a
function that yields one slide at a time), `content/` (prompts), `web/` (TV and phone
pages). The plan and the mockups are in `docs/`.

Fonts: Bungee and Rubik, SIL Open Font License (see `web/fonts/LICENSE.txt`).

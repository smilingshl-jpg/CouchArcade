# Couch Arcade: wave 1 build plan

## Context

You want Jackbox-style party games for big groups: one `.exe` on the PC shows the main
screen on the TV, and phones join by scanning a QR code, with nothing to install.
The mockup (https://claude.ai/artifact/HtchpjRAzaFPucddXmXnfr) is approved as the look.
This plan covers **wave 1: the shared app plus 7 games**. Wave 2 (Werewolf, Traitor Ship,
Deadly Quiz, Sketch Chain, Art Auction) is planned later and reuses everything built here.

Wave 1 games: Caption Battle, Fake Facts, Who Said It?, Odd One Out, Split the Room,
Room Poll, Same Wave.

All names, prompts and art are our own. No Jackbox or Wavelength content.

## Where it lives

- New folder `couch-arcade`, new git repo
  (commits as smilingshl-jpg, no co-author line). Local only, nothing sent to GitHub
  unless you ask.
- Python 3.13 in a `.venv`. Two packages to install: `qrcode` (makes the QR code) and
  `pyinstaller` (makes the exe). Neither is on this PC yet. The server itself uses only
  what comes with Python.
- The mockup files get copied into `docs/mockup/` so the design reference is not lost
  (it is in a temp folder now).

## How it is built

```
couch-arcade/
  run.py                 start here (also what the exe runs)
  arcade/
    server.py            web server, long-poll state, join/action/host routes
    room.py              players, scores, reconnect tokens, timers, audience
    netinfo.py           find the PC's Wi-Fi address, pick a free port, make the QR
    wifi.py              the optional Wi-Fi code (password locked with the Windows account)
    games/base.py        shared game steps: write -> vote -> reveal -> scores
    games/<one file per game>.py
  content/<game>.json    prompts, facts, word lists, scales (all original)
  web/tv.html + tv.js    TV screen: cabinet, lobby, each game's screens
  web/phone.html + phone.js   phone screen: join, text box, choices, dial, wait
  web/style.css          colours and fonts from the mockup (fonts bundled, works offline)
  tests/                 one test file per game + a full-party test
  tools/build.ps1        makes dist/CouchArcade.exe
  tools/fake_players.py  joins N pretend phones for testing
```

Key choices:

- **One server, two pages.** The TV page and phone page both ask the server "what should
  I show now?" and get back a small description (screen type + data). The server holds
  all the rules, so phones cannot cheat by reading other players' answers or roles.
- **Each game is one Python file** built from the same steps. After Caption Battle works,
  most other games are mainly new rules + new content.
- **TV window:** the exe opens the TV page full screen in Edge's app mode (no address
  bar); falls back to the normal browser. A Quit button on the TV closes the program.
- **Who controls the game:** only the PC itself (requests from this computer) can pick
  games, skip, kick a player, or quit. The first phone to join can also press Start.
- **Joining:** QR code holds `http://<PC address>:8090/`. If the PC has more than one
  network address, the lobby shows the others as "not working? try this".
  Windows asks once to allow it through the firewall.
- **Dropping out:** a phone that locks or refreshes is put straight back in (saved token).
  A timer always moves the game on, so one missing player never freezes it.
- **Big groups:** up to 16 players. In games capped at 8 writers (Caption Battle, Fake
  Facts), extra people join as audience and still vote.
- **Safety:** all player text is shown as plain text (no code can be injected), with
  length limits. Content is teen-friendly by default.

## Network errors and short disconnections

Party Wi-Fi is unreliable and phones lock all the time, so this is built into the shared
app (step 1), not added per game.

**On the phone**
- If the phone loses the server, it shows a small "Reconnecting..." bar and keeps trying
  (quickly at first, then every few seconds). It never throws the player out.
- When it gets back, it asks the server for the current screen and carries on. The server
  is the only place the game is stored, so nothing is lost.
- Sending an answer or vote is retried until the server confirms it. Each send carries its
  own id, so a retry can never count twice.
- Half-typed answers are saved on the phone, so a refresh or a drop does not wipe them.
- If it cannot connect for 15 seconds it says: "Can't reach the game. Check you are on
  the same Wi-Fi as the PC."
- Phones cannot be told to stay awake on a home network page (browsers only allow that on
  secure sites), so the plan relies on fast reconnect instead.

**On the server**
- A player who goes quiet for about 10 seconds is marked "away": dimmed on the TV, but
  they keep their seat, role and score, and can come back at any point in the game.
- A round ends when everyone who is connected has answered, or when the timer ends. An
  away player never holds the room up.
- If someone drops in the last seconds of a timer, the timer waits a few extra seconds
  once, to give them a chance to return.
- An away player's missing answer becomes a safety answer (or is skipped), and a missing
  vote is just not counted.
- Special turns: if the player whose turn it is (clue-giver in Same Wave, guesser in Room
  Poll) is away, the turn passes to the next player. If the faker in Odd One Out is away
  when the round starts, a different faker is picked.
- If too many players are away to continue, the TV shows "Waiting for players" and the
  game pauses instead of breaking. The PC can resume or end it.
- **Getting your seat back without the saved token** (new browser, dead battery, borrowed
  phone, or the PC's address changed): joining with the name of an away player offers
  "Take your seat back".
- Someone new joining mid-game watches and votes as audience, then plays the next game.

**On the PC**
- The TV page reconnects the same way, and a refresh picks the game back up.
- If the PC's network address changes mid-party (this PC's address has changed before),
  the TV shows a new QR code so phones can rescan and take their seats back.
- The game is saved to a small file at each step. If the program closes or crashes,
  starting it again within 10 minutes offers "Resume last game".

## Rules for each game (short)

| Game | Players | How it plays | Scoring |
|---|---|---|---|
| Caption Battle | 3–8 + audience | Each player answers 2 prompts; pairs face off; room votes. 2 rounds + a final where all answer one prompt. | 100 per vote, round 2 double, +250 clean sweep, final 300 per vote |
| Fake Facts | 3–8 + audience | True fact with a blank. Everyone writes a lie, then picks what they think is true. | 500 for the truth, 250 for each player you fool; later rounds worth more |
| Who Said It? | 3–10 | Everyone answers one personal question; each answer shown with no name; guess the writer. | 300 per right guess, writer +100 per person fooled |
| Odd One Out | 4–10 | All but one get the secret word; one-word clues; vote for the faker; caught faker may guess the word. | Others +200 if faker caught; faker +500 if not caught, +300 for guessing the word |
| Split the Room | 3–16 | Fill the blank in a "would you...?"; everyone votes yes/no. | Writer scores more the closer the vote is to 50/50 |
| Room Poll | 4–16 | Everyone answers a secret yes/no; one player guesses the percent; others bet higher/lower. | Guesser by closeness; +200 for a right bet |
| Same Wave | 3–16 | Clue-giver sees a hidden spot on a scale and writes a clue; everyone sets a dial. | 4/3/2 points by closeness; clue-giver gets the room average |

## Home screen leaderboard (most wins)

- The cabinet screen gets a **"Most wins"** board: top 5 names with their win counts,
  plus a small "games played" number.
- Whoever finishes a game in first place gets 1 win. A tie for first gives each tied
  player a win. Audience members cannot win.
- Wins are matched by player name (capitals ignored, so "maya" and "Maya" are the same)
  and saved in a small file on the PC, so the board is still there next party.
- The PC has a "Reset leaderboard" button (asks "are you sure" first).

## Game flow: every game is a slideshow

The server holds one "current slide" for the game. The TV shows that slide, and every
phone shows its matching screen. A slide ends when its timer runs out or when everyone
connected has done their part, then the next slide comes in with a short transition.
On the PC: Space = skip to next slide, P = pause. This is the same engine for all games.

Every game is wrapped in the same frame:

**Lobby -> How to play (10 s, skippable) -> [the game's own slides] -> Final scores ->
Winner (adds a win to the leaderboard) -> Play again / Back to cabinet**

The game's own slides, in order (TV slide / what phones show):

**Caption Battle** (2 rounds + final)
1. Write: "Answer on your phones", shows who is done / phones: 2 prompts, one at a time
2. Face-off: the prompt, then the two answers appear / phones: wait
3. Vote: timer runs / phones: tap A or B (the two writers wait)
4. Reveal: votes fill in, writers' names, points, clean-sweep banner / phones: your points
5. Repeat 2–4 for each pair, then Scores slide
6. Round 2: same again, points double
7. Final: one prompt for all -> all answers on one slide -> everyone votes -> reveal

**Fake Facts** (3 rounds: 3 facts, 3 facts, 1 final fact worth most)
1. The fact with its blank / phones: wait
2. Write: who is done / phones: type a lie (typing the truth asks for another lie)
3. Choices: all lies plus the truth, shuffled / phones: tap the one you believe
4. Reveal: each lie one at a time (who fell for it, then who wrote it), truth last
5. Scores, then next fact

**Who Said It?** (2–3 questions)
1. The question / phones: type your answer
2. One answer, no name / phones: tap who you think wrote it
3. Reveal: guesses on each face, then the writer lights up, points
4. Repeat 2–3 for each answer, then Scores, then next question

**Odd One Out** (3 rounds)
1. Roles: "Look at your phone" / phones: the secret word, or "You are the faker"
2. Clues: who is done / phones: type a one-word clue
3. Discuss: all clues on screen, timer / phones: wait
4. Vote: timer / phones: tap who you think is faking
5. Reveal: votes, then the faker
6. Faker's guess (only if caught): 6 possible words / faker's phone: pick one
7. The word, points, then Scores

**Split the Room** (2 rounds)
1. Write: who is done / phones: fill the blank in your scenario
2. One finished scenario / phones: tap Yes or No
3. Reveal: a bar splits into yes and no, how close to 50/50, writer's points
4. Repeat 2–3 for each scenario, then Scores

**Room Poll** (each player guesses once, up to 8 turns)
1. The question / phones: answer Yes or No in secret
2. Guess: "Maya, what percent said yes?" with a live dial / guesser's phone: slider
3. Bets: the guess is locked / other phones: Higher or Lower
4. Reveal: real percent slides in, points
5. Next guesser, Scores every few turns

**Same Wave** (each player gives a clue once, up to 8 turns)
1. Clue: "Priya is thinking..." / clue-giver's phone: the scale, the hidden target, a
   box for the clue. Others: wait
2. Guess: the clue and the empty dial / phones: drag your own dial
3. Reveal: target zone opens, everyone's guess lands, points
4. Next clue-giver, Scores every few turns

Content to write: about 100 caption prompts, 40 fake facts (each checked against a real
source before it goes in), 60 personal questions, 80 secret words in categories,
50 split scenarios, 60 poll questions, 60 scales.

## Build order (a commit after each step)

0. **Mockups first, no code.** Added to the existing mockup page:
   - the home screen with the "Most wins" leaderboard, and an Art Auction tile;
   - one **slideshow board per wave 1 game** (7 boards): the TV slide on the left, the
     matching phone screen on the right, a strip on top naming every slide with the
     current one lit, and Back / Next buttons to step through the whole game in order.
   **Then I stop and wait for your OK on the mockups before writing any game code.**
1. **Shell:** server, cabinet screen, lobby with real QR code, join from a phone, quit,
   the slideshow engine, the "Most wins" leaderboard, and all the reconnect handling
   above (retry, away players, seat back by name, resume after a crash). Build the exe once here to prove packaging works early.
2. **Caption Battle**, fully playable. **You test this one with real phones before I go on.**
3. Fake Facts
4. Who Said It?
5. Odd One Out
6. Split the Room
7. Room Poll
8. Same Wave (needs the drag dial on the phone)
9. Finish: audience voting, kick player, settings (round count, timer length),
   final exe at `dist/CouchArcade.exe`, short README.

## Wave 2 (planned in detail later, listed here so wave 1 leaves room for it)

Werewolf, Traitor Ship, Deadly Quiz, plus two drawing games that share one phone
drawing pad:

- **Sketch Chain** (the Gartic Phone-style game): everyone writes a silly sentence, the
  next player draws it, the next describes the drawing, and so on. At the end every chain
  replays on the TV. No scores, just laughs (optional "favourite" vote).
- **Art Auction** (a simpler take on Idiotic Investing / Jackbox's Bidiots): everyone
  draws 2 prompts. Each drawing is then auctioned on the TV and players bid by tapping
  +$100 on their phone. Each player secretly knows the real value of a couple of the
  pieces. Richest at the end (cash left + value of art bought) wins. Kept simple: no
  loans, no special cards, one auction round.

Wave 1 prepares for these by keeping "what a phone can show" open-ended (a drawing pad
and a bid button are just two more screen types) and by letting the server store
pictures as well as text.

## How it gets checked

- **Rule tests** for every game (pairing, scoring, ties, a player leaving mid-round,
  too few players), run with `python -m unittest`.
- **Full-party test:** `tools/fake_players.py` joins 3, 8 and 16 pretend phones over the
  real server and plays each game start to finish.
- **Disconnection tests:** pretend phones drop mid-answer and come back, send the same
  answer twice, lose their token and rejoin by name, and all drop at once (game pauses).
  Also: the turn player goes away, the server is stopped and restarted mid-game (resume),
  and the phone page is cut off in the browser to see the "Reconnecting..." bar recover.
- **Browser check:** TV page at 1280 wide and phone page at 375 wide in the built-in
  browser, for each game's screens, compared with the mockup.
- **Exe check:** run the built exe, join from the browser pane, play a round, quit.
- **Not possible for me to check:** real phones on your Wi-Fi and the Windows firewall
  prompt. That is your test at step 2 (and again at the end).

// The TV screen. It asks the server what to show and draws it. All rules live on the server.

const stage = document.getElementById('stage');
let state = null;
let version = 0;
let lastSlide = -1;
let timerEnds = null;       // performance.now() value when the slide timer hits 0
let offlineSince = null;
let confirmReset = false;
let help = false;
let codes = false;           // the big "how to get in" screen is open
let muted = false;
try { muted = localStorage.getItem('ca_muted') === '1'; } catch (e) { /* not saved */ }

// Short beeps for the last seconds of a turn, for when nobody is looking at the clock.
let audio = null;
let lastBeep = null;
function beep(pitch, length) {
  if (muted) return;
  try {
    audio = audio || new AudioContext();
    if (audio.state === 'suspended') audio.resume();
    const tone = audio.createOscillator();
    const volume = audio.createGain();
    tone.frequency.value = pitch;
    volume.gain.setValueAtTime(0.18, audio.currentTime);
    volume.gain.exponentialRampToValueAtTime(0.001, audio.currentTime + length);
    tone.connect(volume).connect(audio.destination);
    tone.start();
    tone.stop(audio.currentTime + length);
  } catch (e) { /* no sound on this PC */ }
}
function toggleSound() {
  muted = !muted;
  try { localStorage.setItem('ca_muted', muted ? '1' : '0'); } catch (e) { /* not saved */ }
  if (!muted) beep(880, 0.15);
  render();
}

function fit() {
  const scale = Math.min(window.innerWidth / 1280, window.innerHeight / 720);
  stage.style.transform = `translate(-50%, -50%) scale(${scale})`;
}
window.addEventListener('resize', fit);
fit();

async function host(cmd, extra) {
  try {
    const { data } = await postJSON('/api/host', { cmd, ...(extra || {}) });
    if (data && (data.error || data.message)) flash(data.error || data.message, !data.error);
  } catch (e) { /* the poll loop shows the connection problem */ }
}

let flashText = '';
let flashTimer = null;
let flashGood = false;
function flash(text, good) {
  flashText = text;
  flashGood = !!good;
  clearTimeout(flashTimer);
  flashTimer = setTimeout(() => { flashText = ''; render(); }, 4000);
  render();
}

async function loop() {
  for (;;) {
    try {
      const reply = await fetch(`/api/state?tv=1&v=${version}`, { cache: 'no-store' });
      if (!reply.ok) throw new Error('bad reply');
      state = await reply.json();
      version = state.v;
      offlineSince = null;
      const slide = state.slide;
      timerEnds = slide && slide.remaining != null && !state.paused && !state.waiting
        ? performance.now() + slide.remaining * 1000 : null;
      render();
      if (state.closing) return;
    } catch (e) {
      if (offlineSince === null) offlineSince = Date.now();
      render();
      await sleep(1000);
    }
  }
}

// ------------------------------------------------------------------ getting in
const gameCode = (spot) => art('/qr.svg?for=' + encodeURIComponent(state.join), 'code ' + spot, 'QR code to join the game');
const wifiCode = (spot) => art('/wifi.svg?v=' + state.wifi, 'code ' + spot, 'QR code to get on the Wi-Fi');
const showCodes = (on) => { codes = on; render(); };

// Both codes side by side, or only the game code when no Wi-Fi code was added.
function codePair(spot) {
  return h('div', { class: 'code-pair' },
    state.wifi ? h('div', {}, h('div', { class: 'code-title' }, '1. GET ON THE WI-FI'), h('div', { class: 'qr' }, wifiCode(spot))) : null,
    h('div', {}, h('div', { class: 'code-title' }, state.wifi ? '2. JOIN THE GAME' : 'SCAN TO JOIN'), h('div', { class: 'qr' }, gameCode(spot))));
}

function codesPanel() {
  const here = state.players.filter((p) => p.on);
  return h('div', { class: 'overlay codes', onclick: (e) => { if (e.target === e.currentTarget) showCodes(false); } },
    h('div', { class: 'display' }, 'JOIN ON YOUR PHONE'),
    codePair('huge'),
    h('p', {}, state.wifi ? 'Already on the Wi-Fi? Scan only the second code. Or type ' : 'Point your phone camera at the code. Or type ', h('b', {}, state.join)),
    h('div', { class: 'faces' }, here.length ? here.map((p) => face(p)) : null,
      h('span', {}, here.length === 1 ? '1 player in' : `${here.length} players in`)),
    h('div', { class: 'host-row' },
      h('button', { class: 'ghost', onclick: openWifi }, state.wifi ? 'Change Wi-Fi code' : 'Add a Wi-Fi code'),
      h('button', { class: 'start small-start', onclick: () => showCodes(false) }, 'CLOSE (J)')));
}

// The Wi-Fi form is outside the stage, because the stage is redrawn while someone is typing.
const wifiForm = (() => {
  const name = h('input', { id: 'wifi-name', maxlength: 32, autocomplete: 'off', spellcheck: 'false' });
  const password = h('input', { id: 'wifi-pass', type: 'password', maxlength: 63, autocomplete: 'off' });
  const show = h('input', { type: 'checkbox', onchange: () => { password.type = show.checked ? 'text' : 'password'; } });
  const wrong = h('div', { class: 'wifi-wrong', role: 'alert' });
  const remove = h('button', { class: 'ghost', type: 'button', onclick: () => { host('wifi_off'); box.close(); } }, 'Remove');
  const form = h('form', { onsubmit: async (e) => {
    e.preventDefault();
    try {
      const { data } = await postJSON('/api/host', { cmd: 'wifi', name: name.value, password: password.value });
      if (data.error) { wrong.textContent = data.error; return; }
      box.close();
      codes = true;
      flash(data.message, true);
    } catch (x) { wrong.textContent = 'That did not work. Try again.'; }
  } },
    h('div', { class: 'display' }, 'WI-FI CODE'),
    h('p', {}, 'Guests scan it and their phone gets on your Wi-Fi, with nothing to type. Anyone who can see the TV can use it.'),
    h('label', { for: 'wifi-name' }, 'Wi-Fi name'), name,
    h('label', { for: 'wifi-pass' }, 'Wi-Fi password'), password,
    h('label', { class: 'wifi-show' }, show, 'Show the password while I type'),
    wrong,
    h('div', { class: 'host-row' }, remove, h('div', { class: 'grow' }),
      h('button', { class: 'ghost', type: 'button', onclick: () => box.close() }, 'Cancel'),
      h('button', { class: 'start small-start' }, 'SAVE')));
  const box = h('dialog', { class: 'wifi-box', onclose: () => { password.value = ''; } }, form);
  document.body.append(box);
  return { box, name, password, show, wrong, remove };
})();

async function openWifi() {
  const f = wifiForm;
  f.name.value = f.password.value = f.wrong.textContent = '';
  f.show.checked = false;
  f.password.type = 'password';
  f.remove.style.display = state.wifi ? '' : 'none';
  f.box.style.zoom = Math.max(1, Math.min(window.innerWidth / 1280, window.innerHeight / 720));
  if (!f.box.open) f.box.showModal();
  f.name.focus();
  try {
    const { name } = await (await fetch('/api/wifi', { cache: 'no-store' })).json();
    if (name && !f.name.value) { f.name.value = name; f.password.focus(); }
  } catch (e) { /* they can type it */ }
}

// ------------------------------------------------------------------ screens
function cabinet() {
  const sel = state.games.find((g) => g.id === state.selected) || state.games[0];
  const tiles = state.games.map((g) => h('button', {
    class: 'tile' + (g.id === state.selected ? ' on' : '') + (g.ready ? '' : ' soon'),
    onclick: () => host('select', { game: g.id }),
    ondblclick: () => g.ready && host('lobby'),
  },
    h('div', { class: 'tile-top' },
      h('div', { class: 'badge display', style: { background: g.badge } }, g.mono),
      h('div', { class: 'tile-tag' }, g.ready ? 'READY' : 'COMING SOON')),
    h('div', {},
      h('div', { class: 'tile-name display' }, g.name),
      h('div', { class: 'tile-meta' }, g.meta))));

  const leaders = state.leaders.length
    ? state.leaders.map((l, i) => h('div', { class: 'leader' },
      h('div', { class: 'rank display' }, i + 1),
      h('div', { class: 'who' }, l.name),
      h('div', { class: 'small' }, l.wins === 1 ? '1 win' : l.wins + ' wins')))
    : [h('div', { class: 'empty' }, 'No wins yet. Finish a game in first place to get on the board.')];

  const people = state.players.filter((p) => p.on);
  // The wins board fills the empty places in the last row of games.
  const wins = h('div', { class: 'card wins-board', style: { gridColumn: `span ${4 - (state.games.length % 4)}` } },
    h('div', { class: 'card-title' },
      h('div', { class: 'display' }, 'MOST WINS'),
      h('div', { class: 'small' }, `${state.games_played} game${state.games_played === 1 ? '' : 's'} played`)),
    h('div', { class: 'leaders' }, leaders));
  return h('div', { class: 'screen cab' },
    h('div', { class: 'cab-head' },
      h('div', {},
        h('div', { class: 'brand display' }, 'COUCH ARCADE'),
        h('div', { class: 'sub' }, 'Pick a game. Everyone joins on their phone.')),
      h('div', { class: 'faces' }, people.map((p) => face(p)),
        h('span', {}, people.length === 1 ? '1 player in' : `${people.length} players in`))),
    h('div', { class: 'cab-body' },
      h('div', { class: 'tiles' }, tiles, wins),
      h('div', { class: 'side' },
        h('div', { class: 'card home-join' },
          h('button', { class: 'qr', 'aria-label': 'Show the codes full screen', onclick: () => showCodes(true) }, gameCode('home')),
          h('div', { class: 'home-side' },
            h('div', { class: 'code-title' }, 'SCAN TO JOIN'),
            h('div', { class: 'small' }, 'or type'),
            h('b', {}, state.join.split(':')[0], h('wbr'), ':' + state.join.split(':')[1]),
            h('button', { class: 'ghost', onclick: () => showCodes(true) }, 'Bigger (J)'),
            h('button', { class: 'ghost', onclick: () => (state.wifi ? showCodes(true) : openWifi()) }, state.wifi ? 'Wi-Fi code' : 'Add Wi-Fi'))),
        h('div', { class: 'card grow' },
          h('div', { class: 'sel-label' }, 'SELECTED · ' + sel.meta.toUpperCase()),
          h('div', { class: 'sel-name display' }, sel.name),
          h('div', { class: 'sel-pitch' }, sel.pitch),
          h('div', { class: 'grow' }),
          state.resume ? h('button', { class: 'ghost', onclick: () => host('resume') }, `Resume last game (${state.resume})`) : null,
          sel.ready
            ? h('button', { class: 'big-btn', onclick: () => host('lobby') }, 'PLAY')
            : h('button', { class: 'big-btn', disabled: true }, 'Coming in a later update')),
        h('div', { class: 'host-row' },
          h('button', { class: 'ghost', onclick: () => host('quit') }, 'Quit'),
          state.packaged && !confirmReset ? h('button', { class: 'ghost', onclick: () => host('shortcut') }, 'Desktop icon') : null,
          h('div', { class: 'grow' }),
          confirmReset
            ? [h('button', { class: 'ghost warn', onclick: () => { confirmReset = false; host('reset_leaderboard'); } }, 'Yes, clear wins'),
              h('button', { class: 'ghost', onclick: () => { confirmReset = false; render(); } }, 'Cancel')]
            : h('button', { class: 'ghost', onclick: () => { confirmReset = true; render(); } }, 'Reset wins')))));
}

function lobby() {
  const game = state.lobby.game;
  const people = state.players;
  const many = people.length > 8;
  const total = Math.max(8, Math.min(16, people.length + (people.length % 4 ? 4 - (people.length % 4) : 0)));
  const slots = [];
  for (let i = 0; i < total; i++) {
    const p = people[i];
    slots.push(p
      ? h('div', { class: 'slot' + (p.on ? '' : ' away') },
        face(p), h('div', {}, p.name + (p.on ? '' : ' (away)')),
        h('button', { class: 'kick', title: 'Remove ' + p.name, 'aria-label': 'Remove ' + p.name, onclick: () => host('kick', { id: p.id }) }, '✕'))
      : h('div', { class: 'slot free' }, 'Waiting…'));
  }
  const here = people.filter((p) => p.on).length;
  return h('div', { class: 'screen lobby' },
    h('div', { class: 'lobby-head' },
      h('div', { class: 'lobby-title display' }, game.name.toUpperCase()),
      h('button', { class: 'ghost', onclick: () => host('back') }, 'Back to games')),
    h('div', { class: 'lobby-body' },
      h('div', { class: 'qr-card' + (state.wifi ? ' two' : '') },
        codePair('entry'),
        h('div', { class: 'addr' }, 'or open ', h('b', {}, state.join), h('br'), 'on the same Wi-Fi as this PC'),
        h('div', { class: 'host-row' },
          state.wifi ? null : h('button', { class: 'ghost', onclick: openWifi }, 'Add a Wi-Fi code'),
          h('button', { class: 'ghost', onclick: () => { help = true; render(); } }, "Phone can't connect?"))),
      h('div', { class: 'players-col' },
        h('div', { class: 'players-head' },
          h('h2', {}, 'Players'),
          h('div', { class: 'sub', style: { margin: 0 } }, `${here} in · need ${game.min} to start · up to ${game.max} play${game.max < 16 ? ', the rest ' + game.rest : ''}`)),
        h('div', { class: 'slots' + (many ? ' many' : '') }, slots),
        h('div', { class: 'grow' }),
        h('div', { class: 'host-row' },
          h('div', { class: 'grow sub', style: { margin: 0 } }, 'The first phone to join can also press Start.'),
          h('button', { class: 'start', disabled: !state.lobby.can_start, onclick: () => host('start') }, 'START')))));
}

// Make the middle of a slide as big as the TV allows, so it can be read from the couch.
// The size is picked when a slide starts and only ever shrinks while it is up, so nothing jumps around.
const SIZES = [2, 1.8, 1.65, 1.5, 1.4, 1.3, 1.2, 1.1, 1];
let fitted = { id: null, size: 0 };
function fitSlide() {
  const box = stage.querySelector('.fit');
  if (!box) return;
  const id = box.dataset.slide;
  if (fitted.id !== id) fitted = { id, size: SIZES[0] };
  const room = box.parentNode.getBoundingClientRect().height + 1;
  box.classList.add('measuring');           // long words must not be broken to make them fit
  const words = [...box.querySelectorAll('.txt, .lab, .sub2, .body-text, .body-label, .m-ends span')];
  for (const size of SIZES.filter((x) => x <= fitted.size)) {
    fitted.size = size;
    box.style.zoom = size;
    if (box.getBoundingClientRect().height <= room && words.every((w) => w.scrollWidth <= w.clientWidth + 1)) break;
  }
  box.classList.remove('measuring');
}

function helpPanel() {
  const step = (n, title, text) => h('div', { class: 'help-step' },
    h('div', { class: 'display' }, n), h('div', {}, h('b', {}, title), h('div', {}, text)));
  return h('div', { class: 'overlay' },
    h('div', { class: 'help' },
      h('div', { class: 'display' }, "PHONE CAN'T CONNECT?"),
      step('1', 'Same Wi-Fi', 'The phone must be on the same Wi-Fi as this PC. Mobile data and guest Wi-Fi will not work.'),
      step('2', 'Type the address', h('span', {}, 'In the phone browser, type ', h('b', {}, 'http://' + state.join),
        state.alts.length ? ' (or try ' + state.alts.join(' or ') + ')' : '')),
      step('3', 'Windows blocked it?', 'If Windows asked about Couch Arcade and someone pressed Cancel, phones cannot get in. Press the button below and say Yes.'),
      h('div', { class: 'host-row' },
        h('button', { class: 'ghost', onclick: () => host('allow_phones') }, 'Let phones through the firewall'),
        h('div', { class: 'grow' }),
        h('button', { class: 'start', style: { fontSize: '18px', padding: '10px 24px' }, onclick: () => { help = false; render(); } }, 'CLOSE'))));
}

// Bats to count, one per box of a hidden grid so that none overlap.
function swarm(count, seed) {
  let n = seed * 7919 + 17;
  const random = () => { n = (n * 1103515245 + 12345) % 2147483648; return n / 2147483648; };
  const boxes = Array.from({ length: 24 }, (_, i) => [random(), i]).sort((a, b) => a[0] - b[0]).slice(0, count);
  return h('div', { class: 'swarm' }, boxes.map(([, i]) => {
    const size = 34 + random() * 22;
    return h('div', { class: 'bat', style: { width: size + 'px', left: (i % 8) * 12.2 + 1 + random() * 5 + '%',
      top: Math.floor(i / 8) * 32 + 4 + random() * 12 + '%', animationDelay: -random() * 3 + 's' } });
  }));
}

function slideScreen() {
  const s = state.slide;
  const fresh = s.id !== lastSlide;
  lastSlide = s.id;
  const cards = s.cards || [];
  const cols = s.cols || Math.min(cards.length, 3) || 1;
  const grid = h('div', {
    class: 'cards' + (s.compact ? ' compact' : '') + (cols >= 5 ? ' tight' : ''),
    style: { gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` },
  }, cards.map((c, i) => h('div', {
    class: 'pcard' + (c.dim ? ' dim' : '') + (c.face ? ' person' : '') + (c.img ? ' picture' : '') + (c.glyph ? ' glyph' : ''), vars: { '--i': i },
    style: { borderColor: c.ring || '' },
  },
    c.face ? face({ name: c.text, color: c.face }) : null,
    c.img ? art(c.img, 'art') : null,
    c.label ? h('div', { class: 'lab', style: { color: c.color || '' } }, c.label) : null,
    h('div', { class: 'txt' }, c.text || ''),
    c.sub ? h('div', { class: 'sub2' }, c.sub) : null,
    c.bar != null ? h('div', { class: 'pbar' }, h('div', { style: { width: c.bar + '%', background: c.face || '' } })) : null)));

  const controls = s.final
    ? [h('button', { class: 'ghost', onclick: () => host('menu') }, 'Back to games'),
      h('button', { class: 'start', style: { fontSize: '18px', padding: '10px 22px' }, onclick: () => host('again') }, 'PLAY AGAIN')]
    : [s.ticks ? h('button', { class: 'ghost', onclick: toggleSound }, muted ? 'Sound off (M)' : 'Sound on (M)') : null,
      h('button', { class: 'ghost', onclick: () => host('pause') }, state.paused ? 'Resume (P)' : 'Pause (P)'),
      h('button', { class: 'ghost', onclick: () => host('skip') }, 'Skip (Space)'),
      h('button', { class: 'ghost', onclick: () => host('end') }, 'End game')];

  return h('div', { class: 'screen slide' + (s.mood ? ' ' + s.mood : '') + (fresh ? ' enter' : '') + (fresh && s.stagger ? ' stagger' : '') },
    h('div', { class: 'slide-head' },
      h('div', {},
        h('div', { class: 'tag' }, s.tag || ''),
        h('div', { class: 'title display', style: { color: s.color || 'var(--amber)' } }, s.title || '')),
      s.remaining != null ? h('div', { class: 'timer', id: 'timer' }, clock(s.remaining)) : null),
    h('div', { class: 'mid' }, h('div', { class: 'fit', 'data-slide': s.id },
      s.body ? h('div', { class: 'body' },
        s.bodyLabel ? h('div', { class: 'body-label' }, s.bodyLabel) : null,
        h('div', { class: 'body-text' }, s.body)) : null,
      s.img ? art(s.img, 'art big') : null,
      s.swarm ? swarm(s.swarm, s.id) : null,
      s.meter ? meter(s.meter) : null,
      cards.length ? grid : null)),
    h('div', { class: 'foot' },
      h('div', { class: 'foot-text' }, s.footer || ''),
      h('div', { class: 'host-row' }, controls)));
}

function render() {
  if (!state) {
    stage.replaceChildren(h('div', { class: 'overlay' }, h('div', { class: 'display' }, 'COUCH ARCADE'), h('p', {}, 'Starting…')));
    return;
  }
  if (state.closing) {
    stage.replaceChildren(h('div', { class: 'overlay' },
      h('div', { class: 'display' }, 'THANKS FOR PLAYING'), h('p', {}, 'Couch Arcade has closed. You can close this window.')));
    setTimeout(() => window.close(), 1500);
    return;
  }
  let screen;
  if (state.screen === 'game' && state.slide) screen = slideScreen();
  else if (state.screen === 'lobby' && state.lobby) screen = lobby();
  else screen = cabinet();
  const extras = [];
  if (state.screen === 'game' && state.waiting) {
    extras.push(h('div', { class: 'overlay' },
      h('div', { class: 'display' }, 'WAITING FOR PLAYERS'),
      h('p', {}, 'Some phones are asleep or have dropped off. Wake them up and the game carries on by itself.'),
      codePair('mid'),
      h('p', {}, 'To get back in, scan the code or type ', h('b', {}, state.join)),
      h('button', { class: 'ghost', onclick: () => host('end') }, 'End game')));
  } else if (state.screen === 'game' && state.paused) {
    extras.push(h('div', { class: 'overlay' },
      h('div', { class: 'display' }, 'PAUSED'),
      codePair('mid'),
      h('p', {}, 'Someone new? Scan to join. They play from the next game.'),
      h('button', { class: 'ghost', onclick: () => host('pause') }, 'Resume (P)')));
  }
  if (help && state.screen === 'lobby') extras.push(helpPanel());
  if (codes) extras.push(codesPanel());
  if (offlineSince !== null) {
    extras.push(h('div', { class: 'banner bad' }, 'Lost the game program. Trying again…'));
  } else if (flashText) {
    extras.push(h('div', { class: 'banner' + (flashGood ? '' : ' bad') }, flashText));
  } else if (state.notice) {
    extras.push(h('div', { class: 'banner' }, state.notice,
      h('button', { class: 'ghost', onclick: () => host('dismiss') }, 'OK')));
  }
  stage.replaceChildren(screen, ...extras);
  fitSlide();
  tickTimer();
}

function tickTimer() {
  const el = document.getElementById('timer');
  if (!el || timerEnds === null) return;
  const left = (timerEnds - performance.now()) / 1000;
  el.textContent = clock(left);
  el.classList.toggle('low', left <= 5);
  if (state.slide && state.slide.ticks) {
    const second = Math.max(0, Math.ceil(left));
    if (second !== lastBeep) {
      if (second === 0) beep(220, 0.7); else if (second <= 5) beep(660, 0.12);
      lastBeep = second;
    }
  }
}
setInterval(tickTimer, 250);

document.addEventListener('keydown', (event) => {
  if (wifiForm.box.open) return;                      // typing a password, not pressing shortcuts
  if (event.code === 'KeyM' && !event.repeat) toggleSound();
  if (event.code === 'KeyJ' && !event.repeat && state && !state.closing) showCodes(!codes);
  if (event.code === 'Escape' && (help || codes)) { help = codes = false; render(); }
  if (!state || state.screen !== 'game' || event.repeat) return;
  if (event.code === 'Space') { event.preventDefault(); if (!state.slide.final) host('skip'); }
  if (event.code === 'KeyP') host('pause');
});

loop();

// Letters are measured again each time a font finishes loading.
document.fonts.addEventListener('loadingdone', () => { fitted.id = null; fitSlide(); });

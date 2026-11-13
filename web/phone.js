// The phone screen. It asks the server what to show, and sends back what the player types or taps.
// It is built to survive bad Wi-Fi: it keeps retrying, never loses a typed answer, and never sends twice.

const app = document.getElementById('app');
const net = document.getElementById('net');
const PALETTE = ['#ffbd4a', '#5ad1c4', '#f28ab2', '#9db7ff', '#c6e27a', '#ff9f7a', '#d3a6ff', '#7fe0a1',
  '#ffd166', '#ff7a8a', '#7ad3ff', '#ffa3d1'];

// Saved on the phone. Wrapped because private browsing can block storage.
const store = {
  get(key) { try { return localStorage.getItem('ca_' + key); } catch (e) { return null; } },
  set(key, value) { try { localStorage.setItem('ca_' + key, value); } catch (e) { /* not saved */ } },
  del(key) { try { localStorage.removeItem('ca_' + key); } catch (e) { /* nothing to remove */ } },
};

let token = store.get('token');
let state = null;
let version = 0;
let timerEnds = null;
let offlineSince = null;
let running = 0;                 // changes whenever the poll loop is restarted
let shown = '';                  // what is currently drawn, so typing is not interrupted
let pending = null;              // an answer or vote that is still being sent
let sentKeys = {};               // when each answer was sent, by key

const join = { name: store.get('name') || '', color: store.get('color') || PALETTE[Math.floor(Math.random() * PALETTE.length)],
  error: '', reclaim: null, busy: false };

function newId() {
  return Date.now().toString(36) + Math.random().toString(36).slice(2, 10);
}

// ------------------------------------------------------------------ talking to the server
function showNet() {
  if (offlineSince === null) { net.hidden = true; return; }
  const seconds = (Date.now() - offlineSince) / 1000;
  net.hidden = false;
  net.classList.toggle('bad', seconds >= 15);
  net.textContent = seconds >= 15
    ? "Can't reach the game. Check you are on the same Wi-Fi as the PC."
    : 'Reconnecting…';
}
setInterval(showNet, 1000);

async function loop(mine) {
  let wait = 400;
  while (mine === running && token) {
    try {
      const reply = await fetch(`/api/state?token=${encodeURIComponent(token)}&v=${version}`, { cache: 'no-store' });
      if (mine !== running) return;
      if (reply.status === 410) {            // the server does not know this phone any more
        token = null;
        store.del('token');
        state = null;
        render(true);
        return;
      }
      if (!reply.ok) throw new Error('bad reply');
      state = await reply.json();
      version = state.v;
      offlineSince = null;
      wait = 400;
      timerEnds = state.remaining != null && !state.paused && !state.waiting
        ? performance.now() + state.remaining * 1000 : null;
      showNet();
      render(false);
    } catch (e) {
      if (offlineSince === null) offlineSince = Date.now();
      showNet();
      await sleep(wait);
      wait = Math.min(wait * 1.6, 3000);
    }
  }
}

function start() {
  running += 1;
  version = 0;
  if (token) loop(running); else render(true);
}

// Send an answer or a vote. Keeps trying until the server says it has it.
// The id stays the same for every try, so the server never counts it twice.
async function send(data) {
  const action = { id: newId(), token, data };
  pending = action;
  render(true);
  let wait = 400;
  while (pending === action && token) {
    try {
      const { status } = await postJSON('/api/action', action);
      if (status === 410) { pending = null; return; }
      if (status === 200) {
        if (data.kind === 'text') {
          sentKeys[data.key] = Date.now();
          store.del('draft_' + data.key);
          setTimeout(() => render(true), 1600);   // if the server did not take it, show the box again
        }
        pending = null;
        render(true);
        return;
      }
      throw new Error('bad reply');
    } catch (e) {
      if (offlineSince === null) offlineSince = Date.now();
      showNet();
      await sleep(wait);
      wait = Math.min(wait * 1.6, 3000);
    }
  }
}

async function doJoin(reclaim) {
  const name = join.name.trim();
  if (!name) { join.error = 'Type a name first.'; render(true); return; }
  join.busy = true; join.error = ''; render(true);
  try {
    const { data } = await postJSON('/api/join', { name, color: join.color, reclaim: !!reclaim });
    join.busy = false;
    if (data.token) {
      token = data.token;
      store.set('token', token); store.set('name', data.name); store.set('color', data.color);
      join.reclaim = null;
      start();
      return;
    }
    if (data.need === 'reclaim') { join.reclaim = data.name; render(true); return; }
    join.error = data.error || 'Could not join. Try again.';
  } catch (e) {
    join.busy = false;
    join.error = "Can't reach the game. Check you are on the same Wi-Fi as the PC.";
  }
  render(true);
}

// ------------------------------------------------------------------ screens
function joinScreen() {
  if (join.reclaim) {
    return [
      h('h1', { class: 'p-brand' }, 'COUCH ARCADE'),
      h('h2', { class: 'p-title' }, `Are you ${join.reclaim}?`),
      h('div', { class: 'p-plain' }, `${join.reclaim} is already in this game but their phone dropped out. Take the seat back to keep the score.`),
      h('div', { class: 'grow' }),
      h('button', { class: 'send', onclick: () => doJoin(true) }, 'TAKE MY SEAT BACK'),
      h('button', { class: 'opt', style: { textAlign: 'center' }, onclick: () => { join.reclaim = null; join.name = ''; render(true); } }, "That's not me"),
    ];
  }
  const input = h('input', { class: 'field', id: 'name', maxlength: 12, placeholder: 'Up to 12 letters', autocomplete: 'off', value: join.name,
    oninput: (e) => { join.name = e.target.value; },
    onkeydown: (e) => { if (e.key === 'Enter') doJoin(false); } });
  return [
    h('h1', { class: 'p-brand' }, 'COUCH ARCADE'),
    h('label', { class: 'lbl', for: 'name' }, 'Your name'),
    input,
    h('div', { class: 'lbl' }, 'Pick a colour'),
    h('div', { class: 'swatches' }, PALETTE.map((c, i) => h('button', {
      class: 'swatch' + (c === join.color ? ' on' : ''), style: { background: c }, 'aria-label': 'Colour ' + (i + 1),
      'aria-pressed': c === join.color ? 'true' : 'false',
      onclick: () => { join.color = c; render(true); },
    }))),
    h('div', { class: 'error', role: 'alert' }, join.error),
    h('div', { class: 'grow' }),
    h('button', { class: 'send', disabled: join.busy, onclick: () => doJoin(false) }, join.busy ? 'JOINING…' : 'JOIN'),
    h('div', { class: 'p-note', style: { textAlign: 'center' } }, 'If your phone locks, just open this page again. You are put straight back in.'),
  ];
}

function topBar(screen) {
  return h('div', { class: 'p-top' },
    h('div', { class: 'p-label' }, screen.label || ''),
    state.remaining != null ? h('div', { class: 'p-time', id: 'ptime' }, '') : h('div', { class: 'p-me' }, face(state.me, 'sm'), state.me.name));
}

function gameScreen() {
  const screen = state.screen || { type: 'wait', title: 'Look at the TV' };
  const parts = [topBar(screen)];
  if (state.waiting) {
    parts.push(h('h2', { class: 'p-title' }, 'Waiting for players'),
      h('div', { class: 'wait-box' }, 'Some phones dropped off. The game carries on when they are back.'));
    return parts;
  }
  if (state.paused) {
    parts.push(h('h2', { class: 'p-title' }, 'Paused'), h('div', { class: 'wait-box' }, 'The game is paused on the PC.'));
    return parts;
  }
  if (screen.type === 'text') {
    const key = screen.key;
    const justSent = sentKeys[key] && Date.now() - sentKeys[key] < 1500;
    if (justSent || (pending && pending.data.key === key)) {
      parts.push(h('h2', { class: 'p-title' }, 'Sending…'), h('div', { class: 'wait-box' }, 'Hold on a second.'));
      return parts;
    }
    const count = h('div', { class: 'count' }, '');
    const box = h('textarea', { class: 'field', id: 'answer', maxlength: screen.max, placeholder: screen.placeholder || '',
      'aria-label': 'Your answer', enterkeyhint: 'send' });
    box.value = store.get('draft_' + key) || '';
    const button = h('button', { class: 'send' }, screen.button || 'SEND');
    const refresh = () => {
      count.textContent = `${box.value.length} / ${screen.max}`;
      button.disabled = !box.value.trim();
    };
    const submit = () => { const value = box.value.trim(); if (value) send({ kind: 'text', key, value }); };
    box.addEventListener('input', () => { store.set('draft_' + key, box.value); refresh(); });
    box.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); submit(); } });
    button.addEventListener('click', submit);
    refresh();
    if (screen.title) parts.push(h('h2', { class: 'p-title' }, screen.title));
    parts.push(h('div', { class: 'p-text' }, screen.text), box, count, button);
    if (screen.note) parts.push(h('div', { class: 'p-note' }, screen.note));
    return parts;
  }
  if (screen.type === 'choice') {
    const picked = pending && pending.data.kind === 'pick' ? pending.data.value : screen.picked;
    const single = screen.options.length === 1;
    if (screen.title) parts.push(h('h2', { class: 'p-title' }, screen.title));
    if (screen.text) parts.push(h('div', { class: 'p-plain' }, screen.text));
    for (const option of screen.options) {
      parts.push(h('button', {
        class: 'opt' + (single ? ' main' : '') + (picked === option.id ? ' on' : ''),
        'aria-pressed': picked === option.id ? 'true' : 'false',
        onclick: () => send({ kind: 'pick', value: option.id }),
      }, option.label));
    }
    if (picked && !single) parts.push(h('div', { class: 'p-note', style: { color: 'var(--teal)' } }, 'Vote locked in.'));
    if (screen.note) parts.push(h('div', { class: 'p-note' }, screen.note));
    return parts;
  }
  if (screen.type === 'info') {
    parts.push(h('h2', { class: 'p-big' }, screen.title));
    if (screen.text) parts.push(h('div', { class: 'p-plain' }, screen.text));
    return parts;
  }
  parts.push(h('h2', { class: 'p-title' }, screen.title || 'Look at the TV'));
  parts.push(h('div', { class: 'wait-box' }, screen.text || 'Nothing to tap. Eyes on the TV.'));
  return parts;
}

// Only redraw when what is shown really changed, so the keyboard and typed text are left alone.
function render(force) {
  let parts;
  let signature;
  if (!token) {
    signature = 'join';
    parts = joinScreen;
  } else if (!state) {
    signature = 'loading';
    parts = () => [h('h1', { class: 'p-brand' }, 'COUCH ARCADE'), h('div', { class: 'wait-box' }, 'Connecting…')];
  } else if (state.closing) {
    signature = 'closed';
    parts = () => [h('h1', { class: 'p-brand' }, 'COUCH ARCADE'), h('div', { class: 'wait-box' }, 'The game has closed. Thanks for playing!')];
  } else {
    signature = JSON.stringify([state.sid, state.screen, state.paused, state.waiting, state.remaining != null, !!pending]);
    parts = gameScreen;
  }
  if (!force && signature === shown) { tickTimer(); return; }
  shown = signature;
  app.replaceChildren(...parts());
  tickTimer();
}

function tickTimer() {
  const el = document.getElementById('ptime');
  if (!el) return;
  el.textContent = timerEnds === null ? '' : clock((timerEnds - performance.now()) / 1000) + ' left';
}
setInterval(tickTimer, 250);

// Coming back to the page (after the phone was locked): ask again straight away.
document.addEventListener('visibilitychange', () => {
  if (document.visibilityState === 'visible' && token) { running += 1; loop(running); }
});

start();

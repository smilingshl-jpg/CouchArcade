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
  // Half-typed answers belong to one game. When a new game starts, the old ones go.
  dropDrafts(keep) {
    try {
      Object.keys(localStorage).filter((k) => k.startsWith('ca_draft_') && !k.startsWith('ca_draft_' + keep))
        .forEach((k) => localStorage.removeItem(k));
    } catch (e) { /* nothing to remove */ }
  },
};
const draftKey = (key) => `draft_${state.run}_${state.sid}_${key}`;     // each slide starts empty
let run = null;

let token = store.get('token');
let state = null;
let version = 0;
let timerEnds = null;
let offlineSince = null;
let running = 0;                 // changes whenever the poll loop is restarted
let shown = '';                  // what is currently drawn, so typing is not interrupted
let pending = null;              // an answer or vote that is still being sent
let sentKeys = {};               // when each answer was sent, by key
let peeking = null;              // the slide whose secret card is face up
let autoSent = null;             // the slide whose answer was sent because time ran out
let tapped = null;               // the last Charades word tapped, until the next word arrives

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
      if (state.run !== run) { run = state.run; sentKeys = {}; store.dropDrafts(run); }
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
  // sid says which slide this answers, so a late retry can never count on the next one.
  const action = { id: newId(), token, data: state.sid ? { ...data, sid: state.sid } : data };
  pending = action;
  render(true);
  let wait = 400;
  while (pending === action && token) {
    try {
      const { status } = await postJSON('/api/action', action);
      if (status === 410) { pending = null; return; }
      if (status === 200) {
        if (['text', 'slide', 'draw'].includes(data.kind)) {
          sentKeys[data.key] = Date.now();
          // If the server did not take it, show the box again. Leave any newer question alone:
          // redrawing that would close the keyboard while someone is typing.
          setTimeout(() => { if (state && state.screen && state.screen.key === data.key) render(true); }, 1600);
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

// Shows a dial moving on the TV while the finger is still down. Losing one of these does not matter.
let lastDrag = 0;
let dragLater = null;
function drag(key, value) {
  clearTimeout(dragLater);
  const go = () => {
    lastDrag = Date.now();
    postJSON('/api/action', { id: newId(), token, data: { kind: 'drag', key, value, sid: state.sid } }).catch(() => {});
  };
  if (Date.now() - lastDrag > 250) go(); else dragLater = setTimeout(go, 260);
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

// A secret card. Every phone's card looks the same until its owner taps it.
function peekCard(card) {
  const open = peeking === state.sid;
  return h('button', { class: 'peek', style: open ? { borderColor: card.color } : {}, 'aria-expanded': open ? 'true' : 'false',
    onclick: () => { peeking = open ? null : state.sid; render(true); } },
  h('div', { class: 'peek-label' }, open ? card.label : 'HIDDEN'),
  h('div', { class: 'peek-word', style: open ? { color: card.color } : {} }, open ? card.word : 'TAP TO PEEK'),
  h('div', { class: 'peek-hint' }, open ? `${card.hint} Tap to hide.` : 'Keep your screen away from others'));
}

// The drawing pad. Lines are saved on the phone after every stroke, so a locked phone loses nothing.
const PAD = 400;
const brush = { color: 0, width: 0 };
function drawScreen(screen) {
  const key = screen.key;
  if ((sentKeys[key] && Date.now() - sentKeys[key] < 1500) || (pending && pending.data.key === key)) {
    return [h('h2', { class: 'p-title' }, 'Sending…'), h('div', { class: 'wait-box' }, 'Hold on a second.')];
  }
  const slot = draftKey(key);
  let lines = [];
  try { lines = JSON.parse(store.get(slot)) || []; } catch (e) { /* start with an empty pad */ }
  const canvas = h('canvas', { class: 'pad', width: PAD * 2, height: PAD * 2, 'aria-label': 'Drawing pad' });
  const ctx = canvas.getContext('2d');
  ctx.scale(2, 2);
  ctx.lineCap = ctx.lineJoin = 'round';
  const button = h('button', { class: 'send', 'data-auto': '1' }, screen.button);
  const undo = h('button', { class: 'quiet' }, 'UNDO');
  const clear = h('button', { class: 'quiet' }, 'CLEAR');
  const stroke = ([color, width, p], from) => {
    ctx.strokeStyle = screen.colors[color];
    ctx.lineWidth = screen.widths[width];
    ctx.beginPath();
    ctx.moveTo(p[from], p[from + 1]);
    if (p.length === from + 2) ctx.lineTo(p[from] + 0.01, p[from + 1]);
    for (let i = from + 2; i < p.length; i += 2) ctx.lineTo(p[i], p[i + 1]);
    ctx.stroke();
  };
  const saved = () => {
    store.set(slot, JSON.stringify(lines));
    button.disabled = undo.disabled = clear.disabled = !lines.length;
  };
  const redraw = () => {
    ctx.fillStyle = '#fff';
    ctx.fillRect(0, 0, PAD, PAD);
    lines.forEach((line) => stroke(line, 0));
    saved();
  };
  let now = null;
  let left = 0;                                 // points still allowed in this drawing
  const spot = (e) => {
    const box = canvas.getBoundingClientRect();
    const at = (v) => Math.max(0, Math.min(PAD, Math.round(v * PAD / box.width)));
    return [at(e.clientX - box.left), at(e.clientY - box.top)];
  };
  canvas.addEventListener('pointerdown', (e) => {
    if (now || e.button) return;
    left = 3900 - lines.reduce((sum, line) => sum + line[2].length / 2, 0);
    if (left <= 0 || lines.length >= 590) return;
    try { canvas.setPointerCapture(e.pointerId); } catch (x) { /* the finger is already up */ }
    now = { id: e.pointerId, line: [brush.color, brush.width, spot(e)] };
    lines.push(now.line);
    stroke(now.line, 0);
  });
  canvas.addEventListener('pointermove', (e) => {
    if (!now || e.pointerId !== now.id) return;
    const p = now.line[2];
    const list = e.getCoalescedEvents ? e.getCoalescedEvents() : [];
    for (const one of list.length ? list : [e]) {
      const [x, y] = spot(one);
      if (left <= 0 || Math.hypot(x - p[p.length - 2], y - p[p.length - 1]) < 3) continue;
      p.push(x, y);
      left -= 1;
      stroke(now.line, p.length - 4);
    }
  });
  const lift = (e) => { if (now && e.pointerId === now.id) { now = null; saved(); } };
  canvas.addEventListener('pointerup', lift);
  canvas.addEventListener('pointercancel', lift);
  undo.addEventListener('click', () => { lines.pop(); redraw(); });
  clear.addEventListener('click', () => { lines = []; redraw(); });
  button.addEventListener('click', () => { if (lines.length) send({ kind: 'draw', key, value: lines }); });
  const tools = h('div', { class: 'inks' });
  const showTools = () => tools.replaceChildren(
    ...screen.colors.map((c, i) => h('button', { class: 'ink' + (brush.color === i ? ' on' : ''), style: { background: c },
      'aria-label': c === '#ffffff' ? 'Rubber' : 'Colour ' + (i + 1), 'aria-pressed': brush.color === i ? 'true' : 'false',
      onclick: () => { brush.color = i; showTools(); } }, c === '#ffffff' ? '×' : '')));
  const sizes = h('button', { class: 'quiet', onclick: () => { brush.width = 1 - brush.width; showSize(); } });
  const showSize = () => { sizes.textContent = brush.width ? 'THICK' : 'THIN'; };
  showTools();
  showSize();
  redraw();
  return [
    screen.title ? h('div', { class: 'p-draw' }, h('span', {}, screen.title + ': '), screen.text) : null,
    canvas, tools, h('div', { class: 'pad-row' }, sizes, undo, clear), button,
    screen.note ? h('div', { class: 'p-note' }, screen.note) : null,
  ].filter(Boolean);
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
  if (screen.peek) parts.push(peekCard(screen.peek));
  if (screen.img) parts.push(art(screen.img, 'p-art'));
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
    box.value = store.get(draftKey(key)) || '';
    const button = h('button', { class: 'send', 'data-auto': screen.auto ? '1' : null }, screen.button || 'SEND');
    const refresh = () => {
      count.textContent = `${box.value.length} / ${screen.max}`;
      button.disabled = !box.value.trim();
    };
    const submit = () => { const value = box.value.trim(); if (value) send({ kind: 'text', key, value }); };
    box.addEventListener('input', () => { store.set(draftKey(key), box.value); refresh(); });
    box.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); submit(); } });
    button.addEventListener('click', submit);
    refresh();
    if (screen.title) parts.push(h('h2', { class: 'p-title' }, screen.title));
    if (screen.meter) parts.push(meter(screen.meter));
    parts.push(h('div', { class: 'p-text' }, screen.text));
    if (screen.problem) parts.push(h('div', { class: 'problem', role: 'alert' }, screen.problem));
    parts.push(box, count, button);
    if (screen.note) parts.push(h('div', { class: 'p-note' }, screen.note));
    return parts;
  }
  if (screen.type === 'draw') return [...parts, ...drawScreen(screen)];
  if (screen.type === 'slider') {
    const key = screen.key;
    if ((sentKeys[key] && Date.now() - sentKeys[key] < 1500) || (pending && pending.data.key === key)) {
      parts.push(h('h2', { class: 'p-title' }, 'Sending…'), h('div', { class: 'wait-box' }, 'Hold on a second.'));
      return parts;
    }
    const saved = store.get(draftKey(key));
    const value = h('div', { class: 'dial-value' }, '');
    const dial = h('input', { class: 'dial', id: 'dial', type: 'range', min: 0, max: 100, step: 1, 'aria-label': screen.title });
    dial.value = saved === null ? 50 : saved;
    const button = h('button', { class: 'send', onclick: () => send({ kind: 'slide', key, value: Number(dial.value) }) }, '');
    const refresh = () => {
      value.textContent = dial.value + screen.unit;
      button.textContent = screen.unit ? `${screen.button} ${dial.value}${screen.unit}` : screen.button;
      dial.style.setProperty('--at', dial.value + '%');
    };
    dial.addEventListener('input', () => {
      store.set(draftKey(key), dial.value);
      refresh();
      if (screen.live) drag(key, Number(dial.value));
    });
    refresh();
    parts.push(h('h2', { class: 'p-title' }, screen.title));
    if (screen.text) parts.push(h('div', { class: 'p-text' }, screen.text));
    if (screen.unit) parts.push(value);
    parts.push(dial, h('div', { class: 'm-ends' }, h('span', {}, screen.left), h('span', {}, screen.right)), button);
    if (screen.note) parts.push(h('div', { class: 'p-note' }, screen.note));
    return parts;
  }
  if (screen.type === 'choice') {
    const counted = screen.key != null;      // every tap counts here, so one tap per word
    const mark = `${state.sid}:${screen.key}`;
    const locked = counted && (pending !== null || tapped === mark);
    const picked = !counted && pending && pending.data.kind === 'pick' ? pending.data.value : screen.picked;
    const pick = (id) => {
      if (!counted) { send({ kind: 'pick', value: id }); return; }
      if (pending || tapped === mark) return;
      tapped = mark;
      send({ kind: 'pick', value: id, key: screen.key });
    };
    const single = screen.options.length === 1;
    if (screen.title) parts.push(h('h2', { class: 'p-title' }, screen.title));
    if (screen.big) parts.push(h('div', { class: 'p-word' + (locked ? ' gone' : '') }, screen.big));
    if (screen.text) parts.push(h('div', { class: 'p-plain' }, screen.text));
    parts.push(h('div', { class: 'opts' + (screen.cols === 2 ? ' two' : '') + (screen.options.length > 10 ? ' many' : '') }, screen.options.map((option) => h('button', {
      class: 'opt' + (single && !counted ? ' main' : '') + (picked === option.id ? ' on' : ''),
      'aria-pressed': picked === option.id ? 'true' : 'false', disabled: locked,
      onclick: () => pick(option.id),
    }, option.color ? face({ name: option.label, color: option.color }, 'sm') : null, h('span', {}, option.label)))));
    if (screen.extra.length) {
      parts.push(h('div', { class: 'extras' }, screen.extra.map((option) => h('button', {
        class: 'quiet', disabled: locked, onclick: () => pick(option.id),
      }, option.label))));
    }
    if (picked && !single && screen.done) parts.push(h('div', { class: 'p-note', style: { color: 'var(--teal)' } }, screen.done));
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
  // Drawings and long answers send themselves just before time runs out.
  if (timerEnds !== null && timerEnds - performance.now() < 1500 && !pending && state && autoSent !== state.sid) {
    const ready = document.querySelector('[data-auto]');
    if (ready && !ready.disabled) { autoSent = state.sid; ready.click(); return; }
  }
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

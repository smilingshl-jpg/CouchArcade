// Small helpers shared by the TV page and the phone page.
// Everything players type is put on the page with textContent, never as HTML.

function h(tag, props, ...kids) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key === 'class') el.className = value;
    else if (key === 'style') Object.assign(el.style, value);
    else if (key === 'vars') for (const [name, v] of Object.entries(value)) el.style.setProperty(name, v);
    else if (key.startsWith('on')) el.addEventListener(key.slice(2), value);
    else if (key === 'disabled') el.disabled = true;
    else el.setAttribute(key, value);
  }
  for (const kid of kids.flat()) {
    if (kid === null || kid === undefined || kid === false) continue;
    el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

function face(person, extra) {
  return h('div', { class: 'face ' + (extra || ''), style: { background: person.color } },
    (person.name || '?').slice(0, 1).toUpperCase());
}

async function postJSON(path, body) {
  const reply = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Arcade': '1' },
    body: JSON.stringify(body),
  });
  let data = {};
  try { data = await reply.json(); } catch (e) { /* empty reply */ }
  return { status: reply.status, data };
}

// Drawings and QR codes keep their picture on the page between redraws, so they never blink.
const arts = new Map();
function art(src, cls, alt) {
  const key = cls + src;
  if (!arts.has(key)) arts.set(key, h('img', { class: cls, src, alt: alt || 'A drawing', onerror: () => arts.delete(key) }));
  return arts.get(key);
}

// A scale from left to right: a coloured zone, a fill, and a round marker per person.
// Used on the TV and, for the clue-giver, on the phone.
function meter(m) {
  const lanes = [];                       // last marker in each row, so faces never overlap
  const placed = [...(m.markers || [])].sort((a, b) => a.pos - b.pos).map((k) => {
    let lane = lanes.findIndex((last) => k.pos - last >= 5);
    if (lane < 0) { lane = lanes.length; lanes.push(0); }
    lanes[lane] = k.pos;
    return [k, lane];
  });
  const rise = Math.min(40, 120 / lanes.length);      // many people on one spot overlap a little instead of growing tall
  const markers = placed.map(([k, lane]) => h('div', { class: 'm-mark', title: k.name || '',
    style: { left: k.pos + '%', bottom: 8 + lane * rise + 'px', background: k.color } }, k.initial));
  return h('div', { class: 'meter' },
    markers.length ? h('div', { class: 'm-marks', style: { height: 54 + (lanes.length - 1) * rise + 'px' } }, markers) : null,
    h('div', { class: 'm-bar' },
      m.fill != null ? h('div', { class: 'm-fill', style: { width: m.fill + '%' } }) : null,
      (m.zones || []).map((z) => h('div', { class: 'm-zone', style: { left: z.from + '%', width: z.to - z.from + '%', background: z.color } })),
      m.target != null ? h('div', { class: 'm-target', style: { left: m.target + '%' } }) : null),
    h('div', { class: 'm-ends' }, h('span', {}, m.left), h('span', {}, m.right)),
    m.caption ? h('div', { class: 'm-caption' }, m.caption) : null);
}

const sleep = (ms) => new Promise((done) => setTimeout(done, ms));

function clock(seconds) {
  const s = Math.max(0, Math.ceil(seconds));
  return s >= 60 ? Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0') : String(s);
}

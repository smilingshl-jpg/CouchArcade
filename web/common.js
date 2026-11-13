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

const sleep = (ms) => new Promise((done) => setTimeout(done, ms));

function clock(seconds) {
  const s = Math.max(0, Math.ceil(seconds));
  return s >= 60 ? Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0') : String(s);
}

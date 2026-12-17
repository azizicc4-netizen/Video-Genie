// Zamelody Art-to-Music: the page. Talks to app.py on this computer.
'use strict';
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const TINTS = ['#ff3d8b', '#2fd4ff', '#b7ff3b', '#ffae00', '#a873ff', '#ff6e40', '#3dffb5', '#fff23d',
  '#ff3df5', '#5d8bff'];

const S = {
  meta: null, info: null, step: 1, parts: [], sel: -1, tool: 'brush', size: 60, zoom: 1,
  W: 0, H: 0, undo: [], saveTimer: null, saving: false, statsTimer: null, polling: null,
};

// ------------------------------------------------------------------ helpers
async function api(url, body, isForm) {
  const opt = body === undefined ? {} : {
    method: 'POST',
    body: isForm ? body : JSON.stringify(body),
    headers: isForm ? {} : { 'Content-Type': 'application/json' },
  };
  const r = await fetch(url, opt);
  let j = null;
  try { j = await r.json(); } catch (e) { /* not json */ }
  if (!r.ok) throw new Error((j && j.error) || `Error ${r.status}`);
  return j;
}
function toast(msg, isErr) {
  const t = $('#toast');
  t.textContent = msg;
  t.className = isErr ? 'error' : '';
  clearTimeout(toast.t);
  toast.t = setTimeout(() => t.classList.add('hidden'), isErr ? 7000 : 2500);
}
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const hex = c => c ? '#' + c.map(v => v.toString(16).padStart(2, '0')).join('') : null;
const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
const fmtTime = s => s >= 60 ? `${Math.floor(s / 60)} min ${String(Math.round(s % 60)).padStart(2, '0')} s` : `${Math.round(s)} s`;

// ------------------------------------------------------------------ steps
function go(n) {
  if (n > 1 && !S.info) { toast('Open a painting first.', true); n = 1; }
  S.step = n;
  $$('#steps button').forEach(b => b.classList.toggle('on', +b.dataset.step === n));
  $$('.step').forEach(s => s.classList.add('hidden'));
  $(`#step${n}`).classList.remove('hidden');
  if (n === 2 && isWhole()) loadWhole();
  else if (n === 2) { if (!S.parts.length && !S.loadingParts) loadParts(); else fit(); }
  if (n !== 2) flushSave();
  if (n === 3) flushSave().then(() => { loadStyle(); loadTempo(); loadMixer(); });
  if (n === 4) flushAll().then(checkVideo);
}
$$('#steps button').forEach(b => b.onclick = () => go(+b.dataset.step));
document.addEventListener('click', e => { const g = e.target.closest('[data-go]'); if (g) go(+g.dataset.go); });

// ------------------------------------------------------------------ step 1
async function refresh() {
  const st = await api('/api/state');
  S.meta = st;
  $('#banner').classList.toggle('hidden', st.ffmpeg);
  $('#banner').textContent = st.ffmpeg ? '' : st.ffmpeg_help;
  $('#projectsDir').textContent = 'Saved in: ' + st.projects_dir;
  const box = $('#projects');
  box.innerHTML = st.projects.length ? '' : '<p class="muted">None yet.</p>';
  for (const p of st.projects) {
    const d = document.createElement('div');
    d.className = 'proj';
    d.innerHTML = `<img loading="lazy" src="/api/thumb/${encodeURIComponent(p.folder)}" alt="">
      <div><b>${esc(p.title)}</b><small>${esc(p.artist)} ${esc(p.year)}</small>
      <small>${p.parts} parts${p.video ? ' · ✓ video' : ''}</small></div>`;
    d.onclick = () => openProject(api('/api/open', { folder: p.folder }));
    box.appendChild(d);
  }
  if (st.project && !S.info) setInfo(st.project);
  if (st.job && st.job.running) resumeJob(st.job);
  return st;
}

function setInfo(info) {
  S.info = info;
  S.W = info.W; S.H = info.H;
  const d = info.data;
  $('#current').textContent = `${d.title}${d.artist ? ' · ' + d.artist : ''}`;
  $('#detailsCard').classList.remove('hidden');
  $('#detailsThumb').src = '/api/image?' + Date.now();
  const f = $('#detailsForm');
  for (const k of ['title', 'artist', 'year', 'museum', 'emoji']) f.elements[k].value = d[k] || '';
  showWarnings(info.warnings);
  applyMode();
}

// ------------------------------------------------------------------ 'whole painting' mode
const isWhole = () => !!(S.info && S.info.mode === 'whole');
function applyMode() {
  const w = isWhole();
  $('#modeSel').value = w ? 'whole' : 'scan';
  $('#introChk').checked = !!(S.info && S.info.intro);
  $('#step2Label').textContent = w ? 'Colour groups' : 'Mark the parts';
  $('#next2').textContent = w ? 'Next: colour groups →' : 'Next: mark the parts →';
  $('#wholeBox').classList.toggle('hidden', !w);
  $('#step2 .editor').classList.toggle('hidden', w);
  $('#tempoCard').classList.toggle('hidden', w);
  // not used in this mode: the method line / big-text options, and Claude's honest sentence (no sentence here)
  for (const el of [$('[data-k="footer"]').closest('label'), $('[data-k="heading"]').closest('label'),
                    $('[data-k="footer_color"]').closest('.srow')])
    if (el) el.classList.toggle('hidden', w);
  for (const id of ['#btnDescribe3', '#btnDescribe']) {
    const b = $(id);
    if (!b) continue;
    b.dataset.tip = b.dataset.tip || b.title;
    b.title = w ? 'Claude suggests a short title with one emoji (#Shorts). The description keeps your template.' : b.dataset.tip;
  }
}
$('#modeSel').onchange = async () => {
  try {
    await flushSave();
    const r = await api('/api/mode', { mode: $('#modeSel').value });
    S.info.mode = r.mode;
    applyMode();
    $('#previewOut').classList.add('hidden'); $('#previewOut2').classList.add('hidden');
    $('#mixBox').classList.add('hidden'); mixStop(); MIX.tracks = [];
    toast(r.mode === 'whole' ? 'Whole painting: the colour groups are found for you (step 2).'
                             : 'Scan line: mark the parts in step 2.');
  } catch (e) { toast(e.message, true); }
};
$('#introChk').onchange = async () => {
  try {
    await flushSave();
    const r = await api('/api/intro', { on: $('#introChk').checked });
    S.info.intro = r.intro;
    $('#previewOut').classList.add('hidden'); $('#previewOut2').classList.add('hidden');
    toast(r.intro ? 'The video starts with the 8-second explanation. Make the preview again to see it.'
                  : 'No explanation: the video starts as before.');
  } catch (e) { toast(e.message, true); }
};
const W = { data: null };
async function loadWhole(body) {
  $('#wKey').textContent = 'Reading the colours…';
  try {
    W.data = body ? await api('/api/whole', body) : await (await fetch('/api/whole')).json();
    if (W.data.error) throw new Error(W.data.error);
    showWhole();
  } catch (e) { $('#wKey').textContent = '⚠ ' + e.message; }
}
function wholeImg(id) { $('#wImg').src = `/api/whole_map?id=${id}&v=${Date.now()}`; }
function showWhole() {
  const d = W.data, s = d.settings;
  $$('#wStyle button').forEach(b => b.classList.toggle('on', b.dataset.v === s.style));
  $('#wGroups').value = String(s.groups);
  $('#wSoft').value = String(s.soft);
  $('#wTogether').checked = !!s.together;
  $('#wKey').innerHTML = d.key ? `The colours chose <b>${esc(d.key.name)}</b> (main chord ${esc(d.key.triad.join(' '))}).`
    : 'No coloured pixels: only light and dark.';
  $('#wGroupsList').innerHTML = d.groups.map((g, i) => `<div class="wrow" data-i="${i}">
      <span class="dot" style="background:${hex(g.color)}"></span>
      <input value="${esc(g.name)}" placeholder="${esc(g.auto_name)}" maxlength="40" data-id="${g.id}">
      <div class="wfacts"><div class="wctl">${wholeControls(g, s, d)}</div>
        <b>→ ${esc(g.label)}</b>${g.own ? ' <span class="muted">(your choice)</span>' : g.cell ? ` <span class="muted">(${esc(g.cell)})</span>` : ''}
        · ${g.area}% · ${esc(g.rhythm)}${g.bass ? ' · bass' : ''}<br>
        ${g.notes.length ? `<span class="wnotes">${esc(g.notes.join(' '))}</span>
          <span class="muted">formula: ${esc(g.formula.join(' ') || '-')}</span>` : `<span class="muted">${g.kind === 'black' ? 'black = no light, no note' : 'no note'}</span>`}
        ${g.kind === 'white' ? ' <span class="muted">(white = every note)</span>' : ''}
        ${g.moved.length ? `<br><span class="wmoved">moved: ${esc(g.moved.join(', '))}</span>` : ''}</div></div>`).join('');
  $('#wHonest').innerHTML = (d.honest || []).map(x => `<li>${esc(x)}</li>`).join('');
  W.pinned = null;
  $$('#wGroupsList .wrow').forEach(r => {
    const id = d.groups[+r.dataset.i].id;
    // mouse: hover shows the group; phone (or click): tap a row to show it, tap again for the whole painting
    r.onmouseenter = () => { if (W.pinned === null) wholeImg(id); };
    r.onmouseleave = () => { if (W.pinned === null) wholeImg(-1); };
    r.onclick = e => {
      if (e.target.closest('input, select, button')) return;
      W.pinned = W.pinned === id ? null : id;
      $$('#wGroupsList .wrow').forEach(x => x.classList.toggle('pinned', W.pinned !== null && x === r));
      wholeImg(W.pinned === null ? -1 : id);
    };
  });
  $$('#wGroupsList input[data-id]').forEach(el => el.onchange = () => wholeName(+el.dataset.id, el.value));
  $$('#wGroupsList select[data-ins]').forEach(el => el.onchange = async () => {
    try { W.data = await api('/api/whole', { instr: { id: +el.dataset.ins, instrument: el.value } }); showWhole(); }
    catch (e) { toast(e.message, true); }
  });
  $$('#wGroupsList input[data-vol]').forEach(el => {
    el.oninput = () => { el.nextElementSibling.textContent = el.value + '%'; };
    el.onchange = async () => {
      try { await api('/api/whole', { volume: { id: +el.dataset.vol, volume: +el.value } });
        const g = W.data.groups.find(x => x.id === +el.dataset.vol); if (g) g.volume = +el.value;
        const t = MIX.tracks.find(x => x.group === +el.dataset.vol);      // same volume in the mixer
        if (t) { t.volume = +el.value; const i = MIX.tracks.indexOf(t);
          $$('#mixRows .mixVal')[i].textContent = t.volume + '%'; $$('#mixRows input')[i].value = t.volume; }
      } catch (e) { toast(e.message, true); }
    };
  });
  $$('#wGroupsList button[data-hear]').forEach(el => el.onclick = () => wholeHear(+el.dataset.hear, el));
  wholeImg(-1);
}
function wholeControls(g, s, d) {
  if (g.volume === null || g.volume === undefined) return '';                 // silent (black on the piano)
  let sel = '';
  if (s.style !== 'piano') {
    const list = g.kind === 'black' ? d.drums : d.instruments;
    const first = g.kind === 'black' ? 'soft drum (formula)' : `${g.formula_instrument} (formula)`;
    sel = `<select data-ins="${g.id}" class="plain" title="The formula's choice, or your own">
      <option value="">${esc(first)}</option>
      ${list.map(n => `<option ${g.own && n === g.instrument ? 'selected' : ''}>${esc(n)}</option>`).join('')}</select>`;
  }
  return `<button data-hear="${g.id}" title="Hear this group">▶</button> ${sel}
    <input type="range" min="0" max="150" step="5" value="${g.volume}" data-vol="${g.id}" title="Volume">
    <span class="muted">${g.volume}%</span>`;
}
let W_SAMPLE = null;
async function wholeHear(id, btn) {
  if (W_SAMPLE) { W_SAMPLE.a.pause(); W_SAMPLE.b.textContent = '▶'; const same = W_SAMPLE.b === btn; W_SAMPLE = null; if (same) return; }
  btn.textContent = '…';
  try {
    const g = W.data.groups.find(x => x.id === id);
    const res = await fetch('/api/whole_sound', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ id, volume: g ? g.volume : 100 }) });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).error || 'Could not play the sound.');
    const a = new Audio(URL.createObjectURL(await res.blob()));
    W_SAMPLE = { a, b: btn };
    btn.textContent = '■';
    a.onended = () => { btn.textContent = '▶'; if (W_SAMPLE && W_SAMPLE.a === a) W_SAMPLE = null; };
    await a.play();
  } catch (e) { btn.textContent = '▶'; toast(e.message, true); }
}
async function wholeName(id, name) {
  try { W.data = await api('/api/whole', { name: { id, name } }); showWhole(); }
  catch (e) { toast(e.message, true); }
}
$$('#wStyle button').forEach(b => b.onclick = () => loadWhole({ style: b.dataset.v }));
$('#wGroups').onchange = () => loadWhole({ groups: $('#wGroups').value === 'auto' ? 'auto' : +$('#wGroups').value });
$('#wSoft').onchange = () => loadWhole({ soft: +$('#wSoft').value });
$('#wTogether').onchange = () => loadWhole({ together: $('#wTogether').checked });
$('#wNameAll').onclick = async () => {
  if (!W.data) return;
  const b = $('#wNameAll');
  b.disabled = true;
  try {
    for (const g of W.data.groups) {
      if (g.name !== g.auto_name) continue;           // keep the names he typed
      b.textContent = `✨ Naming ${g.auto_name}…`;
      const r = await api('/api/whole_name', { id: g.id });
      W.data = await api('/api/whole', { name: { id: g.id, name: r.name } });
      showWhole();
    }
    toast('Named. Change any name you like.');
  } catch (e) { toast(e.message, true); }
  b.disabled = false; b.textContent = '✨ Name the groups';
};
function wholeVolumes() {
  const v = {};
  for (const t of MIX.tracks) if (t.group !== undefined && t.group !== null) v[t.group] = t.volume;
  return v;
}
function showWarnings(ws) {
  $('#detailsWarn').innerHTML = (ws || []).filter(w => !w.startsWith('No parts'))
    .map(w => `<div class="warn">⚠ ${esc(w)}</div>`).join('');
}

async function openProject(promise) {
  try {
    await flushSave();
    const info = await promise;
    S.parts = []; S.sel = -1; S.undo = []; S.redo = []; S.pix = null;
    $('#layers').innerHTML = '';
    $('#previewOut').classList.add('hidden');
    $('#previewOut2').classList.add('hidden');
    $('#mixBox').classList.add('hidden');
    mixStop();
    $('#exportOut').classList.add('hidden');
    $('#previewStatus').textContent = '';
    $('#exportStatus').textContent = '';
    setInfo(info);
    refresh();
    showPinned(info.pinned);
    if (info.has_video) showExport({ video: 'short_4k.mp4', description: info.description });
    else $('#desc').value = info.description || '';
    showTitle(info.yt_title);
    go(info.data.parts.length || info.mode === 'whole' ? 2 : 1);
    if (!info.data.parts.length && info.mode !== 'whole') toast('Painting opened. Check the details, then go to step 2.');
  } catch (e) { toast(e.message, true); }
}

$('#newForm').onsubmit = e => {
  e.preventDefault();
  openProject(api('/api/new', new FormData(e.target), true)).then(() => e.target.reset());
};
$('#btnExample').onclick = () => openProject(api('/api/example', {}));
$('#btnImport').onclick = () => $('#importForm').classList.toggle('hidden');
$('#importForm').onsubmit = e => { e.preventDefault(); openProject(api('/api/import', new FormData(e.target), true)); };
let detTimer;
$('#detailsForm').oninput = () => {
  clearTimeout(detTimer);
  detTimer = setTimeout(async () => {
    const f = $('#detailsForm'), body = {};
    for (const k of ['title', 'artist', 'year', 'museum', 'emoji']) body[k] = f.elements[k].value;
    try {
      const info = await api('/api/details', body);
      S.info.data = Object.assign(S.info.data, body);
      $('#current').textContent = `${body.title}${body.artist ? ' · ' + body.artist : ''}`;
      showWarnings(info.warnings);
    } catch (err) { toast(err.message, true); }
  }, 500);
};

// Claude recognises the painting and fills in the details (the user can still change them)
$('#btnIdentify').onclick = async () => {
  if (!(await ensureKey())) return;
  const b = $('#btnIdentify');
  b.disabled = true; b.textContent = '✨ Looking…';
  try {
    const r = await api('/api/identify', {});
    const f = $('#detailsForm');
    let changed = 0;
    for (const k of ['title', 'artist', 'year', 'museum', 'emoji']) {
      if (r[k] && f.elements[k].value !== r[k]) { f.elements[k].value = r[k]; changed++; }
    }
    if (changed) f.oninput();
    $('#identifyNote').textContent = r.sure
      ? `✓ Claude: ${r.title}${r.artist ? ', ' + r.artist : ''}${r.year ? ' (' + r.year + ')' : ''}${r.museum ? ', ' + r.museum : ''}. Please check it.`
      : 'Claude is not sure which painting this is, so it left the details as they were' + (r.emoji ? ' (it only chose an emoji).' : '.');
  } catch (e) { toast(e.message, true); if (/API key/.test(e.message)) api('/api/claude', { key: '' }).catch(() => {}); }
  b.disabled = false; b.textContent = '✨ Recognise this painting';
};

// ------------------------------------------------------------------ step 2: parts
function rleToCanvas(rle, tint) {
  const c = document.createElement('canvas');
  c.width = S.W; c.height = S.H;
  if (!rle) return c;
  const [, w, h, body] = rle.split(':');
  const ctx = c.getContext('2d');
  const img = ctx.createImageData(S.W, S.H);
  const d32 = new Uint32Array(img.data.buffer);
  const [r, g, b] = rgb(tint);
  const val = (255 << 24) | (b << 16) | (g << 8) | r;     // little-endian RGBA
  let pos = 0, on = false;
  if (+w === S.W && +h === S.H) {
    for (const s of body.split(',')) {
      const n = +s;
      if (on) d32.fill(val, pos, pos + n);
      pos += n; on = !on;
    }
  }
  ctx.putImageData(img, 0, 0);
  return c;
}
function canvasToRle(c) {
  const d = c.getContext('2d').getImageData(0, 0, S.W, S.H).data;
  const runs = [];
  let on = false, n = 0;
  for (let i = 3; i < d.length; i += 4) {
    const v = d[i] > 127;
    if (v === on) n++;
    else { runs.push(n); n = 1; on = v; }
  }
  runs.push(n);
  return `rle:${S.W}:${S.H}:${runs.join(',')}`;
}

async function loadParts() {
  S.loadingParts = true;
  try {
    const info = await api('/api/project');
    S.info.data = info.data;
    const img = $('#paint');
    img.src = '/api/image?' + Date.now();
    await img.decode().catch(() => {});
    $('#stage').style.aspectRatio = `${S.W} / ${S.H}`;
    $('#layers').innerHTML = '';
    S.parts = info.data.parts.map((p, i) => makePart(p, i));
    S.parts.forEach(p => $('#layers').appendChild(p.canvas));
    renderPartList();
    select(S.parts.length ? 0 : -1);
    fit();
    for (const p of S.parts) await fetchStats(p);
  } catch (e) { toast(e.message, true); }
  S.loadingParts = false;
}

function makePart(p, i) {
  const tint = TINTS[i % TINTS.length];
  const part = {
    uid: p.uid || Math.random().toString(16).slice(2, 10), name: p.name || '', role: p.role || 'chords',
    instrument: p.instrument || 'strings', color: p.color || null, accent: p.accent || null,
    pick: p.pick || null, volume: p.volume ?? 100,
    emoji: p.emoji || '', tint, dirty: false, stats: null,
  };
  part.canvas = rleToCanvas(p.mask, tint);
  return part;
}

function addPart() {
  const n = S.parts.length;
  const part = makePart({ name: `Part ${n + 1}`, role: n === 0 ? 'chords' : 'strokes',
    instrument: n === 0 ? 'strings' : 'pizzicato' }, n);
  S.parts.push(part);
  $('#layers').appendChild(part.canvas);
  renderPartList();
  select(n);
  $('.part.sel .name').focus();
  scheduleSave();
}
$('#addPart').onclick = addPart;

// ------------------------------------------------------------------ Claude names the parts
async function ensureKey() {
  if ((await api('/api/claude')).has_key) return true;
  const key = prompt('To let Claude name the parts, paste your Anthropic API key once.\n' +
    'Get it at console.anthropic.com → API Keys (it starts with sk-ant-). It is saved on this computer only.');
  if (!key) return false;
  try { await api('/api/claude', { key }); return true; } catch (e) { toast(e.message, true); return false; }
}
async function askName(p, quiet) {
  if (!canvasHasInk(p.canvas)) { if (!quiet) toast('Mark the part on the painting first.', true); return false; }
  if (!(await ensureKey())) return false;
  const btn = p.el && $('.askClaude', p.el);
  if (btn) { btn.disabled = true; btn.textContent = '✨ Looking…'; }
  try {
    const r = await api('/api/name_part', { mask: canvasToRle(p.canvas) });
    p.name = r.name;
    if (p.el) $('.name', p.el).value = r.name;
    updateHead(p); scheduleSave();
    if (!quiet) toast(`Claude says: ${r.name}`);
    return true;
  } catch (e) {
    if (/API key/.test(e.message)) await api('/api/claude', { key: '' }).catch(() => {});
    toast(e.message, true);
    return false;
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = '✨ What is this?'; }
  }
}
function canvasHasInk(cv) {
  const d = cv.getContext('2d').getImageData(0, 0, cv.width, cv.height).data;
  for (let i = 3; i < d.length; i += 4) if (d[i]) return true;
  return false;
}
$('#nameAll').onclick = async () => {
  const todo = S.parts.filter(p => /^part\s*\d+[a-z]?$/i.test(p.name.trim()) || !p.name.trim());
  if (!todo.length) { toast('Every part already has a name. Use ✨ on a part to ask again.'); return; }
  if (!(await ensureKey())) return;
  $('#nameAll').disabled = true;
  let ok = 0;
  for (const p of todo) {
    if (!canvasHasInk(p.canvas)) continue;
    $('#nameAll').textContent = `✨ Naming ${ok + 1} of ${todo.length}…`;
    if (await askName(p, true)) ok++; else if (!S.parts.includes(p)) continue; else break;
  }
  $('#nameAll').disabled = false; $('#nameAll').textContent = '✨ Name all';
  if (ok) toast(`Claude named ${ok} part${ok > 1 ? 's' : ''}.`);
};

function renderPartList() {
  const box = $('#parts');
  box.innerHTML = '';
  const tpl = $('#partTpl');
  S.parts.forEach((p, i) => {
    const el = tpl.content.firstElementChild.cloneNode(true);
    p.el = el;
    $('.tint', el).style.background = p.tint;
    const role = $('.role', el), ins = $('.instrument', el);
    for (const [k, v] of Object.entries(S.meta.roles)) role.add(new Option(v.label, k));
    fillInstruments(ins, p);
    role.value = p.role;
    $('.name', el).value = p.name;
    $('.phead', el).onclick = e => { if (!e.target.classList.contains('del')) select(i); };
    $('.del', el).onclick = () => delPart(i);
    $('.name', el).oninput = e => { p.name = e.target.value; updateHead(p); scheduleSave(); };
    $('.askClaude', el).onclick = () => askName(p);
    role.onchange = () => {
      const wasRhythm = S.meta.roles[p.role].rhythm;
      const wasDefault = p.instrument === S.meta.default_instrument[p.role];
      p.role = role.value;
      const r = S.meta.roles[p.role];
      if (r.rhythm) { if (!wasRhythm) p.instrument = 'drums'; }
      else if (wasRhythm || wasDefault || p.instrument === 'drums') p.instrument = S.meta.default_instrument[p.role];
      fillInstruments(ins, p);
      updateBody(p); scheduleSave(); fetchStats(p);
    };
    ins.onchange = () => { p.instrument = ins.value; updateHead(p); scheduleSave(); hear(p, $('.hear', el)); };
    $('.hear', el).onclick = e => hear(p, e.currentTarget);
    const vol = $('.vol', el);
    vol.value = p.volume; $('.volVal', el).textContent = p.volume + '%';
    vol.oninput = () => { p.volume = +vol.value; $('.volVal', el).textContent = p.volume + '%'; scheduleSave(); };
    vol.onchange = () => hear(p, $('.hear', el));
    $('.pickBtn', el).onclick = () => { select(i); setTool('pick'); toast('Click the colour to keep on the painting.'); };
    $('.pickClear', el).onclick = () => { p.pick = null; updatePick(p); fetchStats(p); scheduleSave(); };
    let tolTimer;
    $('.tol', el).oninput = e => {
      p.pick.tol = +e.target.value; $('.tolVal', el).textContent = p.pick.tol;
      clearTimeout(tolTimer); tolTimer = setTimeout(() => { fetchStats(p); scheduleSave(); }, 250);
    };
    $('.color', el).oninput = e => { p.color = rgb(e.target.value); $('.autoColor', el).checked = false; updateHead(p); scheduleSave(); };
    $('.autoColor', el).onchange = e => {
      p.color = e.target.checked ? null : rgb($('.color', el).value);
      updateHead(p); scheduleSave();
    };
    box.appendChild(el);
    updateBody(p);
  });
  drawAccents();
}

// dark parts get drum sounds (black = no note); the others get the instruments
function fillInstruments(sel, p) {
  const rhythm = S.meta.roles[p.role].rhythm;
  const list = rhythm ? (S.meta.drums || ['drums']) : S.meta.instruments;
  if (!list.includes(p.instrument)) p.instrument = rhythm ? 'drums' : S.meta.default_instrument[p.role];
  sel.innerHTML = '';
  for (const n of list) sel.add(new Option(rhythm && n === 'drums' ? 'drums (usual)' : n, n));
  sel.value = p.instrument;
}

// hear the instrument play this part's own notes (from the formula)
let SAMPLE = null;
async function hear(p, btn) {
  if (SAMPLE) { SAMPLE.audio.pause(); SAMPLE.btn.classList.remove('playing'); SAMPLE.btn.textContent = '▶'; }
  if (SAMPLE && SAMPLE.btn === btn && SAMPLE.part === p && !SAMPLE.fresh) { SAMPLE = null; return; }
  const notes = (p.stats && p.stats.notes || []).slice(0, 3).map(n => n.midi);
  btn.textContent = '…';
  try {
    const res = await fetch('/api/sound', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ instrument: p.instrument, role: p.role, notes, volume: p.volume }) });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).error || 'Could not play the sound.');
    const audio = new Audio(URL.createObjectURL(await res.blob()));
    SAMPLE = { audio, btn, part: p, fresh: true };
    btn.classList.add('playing'); btn.textContent = '■';
    audio.onended = () => { btn.classList.remove('playing'); btn.textContent = '▶'; if (SAMPLE && SAMPLE.audio === audio) SAMPLE = null; };
    await audio.play();
    setTimeout(() => { if (SAMPLE && SAMPLE.audio === audio) SAMPLE.fresh = false; }, 50);
  } catch (e) { btn.textContent = '▶'; btn.classList.remove('playing'); toast(e.message, true); }
}

function dotColor(p) { return p.color ? hex(p.color) : (p.stats && p.stats.dot) || '#777'; }
function updateHead(p) {
  const el = p.el;
  $('.pname', el).textContent = p.name || '(no name)';
  const st = p.stats;
  let notes = '';
  if (st && st.notes) notes = ' · ' + st.notes.slice(0, 3).map(n => n.note).join(' ');
  if (st && S.meta.roles[p.role].rhythm && st.counted) notes = ' · no note';
  $('.psub', el).textContent = `${p.instrument}${notes}`;
  $('.dot', el).style.background = dotColor(p);
  $('.color', el).value = dotColor(p).length === 7 ? dotColor(p) : '#777777';
  $('.autoColor', el).checked = !p.color;
}
function updateBody(p) {
  const r = S.meta.roles[p.role];
  $('.rolehelp', p.el).textContent = r.help;
  $('.hear', p.el).title = r.rhythm ? 'Hear this drum sound (black = no note)' : "Hear this instrument play this part's notes";
  updatePick(p);
  updateHead(p);
  showStats(p);
  $('#toolAccent').disabled = !(S.parts[S.sel] && S.parts[S.sel].role === 'focal');
}

function showStats(p) {
  const box = $('.stats', p.el), st = p.stats;
  const r = S.meta.roles[p.role];
  if (!st) { box.innerHTML = '<span class="muted">…</span>'; return; }
  if (!st.brushed) { box.innerHTML = '<span class="muted">Nothing brushed yet. Brush over this part on the painting.</span>'; return; }
  let h = '';
  if (!st.counted) {
    h = r.rhythm ? (p.role === 'white' ? 'No white or grey pixels here.' : 'No dark pixels here. Drums need dark (black) areas.')
      : 'None of these pixels has a colour (all black, white or grey), so no note.';
    box.innerHTML = `<span class="muted">${h}</span>`;
    return;
  }
  if (r.rhythm) {
    h = p.role === 'white'
      ? `<div><span class="sw" style="background:${st.avg}"></span> ${st.counted.toLocaleString()} white/grey pixels</div>
      <div>White has no colour, so <b>no note</b> → <b>soft rhythm</b>.</div>`
      : `<div><span class="sw" style="background:${st.avg}"></span> ${st.counted.toLocaleString()} dark pixels</div>
      <div>Black has no colour, so <b>no note</b> → <b>drums</b>.</div>`;
  } else {
    h = `<div><span class="sw" style="background:${st.avg}"></span> average colour → ${st.wl} nm → ${st.thz} THz → <b>${st.hz} Hz</b></div>`;
    if (p.role === 'focal') h += `<div>Held note <b>${st.held}</b>, accent <b>${st.accent}</b> at the ✦ accent point${p.accent ? '' : ' (not set: centre is used)'}.</div>`;
    h += `<div class="chips">${st.notes.map(n => `<span class="chip">${n.note} <small>${n.pct}%</small></span>`).join('')}</div>`;
    h += `<div class="muted">Notes of all its coloured pixels (share of pixels).`;
    if (p.role === 'chords') h += ' Each 2 s strip plays its 3 most common (each ≥ 4%).';
    if (p.role === 'pad2') h += ' Each 2 s strip plays up to 2 (each ≥ 15%).';
    if (p.role === 'strokes') h += ' High in the painting = one octave up.';
    h += '</div>';
    if (st.no_colour_pct > 1) h += `<div class="muted">${st.no_colour_pct}% of what you brushed ${p.pick
      ? 'is not the picked colour (or is black, white or grey), so it plays nothing'
      : 'is black, white or grey → no note'}.</div>`;
  }
  if (st.time) h += `<div class="muted">The line crosses it from ${st.time[0]} s to ${st.time[1]} s.</div>`;
  box.innerHTML = h;
}

async function fetchStats(p) {
  try {
    p.stats = await api('/api/stats', { mask: canvasToRle(p.canvas), role: p.role, pick: p.pick });
  } catch (e) { p.stats = null; }
  if (p.el) { updateHead(p); showStats(p); }
  if (S.parts[S.sel] === p) showEffective();
}

async function showEffective() {
  const img = $('#eff'), p = S.parts[S.sel];
  if (!$('#showEff').checked || !p) { img.classList.add('hidden'); return; }
  try {
    const r = await fetch('/api/effective', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mask: canvasToRle(p.canvas), role: p.role, pick: p.pick }) });
    const url = URL.createObjectURL(await r.blob());
    if (img.src.startsWith('blob:')) URL.revokeObjectURL(img.src);
    img.src = url;
    img.classList.remove('hidden');
  } catch (e) { toast(e.message, true); }
}
$('#showEff').onchange = () => { applyLayerStyle(); showEffective(); };
function updatePick(p) {
  const el = p.el, r = S.meta.roles[p.role];
  $('.pickRow', el).classList.toggle('hidden', r.rhythm);
  $('.pickSw', el).style.background = p.pick ? hex(p.pick.rgb) : 'transparent';
  $('.pickSw', el).title = p.pick ? 'Only pixels with about this hue make notes' : 'Off: every coloured pixel counts';
  $('.pickClear', el).classList.toggle('hidden', !p.pick);
  $('.tolLabel', el).classList.toggle('hidden', !p.pick);
  if (p.pick) { $('.tol', el).value = p.pick.tol; $('.tolVal', el).textContent = p.pick.tol; }
}

function select(i) {
  S.sel = i;
  S.parts.forEach((p, j) => p.el && p.el.classList.toggle('sel', i === j));
  applyLayerStyle();
  const p = S.parts[i];
  $('#toolAccent').disabled = !(p && p.role === 'focal');
  if (S.tool === 'accent' && !(p && p.role === 'focal')) setTool('brush');
  if (S.tool === 'pick') setTool('brush');
  showEffective();
}
function applyLayerStyle() {
  const show = $('#showMarks').checked, others = $('#showOthers').checked;
  S.parts.forEach((p, j) => {
    const eff = $('#showEff').checked;
    p.canvas.style.opacity = !show || eff ? 0 : j === S.sel ? 0.5 : others ? 0.2 : 0;
  });
  drawAccents();
}
$('#showMarks').onchange = applyLayerStyle;
$('#showOthers').onchange = applyLayerStyle;

function delPart(i) {
  const p = S.parts[i];
  if (!confirm(`Delete the part "${p.name || '(no name)'}"?`)) return;
  p.canvas.remove();
  S.parts.splice(i, 1);
  S.undo = S.undo.filter(u => u.part !== p);
  S.redo = (S.redo || []).filter(u => u.part !== p);
  updateUndoButtons();
  renderPartList();
  select(Math.min(i, S.parts.length - 1));
  scheduleSave();
}

function drawAccents() {
  const box = $('#accents');
  box.innerHTML = '';
  S.parts.forEach((p, j) => {
    if (p.role !== 'focal' || !p.accent) return;
    const a = document.createElement('div');
    a.className = 'acc';
    a.textContent = '✦';
    a.style.left = (p.accent[0] / S.W * 100) + '%';
    a.style.top = (p.accent[1] / S.H * 100) + '%';
    a.style.opacity = j === S.sel ? 1 : 0.5;
    box.appendChild(a);
  });
}

// ------------------------------------------------------------------ brushing
function setTool(t) {
  S.tool = t;
  $$('[data-tool]').forEach(b => b.classList.toggle('on', b.dataset.tool === t));
  $('#stage').classList.toggle('accent', t === 'accent');
  $('#stage').classList.toggle('pick', t === 'pick' || t === 'wand' || t === 'same');
}
$$('[data-tool]').forEach(b => b.onclick = () => setTool(b.dataset.tool));
$('#size').oninput = e => { S.size = +e.target.value; $('#sizeVal').textContent = S.size; };
$('#match').oninput = e => { $('#matchVal').textContent = e.target.value; };
const matchTol = () => +$('#match').value;

// the painting's own pixels, for the smart brush
function paintPixels() {
  if (S.pix && S.pix.w === S.W) return S.pix.data;
  const img = $('#paint'), c = document.createElement('canvas');
  c.width = S.W; c.height = S.H;
  const ctx = c.getContext('2d');
  ctx.drawImage(img, 0, 0, S.W, S.H);
  S.pix = { w: S.W, data: ctx.getImageData(0, 0, S.W, S.H).data };
  return S.pix.data;
}
function avgColor(x, y) {
  const d = paintPixels(), c = [0, 0, 0];
  let n = 0;
  for (let yy = Math.max(0, Math.round(y) - 2); yy <= Math.min(S.H - 1, Math.round(y) + 2); yy++)
    for (let xx = Math.max(0, Math.round(x) - 2); xx <= Math.min(S.W - 1, Math.round(x) + 2); xx++) {
      const i = (yy * S.W + xx) * 4; c[0] += d[i]; c[1] += d[i + 1]; c[2] += d[i + 2]; n++;
    }
  return c.map(v => v / n);
}

// undo / redo: whole-mask snapshots of one part
function snapshot(p) { return { part: p, data: p.canvas.getContext('2d').getImageData(0, 0, S.W, S.H) }; }
function pushUndo(p) {
  S.undo.push(snapshot(p));
  if (S.undo.length > 10) S.undo.shift();
  S.redo = [];
  updateUndoButtons();
}
function restore(from, to) {
  const u = from.pop();
  if (!u || !S.parts.includes(u.part)) { updateUndoButtons(); return; }
  to.push(snapshot(u.part));
  u.part.canvas.getContext('2d').putImageData(u.data, 0, 0);
  u.part.dirty = true;
  fetchStats(u.part); scheduleSave(); updateUndoButtons();
}
function doUndo() { restore(S.undo, S.redo = S.redo || []); }
function doRedo() { restore(S.redo = S.redo || [], S.undo); }
function updateUndoButtons() {
  $('#undo').disabled = !S.undo.length;
  $('#redo').disabled = !(S.redo && S.redo.length);
}
$('#undo').onclick = doUndo;
$('#redo').onclick = doRedo;

const stage = $('#stage');
function imgPos(e) {
  const r = stage.getBoundingClientRect();
  return [(e.clientX - r.left) / r.width * S.W, (e.clientY - r.top) / r.height * S.H];
}

// magic wand: the whole connected shape of a similar colour. Alt+click removes it.
// same colour: every pixel of the clicked colour in the whole painting. Alt+click removes it.
async function wandAt(p, x, y, remove, everywhere) {
  try {
    $('#saveState').textContent = 'Selecting…';
    const r = await api(everywhere ? '/api/samecolour' : '/api/wand', { x, y, tol: matchTol() });
    if (!r.pixels) { toast('Nothing found there. Try a higher "Match".'); return; }
    pushUndo(p);
    const [, , , body] = r.mask.split(':');
    const ctx = p.canvas.getContext('2d');
    const im = ctx.getImageData(0, 0, S.W, S.H), d32 = new Uint32Array(im.data.buffer);
    const [cr, cg, cb] = rgb(p.tint), val = (255 << 24) | (cb << 16) | (cg << 8) | cr;
    let pos = 0, on = false;
    for (const s of body.split(',')) {
      const n = +s;
      if (on) d32.fill(remove ? 0 : val, pos, pos + n);
      pos += n; on = !on;
    }
    ctx.putImageData(im, 0, 0);
    p.dirty = true; fetchStats(p); scheduleSave();
    toast(`${remove ? 'Removed' : 'Added'} ${r.pixels.toLocaleString()} pixels.`);
  } catch (err) { toast(err.message, true); }
}

let drawing = null;
stage.addEventListener('pointerdown', e => {
  if (e.button !== 0) return;
  const p = S.parts[S.sel];
  if (!p) { toast('Add a part first (right side).', true); return; }
  const [x, y] = imgPos(e);
  if (S.tool === 'pick') {
    api('/api/pixel', { x, y }).then(r => {
      p.pick = { rgb: r.rgb, tol: (p.pick && p.pick.tol) || 25 };
      updatePick(p); fetchStats(p); scheduleSave(); setTool('brush');
    }).catch(err => toast(err.message, true));
    return;
  }
  if (S.tool === 'accent') {
    p.accent = [Math.round(x), Math.round(y)];
    drawAccents(); showStats(p); scheduleSave();
    return;
  }
  if (!$('#showMarks').checked || $('#showEff').checked) {
    $('#showMarks').checked = true; $('#showEff').checked = false; applyLayerStyle(); showEffective();
  }
  if (S.tool === 'wand' || S.tool === 'same') { wandAt(p, x, y, e.altKey, S.tool === 'same'); return; }
  stage.setPointerCapture(e.pointerId);
  pushUndo(p);
  const smart = $('#smart').checked;
  let ctx = p.canvas.getContext('2d');
  if (smart) {                       // draw the stroke on a scratch layer, keep only matching colours at the end
    const t = $('#tmpStroke');
    t.width = S.W; t.height = S.H;
    t.classList.remove('hidden');
    ctx = t.getContext('2d');
  }
  drawing = { p, ctx, x, y, smart, seed: smart ? avgColor(x, y) : null, box: [x, y, x, y] };
  stroke(x, y);
});
stage.addEventListener('pointermove', e => {
  const r = stage.getBoundingClientRect();
  const c = $('#cursor');
  const d = S.size * r.width / S.W;
  c.style.display = 'block';
  c.style.width = c.style.height = d + 'px';
  c.style.left = (e.clientX - r.left) + 'px';
  c.style.top = (e.clientY - r.top) + 'px';
  c.style.borderColor = S.tool === 'erase' ? '#ff6b5b' : $('#smart').checked ? '#f4d35e' : '#fff';
  if (!drawing) return;
  const [x, y] = imgPos(e);
  stroke(x, y);
});
stage.addEventListener('pointerleave', () => { $('#cursor').style.display = 'none'; });
function stroke(x, y) {
  const { ctx, p } = drawing;
  ctx.globalCompositeOperation = S.tool === 'erase' && !drawing.smart ? 'destination-out' : 'source-over';
  ctx.strokeStyle = ctx.fillStyle = drawing.smart ? (S.tool === 'erase' ? '#ff6b5b' : '#ffffff') : p.tint;
  ctx.lineWidth = S.size; ctx.lineCap = ctx.lineJoin = 'round';
  ctx.beginPath(); ctx.moveTo(drawing.x, drawing.y); ctx.lineTo(x, y); ctx.stroke();
  drawing.x = x; drawing.y = y;
  const b = drawing.box;
  b[0] = Math.min(b[0], x); b[1] = Math.min(b[1], y); b[2] = Math.max(b[2], x); b[3] = Math.max(b[3], y);
}
function applySmart(dr) {
  const r = S.size / 2 + 2;
  const x0 = Math.max(0, Math.floor(dr.box[0] - r)), y0 = Math.max(0, Math.floor(dr.box[1] - r));
  const x1 = Math.min(S.W, Math.ceil(dr.box[2] + r)), y1 = Math.min(S.H, Math.ceil(dr.box[3] + r));
  const w = x1 - x0, h = y1 - y0;
  const t = $('#tmpStroke');
  if (w > 0 && h > 0) {
    const st = t.getContext('2d').getImageData(x0, y0, w, h).data;
    const pctx = dr.p.canvas.getContext('2d');
    const out = pctx.getImageData(x0, y0, w, h), od = out.data;
    const pix = paintPixels(), [sr, sg, sb] = dr.seed, tol2 = matchTol() ** 2;
    const [cr, cg, cb] = rgb(dr.p.tint), erase = S.tool === 'erase';
    for (let yy = 0; yy < h; yy++) for (let xx = 0; xx < w; xx++) {
      const i = (yy * w + xx) * 4;
      if (st[i + 3] < 128) continue;
      const j = ((y0 + yy) * S.W + x0 + xx) * 4;
      const dr2 = pix[j] - sr, dg = pix[j + 1] - sg, db = pix[j + 2] - sb;
      if (dr2 * dr2 + dg * dg + db * db > tol2) continue;
      if (erase) od[i + 3] = 0;
      else { od[i] = cr; od[i + 1] = cg; od[i + 2] = cb; od[i + 3] = 255; }
    }
    pctx.putImageData(out, x0, y0);
  }
  t.getContext('2d').clearRect(0, 0, S.W, S.H);
  t.classList.add('hidden');
}
function endStroke() {
  if (!drawing) return;
  const dr = drawing;
  drawing = null;
  if (dr.smart) applySmart(dr);
  dr.p.dirty = true;
  clearTimeout(S.statsTimer);
  S.statsTimer = setTimeout(() => fetchStats(dr.p), 150);
  scheduleSave();
}
stage.addEventListener('pointerup', endStroke);
stage.addEventListener('pointercancel', endStroke);

document.addEventListener('keydown', e => {
  if (S.step !== 2 || e.target.matches('input, select, textarea')) return;
  const k = e.key.toLowerCase(), mod = e.ctrlKey || e.metaKey;
  if (mod && (k === 'y' || (k === 'z' && e.shiftKey))) { e.preventDefault(); doRedo(); }
  else if (mod && k === 'z') { e.preventDefault(); doUndo(); }
  else if (k === 'b') setTool('brush');
  else if (k === 'e') setTool('erase');
  else if (k === 'w') setTool('wand');
  else if (k === 'a') setTool('same');
  else if (k === 's') { $('#smart').checked = !$('#smart').checked; }
  else if (e.key === '[') { S.size = Math.max(4, S.size - 10); $('#size').value = S.size; $('#sizeVal').textContent = S.size; }
  else if (e.key === ']') { S.size = Math.min(400, S.size + 10); $('#size').value = S.size; $('#sizeVal').textContent = S.size; }
});

// zoom
function setZoom(z) {
  const vp = $('#viewport');
  S.zoom = Math.max(0.05, Math.min(8, z));
  stage.style.width = (S.W * S.zoom) + 'px';
  stage.style.height = (S.H * S.zoom) + 'px';
  stage.style.margin = S.W * S.zoom < vp.clientWidth ? '0 auto' : '0';
}
function fit() {
  const vp = $('#viewport');
  if (!S.W || !vp.clientWidth) return;
  setZoom(Math.min((vp.clientWidth - 4) / S.W, (vp.clientHeight - 4) / S.H));
}
$('#zoomFit').onclick = fit;
$('#zoomIn').onclick = () => setZoom(S.zoom * 1.25);
$('#zoomOut').onclick = () => setZoom(S.zoom / 1.25);
$('#viewport').addEventListener('wheel', e => {
  if (!e.ctrlKey) return;
  e.preventDefault();
  setZoom(S.zoom * (e.deltaY < 0 ? 1.15 : 1 / 1.15));
}, { passive: false });
window.addEventListener('resize', () => { if (S.step === 2) fit(); });

// ------------------------------------------------------------------ saving
function scheduleSave() {
  $('#saveState').textContent = 'Not saved yet…';
  clearTimeout(S.saveTimer);
  S.saveTimer = setTimeout(save, 1200);
}
async function save() {
  clearTimeout(S.saveTimer); S.saveTimer = null;
  if (S.saving) { S.saveTimer = setTimeout(save, 400); return; }
  S.saving = true;
  const parts = S.parts.map(p => ({
    uid: p.uid, name: p.name.trim() || `Part ${S.parts.indexOf(p) + 1}`, role: p.role, instrument: p.instrument,
    color: p.color, accent: p.accent, pick: p.pick, emoji: p.emoji || undefined,
    volume: p.volume === 100 ? undefined : p.volume,
    mask: p.dirty ? canvasToRle(p.canvas) : true,
  }));
  const sent = S.parts.filter(p => p.dirty);
  try {
    const r = await api('/api/parts', { parts });
    sent.forEach(p => { p.dirty = false; });
    $('#saveState').textContent = '✓ Saved';
    showWarnings(r.warnings);
  } catch (e) {
    $('#saveState').textContent = '⚠ Not saved';
    toast('Could not save: ' + e.message, true);
  }
  S.saving = false;
}
async function flushSave() {
  if (S.saveTimer) await save();
  while (S.saving) await new Promise(r => setTimeout(r, 100));
}
window.addEventListener('beforeunload', e => { if (S.saveTimer) { save(); e.preventDefault(); } });

// ------------------------------------------------------------------ jobs
async function flushAll() {
  // style, tempo and title are saved a moment after a change: save them now, before a job reads them
  if (typeof remixTimer !== 'undefined' && remixTimer) {
    clearTimeout(remixTimer); remixTimer = null;
    if (isWhole()) { try { await api('/api/remix', { whole_volume: wholeVolumes() }); } catch (e) {} }
  }
  await flushSave();
  if (typeof ST !== 'undefined' && ST.timer) { clearTimeout(ST.timer); ST.timer = null; try { await saveStyle(); } catch (e) {} }
  if (bpmTimer) { clearTimeout(bpmTimer); bpmTimer = null; await saveBpm(+$('#bpm').value); }
  if (titleTimer) {
    clearTimeout(titleTimer); titleTimer = null;
    try { S.info.data = (await api('/api/details', { yt_title: $('#ytTitle').value })).data; } catch (e) {}
  }
}
async function checkVideo() {
  if (!S.info) return;
  try {
    const r = await (await fetch('/api/video_state')).json();
    $('#videoOld').classList.toggle('hidden', !r.outdated);
    $('#exportOut').classList.toggle('old', !!r.outdated);
  } catch (e) {}
}
async function startJob(url) {
  await flushAll();
  try {
    const j = await api(url, {});
    resumeJob(j);
  } catch (e) { toast(e.message, true); }
}
function resumeJob(j) {
  clearInterval(S.polling);
  const tick = async () => {
    try { j = await api('/api/job'); } catch (e) { return; }
    showJob(j);
    if (!j.running) clearInterval(S.polling);
  };
  showJob(j);
  S.polling = setInterval(tick, j.kind === 'export' ? 1000 : 400);
}
function showJob(j) {
  const isExp = j.kind === 'export';
  const st = isExp ? $('#exportStatus') : $('#previewStatus');
  $('#btnPreview').disabled = $('#btnExport').disabled = j.running;
  st.classList.toggle('error', !!j.error);
  if (j.running) st.textContent = j.log.slice(-4).join('\n');
  else if (j.error) st.textContent = j.error === 'Cancelled.' ? 'Cancelled.' : '⚠ ' + j.error;
  if (isExp) {
    $('#progress').classList.toggle('hidden', !j.running && !j.result);
    $('#btnCancel').classList.toggle('hidden', !j.running);
    $('#bar').style.width = (100 * j.progress) + '%';
    let t = `${Math.round(100 * j.progress)}%`;
    if (j.frames) t += ` · frame ${j.frames[0]} of ${j.frames[1]}`;
    if (j.eta != null && j.running) t += ` · about ${fmtTime(j.eta)} left`;
    if (!j.running && j.result) t = `Done in ${fmtTime(j.elapsed)}`;
    $('#progText').textContent = t;
    if (j.running && S.step !== 4) $('#current').textContent = `Exporting… ${Math.round(100 * j.progress)}%`;
  }
  if (!j.running && j.result) {
    if (isExp) { showExport(j.result); st.textContent = '✓ Exported to ' + j.result.folder; toast('Export finished!'); }
    else { showPreview(j.result); st.textContent = ''; }
    if (S.info) $('#current').textContent = `${S.info.data.title}${S.info.data.artist ? ' · ' + S.info.data.artist : ''}`;
  }
}
// ------------------------------------------------------------------ tempo (the owner decides; Claude only suggests)
function bpmWord(b) {
  return b === 60 ? '(usual: 1 beat = 1 second)' : b < 60 ? '(slower)' : '(faster)';
}
function showBpm(b) { $('#bpm').value = b; $('#bpmVal').textContent = b; $('#bpmWord').textContent = bpmWord(b); }
function loadTempo() { if (S.info) { showBpm(S.info.bpm || 60); $('#scanSel').value = S.info.scan || 'line'; } }
$('#scanSel').onchange = async () => {
  try { const r = await api('/api/scan', { scan: $('#scanSel').value }); S.info.scan = r.scan; styleSample(); }
  catch (e) { toast(e.message, true); }
};
let bpmTimer;
async function saveBpm(b) {
  bpmTimer = null;
  try { const r = await api('/api/tempo', { bpm: b }); S.info.bpm = r.bpm; styleSample(); }
  catch (e) { toast(e.message, true); }
}
$('#bpm').oninput = () => { const b = +$('#bpm').value; showBpm(b); clearTimeout(bpmTimer); bpmTimer = setTimeout(() => saveBpm(b), 300); };
$('#bpmReset').onclick = () => { showBpm(60); saveBpm(60); $('#bpmIdea').classList.add('hidden'); };
$('#bpmSuggest').onclick = async () => {
  if (!(await ensureKey())) return;
  const b = $('#bpmSuggest');
  b.disabled = true; b.textContent = '✨ Thinking…';
  try {
    const r = await api('/api/suggest_tempo', {});
    $('#bpmIdeaVal').textContent = r.bpm + ' BPM';
    $('#bpmIdeaWhy').textContent = r.reason || '';
    $('#bpmIdea').dataset.bpm = r.bpm;
    $('#bpmIdea').classList.remove('hidden');
  } catch (e) { toast(e.message, true); if (/API key/.test(e.message)) api('/api/claude', { key: '' }).catch(() => {}); }
  b.disabled = false; b.textContent = '✨ Suggest with Claude';
};
$('#bpmUse').onclick = () => {
  const b = +$('#bpmIdea').dataset.bpm;
  showBpm(b); saveBpm(b); $('#bpmIdea').classList.add('hidden');
  toast(`Tempo set to ${b} BPM. Make a new preview to hear it.`);
};
$('#bpmKeep').onclick = () => $('#bpmIdea').classList.add('hidden');

// ------------------------------------------------------------------ look of the video
const ST = { t: 2, timer: null, fonts: null, seq: 0 };
async function loadStyle() {
  if (!S.info) return;
  if (!ST.fonts) {
    try { ST.fonts = (await api('/api/fonts')).fonts; } catch (e) { ST.fonts = ['Anton', 'Inter', 'Inter Medium', 'Inter SemiBold']; }
  }
  const st = S.info.style || {};
  for (const el of $$('#styleForm [data-k]')) {
    const k = el.dataset.k;
    if (el.classList.contains('plain')) { el.value = st[k] || 'title'; continue; }
    if (el.tagName === 'SELECT') {
      const list = ST.fonts.includes(st[k]) ? ST.fonts : [st[k], ...ST.fonts];
      el.innerHTML = list.map(f => `<option${f === st[k] ? ' selected' : ''}>${esc(f)}</option>`).join('');
    } else el.value = st[k] ?? '';
  }
  styleSample();
}
function readStyle() {
  const st = {};
  for (const el of $$('#styleForm [data-k]')) st[el.dataset.k] = el.value;
  return st;
}
async function saveStyle(asDefault) {
  const r = await api('/api/style', { style: readStyle(), as_default: !!asDefault });
  S.info.style = r.style;
  return r;
}
function styleSample() {
  const n = ++ST.seq;
  const img = $('#styleImg');
  $('#styleBusy').textContent = 'Drawing…';
  const pre = new Image();
  pre.onload = () => { if (n === ST.seq) { img.src = pre.src; $('#styleBusy').textContent = ''; } };
  pre.onerror = () => { if (n === ST.seq) $('#styleBusy').textContent = 'Could not draw the sample.'; };
  pre.src = `/api/style_frame?t=${ST.t}&v=${Date.now()}`;
}
function styleChanged() {
  clearTimeout(ST.timer);
  ST.timer = setTimeout(async () => {
    ST.timer = null;
    try { await saveStyle(); styleSample(); } catch (e) { toast(e.message, true); }
  }, 350);
}
$$('#styleForm [data-k]').forEach(el => { el.oninput = styleChanged; el.onchange = styleChanged; });
$$('.sample [data-st]').forEach(b => b.onclick = () => {
  ST.t = +b.dataset.st;
  $$('.sample [data-st]').forEach(x => x.classList.toggle('on', x === b));
  styleSample();
});
$('#styleReset').onclick = () => {
  const d = S.info.style_defaults;
  for (const el of $$('#styleForm [data-k]')) {
    const k = el.dataset.k;
    if (el.tagName === 'SELECT' && ![...el.options].some(o => o.value === d[k])) el.add(new Option(d[k]), 0);
    el.value = d[k];
  }
  styleChanged();
};
$('#styleDefault').onclick = async () => {
  try { await saveStyle(true); toast('New paintings will start with this look.'); } catch (e) { toast(e.message, true); }
};

$('#btnPreview').onclick = () => startJob('/api/preview');
$('#btnExport').onclick = () => startJob('/api/export');
$('#btnCancel').onclick = () => api('/api/cancel', {});

function showPreview(r) {
  const v = Date.now();
  const when = f => {                     // test_315.png -> 0:31.5
    const m = /test_(\d+)\.png/.exec(f);
    if (!m) return '';
    const t = +m[1] / 10, sec = Math.floor(t), d = Math.round((t - sec) * 10);
    return `0:${String(sec).padStart(2, '0')}${d ? '.' + d : ''}`;
  };
  $('#frames').innerHTML = r.frames.map(f =>
    `<figure><img src="/files/${f}?${v}" alt=""><figcaption>${when(f)}</figcaption></figure>`).join('');
  $$('#frames img').forEach(img => img.onclick = () => {
    const lb = document.createElement('div');
    lb.className = 'lightbox';
    lb.innerHTML = `<img src="${img.src}">`;
    lb.onclick = () => lb.remove();
    document.body.appendChild(lb);
  });
  $('#audio').src = `/files/${r.audio}?${v}`;
  $('#trackTable').innerHTML = '<tr><th></th><th>Part</th><th>Instrument</th><th>Notes used</th><th>Events</th><th>MIDI file</th></tr>' +
    r.tracks.map(t => `<tr><td><span class="dot" style="display:inline-block;background:${hex(t.color)}"></span></td>
      <td>${esc(t.name)}</td><td>${esc(t.instrument)}</td><td>${esc(t.used)}</td><td>${t.notes}</td><td class="muted">${esc(t.file)}.mid</td></tr>`).join('');
  $('#report').textContent = r.report;
  $('#desc').value = r.description;
  showTitle(r.yt_title);
  showPinned(r.pinned);
  $('#descPreview').textContent = (r.yt_title ? 'TITLE: ' + r.yt_title + '\n\n' : '') + (r.description || '');
  $('#descPreview').classList.remove('hidden');
  $('#previewOut').classList.remove('hidden');
  $('#previewOut2').classList.remove('hidden');
  showMixer(r.tracks, v);
}

// ------------------------------------------------------------------ mixer: play the stems together, live volumes
const MIX = { ctx: null, tracks: [], buffers: {}, gains: {}, sources: [], playing: false, start: 0, timer: null, v: 0 };
function partsOfTrack(t) {
  return S.parts.filter(p => (p.name.trim() || '').toLowerCase() === t.name.toLowerCase() && p.instrument === t.instrument);
}
function showMixer(tracks, v) {
  mixStop();
  if (!tracks) { $('#mixBox').classList.add('hidden'); return; }
  $('#mixBox').classList.remove('hidden');
  $('#mixState').textContent = '';
  MIX.tracks = tracks; MIX.buffers = {}; MIX.v = v;
  $('#mixRows').innerHTML = tracks.map((t, i) => `<div class="mixRow">
      <span class="dot" style="display:inline-block;background:${hex(t.color)}"></span>
      <span>${esc(t.name)} <span class="muted">· ${esc(t.instrument)}</span></span>
      <input type="range" min="0" max="150" step="5" value="${t.volume}" data-i="${i}">
      <b class="mixVal">${t.volume}%</b></div>`).join('');
  $$('#mixRows input').forEach(el => el.oninput = () => setMixVolume(+el.dataset.i, +el.value));
}
function setMixVolume(i, vol) {
  const t = MIX.tracks[i];
  t.volume = vol;
  $$('#mixRows .mixVal')[i].textContent = vol + '%';
  $$('#mixRows input')[i].value = vol;
  if (MIX.gains[t.file]) MIX.gains[t.file].gain.value = mixGain(t);
  if (isWhole()) { remixSoon(); return; }          // saved with the remix, per colour group
  for (const p of partsOfTrack(t)) {             // same volume on the part cards (step 2), saved
    p.volume = vol;
    if (p.el) { $('.vol', p.el).value = vol; $('.volVal', p.el).textContent = vol + '%'; }
  }
  scheduleSave();
  remixSoon();
}
// after the sliders stop moving: save, then make the preview music again with the new volumes
let remixTimer;
function remixSoon() {
  $('#mixState').textContent = '';
  clearTimeout(remixTimer);
  remixTimer = setTimeout(async () => {
    remixTimer = null;
    $('#mixState').textContent = 'Saving the mix…';
    try {
      await flushSave();
      const r = await api('/api/remix', isWhole() ? { whole_volume: wholeVolumes() } : {});
      const a = $('#audio'), playing = !a.paused;
      a.src = `/files/${r.audio}?${Date.now()}`;
      if (playing) a.play().catch(() => {});
      $('#mixState').textContent = '✓ Mix saved';
    } catch (e) { $('#mixState').textContent = '⚠ ' + e.message; }
  }, 1500);
}
async function loadMixer() {
  if (!S.info || MIX.tracks.length && !$('#mixBox').classList.contains('hidden')) return;
  try {
    const r = await (await fetch('/api/mixer')).json();
    if (r.tracks) {
      showMixer(r.tracks, Date.now());
      $('#audio').src = `/files/preview_mix.wav?${Date.now()}`;
      $('#previewOut').classList.remove('hidden');
      $('#frames').innerHTML = '<p class="hint">Click “Make preview” to see the test frames again.</p>';
    }
  } catch (e) {}
}
function mixGain(t) {
  const total = MIX.tracks.reduce((s, x) => s + (x.level || 0), 0) || 1;
  return (t.level || 0) / 0.9 * (t.volume / 100) * (0.9 / total) * 1.6;
}
async function mixLoad() {
  MIX.ctx = MIX.ctx || new (window.AudioContext || window.webkitAudioContext)();
  await Promise.all(MIX.tracks.map(async t => {
    if (MIX.buffers[t.file]) return;
    const res = await fetch(`/files/stems/${encodeURIComponent(t.file)}.wav?${MIX.v}`);
    MIX.buffers[t.file] = await MIX.ctx.decodeAudioData(await res.arrayBuffer());
  }));
}
function mixStop() {
  for (const s of MIX.sources) { try { s.stop(); } catch (e) {} }
  MIX.sources = []; MIX.playing = false; clearInterval(MIX.timer);
  if ($('#mixPlay')) $('#mixPlay').textContent = '▶ Play with these volumes';
  if ($('#mixPos')) $('#mixPos').textContent = '';
}
$('#mixPlay').onclick = async () => {
  if (MIX.playing) { mixStop(); return; }
  $('#audio').pause();
  const b = $('#mixPlay');
  b.textContent = 'Loading…';
  try { await mixLoad(); } catch (e) { b.textContent = '▶ Play with these volumes'; toast('Could not load the stems. Make the preview again.', true); return; }
  await MIX.ctx.resume();
  const at = MIX.ctx.currentTime + 0.1;
  MIX.gains = {};
  for (const t of MIX.tracks) {
    const src = MIX.ctx.createBufferSource(), g = MIX.ctx.createGain();
    src.buffer = MIX.buffers[t.file]; g.gain.value = mixGain(t);
    src.connect(g).connect(MIX.ctx.destination); src.start(at);
    MIX.gains[t.file] = g; MIX.sources.push(src);
  }
  MIX.sources[0].onended = mixStop;
  MIX.playing = true; MIX.start = at;
  b.textContent = '■ Stop';
  MIX.timer = setInterval(() => {
    const s = Math.max(0, MIX.ctx.currentTime - MIX.start);
    $('#mixPos').textContent = `· ${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
  }, 250);
};
$('#mixReset').onclick = () => MIX.tracks.forEach((t, i) => setMixVolume(i, 100));
$('#audio').onplay = () => mixStop();
function showPinned(text) {
  $('#pinned').value = text || '';
  $('#pinBox').classList.toggle('hidden', !text);
}
function showExport(r) {
  if (r.pinned !== undefined) showPinned(r.pinned);
  $('#video').src = `/files/${r.video}?${Date.now()}`;
  if (r.description) $('#desc').value = r.description;
  showTitle(r.yt_title);
  $('#exportOut').classList.remove('hidden');
  checkVideo();
}
$('#btnOpenFolder').onclick = async () => {
  try { const r = await api('/api/open_folder', {}); toast('Folder: ' + r.folder); } catch (e) { toast(e.message, true); }
};
async function describeWithClaude(btn) {
  await flushSave();
  if (!(await ensureKey())) return;
  const label = btn.textContent;
  btn.disabled = true; btn.textContent = '✨ Writing…';
  try {
    const r = await api('/api/describe', {});
    $('#desc').value = r.description;
    showTitle(r.yt_title);
    $('#descPreview').textContent = (r.yt_title ? 'TITLE: ' + r.yt_title + '\n\n' : '') + r.description;
    $('#descPreview').classList.remove('hidden');
    if (r.report) $('#report').textContent = r.report;
    toast('Done: Claude\'s title, emojis and sentence. You can still change them.');
  } catch (e) { toast(e.message, true); if (/API key/.test(e.message)) api('/api/claude', { key: '' }).catch(() => {}); }
  btn.disabled = false; btn.textContent = label;
}
$('#btnDescribe').onclick = e => describeWithClaude(e.target);
$('#btnDescribe3').onclick = e => describeWithClaude(e.target);

// the YouTube title: the owner's own text, Claude's suggestion, or the usual title when empty
function showTitle(t) {
  if (t === undefined || document.activeElement === $('#ytTitle')) return;
  $('#ytTitle').value = t || '';
  $('#ytLen').textContent = $('#ytTitle').value.length;
}
let titleTimer;
$('#ytTitle').oninput = () => {
  $('#ytLen').textContent = $('#ytTitle').value.length;
  clearTimeout(titleTimer);
  titleTimer = setTimeout(async () => {
    titleTimer = null;
    try {
      const info = await api('/api/details', { yt_title: $('#ytTitle').value });
      S.info.data = info.data;
    } catch (e) { toast(e.message, true); }
  }, 500);
};
$('#ytTitle').onblur = async () => {
  if ($('#ytTitle').value.trim()) return;
  clearTimeout(titleTimer);
  try { const info = await api('/api/details', { yt_title: '' }); S.info.data = info.data; showTitle(info.yt_title); } catch (e) {}
};
$('#copyTitle').onclick = async () => {
  try { await navigator.clipboard.writeText($('#ytTitle').value); }
  catch (e) { $('#ytTitle').select(); document.execCommand('copy'); }
  toast('Title copied.');
};

$('#copyPinned').onclick = async () => {
  try { await navigator.clipboard.writeText($('#pinned').value); }
  catch (e) { $('#pinned').select(); document.execCommand('copy'); }
  toast('Comment copied.');
};
$('#copyDesc').onclick = async () => {
  try { await navigator.clipboard.writeText($('#desc').value); }
  catch (e) { $('#desc').select(); document.execCommand('copy'); }
  toast('Copied.');
};
$('#musicForm').onsubmit = async e => {
  e.preventDefault();
  const st = $('#musicStatus');
  st.textContent = 'Working…';
  try {
    const r = await api('/api/final_music', new FormData(e.target), true);
    st.textContent = '✓ Saved as ' + r.video + ' in the painting folder (−14 LUFS).'
      + ((r.warnings || []).length ? '  ⚠ ' + r.warnings.join('  ⚠ ') : '');
    $('#video').src = `/files/${r.video}?${Date.now()}`;
  } catch (err) { st.textContent = '⚠ ' + err.message; }
};

// ------------------------------------------------------------------ automatic updates
function showUpdate(u) {
  const bar = $('#updateBar');
  if (!u || !u.enabled || !u.available || u.updating) { if (!S.restarting) bar.classList.add('hidden'); return; }
  $('#updateText').textContent = `✨ A new version is ready${u.message ? ': ' + u.message : ''}.`;
  $('#btnUpdate').disabled = false;
  bar.classList.remove('hidden');
}
async function pollUpdate() {
  try { showUpdate(await api('/api/update')); } catch (e) { /* app busy or restarting */ }
}
$('#btnUpdate').onclick = async () => {
  await flushSave();
  $('#btnUpdate').disabled = true;
  $('#updateText').textContent = 'Downloading the new version…';
  try {
    await api('/api/update', {});
  } catch (e) {
    $('#updateText').textContent = '⚠ ' + e.message;
    $('#btnUpdate').disabled = false;
    return;
  }
  S.restarting = true;
  $('#updateText').textContent = 'Updated. Restarting the app… (this page reloads by itself)';
  $('#btnUpdate').classList.add('hidden');
  let wentDown = false;
  const t0 = Date.now();
  const iv = setInterval(async () => {
    try {
      await fetch('/api/update', { cache: 'no-store' }).then(r => { if (!r.ok) throw 0; });
      if (wentDown || Date.now() - t0 > 8000) { clearInterval(iv); location.reload(); }
    } catch (e) { wentDown = true; }
  }, 1000);
};
setInterval(pollUpdate, 5 * 60 * 1000);
setTimeout(async () => {                    // look for a new version as soon as the app opens
  try { showUpdate(await api('/api/update?check=1')); } catch (e) { /* offline */ }
}, 4000);

// ------------------------------------------------------------------ open on the phone
$('#btnPhone').onclick = async () => {
  try {
    const r = await api('/api/phone', {});
    $('#phoneQr').src = r.qr;
    $('#phoneUrl').textContent = r.url.replace(/\?t=.*/, '');
    $('#phoneBox').classList.remove('hidden');
  } catch (e) { toast(e.message, true); }
};
$('#phoneClose').onclick = () => $('#phoneBox').classList.add('hidden');
if (!['127.0.0.1', 'localhost'].includes(location.hostname)) $('#btnPhone').classList.add('hidden');
if (location.search.includes('t=')) history.replaceState(null, '', location.pathname);

// ------------------------------------------------------------------ start
refresh().then(st => {
  if (st.project) go(st.project.data.parts.length ? 2 : 1);
  else go(1);
}).catch(e => toast('Cannot reach the app: ' + e.message, true));

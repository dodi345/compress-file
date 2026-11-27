// UI controller: tool menu, file queue, results list, settings.
import { ApiError, fetchTools, processFile } from './api.js';
import { initDialogs, openCompare, openPreview } from './dialogs.js';
import { extOf, fmtSize, withDir } from './format.js';
import { makeZip } from './zip.js';

const $ = (id) => document.getElementById(id);
const CONCURRENCY = 3;
const BLANK = 'data:image/gif;base64,R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw==';

// Presentation details per tool. Which files a tool accepts comes from the
// server (GET /api/tools), so the backend registry stays the single source.
const UI = {
  compress: { kind: 'image', zipName: 'compressed-images.zip', dropTitle: 'Drop images or folders here' },
  resize: { kind: 'image', zipName: 'resized-images.zip', dropTitle: 'Drop images or folders here' },
  gif: { kind: 'image', zipName: 'resized-gifs.zip', dropTitle: 'Drop animated GIFs here' },
  excel: { kind: 'text', zipName: 'converted-txt.zip', dropTitle: 'Drop Excel or CSV files here' },
};

// state[tool] = { accepts, items, stale, list }
// item = { id, tool, file, path, status, version, origUrl, outBlob, outUrl, outName, note, el }
const state = {};
const queue = [];
let current = 'compress', nextId = 1, running = 0;

const formOf = (tool) => document.querySelector(`.tool-form[data-tool="${tool}"]`);
const isDone = (i) => i.status === 'ok' || i.status === 'kept';
const isBusy = (i) => i.status === 'queued' || i.status === 'working';

function notice(text) {
  $('notice').textContent = text;
  $('notice').hidden = !text;
}

// ----------------------------------------------------------- tool menu ---
function switchTool(tool) {
  if (!state[tool]) tool = 'compress';
  current = tool;
  document.querySelectorAll('nav.tools a').forEach((a) => {
    if (a.getAttribute('href') === '#' + tool) {
      a.setAttribute('aria-current', 'page');
      a.scrollIntoView({ block: 'nearest', inline: 'nearest' });   // phones: menu scrolls sideways
    } else a.removeAttribute('aria-current');
  });
  document.querySelectorAll('.tool-form').forEach((f) => { f.hidden = f.dataset.tool !== tool; });
  Object.entries(state).forEach(([t, s]) => { s.list.hidden = t !== tool; });

  $('dropTitle').textContent = UI[tool].dropTitle;
  $('dropTypes').textContent = typesLabel(tool);
  $('fileInput').accept = state[tool].accepts.join(',');
  notice('');
  document.title = `${document.querySelector(`nav.tools a[href="#${tool}"] strong`).textContent} — Image Tools`;
  updateSummary();
}

function typesLabel(tool) {
  const hidden = new Set(['.jpeg', '.tif', '.xlsm', '.xltx', '.xltm']);   // aliases of listed types
  return state[tool].accepts.filter((e) => !hidden.has(e)).map((e) => e.slice(1).toUpperCase()).join(', ');
}

// ----------------------------------------------------------- add files ---
function addFiles(list) {
  const tool = current, s = state[tool];
  let skipped = 0;
  for (const { file, path } of list) {
    if (!s.accepts.includes(extOf(file.name))) { skipped++; continue; }
    const item = { id: nextId++, tool, file, path: path || file.name, status: 'queued', version: 0 };
    if (UI[tool].kind === 'image') item.origUrl = URL.createObjectURL(file);
    item.el = buildRow(item);
    s.list.append(item.el);
    s.items.push(item);
    enqueue(item);
  }
  notice(skipped ? `Skipped ${skipped} file(s) this tool can't use (accepts ${typesLabel(tool)}).` : '');
  updateSummary();
}

async function filesFromDrop(dt) {
  // Entries must be read synchronously, before any await.
  const entries = [...dt.items].map((i) => i.webkitGetAsEntry && i.webkitGetAsEntry()).filter(Boolean);
  if (!entries.length) return [...dt.files].map((f) => ({ file: f, path: f.name }));
  const out = [];
  async function walk(entry, prefix) {
    if (entry.isFile) {
      const f = await new Promise((res, rej) => entry.file(res, rej));
      out.push({ file: f, path: prefix + f.name });
    } else if (entry.isDirectory) {
      const reader = entry.createReader();
      let batch;
      do {
        batch = await new Promise((res, rej) => reader.readEntries(res, rej));
        for (const e of batch) await walk(e, prefix + entry.name + '/');
      } while (batch.length);
    }
  }
  for (const e of entries) await walk(e, '');
  return out;
}

// --------------------------------------------------------------- queue ---
function enqueue(item) {
  item.version++;
  item.status = 'queued';
  renderRow(item);
  queue.push(item);
  pump();
}

function pump() {
  while (running < CONCURRENCY && queue.length) {
    const item = queue.shift();
    if (!state[item.tool].items.includes(item)) continue;   // removed while waiting
    running++;
    run(item).finally(() => { running--; pump(); updateSummary(); });
  }
}

async function run(item) {
  const version = item.version;
  item.status = 'working';
  renderRow(item);
  try {
    const result = await processFile(item.tool, item.file, formOf(item.tool));
    if (version !== item.version) return;   // re-run or removed meanwhile
    if (item.outUrl) URL.revokeObjectURL(item.outUrl);
    Object.assign(item, {
      outBlob: result.blob, outUrl: URL.createObjectURL(result.blob),
      outName: result.filename, note: result.note, status: result.status,
    });
  } catch (e) {
    if (version !== item.version) return;
    item.status = 'error';
    item.note = e instanceof ApiError ? e.message : `unexpected error: ${e.message}`;
  }
  renderRow(item);
}

// -------------------------------------------------------------- render ---
function buildRow(item) {
  const el = document.createElement('div');
  el.className = 'item panel';
  const image = UI[item.tool].kind === 'image';
  el.innerHTML = `
    ${image ? '<img class="thumb" alt="">' : '<div class="filetile"></div>'}
    <div class="info">
      <div class="name"></div>
      <div class="meta"><span class="sizes"></span><span class="badge"></span><span class="note"></span></div>
      <div class="bar"><div></div></div>
    </div>
    <div class="actions">
      <button class="small view">${image ? 'Compare' : 'Preview'}</button>
      <a class="btn small dl">Download</a>
      <button class="icon-btn rm" title="Remove" aria-label="Remove">×</button>
    </div>`;
  el.querySelector('.name').textContent = el.querySelector('.name').title = item.path;
  if (image) {
    const thumb = el.querySelector('.thumb');
    thumb.onerror = () => { thumb.onerror = null; thumb.src = BLANK; };   // TIFF / broken file
    thumb.src = item.origUrl;
  } else {
    el.querySelector('.filetile').textContent = extOf(item.file.name).slice(1).toUpperCase();
  }
  el.querySelector('.view').onclick = () => (image ? openCompare(item) : openPreview(item));
  el.querySelector('.rm').onclick = () => removeItem(item);
  return el;
}

function renderRow(item) {
  const el = item.el, done = isDone(item);
  const text = UI[item.tool].kind === 'text';
  const orig = item.file.size, out = done ? item.outBlob.size : 0;
  let change = done ? Math.round((out / orig - 1) * 100) : 0;
  if (change === -100 && out > 0) change = -99;   // 99.8% smaller isn't 100%

  el.dataset.status = item.status;
  el.querySelector('.sizes').textContent = done ? `${fmtSize(orig)} → ${fmtSize(out)}` : fmtSize(orig);
  const badge = el.querySelector('.badge');
  badge.className = 'badge ' + item.status;
  badge.textContent = {
    queued: 'Waiting', working: 'Working…', error: 'Error', kept: 'Kept original',
    ok: text ? 'Done' : `${change > 0 ? '+' : ''}${change}%`,
  }[item.status];
  el.querySelector('.note').textContent = isBusy(item) ? '' : (item.note || '');
  el.querySelector('.bar').hidden = text;
  el.querySelector('.bar > div').style.width = done && !text ? `${Math.max(0, -change)}%` : '0';

  if (item.status === 'ok' && !text) el.querySelector('.thumb').src = item.outUrl;
  const dl = el.querySelector('.dl'), view = el.querySelector('.view');
  dl.style.visibility = view.style.visibility = done ? 'visible' : 'hidden';
  if (done) { dl.href = item.outUrl; dl.download = item.outName; }
}

function updateSummary() {
  const s = state[current];
  if (!s) return;
  const items = s.items, done = items.filter(isDone), busy = items.filter(isBusy).length;
  const errors = items.filter((i) => i.status === 'error').length;
  $('summary').hidden = items.length === 0;
  $('stale').hidden = !(s.stale && items.length);
  $('rerun').classList.toggle('pulse', s.stale && items.length > 0);
  if (!items.length) return;

  const image = UI[current].kind === 'image';
  const before = done.reduce((n, i) => n + i.file.size, 0);
  const after = done.reduce((n, i) => n + i.outBlob.size, 0);
  if (busy && !done.length) $('totalBig').textContent = 'Working…';
  else if (image && after < before)
    $('totalBig').textContent = `Saved ${fmtSize(before - after)} (${Math.min(99, Math.round((1 - after / before) * 100))}%)`;
  else $('totalBig').textContent = `${done.length} file${done.length === 1 ? '' : 's'} ready`;

  $('totalDetail').textContent = [
    `${done.length} of ${items.length} done`,
    done.length && image ? `${fmtSize(before)} → ${fmtSize(after)}` : '',
    busy ? `${busy} in progress` : '',
    errors ? `${errors} error(s)` : '',
  ].filter(Boolean).join(' · ');
  $('downloadZip').disabled = !done.length || busy > 0;
  $('rerun').disabled = busy > 0;
}

function removeItem(item) {
  const items = state[item.tool].items, idx = items.indexOf(item);
  if (idx >= 0) items.splice(idx, 1);
  item.version++;
  item.el.remove();
  if (item.origUrl) URL.revokeObjectURL(item.origUrl);
  if (item.outUrl) URL.revokeObjectURL(item.outUrl);
  if (!items.length) state[item.tool].stale = false;
  updateSummary();
}

async function downloadAll() {
  const btn = $('downloadZip');
  btn.disabled = true;
  btn.textContent = 'Preparing…';
  try {
    const used = new Set(), entries = [];
    for (const i of state[current].items.filter(isDone)) {
      const base = withDir(i.path, i.outName), dot = base.lastIndexOf('.');
      let name = base, n = 1;
      while (used.has(name.toLowerCase())) name = `${base.slice(0, dot)}-${n++}${base.slice(dot)}`;   // a.png + a.jpg -> a.webp, a-1.webp
      used.add(name.toLowerCase());
      entries.push({ name, blob: i.outBlob });
    }
    const a = document.createElement('a');
    a.href = URL.createObjectURL(await makeZip(entries));
    a.download = UI[current].zipName;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 10000);
  } finally {
    btn.textContent = 'Download all (.zip)';
    updateSummary();
  }
}

// ------------------------------------------------------------- settings ---
function syncLabels(form) {
  form.querySelectorAll('.field').forEach((field) => {
    const range = field.querySelector('input[type=range]'), out = field.querySelector('output');
    if (range && out) out.textContent = range.value + (range.name === 'scale' ? '%' : '');
  });
  const fmt = form.querySelector('select[name=format]'), q = form.querySelector('[data-quality]');
  if (fmt && q) q.classList.toggle('dim', ['png', 'tiff', 'bmp'].includes(fmt.value));
}

function initSettings() {
  document.querySelectorAll('.tool-form').forEach((form) => {
    const tool = form.dataset.tool, key = `image-tools:${tool}`;
    try {   // remembered settings are a convenience; ignore storage errors
      const saved = JSON.parse(localStorage.getItem(key) || '{}');
      for (const el of form.elements) {
        if (!el.name || !(el.name in saved)) continue;
        if (el.type === 'checkbox') el.checked = saved[el.name]; else el.value = saved[el.name];
      }
    } catch { /* private mode etc. */ }
    syncLabels(form);
    form.addEventListener('submit', (e) => e.preventDefault());   // Enter key shouldn't reload the page
    form.addEventListener('input', () => {
      syncLabels(form);
      if (state[tool]) state[tool].stale = state[tool].items.length > 0;
      updateSummary();
    });
    ['input', 'change'].forEach((type) => form.addEventListener(type, () => {
      try {
        const s = {};
        for (const el of form.elements) if (el.name) s[el.name] = el.type === 'checkbox' ? el.checked : el.value;
        localStorage.setItem(key, JSON.stringify(s));
      } catch { /* ignore */ }
    }));
  });
}

// --------------------------------------------------------------- wiring ---
function initEvents() {
  $('pickFiles').onclick = () => $('fileInput').click();
  $('pickFolder').onclick = () => $('folderInput').click();
  $('fileInput').onchange = (e) => { addFiles([...e.target.files].map((f) => ({ file: f, path: f.name }))); e.target.value = ''; };
  $('folderInput').onchange = (e) => {
    addFiles([...e.target.files].map((f) => ({ file: f, path: f.webkitRelativePath || f.name })));
    e.target.value = '';
  };

  const drop = $('drop');
  ['dragenter', 'dragover'].forEach((t) => drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.add('over'); }));
  ['dragleave', 'drop'].forEach((t) => drop.addEventListener(t, () => drop.classList.remove('over')));
  drop.addEventListener('drop', async (e) => { e.preventDefault(); addFiles(await filesFromDrop(e.dataTransfer)); });
  // Dropping a file elsewhere on the page shouldn't open it in the tab.
  window.addEventListener('dragover', (e) => e.preventDefault());
  window.addEventListener('drop', (e) => e.preventDefault());

  $('rerun').onclick = () => {
    state[current].stale = false;
    state[current].items.forEach(enqueue);
    updateSummary();
  };
  $('clearAll').onclick = () => { [...state[current].items].forEach(removeItem); notice(''); };
  $('downloadZip').onclick = downloadAll;
  window.addEventListener('hashchange', () => switchTool(location.hash.slice(1)));
}

async function init() {
  initDialogs();
  initSettings();
  initEvents();
  let tools;
  try {
    tools = await fetchTools();
  } catch (e) {
    notice(`${e.message} — is the server running? Start it with: tools-work web`);
    return;
  }
  for (const t of tools) {
    if (!UI[t.name]) continue;   // a backend tool without a UI yet
    const list = document.createElement('div');
    list.className = 'list';
    list.hidden = true;
    $('lists').append(list);
    state[t.name] = { accepts: t.accepts, items: [], stale: false, list };
  }
  switchTool(location.hash.slice(1));
}

init();

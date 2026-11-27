// UI controller: tool picker, file queue, results list and summary.
import { ApiError, fetchTools, processFile } from './api.js';
import { initDialogs, openCompare, openPreview } from './dialogs.js';
import { extOf, fmtSize, withDir } from './format.js';
import { initSettings } from './settings.js';
import { toast } from './toast.js';
import { makeZip } from './zip.js';

const $ = (id) => document.getElementById(id);
const CONCURRENCY = 3;
const BLANK = 'data:image/gif;base64,R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw==';
const icon = (name) => `<svg class="icon" aria-hidden="true"><use href="#i-${name}"/></svg>`;

// Wording and presentation per tool. Which files a tool accepts comes from the
// server (GET /api/tools), so the backend registry stays the single source.
const UI = {
  compress: { kind: 'image', noun: 'image', verb: 'Compressing', done: 'compressed',
    dropTitle: 'Drop images to compress', zipName: 'compressed-images.zip' },
  resize: { kind: 'image', noun: 'image', verb: 'Resizing', done: 'resized',
    dropTitle: 'Drop images to resize', zipName: 'resized-images.zip' },
  gif: { kind: 'image', noun: 'GIF', verb: 'Resizing', done: 'resized',
    dropTitle: 'Drop animated GIFs', zipName: 'resized-gifs.zip' },
  excel: { kind: 'text', noun: 'file', verb: 'Converting', done: 'converted',
    dropTitle: 'Drop Excel or CSV files', zipName: 'converted-txt.zip' },
};

// state[tool] = { accepts, items, stale, list }
// item = { id, tool, file, path, status, version, origUrl, outBlob, outUrl, outName, note, el }
const state = {};
const queue = [];
let current = 'compress', nextId = 1, running = 0;

const formOf = (tool) => document.querySelector(`.tool-form[data-tool="${tool}"]`);
const isDone = (i) => i.status === 'ok' || i.status === 'kept';
const isBusy = (i) => i.status === 'queued' || i.status === 'working';
const plural = (n, word) => `${n.toLocaleString()} ${word}${n === 1 ? '' : 's'}`;

function notice(text, type = 'warn') {
  $('notice').className = `banner ${type}`;
  $('noticeText').textContent = text;
  $('notice').hidden = !text;
}

// --------------------------------------------------------------- tools ---
function switchTool(tool) {
  if (!state[tool]) tool = 'compress';
  current = tool;
  document.querySelectorAll('nav.tools a').forEach((a) => {
    if (a.getAttribute('href') === '#' + tool) {
      a.setAttribute('aria-current', 'page');
      a.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    } else a.removeAttribute('aria-current');
  });
  document.querySelectorAll('.tool-form').forEach((f) => { f.hidden = f.dataset.tool !== tool; });
  Object.entries(state).forEach(([t, s]) => { s.list.hidden = t !== tool; });

  $('dropTypes').textContent = typesLabel(tool);
  $('pasteHint').hidden = UI[tool].kind !== 'image';
  $('fileInput').accept = state[tool].accepts.join(',');
  notice('');
  document.title = `${document.querySelector(`nav.tools a[href="#${tool}"] strong`).textContent} · Image Tools`;
  updateSummary();
}

function typesLabel(tool) {
  const aliases = new Set(['.jpeg', '.tif', '.xlsm', '.xltx', '.xltm']);
  return state[tool].accepts.filter((e) => !aliases.has(e)).map((e) => e.slice(1).toUpperCase()).join(', ');
}

// ----------------------------------------------------------- add files ---
function addFiles(list) {
  const tool = current, s = state[tool];
  let added = 0, skipped = 0;
  for (const { file, path } of list) {
    if (!s.accepts.includes(extOf(file.name))) { skipped++; continue; }
    const item = { id: nextId++, tool, file, path: path || file.name, status: 'queued', version: 0 };
    if (UI[tool].kind === 'image') item.origUrl = URL.createObjectURL(file);
    item.el = buildRow(item);
    s.list.append(item.el);
    s.items.push(item);
    enqueue(item);
    added++;
  }
  if (skipped) {
    notice(`${plural(skipped, 'file')} skipped — this tool only accepts ${typesLabel(tool)}.`);
  } else notice('');
  if (!added && !skipped) notice('No files found in what you dropped.');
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
  updateSummary();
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
    item.note = e instanceof ApiError ? e.message : `Unexpected error: ${e.message}`;
  }
  renderRow(item);
}

// -------------------------------------------------------------- render ---
/** Turn the server's short notes into plain language. */
function friendlyNote(item) {
  const note = item.note || '';
  if (item.status === 'kept') {
    return note.startsWith('animated') ? 'Animated image — kept unchanged'
      : 'Already as small as it gets — original kept';
  }
  let m;
  if ((m = note.match(/^q=(\d+)(, target not reached)?$/))) {
    return `Quality ${m[1]}${m[2] ? ' · couldn’t reach the size limit' : ''}`;
  }
  if ((m = note.match(/^(\d+)×(\d+) \w+$/))) return `${m[1]} × ${m[2]} px`;
  if ((m = note.match(/^width (\d+)px$/))) return `${m[1]} px wide`;
  if ((m = note.match(/^(\d+(?:\.\d+)?)%$/))) return `Scaled to ${m[1]}%`;
  return note;
}

function buildRow(item) {
  const el = document.createElement('div');
  el.className = 'row';
  const image = UI[item.tool].kind === 'image';
  el.innerHTML = `
    ${image ? '<img class="thumb" alt="">' : `<div class="filetile">${icon('table')}<span></span></div>`}
    <div class="row-info">
      <div class="row-name"></div>
      <div class="row-meta"><span class="sizes"></span><span class="fmt" hidden></span><span class="note"></span></div>
    </div>
    <span class="badge"></span>
    <div class="row-actions">
      <button type="button" class="icon-btn view" title="${image ? 'Compare before and after' : 'Preview'}"
        aria-label="${image ? 'Compare before and after' : 'Preview'}">${icon(image ? 'compare' : 'eye')}</button>
      <a class="icon-btn dl" title="Download" aria-label="Download">${icon('download')}</a>
      <button type="button" class="icon-btn danger rm" title="Remove from list" aria-label="Remove from list">${icon('x')}</button>
    </div>`;
  el.querySelector('.row-name').textContent = el.querySelector('.row-name').title = item.path;
  if (image) {
    const thumb = el.querySelector('.thumb');
    thumb.onerror = () => { thumb.onerror = null; thumb.src = BLANK; };   // TIFF / broken file
    thumb.src = item.origUrl;
  } else {
    el.querySelector('.filetile span').textContent = extOf(item.file.name).slice(1).toUpperCase();
  }
  el.querySelector('.view').onclick = () => (image ? openCompare(item) : openPreview(item));
  el.querySelector('.rm').onclick = () => removeItem(item);
  el.querySelector('.dl').onclick = () => toast(`Downloading ${item.outName}`);
  return el;
}

function renderRow(item) {
  const el = item.el, done = isDone(item);
  const ui = UI[item.tool], text = ui.kind === 'text';
  const orig = item.file.size, out = done ? item.outBlob.size : 0;
  let change = done ? Math.round((out / orig - 1) * 100) : 0;
  if (change === -100 && out > 0) change = -99;   // 99.8% smaller isn't 100%

  el.dataset.status = item.status;
  el.querySelector('.sizes').textContent = done && item.status === 'ok' ? `${fmtSize(orig)} → ${fmtSize(out)}` : fmtSize(orig);

  const fromExt = extOf(item.file.name).slice(1).toUpperCase().replace('JPEG', 'JPG');
  const toExt = done ? extOf(item.outName).slice(1).toUpperCase().replace('JPEG', 'JPG') : fromExt;
  const fmt = el.querySelector('.fmt');
  fmt.hidden = !done || fromExt === toExt;
  fmt.textContent = `${fromExt} → ${toExt}`;

  const note = el.querySelector('.note');
  note.className = 'note' + (item.status === 'error' ? ' error' : '');
  const message = item.status === 'error' ? item.note : friendlyNote(item);
  note.textContent = isBusy(item) ? '' : message.charAt(0).toUpperCase() + message.slice(1);

  const badge = el.querySelector('.badge');
  badge.className = 'badge ' + item.status;
  if (item.status === 'working') badge.innerHTML = `<span class="spinner"></span>${ui.verb}…`;
  else if (item.status === 'queued') badge.textContent = 'Waiting';
  else if (item.status === 'error') badge.innerHTML = `${icon('alert')}Failed`;
  else if (item.status === 'kept') badge.innerHTML = `${icon('check')}Kept`;
  else if (text) badge.innerHTML = `${icon('check')}Done`;
  else {
    badge.textContent = change < 0 ? `−${Math.abs(change)}%` : change > 0 ? `+${change}%` : 'Same size';
    if (change >= 0) badge.className = 'badge neutral';
  }

  if (item.status === 'ok' && !text) el.querySelector('.thumb').src = item.outUrl;
  const dl = el.querySelector('.dl'), view = el.querySelector('.view');
  dl.hidden = view.hidden = !done;
  if (done) { dl.href = item.outUrl; dl.download = item.outName; }
}

function updateSummary() {
  const s = state[current];
  if (!s) return;
  const ui = UI[current], items = s.items;
  const done = items.filter(isDone), busy = items.filter(isBusy).length;
  const errors = items.filter((i) => i.status === 'error').length;
  const total = items.length, finished = total - busy;

  $('summary').hidden = total === 0;
  $('howto').hidden = total > 0;
  $('drop').classList.toggle('compact', total > 0);
  $('dropTitle').textContent = total > 0 ? 'Add more files' : ui.dropTitle;
  if (!total) return;

  $('progress').hidden = busy === 0;
  $('progress').firstElementChild.style.width = `${Math.round((finished / total) * 100)}%`;

  const before = done.reduce((n, i) => n + i.file.size, 0);
  const after = done.reduce((n, i) => n + i.outBlob.size, 0);
  const big = $('totalBig');
  big.className = 'big';
  if (busy) {
    big.textContent = `${ui.verb} ${plural(total, ui.noun)}…`;
    $('totalDetail').textContent = `${finished} of ${total} done`;
  } else {
    if (ui.kind === 'image' && after < before && done.length) {
      big.textContent = `You saved ${fmtSize(before - after)}`;
      big.classList.add('good');
    } else {
      big.textContent = done.length ? `${plural(done.length, ui.noun)} ${ui.done}` : 'Nothing could be processed';
    }
    const pct = before ? Math.round((1 - after / before) * 100) : 0;
    $('totalDetail').textContent = [
      ui.kind === 'image' && done.length ? `${fmtSize(before)} → ${fmtSize(after)}${pct > 0 ? ` (−${Math.min(pct, 99)}%)` : ''}` : '',
      ui.kind === 'image' && after < before ? `${plural(done.length, ui.noun)} ${ui.done}` : '',
      errors ? `${errors} failed` : '',
    ].filter(Boolean).join(' · ');
  }

  const dl = $('downloadZip');
  dl.disabled = !done.length || busy > 0;
  dl.querySelector('span').textContent = done.length === 1 ? 'Download' : `Download all (${done.length})`;

  $('stale').hidden = !(s.stale && total && !busy);
  $('rerun').querySelector('span').textContent = total === 1 ? 'Apply to this file' : `Apply to all ${total} files`;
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

function triggerDownload(url, filename) {
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
}

async function downloadAll() {
  const done = state[current].items.filter(isDone);
  if (done.length === 1) {
    triggerDownload(done[0].outUrl, done[0].outName);
    toast(`Downloading ${done[0].outName}`);
    return;
  }
  const btn = $('downloadZip'), label = btn.querySelector('span');
  btn.disabled = true;
  label.textContent = 'Preparing ZIP…';
  try {
    const used = new Set(), entries = [];
    for (const i of done) {
      const base = withDir(i.path, i.outName), dot = base.lastIndexOf('.');
      let name = base, n = 1;
      while (used.has(name.toLowerCase())) name = `${base.slice(0, dot)}-${n++}${base.slice(dot)}`;   // a.png + a.jpg -> a.webp, a-1.webp
      used.add(name.toLowerCase());
      entries.push({ name, blob: i.outBlob });
    }
    const url = URL.createObjectURL(await makeZip(entries));
    triggerDownload(url, UI[current].zipName);
    setTimeout(() => URL.revokeObjectURL(url), 10000);
    toast(`Downloading ${plural(done.length, 'file')} as ${UI[current].zipName}`);
  } catch (e) {
    toast(`Couldn't create the ZIP: ${e.message}`, 'error');
  } finally {
    updateSummary();
  }
}

// --------------------------------------------------------------- wiring ---
function initEvents() {
  $('pickFiles').onclick = (e) => { e.stopPropagation(); $('fileInput').click(); };
  $('pickFolder').onclick = (e) => { e.stopPropagation(); $('folderInput').click(); };
  $('fileInput').onchange = (e) => { addFiles([...e.target.files].map((f) => ({ file: f, path: f.name }))); e.target.value = ''; };
  $('folderInput').onchange = (e) => {
    addFiles([...e.target.files].map((f) => ({ file: f, path: f.webkitRelativePath || f.name })));
    e.target.value = '';
  };

  const drop = $('drop');
  drop.addEventListener('click', (e) => {   // the whole area is clickable
    if (!e.target.closest('button, input')) $('fileInput').click();
  });
  ['dragenter', 'dragover'].forEach((t) => drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.add('over'); }));
  ['dragleave', 'drop'].forEach((t) => drop.addEventListener(t, () => drop.classList.remove('over')));
  drop.addEventListener('drop', async (e) => { e.preventDefault(); addFiles(await filesFromDrop(e.dataTransfer)); });
  // Dropping a file elsewhere on the page shouldn't open it in the tab.
  window.addEventListener('dragover', (e) => e.preventDefault());
  window.addEventListener('drop', (e) => e.preventDefault());

  // Paste images (e.g. a screenshot) with Ctrl+V
  window.addEventListener('paste', (e) => {
    if (e.target.closest('input, textarea') || !e.clipboardData?.files.length) return;
    addFiles([...e.clipboardData.files].map((f) => ({ file: f, path: f.name })));
  });

  $('rerun').onclick = () => {
    state[current].stale = false;
    state[current].items.forEach(enqueue);
    updateSummary();
  };
  $('clearAll').onclick = () => {
    const n = state[current].items.length;
    [...state[current].items].forEach(removeItem);
    notice('');
    toast(`Cleared ${plural(n, 'file')}`);
  };
  $('downloadZip').onclick = downloadAll;
  document.querySelectorAll('[data-scroll-to]').forEach((b) => {
    b.onclick = () => $(b.dataset.scrollTo).scrollIntoView({ behavior: 'smooth', block: 'start' });
  });
  window.addEventListener('hashchange', () => switchTool(location.hash.slice(1)));
}

async function init() {
  initDialogs();
  initSettings((tool) => {
    if (state[tool]) state[tool].stale = state[tool].items.length > 0;
    updateSummary();
  });
  initEvents();
  let tools;
  try {
    tools = await fetchTools();
  } catch (e) {
    notice(`Can't reach the tools server (${e.message}). Start it with: tools-work web`, 'error');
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

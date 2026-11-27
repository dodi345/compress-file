// Before/after compare slider (images) and text preview (Excel results).
import { fmtSize } from './format.js';

const $ = (id) => document.getElementById(id);
let actualSize = false;

export function openCompare(item) {
  if (!item.outBlob) return;   // no result yet
  $('cmpName').textContent = item.outName || item.path;
  $('cmpWrap').hidden = false;
  $('cmpMissing').hidden = true;
  $('cmpA').onerror = () => { $('cmpWrap').hidden = true; $('cmpMissing').hidden = false; };
  $('cmpA').src = item.origUrl;
  $('cmpB').src = item.outUrl;
  $('cmpLeft').textContent = `◀ Original · ${fmtSize(item.file.size)}`;
  $('cmpRight').textContent = `Result · ${fmtSize(item.outBlob.size)} ▶`;
  $('cmpSlider').value = 50;
  setActualSize(false);
  updateSlider();
  $('compare').showModal();
}

export async function openPreview(item, limit = 300) {
  if (!item.outBlob) return;
  const lines = (await item.outBlob.text()).split('\n').filter(Boolean);
  $('pvName').textContent = `${item.outName} · ${lines.length} lines`;
  $('textPreview').textContent = lines.slice(0, limit).join('\n')
    + (lines.length > limit ? `\n… ${lines.length - limit} more lines (download to see all)` : '');
  $('preview').showModal();
}

function updateSlider() {
  const v = $('cmpSlider').value;
  $('cmpB').style.clipPath = `inset(0 0 0 ${v}%)`;
  $('cmpLine').style.left = `calc(${v}% - 1px)`;
}

function setActualSize(on) {
  actualSize = on;
  $('cmpA').style.maxWidth = $('cmpA').style.maxHeight = on ? 'none' : '';
  Object.assign($('cmpWrap').style, on
    ? { overflow: 'auto', maxHeight: '75vh', maxWidth: 'min(96vw, 1400px)' }
    : { overflow: '', maxHeight: '', maxWidth: '' });
  $('cmpZoom').textContent = on ? 'Fit to screen' : 'Actual size';
}

export function initDialogs() {
  $('cmpSlider').oninput = updateSlider;
  $('cmpZoom').onclick = () => setActualSize(!actualSize);
  document.querySelectorAll('dialog').forEach((d) => {
    d.addEventListener('click', (e) => {
      if (e.target === d || e.target.hasAttribute('data-close')) d.close();
    });
  });
}

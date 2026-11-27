// Settings forms: preset chips, live labels and hints, swap/reset buttons,
// and remembering each tool's settings in this browser.
const STORAGE_PREFIX = 'image-tools:';

/** Current form values as a plain object (radio groups -> the checked value). */
function readValues(form) {
  const values = {};
  for (const el of form.elements) {
    if (!el.name) continue;
    if (el.type === 'checkbox') values[el.name] = el.checked;
    else if (el.type === 'radio') { if (el.checked) values[el.name] = el.value; }
    else values[el.name] = el.value;
  }
  return values;
}

function writeValues(form, values) {
  for (const el of form.elements) {
    if (!el.name || !(el.name in values)) continue;
    if (el.type === 'checkbox') el.checked = Boolean(values[el.name]);
    else if (el.type === 'radio') el.checked = el.value === String(values[el.name]);
    else el.value = values[el.name];
  }
}

/** Refresh everything that depends on the values: outputs, hints, active chips. */
function sync(form) {
  form.querySelectorAll('input[type=range]').forEach((range) => {
    const out = form.querySelector(`output[for="${range.id}"]`);
    if (out) out.textContent = range.value + (range.dataset.unit || '');
  });
  form.querySelectorAll('[data-describe]').forEach((hint) => {
    const checked = form.querySelector(`input[name="${hint.dataset.describe}"]:checked`);
    hint.textContent = checked?.dataset.hint || '';
  });
  form.querySelectorAll('[data-set]').forEach((chip) => {
    const preset = JSON.parse(chip.dataset.set);
    const active = Object.entries(preset).every(([name, v]) => String(form.elements[name].value) === String(v));
    chip.classList.toggle('active', active);
    chip.setAttribute('aria-pressed', String(active));
  });
  const quality = form.querySelector('[data-quality]');
  const format = form.elements.format;
  if (quality && format) quality.classList.toggle('dim', ['png', 'tiff', 'bmp'].includes(format.value));
}

/** onChange(tool) is called whenever a tool's settings change. */
export function initSettings(onChange) {
  document.querySelectorAll('.tool-form').forEach((form) => {
    const tool = form.dataset.tool, key = STORAGE_PREFIX + tool;
    try { writeValues(form, JSON.parse(localStorage.getItem(key) || '{}')); } catch { /* storage unavailable */ }

    const changed = () => {
      sync(form);
      try { localStorage.setItem(key, JSON.stringify(readValues(form))); } catch { /* ignore */ }
      onChange(tool);
    };

    form.addEventListener('submit', (e) => e.preventDefault());   // Enter shouldn't reload the page
    form.addEventListener('input', changed);
    form.addEventListener('click', (e) => {
      const chip = e.target.closest('[data-set]');
      if (chip) {
        for (const [name, v] of Object.entries(JSON.parse(chip.dataset.set))) form.elements[name].value = v;
        changed();
        return;
      }
      const swap = e.target.closest('[data-swap]');
      if (swap) {
        const [a, b] = swap.dataset.swap.split(',');
        [form.elements[a].value, form.elements[b].value] = [form.elements[b].value, form.elements[a].value];
        changed();
        return;
      }
      if (e.target.closest('[data-reset]')) {
        form.reset();
        changed();
      }
    });
    sync(form);
  });
}

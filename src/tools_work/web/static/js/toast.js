// Small, self-dismissing confirmation messages at the bottom of the screen.
const ICONS = { ok: 'check', error: 'alert' };

export function toast(message, type = 'ok', ms = 3000) {
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  el.innerHTML = `<svg class="icon" aria-hidden="true"><use href="#i-${ICONS[type] || 'check'}"/></svg><span></span>`;
  el.querySelector('span').textContent = message;
  document.getElementById('toasts').append(el);
  setTimeout(() => {
    el.classList.add('leaving');
    setTimeout(() => el.remove(), 250);
  }, ms);
}

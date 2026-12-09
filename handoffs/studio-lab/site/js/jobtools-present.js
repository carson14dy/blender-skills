// Job tools: customer presentation mode (plan tool 9). Hides prices, crew notes, code and safety cards and internal labels,
// gives the 3D view the whole window, keeps a before/after switch, and shows "Estimate only" plus the data credits.
// The mode lives in the URL hash (#present=1, #present=1&view=before) so a link reopens it. Esc or the button exits.
// Everything hidden is hidden by CSS (body.presenting in css/jobtools.css); nothing is removed from the page.
import { parsePresentHash, presentHash } from './jobtools-math.js';
import { el } from './jobtools-ui.js';

export function createPresentation({ $, credits, toast }) {
  let on = false, bar = null, returnFocus = null;
  const studio = () => window.roofStudio;
  const isBefore = () => (studio()?.state?.t ?? 1) <= 1e-3;

  function setHash(before) {
    const h = presentHash(location.hash, { on, before });
    history.replaceState(null, '', location.pathname + location.search + h);
  }
  function paintSwitch() {
    if (!bar) return;
    const b = isBefore();
    bar.querySelector('#presBefore').setAttribute('aria-pressed', String(b));
    bar.querySelector('#presAfter').setAttribute('aria-pressed', String(!b));
  }
  function show(before) {
    studio()?.seek?.(before ? 0 : 1); // 0: the existing roof, 1: the finished roof
    studio()?.settle?.();
    paintSwitch(); if (on) setHash(before);
  }

  function build() {
    bar = el('section', { class: 'pres-bar', id: 'presBar', 'aria-label': 'Customer presentation' },
      el('div', { class: 'pres-top' },
        el('div', { class: 'pres-seg', role: 'group', 'aria-label': 'Roof shown' },
          el('button', { type: 'button', class: 'btn', id: 'presBefore', 'aria-pressed': 'false', onclick: () => show(true) }, 'Before'),
          el('button', { type: 'button', class: 'btn', id: 'presAfter', 'aria-pressed': 'true', onclick: () => show(false) }, 'After')),
        el('button', { type: 'button', class: 'btn', id: 'presExit', onclick: () => exit() }, 'Exit (Esc)')),
      el('p', { class: 'pres-est', id: 'presEst' }, 'Estimate only.'),
      el('p', { class: 'pres-cred', id: 'presCred' }));
    $('stage').append(bar);
  }
  function fill() {
    const lines = credits();
    $('presCred').textContent = lines.length ? lines.join(' ') : 'Sample house: an illustrative model, not a real roof.';
    $('presEst').textContent = 'Estimate only. Measurements are planning figures, confirmed on site before work or ordering.';
  }

  function enter({ before = false, fromHash = false } = {}) {
    if (on) return;
    returnFocus = document.activeElement;
    on = true;
    if (!bar) build();
    fill();
    document.body.classList.add('presenting');
    bar.hidden = false;
    document.querySelectorAll('[aria-pressed]').forEach(() => {});
    if (before) show(true); else { paintSwitch(); }
    if (!fromHash) setHash(before);
    window.dispatchEvent(new Event('resize')); // the 3D view takes the freed space
    $('presExit')?.focus({ preventScroll: true });
    syncToggles();
  }
  function exit({ fromHash = false } = {}) {
    if (!on) return;
    on = false;
    document.body.classList.remove('presenting');
    if (bar) bar.hidden = true;
    if (!fromHash) setHash(false);
    window.dispatchEvent(new Event('resize'));
    syncToggles();
    try { returnFocus?.focus?.({ preventScroll: true }); } catch (_) { /* element gone */ }
  }
  const toggle = () => (on ? exit() : enter());
  const buttons = [];
  function syncToggles() { for (const b of buttons) b.setAttribute('aria-pressed', String(on)); }
  /** A button that turns the mode on (the Job tools card and the toolbar each have one). */
  function toggleButton(attrs, ...kids) {
    const b = el('button', { type: 'button', 'aria-pressed': 'false', ...attrs, onclick: () => toggle() }, ...kids);
    buttons.push(b); return b;
  }

  window.addEventListener('keydown', (e) => { if (on && e.key === 'Escape') { e.preventDefault(); exit(); } });
  window.addEventListener('hashchange', () => {
    const h = parsePresentHash(location.hash);
    if (h.on && !on) enter({ before: h.before, fromHash: true });
    else if (!h.on && on) exit({ fromHash: true });
    else if (h.on && on) show(h.before);
  });
  // open from a link: wait for the studio to finish loading, then enter
  const h0 = parsePresentHash(location.hash);
  if (h0.on) {
    const wait = () => (window.roofStudio?.ready ? window.roofStudio.ready : new Promise((r) => setTimeout(r, 60)).then(wait));
    wait().then(() => enter({ before: h0.before, fromHash: true }));
  }
  return { enter, exit, toggle, toggleButton, isOn: () => on, isBefore };
}

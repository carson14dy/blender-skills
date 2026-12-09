// Job tools: small DOM helpers shared by the cards (no three.js).
import { LABEL_HELP, isNum } from './jobtools-math.js';

export function el(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === 'class') e.className = v;
    else if (k === 'text') e.textContent = v;
    else if (k.startsWith('on') && typeof v === 'function') e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v === true ? '' : String(v));
  }
  for (const c of kids.flat()) if (c != null && c !== false) e.append(c.nodeType ? c : document.createTextNode(String(c)));
  return e;
}

/** The label chip: the word is always shown, colour only helps. */
export const chip = (label, help) => el('span', { class: `jt-chip jt-${String(label).toLowerCase()}`, title: help || LABEL_HELP[label] || '' }, label);

export function fmt(x, d = 0) {
  if (!isNum(x)) return 'unknown';
  return x.toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
}
/** "29.1 ± 2.6": value then the +- in the same unit. No range: the value alone. */
export function fmtPm(x, pm, d = 0) {
  if (!isNum(x)) return 'unknown';
  return isNum(pm) && pm > 0 ? `${fmt(x, d)} ± ${fmt(pm, d)}` : fmt(x, d);
}
export const fmtRange = (lo, hi, d = 1, unit = '') => (isNum(lo) && isNum(hi) ? `${fmt(lo, d)} to ${fmt(hi, d)}${unit}` : '');
export const pitchText = (p) => (isNum(p) ? `${(Math.round(p * 10) / 10).toString()}/12` : 'unknown');

/** A labelled output row: name, value, chip, optional note under it. */
export function row(name, value, label, note) {
  return el('div', { class: 'jt-row' },
    el('span', { class: 'jt-k' }, name),
    el('span', { class: 'jt-v' }, value),
    label ? chip(label) : null,
    note ? el('span', { class: 'jt-note' }, note) : null);
}

export function link(text, url) {
  return url ? el('a', { href: url, target: '_blank', rel: 'noopener noreferrer' }, text) : document.createTextNode(text);
}

export function card(id, title, sub) {
  const root = el('section', { class: 'jt-card', id, 'aria-labelledby': `${id}-h` });
  root.append(el('h3', { id: `${id}-h` }, title));
  if (sub) root.append(el('p', { class: 'hint' }, sub));
  return root;
}

/** Number input that reports on `change` (and Enter), so focus is never taken while typing. */
export function numInput({ id, label, value, min, max, step = 'any', width = 88, onChange, aria }) {
  const inp = el('input', { id, type: 'number', min, max, step, inputmode: 'decimal', 'aria-label': aria || label, style: `width:${width}px` });
  if (value != null) inp.value = value;
  inp.addEventListener('change', () => onChange(inp.value === '' ? null : Number(inp.value), inp));
  return inp;
}

/** A credit ({ name, url, use }) as a line: the name as a link, then what it was used for. */
export function creditLine(c) {
  return el('p', { class: 'hint' }, c.url ? link(c.name, c.url) : c.name, c.use ? ` (${c.use})` : '');
}

/** A non-blocking note when more layers are entered than the code sheet's max_layers fact allows; '' when fine or unknown. */
export function layersNoteText(ctx, layers) {
  const max = ctx.maxLayers?.();
  if (!isNum(max) || !(layers > max)) return '';
  return `${layers} layers is more than the ${max} the code sheet lists (to confirm): the roof would have to come down to the deck.`;
}

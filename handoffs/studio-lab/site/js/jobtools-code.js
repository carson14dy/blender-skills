// Job tools, cards 3 and 4: the code sheet (plan tool 6) and storm history per county (plan tool 10).
import { matchAreas, factStatus, factValue, stormCounty, stormSeries, stormEvents, windExtremes, isNum } from './jobtools-math.js';
import { el, chip, card, row, link, fmt, numInput } from './jobtools-ui.js';

let pickedArea = null; // the area chosen in the picker (null: this job's place)

const STATUS_HELP = { confirmed: 'confirmed: read from an official source', 'to confirm': 'to confirm: check with the building office before relying on it', 'you enter': 'you enter: type the value in for this site' };
const statusChip = (st) => el('span', { class: `jt-chip jt-${st.replace(/\s+/g, '-')}`, title: STATUS_HELP[st] }, st);
const placeText = (H) => [H.city, H.county ? `${H.county} County${H.countyFips ? ' ' + H.countyFips : ''}` : null, H.state].filter(Boolean).join(', ');
const mph = (kt) => Math.round(kt * 1.15078);
const where = (e) => [e?.place ? String(e.place).replace(/\s*\(zone\)\s*$/i, '') : null, e?.d].filter(Boolean).join(', ');
/** The strongest wind at a named place, and (when higher) the mountain-zone one, in words. */
function windLines(w) {
  const x = windExtremes(w), f = (e) => `${e.kt} kt (${mph(e.kt)} mph)`;
  if (x.only) return [`strongest ${f(x.only)}`];
  const out = [];
  if (x.place) out.push(`largest wind at a named place ${f(x.place)}${where(x.place) ? ` (${where(x.place)})` : ''}`);
  else out.push('largest wind at a named place: none with a speed in the file');
  if (x.zone) out.push(`${f(x.zone)} was a ${/mountain|zone/i.test(x.zone.place ?? '') || x.zone.zone !== false ? 'mountain-zone' : 'higher'} event${where(x.zone) ? ` (${where(x.zone)})` : ''}`);
  return out;
}
const zoneNote = (k) => (k?.fromZones > 0 ? `${fmt(k.fromZones)} of ${fmt(k.count)} placed through a forecast zone, so this runs high` : null);
const fetched = (t) => (t ? `fetched ${t}` : 'fetch date not recorded');

export function codeCard(ctx) {
  const { state } = ctx;                      // state.areas = { [areaId]: { [factKey]: number } }, saved in the project
  const root = card('jtCode', 'Code sheet', 'Facts for the job’s area, from the city, county and state. The chips say how sure each one is.');
  root.classList.add('jt-internal');
  const place = el('p', { class: 'jt-place', id: 'jtPlace' });
  const pick = el('select', { id: 'jtAreaPick', 'aria-label': 'Area shown in the code sheet', onchange: () => { pickedArea = pick.value || null; update(); } });
  const body = el('div', { class: 'jt-areas', id: 'jtAreas' });
  const src = el('p', { class: 'hint jt-src' });
  root.append(el('div', { class: 'row' }, el('label', { for: 'jtAreaPick' }, 'Area'), pick), place, body, src);

  function update() {
    const H = ctx.house(), sheet = ctx.data.code;
    body.replaceChildren();
    if (!sheet) { place.textContent = ''; body.append(el('p', { class: 'hint' }, 'No code sheet file (catalog/jobtools/code-sheet.json) was found: nothing to show. Nothing here is assumed.')); src.replaceChildren(); return; }
    const where = placeText(H);
    pick.replaceChildren(el('option', { value: '' }, `This job's place${where ? ` (${where})` : ' (none on file)'}`), ...sheet.areas.map((a) => el('option', { value: a.id }, a.name || a.id)));
    if (pickedArea && !sheet.areas.some((a) => a.id === pickedArea)) pickedArea = null;
    pick.value = pickedArea || '';
    place.replaceChildren(pickedArea ? el('b', {}, `Facts for ${sheet.areas.find((a) => a.id === pickedArea)?.name}`) : el('b', {}, where ? `Facts for ${where}` : 'This house has no place on file'), !pickedArea && !where ? el('span', { class: 'hint' }, ' (a sample house: pick an area above, or open a measured job)') : '');
    const areas = pickedArea ? sheet.areas.filter((a) => a.id === pickedArea) : matchAreas(sheet.areas, H);
    if (!areas.length) body.append(el('p', { class: 'hint' }, where ? 'The file has no facts for this area yet: unknown, not none. Ask the building office.' : 'No area to match.'));
    for (const a of areas) {
      const entries = { ...(state.areas[a.id] || {}) };
      const list = el('div', { class: 'jt-facts' });
      for (const f of a.facts || []) {
        const st = factStatus(f);
        const labelSlot = el('span', { class: 'jt-labelslot' }), hintSlot = el('span', { class: 'hint' });
        // typing in a fact never rebuilds the list (that would drop the focus when tabbing to the next field): only this fact's chip and hint change
        const paint = () => { const fv = factValue(f, entries); labelSlot.replaceChildren(fv.valueLabel ? chip(fv.valueLabel, sheet.labels?.[fv.valueLabel]) : ''); hintSlot.textContent = st === 'you enter' && !fv.entered ? ' unknown: not entered' : ''; return fv; };
        const fv = paint();
        const valueEl = st === 'you enter'
          ? el('span', { class: 'jt-enter' }, numInput({ id: `jtFact-${a.id}-${f.key}`, label: `${f.label}, ${a.name}${f.unit ? ' (' + f.unit + ')' : ''}`, value: entries[f.key] ?? '', min: 0, step: 'any', width: 84,
              onChange: (v) => { if (v == null || !(v >= 0)) delete entries[f.key]; else entries[f.key] = v; if (!Object.keys(entries).length) delete state.areas[a.id]; else state.areas[a.id] = entries; ctx.save(); paint(); } }), f.unit ? el('span', { class: 'hint' }, ` ${f.unit}`) : null, hintSlot)
          : el('span', { class: 'jt-fv' }, fv.text ?? 'unknown');
        list.append(el('div', { class: 'jt-fact', 'data-key': f.key },
          el('div', { class: 'jt-fact-h' }, el('b', {}, f.label), statusChip(st), labelSlot),
          valueEl,
          f.note ? el('p', { class: 'hint' }, f.note) : null,
          el('p', { class: 'hint jt-fsrc' }, 'Source: ', f.source?.name ? link(f.source.name, f.source.url) : 'not given', ` \u00b7 ${fetched(f.fetched_at)}`)));
      }
      if (!(a.facts || []).length) list.append(el('p', { class: 'hint' }, 'No facts listed.'));
      body.append(el('h4', {}, a.name), list);
    }
    src.replaceChildren(sheet.fixture ? 'This list comes from a small stand-in file (catalog/jobtools/code-sheet.json). ' : '', 'A fact marked to confirm is a lead, not a ruling: ask the building office on the first permit. Warnings here never block anything.');
  }
  return { el: root, update, rebuild: update };
}

const SVGNS = 'http://www.w3.org/2000/svg';
const sv = (tag, attrs = {}, ...kids) => { const e = document.createElementNS(SVGNS, tag); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); for (const c of kids) if (c) e.append(c); return e; };

/** The per-year bar strip: stacked hail, wind and winter report counts, inline SVG. */
export function stormStrip(series) {
  const W = 320, H = 84, padL = 4, padB = 16, padT = 6, n = series.length;
  const max = Math.max(1, ...series.map((s) => s.hail + s.wind + s.winter));
  const bw = (W - padL * 2) / n, plotH = H - padB - padT;
  const svg = sv('svg', { viewBox: `0 0 ${W} ${H}`, class: 'jt-strip', role: 'img', 'aria-label': `Storm reports per year, ${series[0]?.year} to ${series[n - 1]?.year}: ${series.map((s) => `${s.year} ${s.missing ? 'no entry' : s.hail + s.wind + s.winter}`).join(', ')}` });
  series.forEach((s, i) => {
    const x = padL + i * bw + bw * 0.14, w = bw * 0.72;
    const g = sv('g', {}, sv('title', {}));
    g.firstChild.textContent = s.missing ? `${s.year}: no entry in the file` : `${s.year}: ${s.hail} hail, ${s.wind} wind, ${s.winter} winter`;
    let y = H - padB;
    for (const [k, cls] of [['hail', 'hail'], ['wind', 'wind'], ['winter', 'winter']]) {
      const h = (s[k] / max) * plotH;
      if (h > 0) { y -= h; g.append(sv('rect', { x: x.toFixed(1), y: y.toFixed(1), width: w.toFixed(1), height: h.toFixed(1), class: `jt-bar-${cls}` })); }
    }
    if (s.missing) g.append(sv('line', { x1: x.toFixed(1), x2: (x + w).toFixed(1), y1: H - padB - 1, y2: H - padB - 1, class: 'jt-bar-missing' }));
    if (i === 0 || i === n - 1 || n <= 16) { const t = sv('text', { x: (x + w / 2).toFixed(1), y: H - 3, 'text-anchor': 'middle', class: 'jt-strip-t' }); t.textContent = String(s.year).slice(2) === '' ? s.year : `'${String(s.year).slice(2)}`; g.append(t); }
    svg.append(g);
  });
  svg.append(sv('line', { x1: padL, x2: W - padL, y1: H - padB, y2: H - padB, class: 'jt-strip-axis' }));
  return svg;
}

export function stormCard(ctx) {
  const root = card('jtStorm', 'Storm history', 'Hail, wind and winter-storm reports for the county, from the NOAA storm-events record. County counts, not this roof.');
  root.classList.add('jt-internal');
  const pick = el('select', { id: 'jtStormCounty', 'aria-label': 'County for the storm history', onchange: () => { chosen = pick.value || null; update(); } });
  let chosen = null;
  const out = el('div', { class: 'jt-out', id: 'jtStormOut' });
  const stripBox = el('div', { class: 'jt-stripbox' });
  const events = el('div', { class: 'jt-events' });
  const notes = el('details', { class: 'jt-cites', id: 'jtStormNotes' });
  const src = el('p', { class: 'hint jt-src' });
  root.append(el('div', { class: 'row' }, el('label', { for: 'jtStormCounty' }, 'County'), pick), out, stripBox, events, notes, src);

  function update() {
    const H = ctx.house(), storm = ctx.data.storm;
    out.replaceChildren(); stripBox.replaceChildren(); events.replaceChildren(); pick.replaceChildren();
    if (!storm) { pick.disabled = true; out.append(el('p', { class: 'hint' }, 'No storm file (catalog/jobtools/storm-history.json) was found: unknown, not zero.')); src.replaceChildren(); return; }
    pick.disabled = false;
    const cs = storm.counties || [];
    const own = stormCounty(storm, H);
    pick.append(el('option', { value: '' }, own ? `${own.name} County, ${own.state} (this job)` : 'Choose a county'));
    for (const c of cs) if (c !== own) pick.append(el('option', { value: c.fips }, `${c.name} County, ${c.state}`));
    pick.value = chosen && cs.some((c) => String(c.fips) === String(chosen)) ? chosen : '';
    const county = pick.value ? cs.find((c) => String(c.fips) === pick.value) : own;
    const lab = storm.valueLabel || 'Measured';
    const yrs = Array.isArray(storm.years) ? `${storm.years[0]} to ${storm.years[1]}` : 'the years in the file';
    if (storm.fixture) out.append(el('p', { class: 'jt-warn' }, 'Placeholder numbers: this file is a stand-in, not NOAA records.'));
    if (!county) out.append(el('p', { class: 'hint' }, H.countyFips || H.county ? `The file has no record for this house’s county (${placeText(H)}): unknown, not zero. Pick another county above.` : 'This house has no county on file: choose one above.'));
    else {
      const kt = county.wind?.maxKt;
      out.append(
        row('Hail reports', `${fmt(county.hail?.count)} in ${yrs}`, lab, zoneNote(county.hail)),
        row('Largest hail', isNum(county.hail?.maxSizeIn) ? `${county.hail.maxSizeIn} in` : 'unknown', lab),
        row('Wind reports', `${fmt(county.wind?.count)}`, lab, [...windLines(county.wind), zoneNote(county.wind)].filter(Boolean).join('. ') || null),
        row('Winter-storm reports', `${fmt(county.winter?.count)}`, lab, zoneNote(county.winter)));
      const series = stormSeries(county, storm.years);
      if (series.length) {
        stripBox.append(stormStrip(series), el('p', { class: 'jt-legend hint' }, el('span', { class: 'jt-sw jt-bar-hail' }), 'hail ', el('span', { class: 'jt-sw jt-bar-wind' }), 'wind ', el('span', { class: 'jt-sw jt-bar-winter' }), 'winter. A flat dash means the file has no entry for that year.'));
      }
      const ev = stormEvents(county);
      if (ev.length) events.append(el('h4', {}, 'Recent events'), ...ev.map((e) => el('p', { class: 'jt-ev' }, el('span', { class: 'mono' }, e.date), ' ', el('span', { class: `jt-evtype jt-ev-${e.type}` }, e.type), ' ', e.text)));
    }
    src.replaceChildren(el('span', {}, 'Source: ', storm.source?.name ? link(storm.source.name, storm.source.url) : 'not given', ` · ${fetched(storm.source?.fetched_at)}`,
      storm.zoneSource?.name ? ['; zones: ', link(storm.zoneSource.name, storm.zoneSource.url)] : '', '. A report is a spotter or station entry for the county; it does not mean this roof was hit.'));
  }
  return { el: root, update, rebuild: update };
}

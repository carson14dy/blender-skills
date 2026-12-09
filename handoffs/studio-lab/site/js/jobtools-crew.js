// Job tools, card 1: fall protection and crew-days (plan tool 8).
import { fallProtection, effectiveCrewBands, crewDays, bandTitle, siteNotesFor, isNum } from './jobtools-math.js';
import { el, chip, card, row, link, fmt, fmtPm, pitchText, numInput, layersNoteText } from './jobtools-ui.js';

export function crewCard(ctx) {
  const { state, data } = ctx;               // state.crew = { size, layers, rates: { [band]: { tear, install } } } (saved in the project)
  const root = card('jtCrew', 'Crew and safety', 'Fall protection by roof face, and how many crew-days the job takes.');
  root.classList.add('jt-internal');
  const faces = el('div', { class: 'jt-faces' });
  const cites = el('details', { class: 'jt-cites' });
  const sizeIn = numInput({ id: 'jtCrewSize', label: 'Crew size', value: state.crew.size, min: 1, max: 12, step: 1, width: 64, onChange: (v) => { state.crew.size = v >= 1 ? Math.round(v) : 4; ctx.save(); update(); } });
  const layersIn = numInput({ id: 'jtLayers', label: 'Layers to tear off', value: state.crew.layers, min: 1, max: 4, step: 1, width: 64, onChange: (v) => { state.crew.layers = v >= 1 ? Math.round(v) : 1; ctx.save(); update(); } });
  const out = el('div', { class: 'jt-out' });
  const layersNote = el('p', { class: 'jt-warn', id: 'jtCrewLayersNote' });
  const ratesBody = el('tbody');
  const rates = el('details', { class: 'jt-rates' }, el('summary', {}, 'Your rates (squares per crew-day)'),
    el('p', { class: 'hint' }, 'The defaults are Illustrative. Type your own crews’ numbers: they are saved in the project file and relabelled Measured.'),
    el('table', { class: 'jt-table' }, el('thead', {}, el('tr', {}, ...['Pitch band', 'Tear-off', 'Install', 'Label'].map((h) => el('th', {}, h)))), ratesBody),
    el('button', { class: 'btn', type: 'button', id: 'jtRatesReset', onclick: () => { state.crew.rates = {}; ctx.save(); buildRates(); update(); } }, 'Use the defaults again'));
  const src = el('p', { class: 'hint jt-src' });
  // site notes: a free-text list, each with a source tag; saved in the project (state.notes = { houseId, items }), else the house record's
  const notesBox = el('div', { class: 'jt-notes', id: 'jtNotes' });
  let notesSig = null;
  const items = () => siteNotesFor(ctx.house(), state.notes);
  const commit = (list) => { state.notes = { houseId: ctx.house().id ?? null, items: list }; notesSig = JSON.stringify(state.notes); ctx.save(); };
  function drawNotes(force) {
    const H = ctx.house(), list = items(), sig = JSON.stringify({ h: H.id ?? null, list });
    if (!force && sig === notesSig) return;
    notesSig = sig;
    notesBox.replaceChildren();
    list.forEach((n, i) => {
      const inp = el('textarea', { rows: 3, class: 'grow', 'aria-label': `Site note ${i + 1}`, onchange: (e) => { const cur = items().map((x) => ({ ...x })); const t = e.target.value.trim(); if (t) cur[i].text = t; else cur.splice(i, 1); commit(cur); drawNotes(true); } }, n.text);
      notesBox.append(el('div', { class: 'jt-note-row' }, inp, el('span', { class: 'jt-tag', title: 'Where this note came from' }, n.source || 'owner'),
        el('button', { type: 'button', class: 'btn', 'aria-label': `Remove site note ${i + 1}`, onclick: () => { const cur = items().map((x) => ({ ...x })); cur.splice(i, 1); commit(cur); drawNotes(true); } }, 'Remove')));
    });
    if (!list.length) notesBox.append(el('p', { class: 'hint' }, 'No site notes yet for this job.'));
    const add = el('input', { type: 'text', class: 'grow', id: 'jtNoteNew', placeholder: 'Add a site note (ladder height, deck, A/C, steps, pets)', 'aria-label': 'New site note' });
    const addNote = () => { const t = add.value.trim(); if (!t) return; commit([...items().map((x) => ({ ...x })), { text: t, source: 'owner' }]); drawNotes(true); };
    add.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); addNote(); } });
    notesBox.append(el('div', { class: 'jt-note-row' }, add, el('button', { type: 'button', class: 'btn', id: 'jtNoteAdd', onclick: addNote }, 'Add')));
  }
  root.append(
    el('h4', {}, 'Site notes'), notesBox,
    el('h4', {}, 'Fall protection'), faces, cites,
    el('h4', {}, 'Crew-days'),
    el('div', { class: 'row' }, el('label', { for: 'jtCrewSize' }, 'Crew size'), sizeIn, el('label', { for: 'jtLayers', style: 'min-width:0;margin-left:8px' }, 'Layers off'), layersIn),
    layersNote, out, rates, src);

  function buildRates() {
    const safety = ctx.safety();
    ratesBody.replaceChildren();
    const eff = effectiveCrewBands(safety.crew, state.crew.rates);
    eff.forEach((b, i) => {
      const mk = (key, own) => {
        const inp = numInput({ id: `jtRate${key}${i}`, label: `${key === 'tear' ? 'Tear-off' : 'Install'} squares per crew-day, ${bandTitle(safety.crew.bands, i)}`, value: own ? b[key] : '', min: 1, step: 0.5, width: 64,
          onChange: (v) => { const r = (state.crew.rates[i] ||= {}); if (v > 0) r[key] = v; else delete r[key]; if (!Object.keys(r).length) delete state.crew.rates[i]; ctx.save(); update(); } });
        inp.placeholder = String(key === 'tear' ? safety.crew.bands[i].tearOffSqPerDay ?? '' : safety.crew.bands[i].installSqPerDay ?? '');
        return inp;
      };
      ratesBody.append(el('tr', { 'data-band': i }, el('td', {}, bandTitle(safety.crew.bands, i)), el('td', {}, mk('tear', b.tearOwn)), el('td', {}, mk('install', b.installOwn)), el('td', { class: 'jt-ratelabel' }, chip(b.valueLabel))));
    });
  }

  function update() {
    const H = ctx.house(), safety = ctx.safety();
    drawNotes(false);
    const fp = safety.fallProtection;
    faces.replaceChildren();
    if (!H.faces.length) faces.append(el('p', { class: 'hint' }, 'No roof faces yet.'));
    const fpRows = fallProtection(H, safety);
    for (const f of fpRows) {
      const steep = f.cls === 'steep' || f.straddles;
      faces.append(el('div', { class: `jt-face ${steep ? 'is-steep' : 'is-low'}` },
        el('div', { class: 'jt-face-h' },
          el('b', {}, `${f.label}${f.dir ? ' · ' + f.dir : ''}`),
          el('span', { class: 'mono' }, `${pitchText(f.pitch12)}${H.pitchPm ? ' ± ' + fmt(H.pitchPm, H.pitchPm < 1 ? 2 : 0) : ''}`),
          el('span', { class: `jt-cls ${steep || f.straddles ? 'steep' : 'low'}` }, !f.cls ? 'Class unknown' : f.straddles ? `Steep or low slope: treat as steep` : (steep ? `Steep (over ${fp.steepOver}/12)` : `Low slope (${fp.steepOver}/12 or less)`)),
          chip(f.valueLabel)),
        f.straddles ? el('p', { class: 'jt-warn' }, `The ± on this pitch crosses ${fp.steepOver}/12: plan for the steep setup until the pitch is gauged.`) : null,
        !f.straddles && f.bandCrossed ? el('p', { class: 'jt-warn' }, 'The ± on this pitch reaches the next setup band: the setup for the higher pitch is shown.') : null,
        el('p', { class: 'jt-setup' }, f.bandLabel ? el('b', {}, `${f.bandLabel}: `) : null, f.setup ?? 'No setup text for this pitch in the data file.'),
        f.note ? el('p', { class: 'hint' }, f.note) : null,
        f.areaFt2 != null ? el('p', { class: 'hint' }, `${fmtPm(f.areaFt2 / 100, H.areaPct != null ? f.areaFt2 / 100 * H.areaPct / 100 : null, 1)} sq`) : null));
    }
    faces.append(el('p', { class: 'hint' }, `Protection is required at ${fp.triggerFt} ft or more above the level below. This job’s eave height: not entered.${fp.note ? ' ' + fp.note : ''}`));
    const seal = safety.sealing;
    if (isNum(seal?.minF) && seal.source) faces.append(el('p', { class: 'hint' }, `Cold weather: at or below ${seal.minF} °F (air and surface) ${seal.source} asks for extra care and hand-sealing the perimeter shingles. `, seal.url ? el('a', { href: seal.url, target: '_blank', rel: 'noopener noreferrer' }, 'Bulletin') : '', ' ', chip(seal.valueLabel || 'Draft')));
    cites.replaceChildren(el('summary', {}, `Rules cited (${fp.citations.length})`),
      ...fp.citations.map((c) => el('p', { class: 'jt-cite' }, el('b', {}, link(c.id, c.url)), ' ', c.text, c.valueLabel ? [' ', chip(c.valueLabel)] : null, c.fetched_at ? ` (read ${c.fetched_at})` : '')));
    if (!fp.citations.length) cites.hidden = true; else cites.hidden = false;

    // crew-days
    layersNote.textContent = layersNoteText(ctx, state.crew.layers);
    const eff = effectiveCrewBands(safety.crew, state.crew.rates);
    const cd = crewDays({ house: H, bands: eff, extraLayers: Math.max(0, state.crew.layers - 1), extraLayerFactor: safety.crew.extraLayerFactor, extraLayerTearOffMultiplier: safety.crew.extraLayerTearOffMultiplier, extraLayerInstallMultiplier: safety.crew.extraLayerInstallMultiplier, crewSize: state.crew.size, referenceCrew: safety.crew.referenceCrew });
    out.replaceChildren();
    if (!cd) out.append(el('p', { class: 'hint' }, 'Crew-days need a roof area and pitch: not known for this house yet.'));
    else {
      const pmDays = (a, lo, hi) => (cd.hasPm ? `${fmt(a, 1)} (${fmt(lo, 1)} to ${fmt(hi, 1)})` : fmt(a, 1));
      const sq = H.squares;
      out.append(
        row('Roof', `${fmtPm(sq, H.areaPct != null ? sq * H.areaPct / 100 : null, 1)} sq`, H.valueLabel, H.rangeNote),
        row('Tear-off', `${fmt(cd.tearDays, 1)} crew-days`, cd.valueLabel, state.crew.layers > 1 ? `${state.crew.layers} layers: ${isNum(safety.crew.extraLayerTearOffMultiplier) ? `each extra layer makes tear-off take ${safety.crew.extraLayerTearOffMultiplier} times longer` : `each extra layer adds ${Math.round(safety.crew.extraLayerFactor * 100)}% to tear-off time`}` : null),
        row('Install', `${fmt(cd.installDays, 1)} crew-days`, cd.valueLabel),
        row('Total', el('b', {}, `${pmDays(cd.crewDays, cd.low, cd.high)} crew-days`), cd.valueLabel, `one crew-day is ${cd.referenceCrew} people for one working day: ${fmt(cd.personDays, 0)} person-days`),
        row(`With ${cd.crewSize} people`, `${pmDays(cd.calendarDays, cd.calendarLow, cd.calendarHigh)} working days`, cd.valueLabel, cd.hasPm ? 'range from the roof’s ± on area and pitch, both at their worst and best' : null));
    }
    for (const tr of ratesBody.querySelectorAll('tr')) { // keep chips in step with typed rates
      const i = Number(tr.dataset.band), b = eff[i];
      tr.querySelector('.jt-ratelabel').replaceChildren(chip(b.valueLabel));
    }
    const credit = safety.missing ? 'catalog/jobtools/safety.json was not found: built-in Illustrative defaults are shown.' : (safety.fixture ? 'Rates and setups come from a small stand-in file (catalog/jobtools/safety.json), not yet the researched data.' : null);
    src.replaceChildren('Source: OSHA 29 CFR 1926 Subpart M (eCFR) for the rules; crew rates are ', chip(safety.crew.valueLabel), ' until you enter your own', safety.crew.note ? ` (${safety.crew.note})` : '', '.', credit ? ` ${credit}` : '');
  }
  return { el: root, update, rebuild: () => { buildRates(); update(); } };
}

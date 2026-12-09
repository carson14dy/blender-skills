// Job tools, card 2: calculators (plan tool 14): pitch factor, attic ventilation, tear-off weight and dumpster.
import { pitchCalc, atticArea, ventilation, tearOffWeight, suggestDumpsters, weakest, isNum } from './jobtools-math.js';
import { el, card, row, link, fmt, fmtPm, fmtRange, pitchText, numInput, chip, layersNoteText } from './jobtools-ui.js';

const SHINGLES = [['threeTab', '3-tab shingles'], ['architectural', 'Architectural shingles'], ['shake', 'Wood shake']];

export function calcCard(ctx) {
  const { state } = ctx;                      // state.calc = { rise, atticFt2, balanced, intakeShare, shingle, layers }, saved in the project
  const root = card('jtCalc', 'Calculators', 'Each result shows its label and the ± carried from the roof. Leave an input blank to use the house.');
  root.classList.add('jt-internal');
  const c = () => state.calc;
  const set = (k, v) => { if (v == null || v === '') delete state.calc[k]; else state.calc[k] = v; ctx.save(); update(); };

  // pitch factor
  const riseIn = numInput({ id: 'jtRise', label: 'Rise in 12', value: c().rise ?? '', min: 0, max: 24, step: 0.25, width: 80, onChange: (v) => set('rise', v) });
  const pitchOut = el('div', { class: 'jt-out', id: 'jtPitchOut' });
  // ventilation
  const atticIn = numInput({ id: 'jtAttic', label: 'Attic floor area, square feet', value: c().atticFt2 ?? '', min: 1, step: 10, width: 96, onChange: (v) => set('atticFt2', v) });
  const balChk = el('input', { type: 'checkbox', id: 'jtBalanced', onchange: (e) => set('balanced', e.target.checked || null) });
  balChk.checked = !!c().balanced;
  const shareSel = el('select', { id: 'jtShare', 'aria-label': 'Intake share of the ventilation', onchange: (e) => set('intakeShare', Number(e.target.value) === 0.5 ? null : Number(e.target.value)) },
    ...[[0.4, '40% intake, 60% exhaust'], [0.5, '50% intake, 50% exhaust'], [0.6, '60% intake, 40% exhaust']].map(([v, t]) => el('option', { value: v }, t)));
  shareSel.value = String(c().intakeShare ?? 0.5);
  const ventOut = el('div', { class: 'jt-out', id: 'jtVentOut' });
  // tear-off
  const shingleSel = el('select', { id: 'jtShingle', 'aria-label': 'Shingle type being torn off', onchange: (e) => set('shingle', e.target.value === 'architectural' ? null : e.target.value) },
    ...SHINGLES.map(([v, t]) => el('option', { value: v }, t)));
  shingleSel.value = c().shingle ?? 'architectural';
  const layersIn = numInput({ id: 'jtTearLayers', label: 'Layers of roofing', value: c().layers ?? '', min: 1, max: 4, step: 1, width: 64, onChange: (v) => set('layers', v >= 1 ? Math.round(v) : null) });
  const tearOut = el('div', { class: 'jt-out', id: 'jtTearOut' });
  const layersNote = el('p', { class: 'jt-warn', id: 'jtTearLayersNote' });
  const src = el('p', { class: 'hint jt-src', id: 'jtCalcSrc' });

  root.append(
    el('h4', {}, 'Pitch factor'),
    el('div', { class: 'row' }, el('label', { for: 'jtRise' }, 'Rise in 12'), riseIn, el('span', { class: 'hint', id: 'jtRiseHint' })), pitchOut,
    el('h4', {}, 'Attic ventilation'),
    el('div', { class: 'row' }, el('label', { for: 'jtAttic' }, 'Attic floor (sq ft)'), atticIn),
    el('div', { class: 'row' }, balChk, el('label', { for: 'jtBalanced', style: 'min-width:0;color:var(--fg)' }, 'Balanced attic (1/300)'), shareSel), ventOut,
    el('h4', {}, 'Tear-off weight and dumpster'),
    el('div', { class: 'row' }, el('label', { for: 'jtShingle' }, 'Removing'), shingleSel, el('label', { for: 'jtTearLayers', style: 'min-width:0' }, 'Layers'), layersIn), layersNote, tearOut, src);

  function update() {
    const H = ctx.house(), safety = ctx.safety();
    for (const o of shareSel.options) o.disabled = !!c().balanced && Number(o.value) < 0.5; // 1/300 needs 40 to 50% of the area at the top
    // pitch factor: the typed rise, else the house's main pitch with its ±
    const typedRise = isNum(c().rise);
    const rise = typedRise ? c().rise : H.mainPitch12;
    riseIn.placeholder = isNum(H.mainPitch12) ? String(Math.round(H.mainPitch12 * 10) / 10) : 'rise';
    root.querySelector('#jtRiseHint').textContent = typedRise ? 'typed by you' : (isNum(H.mainPitch12) ? 'from the house (area-weighted main pitch)' : 'no pitch known: type one');
    const pc = pitchCalc(rise, typedRise ? null : H.pitchPm);
    pitchOut.replaceChildren();
    if (!pc) pitchOut.append(el('p', { class: 'hint' }, 'Pitch unknown: type a rise to see the factor.'));
    else {
      const lab = typedRise ? 'Draft' : H.valueLabel;
      pitchOut.append(
        row('Pitch', `${pitchText(pc.rise)}${pc.hasPm ? ` ± ${fmt(H.pitchPm, H.pitchPm < 1 ? 2 : 0)}` : ''}`, lab),
        row('Factor', pc.hasPm ? `${fmt(pc.factor, 3)} (${fmt(pc.factorLow, 3)} to ${fmt(pc.factorHigh, 3)})` : fmt(pc.factor, 3), lab, 'roof surface area = plan area × factor'),
        row('Angle', pc.hasPm ? `${fmt(pc.degrees, 1)}° (${fmt(pc.degLow, 1)}° to ${fmt(pc.degHigh, 1)}°)` : `${fmt(pc.degrees, 1)}°`, lab));
    }

    // ventilation
    const vent = safety.ventilation, att = atticArea(H, c().atticFt2);
    atticIn.placeholder = att && !isNum(c().atticFt2) ? String(Math.round(att.ft2)) : 'sq ft';
    const ridgeAvail = H.edges && (isNum(H.edges.ridgeFt) || isNum(H.edges.hipFt)) ? (H.edges.ridgeFt || 0) + (H.edges.hipFt || 0) : null;
    const v = att ? ventilation({ atticFt2: att.ft2, pct: att.pct, ratio: vent.ratio, balanced: !!c().balanced, balancedRatio: vent.balancedRatio, intakeShare: c().intakeShare ?? 0.5, ridge: vent.units.ridge, intake: vent.units.intake, ridgeAvailFt: ridgeAvail }) : null;
    ventOut.replaceChildren();
    if (!v) ventOut.append(el('p', { class: 'hint' }, 'Attic floor area unknown: the house has no footprint yet. Type one above.'));
    else {
      const lab = weakest(att.valueLabel, vent.units.ridge.valueLabel, vent.units.intake.valueLabel);
      const rng = (a, b, d = 0) => (v.hasPm ? ` (${fmt(a, d)} to ${fmt(b, d)})` : '');
      const ratioText = `1/${v.ratio}`;
      ventOut.append(
        row('Attic floor', `${fmtPm(att.ft2, att.pct != null ? att.ft2 * att.pct / 100 : null, 0)} sq ft`, att.valueLabel, att.note),
        row('Net free area', `${fmt(v.nfaIn2, 0)} sq in${rng(v.low.nfaIn2, v.high.nfaIn2)} at ${ratioText}`, lab, `${fmt(v.nfaFt2, 1)} sq ft`),
        row(`Exhaust (${Math.round((1 - v.share) * 100)}%)`, `${fmt(v.exhaustIn2, 0)} sq in`, lab),
        row(`Intake (${Math.round(v.share * 100)}%)`, `${fmt(v.intakeIn2, 0)} sq in`, lab),
        row('Ridge vent', `${v.ridgePieces}${rng(v.low.ridgePieces, v.high.ridgePieces)} × ${vent.units.ridge.label}`, weakest(att.valueLabel, vent.units.ridge.valueLabel), `${fmt(v.ridgeFt, 1)} ft of ridge vent at ${vent.units.ridge.nfaPerFt} sq in per ft`),
        row('Intake', `${v.intakePieces}${rng(v.low.intakePieces, v.high.intakePieces)} × ${vent.units.intake.label}`, weakest(att.valueLabel, vent.units.intake.valueLabel), `${fmt(v.intakeFt, 1)} ft of intake at ${vent.units.intake.nfaPerFt} sq in per ft`));
      if (v.shareClamped) ventOut.append(el('p', { class: 'jt-warn' }, 'A balanced attic (1/300) needs 40 to 50% of the area in upper vents: the split is held to 50/50 or 60% intake.'));
      if (c().balanced) ventOut.append(el('p', { class: 'hint' }, '1/300 also applies where a Class I or II vapor retarder is on the warm side of the ceiling (climate zones 6 to 8): to confirm with the building office.'));
      if (v.ridgeShort) ventOut.append(el('p', { class: 'jt-warn' }, `This roof has about ${fmt(ridgeAvail, 0)} ft of ridge and hip, less than the ${fmt(v.ridgeFt, 0)} ft needed for all the exhaust: add box vents or turbines for the rest.`));
      if (ridgeAvail == null) ventOut.append(el('p', { class: 'hint' }, 'Ridge length for this roof: unknown, so the ridge was not checked.'));
      if (vent.citation) ventOut.append(el('p', { class: 'hint' }, link(vent.citation.id, vent.citation.url), ': ', vent.citation.text, vent.citation.note ? ` Note: ${vent.citation.note}` : ''));
    }

    // tear-off weight and dumpster
    const layers = c().layers ?? 1, type = c().shingle ?? 'architectural';
    layersNote.textContent = layersNoteText(ctx, layers);
    layersIn.placeholder = '1';
    const tw = tearOffWeight({ squares: H.squares, pct: H.areaPct, layers, type, weights: safety.tearOff.weightsLbPerSq, ranges: safety.tearOff.ranges, wetFactor: safety.tearOff.wetFactor });
    tearOut.replaceChildren();
    if (!tw) tearOut.append(el('p', { class: 'hint' }, 'Roof area unknown: tear-off weight needs the squares.'));
    else {
      const lab = weakest(H.valueLabel, safety.tearOff.labels?.[type] ?? safety.tearOff.valueLabel, isNum(c().layers) ? 'Draft' : 'Measured');
      const hiD = suggestDumpsters(tw.high, safety.dumpsters), midD = suggestDumpsters(tw.tons, safety.dumpsters), loD = suggestDumpsters(tw.low, safety.dumpsters);
      const incl = (d) => (isNum(d.minTons) && isNum(d.maxTonsHi) && d.minTons !== d.maxTonsHi ? `about ${fmt(d.minTons, 0)} to ${fmt(d.maxTonsHi, 0)} tons included` : `up to ${fmt(d.maxTons, 0)} tons`);
      const dlabel = (d) => (d ? `${d.count} × ${d.yd} yd (${incl(d)} each)` : 'unknown');
      const dmain = tw.hasPm ? midD : hiD;
      tearOut.append(...[
        row('Squares', `${fmtPm(H.squares, H.areaPct != null ? H.squares * H.areaPct / 100 : null, 1)} sq`, H.valueLabel),
        row('Weight', `${fmt(tw.tons, 1)} tons${tw.hasPm ? ` (${fmtRange(tw.low, tw.high, 1)})` : ''}`, lab, `${tw.layers} layer${tw.layers > 1 ? 's' : ''} × ${fmt(tw.lbPerSq, 0)} lb per square (shingle and underlayment)${tw.weightRange ? `, sources range ${fmt(tw.lbPerSqRange[0], 0)} to ${fmt(tw.lbPerSqRange[1], 0)}` : ''}`),
        tw.wetTons != null ? row('If rained on', `${fmt(tw.wetTons, 1)} tons${tw.wetHigh != null ? ` (up to ${fmt(tw.wetHigh, 1)})` : ''}`, lab, safety.tearOff.wetFactor?.note ?? null) : null,
        row('Dumpster', el('b', {}, dlabel(dmain)), weakest(lab, dmain?.valueLabel ?? 'Illustrative'), tw.hasPm && dlabel(hiD) !== dlabel(midD) ? `at the high end of the \u00b1 (${fmt(tw.high, 1)} tons): ${dlabel(hiD)}. Plan a second can or a return trip.` : 'sized for the weight above')].filter(Boolean));
      const hiList = safety.dumpsters.map((d) => (isNum(d.maxTonsHi) ? { ...d, maxTons: d.maxTonsHi } : d)), dmainHi = suggestDumpsters(tw.tons, hiList);
      if (dmain && dmainHi && (dmainHi.yd !== dmain.yd || dmainHi.count !== dmain.count)) tearOut.append(el('p', { class: 'hint' }, `Planned on the lower included weight. If your hauler includes the higher figure: ${dlabel(dmainHi)}.`));
      if (dmain?.note) tearOut.append(el('p', { class: 'hint' }, dmain.note));
      if (safety.tearOff.note) tearOut.append(el('p', { class: 'hint' }, safety.tearOff.note));
      if (tw.layers > 1) tearOut.append(el('p', { class: 'hint' }, 'More than one layer: the deck under the oldest layer may need repair, and the extra weight can fill a dumpster sooner than the squares suggest.'));
    }
    const credit = safety.fixture ? ' Weights, vent units and dumpster sizes come from a small stand-in file, not yet the researched data.' : ' The ridge and intake vent units are built in (18 and 9 sq in of net free area per foot): check the label of the vent you buy.';
    src.replaceChildren(el('span', {}, 'Source: pitch factor is geometry. Weights per square and dumpster limits: ', chip(safety.tearOff.valueLabel), safety.tearOff.sources?.length ? [' ', ...safety.tearOff.sources.slice(0, 4).flatMap((x, i) => [i ? '; ' : '', link(x.name, x.url)]), '.'] : '', ' Typed inputs are Draft.', credit));
  }
  return { el: root, update, rebuild: () => { balChk.checked = !!c().balanced; shareSel.value = String(c().intakeShare ?? 0.5); shingleSel.value = c().shingle ?? 'architectural'; riseIn.value = c().rise ?? ''; atticIn.value = c().atticFt2 ?? ''; layersIn.value = c().layers ?? ''; update(); } };
}

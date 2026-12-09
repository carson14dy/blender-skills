// Job tools: the arithmetic, with no DOM and no three.js, so `node --test` can import it (scripts/test/jobtools.test.mjs).
// Every function takes plain numbers and plain JSON from catalog/jobtools/*.json and tolerates missing keys.
// Value labels (owner rule): Draft, Inferred, Measured, Illustrative. A number built from several inputs
// carries the weakest label among them. Unknown is null, never 0.

import * as Solar from './solar.js';
import { adaptSafety, riseMatches } from './jobtools-adapt.js';

export const LABELS = ['Measured', 'Inferred', 'Draft', 'Illustrative']; // strongest first
export const LABEL_HELP = {
  Measured: 'Measured: read from the roof or typed in from your own jobs',
  Inferred: 'Inferred: worked out from other data (a desk estimate, a formula)',
  Draft: 'Draft: a first value, check it before relying on it',
  Illustrative: 'Illustrative: an example figure until you enter your own',
};
export const isLabel = (x) => LABELS.includes(x);
/** The weakest of several labels (an unknown label counts as Illustrative). */
export function weakest(...labels) {
  let w = 0;
  for (const l of labels.flat()) { const i = LABELS.indexOf(l); w = Math.max(w, i < 0 ? LABELS.length - 1 : i); }
  return LABELS[w];
}

export const isNum = (x) => typeof x === 'number' && Number.isFinite(x);
const num = (x, d = null) => (isNum(x) ? x : (x != null && x !== '' && Number.isFinite(Number(x)) ? Number(x) : d));
export const FT2_M2 = 0.09290304;

// ---------------------------------------------------------------------------
// the house, as the cards see it

export const DESK_AREA_PCT = 9;      // a desk-estimate roof: about ±9% area
export const DESK_PITCH_PM = 1;      // and ±1/12 pitch
export const FIELD_AREA_PCT = 3;     // field-confirmed roof with no stated range: assumed
export const FIELD_PITCH_PM = 0.25;  // one gauge step

/**
 * One plain object from the studio's parts.
 * @param {object} p
 *   faces:   [{ label, dir, pitch12, areaFt2 }]  (roof faces as the sun feature sees them)
 *   edgesM:  { eaveM, rakeM, ridgeM, hipM, valleyM } (the studio's measureRoof output)
 *   areaM2:  sloped roof area from the studio
 *   entry:   houses/index.json record (id, label, lat, lon, countyFips, city, state, tier?)
 *   measure: S.measure (null for a house with no tier) = { tier, doc, result }
 *   detail:  houses/<id>/detail.json (verified and sigma) for a measured house
 *   sun:     { lat, lon, tz }
 */
export function buildHouse({ faces = [], edgesM = null, areaM2 = null, entry = null, measure = null, detail = null, sun = null } = {}) {
  const fl = faces.filter((f) => isNum(f.pitch12) && isNum(f.areaFt2) && f.areaFt2 > 0);
  const sumFaces = fl.reduce((a, f) => a + f.areaFt2, 0);
  const areaFt2 = isNum(areaM2) && areaM2 > 0 ? areaM2 / FT2_M2 : (sumFaces > 0 ? sumFaces : null);
  const scale = areaFt2 && sumFaces ? areaFt2 / sumFaces : 1;
  const out = faces.map((f) => ({ label: f.label ?? 'Face', dir: f.dir ?? '', pitch12: num(f.pitch12), areaFt2: isNum(f.areaFt2) ? f.areaFt2 * scale : null }));
  let kind = 'preset', tier = 'illustrative', valueLabel = 'Illustrative', tierText = 'Sample house (illustrative model, not a real roof)';
  let areaPct = null, pitchPm = null, rangeNote = 'not a real roof: no range';
  if (measure?.tier === 'field-confirmed') {
    kind = 'measured'; tier = 'field-confirmed'; valueLabel = 'Measured'; tierText = 'Field-confirmed';
    const r = measure.result;
    const own = num(r?.plusMinusPct ?? r?.areaRange?.plusMinusPct ?? r?.summary?.areaRange?.plusMinusPct ?? measure.doc?.fieldConfirm?.plusMinusPct);
    areaPct = own ?? FIELD_AREA_PCT; pitchPm = num(r?.pitchPlusMinus ?? r?.pitchPlusMinusIn12, FIELD_PITCH_PM);
    rangeNote = own != null ? 'field-confirmed range' : 'field-confirmed, range assumed (3% area, 1/4 in 12 pitch)';
  } else if (measure) {
    kind = 'measured'; tier = 'desk-estimate'; valueLabel = 'Inferred'; tierText = 'Desk estimate';
    areaPct = num(measure.doc?.summary?.areaRange?.plusMinusPct, DESK_AREA_PCT); pitchPm = DESK_PITCH_PM;
    rangeNote = `desk estimate: about \u00b1${Math.round(areaPct)}% area and \u00b1${DESK_PITCH_PM}/12 pitch`;
  } else if (entry && !entry.preset) {
    kind = 'measured'; tier = 'measured'; valueLabel = 'Measured'; tierText = 'Measured';
    const v = detail?.verified?.areaM2, s = detail?.sigma?.areaM2;
    areaPct = isNum(v) && isNum(s) && v > 0 ? (s / v) * 100 : 2;
    const ps = Object.values(detail?.pitch || {}).map((t) => Number(/±\s*([\d.]+)/.exec(String(t))?.[1])).filter(Number.isFinite);
    pitchPm = ps.length ? Math.max(...ps) : 0.25;
    rangeNote = isNum(v) && isNum(s) ? "this roof's own range from the model fit" : 'range assumed (2% area, 1/4 in 12 pitch)';
  }
  const ftOf = (m) => (isNum(m) ? m / 0.3048 : null);
  const weights = out.filter((f) => isNum(f.areaFt2) && isNum(f.pitch12));
  const wsum = weights.reduce((a, f) => a + f.areaFt2, 0);
  const mainPitch12 = wsum > 0 ? weights.reduce((a, f) => a + f.pitch12 * f.areaFt2, 0) / wsum : null;
  return {
    id: entry?.id ?? null, label: entry?.label ?? 'Sample house', kind, tier, tierText, valueLabel,
    areaFt2, squares: areaFt2 != null ? areaFt2 / 100 : null, areaPct, pitchPm, rangeNote,
    faces: out, mainPitch12, maxPitch12: out.length ? Math.max(...out.map((f) => f.pitch12 ?? 0)) : null,
    edges: edgesM ? { eaveFt: ftOf(edgesM.eaveM), rakeFt: ftOf(edgesM.rakeM), ridgeFt: ftOf(edgesM.ridgeM), hipFt: ftOf(edgesM.hipM), valleyFt: ftOf(edgesM.valleyM) } : null,
    plan: planAreaFt2(out), footprintFt2: num(measure?.doc?.building?.footprintAreaFt2), footprintPct: num(measure?.doc?.summary?.areaRange?.outlinePct, areaPct),
    lat: num(entry?.lat ?? sun?.lat), lon: num(entry?.lon ?? sun?.lon), tz: sun?.tz ?? null,
    city: entry?.city ?? null, state: entry?.state ?? null, county: entry?.county ?? null, countyFips: entry?.countyFips ?? null,
    siteNotes: Array.isArray(entry?.siteNotes) ? entry.siteNotes.filter((n) => n && typeof n.text === 'string') : [],
    credits: [],
  };
}

/** Roof plan area (what the roof covers seen from above): sloped area times cosine of the tilt, per face. */
export function planAreaFt2(faces) {
  let s = 0, n = 0;
  for (const f of faces) if (isNum(f.areaFt2) && isNum(f.pitch12)) { s += f.areaFt2 * Math.cos(Math.atan(f.pitch12 / 12)); n++; }
  return n ? s : null;
}

/** "29.1 ± 2.6" parts: value, absolute ±, low, high (all null when the value is unknown). */
export function withPm(value, pct) {
  if (!isNum(value)) return { value: null, pm: null, low: null, high: null };
  const pm = isNum(pct) ? Math.abs(value) * pct / 100 : null;
  return { value, pm, low: pm == null ? null : value - pm, high: pm == null ? null : value + pm };
}

// ---------------------------------------------------------------------------
// safety.json, filled in where keys are missing

export const SAFETY_DEFAULTS = {
  fallProtection: { triggerFt: 6, steepOver: 4, citations: [], bands: [{ maxPitch: null, class: null, setup: 'No setup text in the data file: follow the rule and your safety plan.', valueLabel: 'Draft' }] },
  crew: { referenceCrew: 4, bands: [{ maxPitch: null, tearOffSqPerDay: 15, installSqPerDay: 12 }], extraLayerFactor: 0.5, extraLayerTearOffMultiplier: null, extraLayerInstallMultiplier: null, valueLabel: 'Illustrative' },
  tearOff: { weightsLbPerSq: { threeTab: 240, architectural: 320, shake: 400, underlayment: 20 }, ranges: {}, labels: {}, notes: {}, sources: [], wetFactor: null, valueLabel: 'Illustrative' },
  dumpsters: [{ yd: 20, maxTons: 4, valueLabel: 'Illustrative' }],
  ventilation: { ratio: 150, balancedRatio: 300, citation: null, units: {
    ridge: { label: 'Ridge vent, 4 ft piece', nfaPerFt: 18, lengthFt: 4, valueLabel: 'Illustrative' },
    intake: { label: 'Continuous soffit vent, 8 ft strip', nfaPerFt: 9, lengthFt: 8, valueLabel: 'Illustrative' } } },
  sealing: { minF: 40, source: null, text: null, url: null, valueLabel: 'Draft' },
  credits: [],
};

const isObj = (x) => x != null && typeof x === 'object' && !Array.isArray(x);
function mergeDefaults(def, raw) {
  if (Array.isArray(def)) return Array.isArray(raw) && raw.length ? raw : def;
  if (!isObj(def)) return raw === undefined || raw === null ? def : raw;
  const out = {};
  for (const k of new Set([...Object.keys(def), ...Object.keys(isObj(raw) ? raw : {})])) out[k] = k in def ? mergeDefaults(def[k], isObj(raw) ? raw[k] : undefined) : raw[k];
  return out;
}
/** safety.json (the data lane's shape or the stand-in shape) with every missing key filled from SAFETY_DEFAULTS. `missing` is true when nothing was loaded. */
export function normalizeSafety(raw) {
  const adapted = adaptSafety(raw);
  const out = mergeDefaults(SAFETY_DEFAULTS, adapted || {});
  out.missing = !adapted;
  out.crew.bands = sortBands(out.crew.bands);
  if (!out.fallProtection.bands.some((b) => b.rise)) out.fallProtection.bands = sortBands(out.fallProtection.bands); // bands with rise tests keep the file's order
  return out;
}
export function sortBands(bands) {
  return [...bands].sort((a, b) => (isNum(a.maxPitch) ? a.maxPitch : Infinity) - (isNum(b.maxPitch) ? b.maxPitch : Infinity));
}
/** Index of the band holding a pitch (in 12). Bands are ascending; the last one is open-ended. */
export function bandIndex(bands, pitch12) {
  if (!bands.length) return -1;
  for (let i = 0; i < bands.length; i++) if (pitch12 <= (isNum(bands[i].maxPitch) ? bands[i].maxPitch : Infinity)) return i;
  return bands.length - 1;
}
/** A crew or fall band's name: the data file's own label when it has one, else worked out from maxPitch. */
export const bandTitle = (bands, i) => bands[i]?.label ?? bandName(bands, i);
export const bandName = (bands, i) => {
  const lo = i > 0 && isNum(bands[i - 1].maxPitch) ? bands[i - 1].maxPitch : null, hi = bands[i]?.maxPitch;
  if (lo == null && isNum(hi)) return `up to ${hi}/12`;
  if (isNum(lo) && isNum(hi)) return `over ${lo} to ${hi}/12`;
  if (isNum(lo)) return `over ${lo}/12`;
  return 'any pitch';
};

// ---------------------------------------------------------------------------
// step 1: fall protection and crew-days

/** Class of one face: steep above the OSHA line (4 in 12). `straddles` when the ± reaches across the line. */
export function faceClass(pitch12, pitchPm, steepOver = 4) {
  if (!isNum(pitch12)) return { cls: null, straddles: false };
  const pm = isNum(pitchPm) ? pitchPm : 0;
  const cls = pitch12 > steepOver ? 'steep' : 'low-slope';
  return { cls, straddles: pitch12 - pm <= steepOver && pitch12 + pm > steepOver };
}

/** Index of the fall-protection band for a pitch: bands with rise tests ({ lt, lte, gte, gt }) or with maxPitch. */
export function fallBandIndex(bands, p) {
  if (!bands.length || !isNum(p)) return -1;
  const i = bands.findIndex((b) => (b.rise ? riseMatches(b.rise, p) : p <= (isNum(b.maxPitch) ? b.maxPitch : Infinity)));
  return i >= 0 ? i : bands.length - 1;
}
const fallBandName = (bands, i) => (bands[i]?.label ?? (bands[i]?.rise ? '' : bandName(bands, i)));

/**
 * Per face: the OSHA class (steep is over 4/12), whether the ± crosses that line, and the setup of the pitch band. A setup is read at the
 * high end of the pitch range (the more protective one); `bandCrossed` says the range reaches into another band.
 */
export function fallProtection(house, safety) {
  const fp = safety.fallProtection, pm = isNum(house.pitchPm) ? house.pitchPm : 0;
  return house.faces.map((f) => {
    const c = faceClass(f.pitch12, house.pitchPm, fp.steepOver);
    const hi = isNum(f.pitch12) ? f.pitch12 + pm : null;
    const i = fallBandIndex(fp.bands, hi), lo = fallBandIndex(fp.bands, isNum(f.pitch12) ? Math.max(0, f.pitch12 - pm) : null);
    const b = i >= 0 ? fp.bands[i] : null;
    return { ...f, cls: c.cls, straddles: c.straddles, bandCrossed: i !== lo, setup: b?.setup ?? null, note: b?.note ?? null, band: i, bandLabel: b ? fallBandName(fp.bands, i) : null, valueLabel: weakest(house.valueLabel, b?.valueLabel ?? 'Draft') };
  });
}

/** Crew bands with the owner's own rates laid over the data file's. overrides = { [bandIndex]: { tear, install } } */
export function effectiveCrewBands(crew, overrides = {}) {
  return crew.bands.map((b, i) => {
    const o = overrides?.[i] || overrides?.[String(i)];
    const tear = num(o?.tear), install = num(o?.install);
    return {
      maxPitch: b.maxPitch ?? null,
      tear: tear != null && tear > 0 ? tear : num(b.tearOffSqPerDay, 15), install: install != null && install > 0 ? install : num(b.installSqPerDay, 12),
      tearOwn: tear != null && tear > 0, installOwn: install != null && install > 0,
      valueLabel: (tear != null && tear > 0 && install != null && install > 0) ? 'Measured' : (b.valueLabel ?? crew.valueLabel ?? 'Illustrative'),
    };
  });
}

/**
 * Crew-days for the roof. Each face's squares run at the rate of its pitch band.
 * One crew-day = one reference crew (4) for one working day. Person-days = crew-days x reference crew.
 * The range moves area by ±areaPct and pitch by ±pitchPm together (the slowest and the fastest case).
 */
export function crewDays({ house, bands, extraLayers = 0, extraLayerFactor = 0.5, extraLayerTearOffMultiplier = null, extraLayerInstallMultiplier = null, crewSize = 4, referenceCrew = 4 }) {
  if (!house?.faces?.length || !isNum(house.squares)) return null;
  const faces = house.faces.filter((f) => isNum(f.areaFt2) && isNum(f.pitch12));
  if (!faces.length) return null;
  const total = faces.reduce((a, f) => a + f.areaFt2, 0);
  const extra = Math.max(0, extraLayers);
  // the data file's multiplier compounds per extra layer (each extra layer makes tear-off take that many times longer); else a flat add per layer
  const layerMult = isNum(extraLayerTearOffMultiplier) && extraLayerTearOffMultiplier > 0 ? extraLayerTearOffMultiplier ** extra : 1 + extra * (isNum(extraLayerFactor) ? extraLayerFactor : 0.5);
  const installMult = isNum(extraLayerInstallMultiplier) && extraLayerInstallMultiplier > 0 ? extraLayerInstallMultiplier ** extra : 1;
  const run = (areaK, shift) => {
    let tear = 0, inst = 0; const used = new Set();
    for (const f of faces) {
      const sq = house.squares * areaK * (f.areaFt2 / total);
      const i = bandIndex(bands, Math.max(0, f.pitch12 + shift));
      used.add(i);
      tear += sq / bands[i].tear * layerMult; inst += sq / bands[i].install * installMult;
    }
    return { tear, inst, sum: tear + inst, used };
  };
  const pct = (house.areaPct ?? 0) / 100, pm = house.pitchPm ?? 0;
  const mid = run(1, 0), lo = run(1 - pct, -pm), hi = run(1 + pct, pm);
  const cs = Math.max(1, crewSize), ref = Math.max(1, referenceCrew);
  const cal = (x) => x * ref / cs;
  return {
    tearDays: mid.tear, installDays: mid.inst, crewDays: mid.sum, low: lo.sum, high: hi.sum,
    personDays: mid.sum * ref, calendarDays: cal(mid.sum), calendarLow: cal(lo.sum), calendarHigh: cal(hi.sum),
    crewSize: cs, referenceCrew: ref, extraLayers, usedBands: [...mid.used].sort(),
    valueLabel: weakest(house.valueLabel, [...mid.used].map((i) => bands[i].valueLabel)),
    hasPm: house.areaPct != null,
  };
}

// ---------------------------------------------------------------------------
// step 2: calculators

/** Roof surface per square foot of plan, and the slope in degrees, for a rise in 12. */
export const pitchFactor = (rise) => (isNum(rise) && rise >= 0 ? Math.sqrt(1 + (rise / 12) ** 2) : null);
export const pitchDegrees = (rise) => (isNum(rise) && rise >= 0 ? Math.atan(rise / 12) * 180 / Math.PI : null);
/** Factor and angle for a rise, with the range when the rise has a +- (null pm: no range). */
export function pitchCalc(rise, pm = null) {
  if (!isNum(rise) || rise < 0) return null;
  const p = isNum(pm) && pm > 0 ? pm : 0;
  return { rise, factor: pitchFactor(rise), degrees: pitchDegrees(rise), hasPm: p > 0,
    factorLow: pitchFactor(Math.max(0, rise - p)), factorHigh: pitchFactor(rise + p), degLow: pitchDegrees(Math.max(0, rise - p)), degHigh: pitchDegrees(rise + p) };
}

/**
 * Attic floor area for the vent calculator. A typed value wins; else the state footprint if the house has one;
 * else the roof plan area (it includes the eave overhang, so it reads high).
 */
export function atticArea(house, typed = null) {
  if (isNum(typed) && typed > 0) return { ft2: typed, pct: null, source: 'typed', valueLabel: 'Draft', note: 'typed by you: no range' };
  if (isNum(house?.footprintFt2)) return { ft2: house.footprintFt2, pct: house.footprintPct ?? house.areaPct, source: 'footprint', valueLabel: weakest(house.valueLabel, 'Inferred'), note: 'the state lidar building footprint; it can include some eave overhang, so type the attic floor if you know it' };
  if (isNum(house?.plan)) return { ft2: house.plan, pct: house.areaPct, source: 'roof-plan', valueLabel: weakest(house.valueLabel, 'Inferred'), note: 'roof area seen from above, which includes the eave overhang: the attic floor is smaller, so this reads high' };
  return null;
}

/**
 * Net free ventilation area. required = attic floor / ratio (1/150, or 1/300 for a balanced attic); intakeShare goes low (soffit),
 * the rest high (ridge). Units: the ridge piece covers nfaPerFt x lengthFt, the intake piece likewise.
 * ridgeAvailFt: ridge and hip length on the roof (null = unknown, no check).
 */
export function ventilation({ atticFt2, pct = null, ratio = 150, balanced = false, balancedRatio = 300, intakeShare = 0.5, ridge, intake, ridgeAvailFt = null }) {
  if (!isNum(atticFt2) || atticFt2 <= 0) return null;
  const r = balanced ? balancedRatio : ratio;
  let share = Math.min(0.8, Math.max(0.2, isNum(intakeShare) ? intakeShare : 0.5));
  // 1/300 needs 40 to 50% of the area at the top (exhaust): the intake share is held to 50 to 60%
  const shareWas = share;
  if (balanced) share = Math.min(0.6, Math.max(0.5, share));
  const calc = (a) => {
    const nfaIn2 = a / r * 144, exhaust = nfaIn2 * (1 - share), inl = nfaIn2 * share;
    const ridgePiece = ridge.nfaPerFt * ridge.lengthFt, intakePiece = intake.nfaPerFt * intake.lengthFt;
    return { nfaFt2: a / r, nfaIn2, exhaustIn2: exhaust, intakeIn2: inl, ridgeFt: exhaust / ridge.nfaPerFt, ridgePieces: Math.ceil(exhaust / ridgePiece - 1e-9), intakeFt: inl / intake.nfaPerFt, intakePieces: Math.ceil(inl / intakePiece - 1e-9) };
  };
  const k = isNum(pct) ? pct / 100 : 0;
  const mid = calc(atticFt2), lo = calc(atticFt2 * (1 - k)), hi = calc(atticFt2 * (1 + k));
  return { ...mid, ratio: r, share, shareClamped: share !== shareWas, hasPm: k > 0, low: lo, high: hi,
    ridgeShort: isNum(ridgeAvailFt) ? mid.ridgeFt > ridgeAvailFt + 1e-9 : null, ridgeAvailFt };
}

/**
 * Tear-off weight in tons: squares x layers x (shingle + underlayment) lb per square / 2000. The range takes the area's ± and, when the data
 * gives one, the range of weights per square (public sources disagree widely). wetFactor (rain-soaked roofing weighs more) adds wetTons.
 */
export function tearOffWeight({ squares, pct = null, layers = 1, type = 'architectural', weights, ranges = {}, wetFactor = null }) {
  if (!isNum(squares) || squares <= 0) return null;
  const w = weights?.[type];
  if (!isNum(w)) return null;
  const under = isNum(weights?.underlayment) ? weights.underlayment : 0;
  const per = w + under;
  const rShingle = Array.isArray(ranges?.[type]) && ranges[type].every(isNum) ? ranges[type] : [w, w];
  const rUnder = Array.isArray(ranges?.underlayment) && ranges.underlayment.every(isNum) ? ranges.underlayment : [under, under];
  const perLo = rShingle[0] + rUnder[0], perHi = rShingle[1] + rUnder[1];
  const n = Math.max(1, Math.round(layers || 1));
  const tons = (sq, lb) => sq * n * lb / 2000;
  const k = isNum(pct) ? pct / 100 : 0;
  const wf = isNum(wetFactor?.value) ? wetFactor.value : null;
  return { tons: tons(squares, per), low: tons(squares * (1 - k), perLo), high: tons(squares * (1 + k), perHi), lbPerSq: per, lbPerSqRange: [perLo, perHi], layers: n, hasPm: k > 0 || perLo !== per || perHi !== per,
    weightRange: perLo !== per || perHi !== per, wetTons: wf ? tons(squares, per) * wf : null, wetHigh: wf ? tons(squares * (1 + k), perHi) * (isNum(wetFactor?.range?.[1]) ? wetFactor.range[1] : wf) : null };
}

/** Smallest single dumpster that holds the tons; over the biggest one, that many of the biggest. `maxTons` is the typical included weight. */
export function suggestDumpsters(tons, dumpsters) {
  if (!isNum(tons) || tons < 0 || !dumpsters?.length) return null;
  const list = [...dumpsters].filter((d) => isNum(d.maxTons) && isNum(d.yd)).sort((a, b) => a.maxTons - b.maxTons || a.yd - b.yd);
  if (!list.length) return null;
  const pack = (d, count) => ({ count, yd: d.yd, maxTons: d.maxTons, minTons: d.minTons ?? null, maxTonsHi: d.maxTonsHi ?? null, totalTons: count * d.maxTons, note: d.note ?? null, valueLabel: d.valueLabel ?? 'Illustrative' });
  const fit = list.find((d) => d.maxTons >= tons - 1e-9);
  if (fit) return pack(fit, 1);
  const big = list[list.length - 1];
  return pack(big, Math.ceil(tons / big.maxTons - 1e-9));
}

// ---------------------------------------------------------------------------
// step 3: code sheet and storm history

export const FACT_STATUSES = ['confirmed', 'to confirm', 'you enter'];
const eqi = (a, b) => a != null && b != null && String(a).trim().toLowerCase() === String(b).trim().toLowerCase();

/**
 * The code-sheet areas that apply to a place, most specific first (city, then county, then state).
 * An area's `match` keys must all agree with the place; a key the place lacks (no county known) means no match.
 * An area with no match keys applies to nothing.
 */
export function matchAreas(areas, loc) {
  const out = [];
  for (const a of Array.isArray(areas) ? areas : []) {
    const m = a?.match;
    if (!isObj(m)) continue;
    const keys = ['state', 'countyFips', 'county', 'city'].filter((k) => m[k] != null && m[k] !== '');
    if (!keys.length) continue;
    // outsideCity: a county area for addresses outside every city; it does not apply to a place that has a city (unless that is marked outside)
    if (m.outsideCity === true && loc?.city && loc?.outsideCity !== true) continue;
    let ok = true;
    for (const k of keys) {
      const have = loc?.[k];
      if (have == null || have === '' || !eqi(m[k], have)) { ok = false; break; }
    }
    if (!ok) continue;
    out.push({ area: a, specificity: m.city ? 3 : (m.countyFips || m.county) ? 2 : 1 });
  }
  return out.sort((x, y) => y.specificity - x.specificity).map((x) => x.area);
}

/** The status of a fact, one of the three chips ('confirmed', 'to confirm', 'you enter'); anything else is 'to confirm'. */
export const factStatus = (f) => (FACT_STATUSES.includes(f?.status) ? f.status : 'to confirm');

/**
 * What a fact shows: an owner-entered fact ('you enter') shows the typed value (or unknown), others show the file's value.
 * entries = state.areas[areaId] = { [factKey]: number }.
 */
export function factValue(f, entries = {}) {
  const st = factStatus(f);
  if (st === 'you enter') {
    const v = num(entries?.[f.key]);
    return { value: v, text: v == null ? null : `${v}${f.unit ? ' ' + f.unit : ''}`, entered: v != null, valueLabel: v == null ? null : 'Draft' };
  }
  const v = f.value;
  return { value: v ?? null, text: v == null || v === '' ? null : `${v}${f.unit && typeof v === 'number' ? ' ' + f.unit : ''}`, entered: false, valueLabel: isLabel(f.valueLabel) ? f.valueLabel : (st === 'confirmed' ? 'Measured' : 'Draft') };
}

/** The county record for a place: by FIPS, else by name and state. Null when the file has none (unknown, not zero). */
export function stormCounty(storm, loc) {
  const cs = Array.isArray(storm?.counties) ? storm.counties : [];
  if (loc?.countyFips) { const c = cs.find((x) => String(x.fips) === String(loc.countyFips)); if (c) return c; }
  if (loc?.county && loc?.state) return cs.find((x) => eqi(x.name, loc.county) && eqi(x.state, loc.state)) ?? null;
  return null;
}

/** Per-year counts for the bar strip. A year with no entry is `missing` (the file has no number), not 0. */
export function stormSeries(county, years) {
  const [y0, y1] = Array.isArray(years) && years.length === 2 ? years : [null, null];
  const by = isObj(county?.byYear) ? county.byYear : {};
  const keys = Object.keys(by).map(Number).filter(Number.isFinite);
  const lo = isNum(y0) ? y0 : (keys.length ? Math.min(...keys) : null), hi = isNum(y1) ? y1 : (keys.length ? Math.max(...keys) : null);
  if (lo == null || hi == null || hi < lo) return [];
  const out = [];
  for (let y = lo; y <= hi; y++) {
    const e = by[String(y)];
    out.push(e ? { year: y, hail: num(e.hail, 0), wind: num(e.wind, 0), winter: num(e.winter, 0), missing: false } : { year: y, hail: 0, wind: 0, winter: 0, missing: true });
  }
  return out;
}

const WIND_TYPE = { TSTM: 'thunderstorm', HIGH: 'high', STRONG: 'strong', MARINE: 'marine' };
const isZonePlace = (p) => /\(zone\)\s*$/i.test(String(p ?? ''));
/**
 * The strongest wind two ways: at a named place (maxKtPlace) and overall (maxKt), which can be a mountain-zone gauge.
 * -> { place: { kt, d, place } | null, zone: { kt, d, place } | null }. `zone` is set only when the overall maximum is higher than the one at a place.
 * A file without maxKtPlace gives only the overall value, as `place` with unknown = false (cannot tell).
 */
export function windExtremes(wind) {
  if (!isObj(wind)) return { place: null, zone: null, only: null };
  const all = isNum(wind.maxKt) ? { kt: wind.maxKt, d: wind.maxKtEvent?.d ?? null, place: wind.maxKtEvent?.place ?? null } : null;
  if (!('maxKtPlace' in wind)) return { place: null, zone: null, only: all };
  const place = isNum(wind.maxKtPlace) ? { kt: wind.maxKtPlace, d: wind.maxKtPlaceEvent?.d ?? null, place: wind.maxKtPlaceEvent?.place ?? null } : null;
  const zone = all && (!place || all.kt > place.kt) ? all : null;
  return { place, zone, only: null };
}

/** The site notes in force: the project's own for this house, else the house record's. [{ text, source }] */
export function siteNotesFor(house, saved) {
  if (saved && Array.isArray(saved.items) && (saved.houseId ?? null) === (house?.id ?? null)) return saved.items.filter((n) => n && typeof n.text === 'string');
  return house?.siteNotes ?? [];
}

/** Recent events of all three kinds, newest first: [{ type, date, text, zone }]. A place ending "(zone)" is a forecast zone, not a spot. */
export function stormEvents(county, limit = 6) {
  const ev = [], at = (e) => (e.place ? `, ${String(e.place).replace(/\s*\(zone\)\s*$/i, '')}${isZonePlace(e.place) ? ' (forecast zone)' : ''}` : '');
  const dt = (e) => e.date ?? e.d ?? '';
  for (const e of county?.hail?.recent || []) ev.push({ type: 'hail', date: dt(e), zone: isZonePlace(e.place), text: `${isNum(e.sizeIn) ? e.sizeIn + ' in hail' : 'hail, size not recorded'}${at(e)}` });
  for (const e of county?.wind?.recent || []) {
    const kind = WIND_TYPE[String(e.type || '').toUpperCase()] ? ` ${WIND_TYPE[String(e.type).toUpperCase()]}` : '';
    ev.push({ type: 'wind', date: dt(e), zone: isZonePlace(e.place), text: `${isNum(e.kt) ? e.kt + ' kt' + kind + ' wind (' + Math.round(e.kt * 1.15078) + ' mph)' : isNum(e.mph) ? e.mph + ' mph' + kind + ' wind' : 'wind, speed not recorded'}${at(e)}` });
  }
  for (const e of county?.winter?.recent || []) ev.push({ type: 'winter', date: dt(e), zone: isZonePlace(e.place), text: `${e.type ? String(e.type).toLowerCase() : 'winter storm'}${at(e)}` });
  return ev.sort((a, b) => String(b.date).localeCompare(String(a.date))).slice(0, limit);
}

// ---------------------------------------------------------------------------
// step 4: daylight planner. Reuses js/solar.js (NOAA algorithm, the same code as the Sun tab): sunrise and sunset from
// Solar.sunTimes, civil dawn and dusk found with Solar.sunAt where the sun is 6 degrees below the horizon.

export const CIVIL_DEG = -6;
const MS_MIN = 60000;

/** Civil dawn and dusk (UTC ms) on one local day: where the sun's centre crosses 6 degrees below the horizon. Null when it never does. */
export function civilTwilight(y, mo, d, lat, lon, tz) {
  const { start, end } = Solar.dayBounds(y, mo, d, tz);
  const noon = Solar.sunTimes(y, mo, d, lat, lon, tz).solarNoon ?? (start + end) / 2;
  const el = (ms) => Solar.sunAt(ms, lat, lon).exoElevation;
  const cross = (a, b, rising) => { // a bisection on [a, b]; the sun is below the line at one end and above it at the other
    if (!(rising ? el(a) < CIVIL_DEG && el(b) >= CIVIL_DEG : el(a) >= CIVIL_DEG && el(b) < CIVIL_DEG)) return null;
    for (let i = 0; i < 40; i++) { const m = (a + b) / 2; if ((el(m) >= CIVIL_DEG) === rising) b = m; else a = m; }
    return (a + b) / 2;
  };
  return { dawn: cross(start, noon, true), dusk: cross(noon, end, false) };
}

/** One day's light: sunrise, sunset, civil dawn and dusk (UTC ms or null), minutes of working daylight (dawn to dusk) and of sun (rise to set). */
export function daylightDay(y, mo, d, lat, lon, tz) {
  const t = Solar.sunTimes(y, mo, d, lat, lon, tz), c = civilTwilight(y, mo, d, lat, lon, tz);
  const { start, end, minutes } = Solar.dayBounds(y, mo, d, tz);
  const mins = (a, b) => (a != null && b != null ? Math.round((b - a) / MS_MIN) : null);
  let work = mins(c.dawn, c.dusk), sun = mins(t.sunrise, t.sunset);
  if (t.polar === 'day') { work = sun = minutes; } else if (t.polar === 'night') { work = work ?? 0; sun = 0; }
  return { y, m: mo, d, dow: new Date(Date.UTC(y, mo - 1, d)).getUTCDay(), dawn: c.dawn, sunrise: t.sunrise, sunset: t.sunset, dusk: c.dusk, workMin: work, sunMin: sun, dayStart: start, dayEnd: end, polar: t.polar };
}

/** The next n local days starting with the day that holds `nowMs` in the house's zone. */
export function daylightDays(nowMs, n, lat, lon, tz) {
  if (!isNum(lat) || !isNum(lon) || !tz) return [];
  const t = Solar.localYMD(nowMs, tz), out = [];
  for (let k = 0; k < n; k++) {
    const dt = new Date(Date.UTC(t.y, t.m - 1, t.d + k));
    out.push(daylightDay(dt.getUTCFullYear(), dt.getUTCMonth() + 1, dt.getUTCDate(), lat, lon, tz));
  }
  return out;
}

/** "9:41" for 581 minutes; null stays null (shown as unknown). */
export const hm = (min) => (isNum(min) ? `${Math.floor(min / 60)}:${String(Math.round(min % 60)).padStart(2, '0')}` : null);

// ---------------------------------------------------------------------------
// presentation mode: the URL hash it lives in

/** { on, before } from a hash like "#present=1&view=before" or "#present". */
export function parsePresentHash(hash) {
  const p = new URLSearchParams(String(hash || '').replace(/^#/, ''));
  return { on: p.has('present') && p.get('present') !== '0', before: p.get('view') === 'before' };
}
/** The hash for a state, keeping any other keys already in the hash. */
export function presentHash(hash, { on, before = false }) {
  const p = new URLSearchParams(String(hash || '').replace(/^#/, ''));
  p.delete('present'); p.delete('view');
  if (on) { p.set('present', '1'); if (before) p.set('view', 'before'); }
  const s = p.toString();
  return s ? `#${s}` : '';
}

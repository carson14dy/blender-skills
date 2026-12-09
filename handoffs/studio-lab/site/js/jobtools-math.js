// Job tools: the arithmetic, with no DOM and no three.js, so `node --test` can import it (scripts/test/jobtools.test.mjs).
// Every function takes plain numbers and plain JSON from catalog/jobtools/*.json and tolerates missing keys.
// Value labels (owner rule): Draft, Inferred, Measured, Illustrative. A number built from several inputs
// carries the weakest label among them. Unknown is null, never 0.

import * as Solar from './solar.js';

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
    plan: planAreaFt2(out),
    lat: num(entry?.lat ?? sun?.lat), lon: num(entry?.lon ?? sun?.lon), tz: sun?.tz ?? null,
    city: entry?.city ?? null, state: entry?.state ?? null, county: entry?.county ?? null, countyFips: entry?.countyFips ?? null,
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
  crew: { referenceCrew: 4, bands: [{ maxPitch: null, tearOffSqPerDay: 15, installSqPerDay: 12 }], extraLayerFactor: 0.5, valueLabel: 'Illustrative' },
  tearOff: { weightsLbPerSq: { threeTab: 240, architectural: 320, shake: 400, underlayment: 20 }, sources: [], valueLabel: 'Illustrative' },
  dumpsters: [{ yd: 20, maxTons: 4, valueLabel: 'Illustrative' }],
  ventilation: { ratio: 150, balancedRatio: 300, citation: null, units: {
    ridge: { label: 'Ridge vent, 4 ft piece', nfaPerFt: 18, lengthFt: 4, valueLabel: 'Illustrative' },
    intake: { label: 'Continuous soffit vent, 8 ft strip', nfaPerFt: 9, lengthFt: 8, valueLabel: 'Illustrative' } } },
  sealing: { minF: 40, source: null, valueLabel: 'Draft' },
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
/** safety.json with every missing key filled from SAFETY_DEFAULTS. `missing` is true when nothing was loaded. */
export function normalizeSafety(raw) {
  const out = mergeDefaults(SAFETY_DEFAULTS, isObj(raw) ? raw : {});
  out.missing = !isObj(raw);
  for (const key of ['bands']) { // bands must be ascending, the open-ended band (maxPitch null) last
    for (const grp of [out.fallProtection, out.crew]) grp[key] = sortBands(grp[key]);
  }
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

/** Per face: the class and the setup text of the pitch band; a face that could be either class takes the steep setup. */
export function fallProtection(house, safety) {
  const fp = safety.fallProtection;
  return house.faces.map((f) => {
    const c = faceClass(f.pitch12, house.pitchPm, fp.steepOver);
    const pitchForBand = isNum(f.pitch12) ? (c.straddles ? Math.max(f.pitch12, fp.steepOver + 0.01) : f.pitch12) : null;
    const i = pitchForBand == null ? -1 : bandIndex(fp.bands, pitchForBand);
    const b = i >= 0 ? fp.bands[i] : null;
    return { ...f, cls: c.cls, straddles: c.straddles, setup: b?.setup ?? null, band: i, bandLabel: b ? bandName(fp.bands, i) : null, valueLabel: weakest(house.valueLabel, b?.valueLabel ?? 'Draft') };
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
export function crewDays({ house, bands, extraLayers = 0, extraLayerFactor = 0.5, crewSize = 4, referenceCrew = 4 }) {
  if (!house?.faces?.length || !isNum(house.squares)) return null;
  const faces = house.faces.filter((f) => isNum(f.areaFt2) && isNum(f.pitch12));
  if (!faces.length) return null;
  const total = faces.reduce((a, f) => a + f.areaFt2, 0);
  const layerMult = 1 + Math.max(0, extraLayers) * (isNum(extraLayerFactor) ? extraLayerFactor : 0.5);
  const run = (areaK, shift) => {
    let tear = 0, inst = 0; const used = new Set();
    for (const f of faces) {
      const sq = house.squares * areaK * (f.areaFt2 / total);
      const i = bandIndex(bands, Math.max(0, f.pitch12 + shift));
      used.add(i);
      tear += sq / bands[i].tear * layerMult; inst += sq / bands[i].install;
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

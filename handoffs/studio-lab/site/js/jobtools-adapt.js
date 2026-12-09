// Job tools: turns the data files into one internal shape. Two writers produce them (the data lane's real files and the
// small stand-ins the screens lane first shipped), so each loader accepts both and fills what is missing. Pure: no DOM.
// Internal shapes are documented where they are used (jobtools-math.js). Unknown stays null, never 0.

const isObj = (x) => x != null && typeof x === 'object' && !Array.isArray(x);
const isNum = (x) => typeof x === 'number' && Number.isFinite(x);
const arr = (x) => (Array.isArray(x) ? x : []);

/** 'to-confirm' -> 'to confirm', 'owner-entry' -> 'you enter'; the three statuses the chips show. */
export function normStatus(s) {
  const t = String(s ?? '').toLowerCase().replace(/[-_]+/g, ' ').trim();
  if (t === 'confirmed') return 'confirmed';
  if (t === 'you enter' || t === 'owner entry') return 'you enter';
  return 'to confirm';
}

/** A credit as { name, url, use }: accepts a string or an object. */
export function normCredit(c) {
  if (typeof c === 'string') return { name: c, url: null, use: null };
  if (isObj(c) && c.name) return { name: String(c.name), url: c.url ?? null, use: c.use ?? null };
  return null;
}
export const normCredits = (list) => arr(list).map(normCredit).filter(Boolean);

// ---------------------------------------------------------------------------
// safety.json

/** Rise tests of a setup band: { lt, lte, gte, gt }. */
export function riseMatches(tests, p) {
  if (!isObj(tests) || !isNum(p)) return false;
  return (tests.lt == null || p < tests.lt) && (tests.lte == null || p <= tests.lte) && (tests.gte == null || p >= tests.gte) && (tests.gt == null || p > tests.gt);
}

/**
 * The data lane's safety.json ({ fallProtection: { thresholdFt, slope, rules[], setups[] }, crewDays, tearOffWeights, dumpsters, ventilation, shingleWeather })
 * or the stand-in shape ({ fallProtection: { triggerFt, steepOver, citations, bands }, crew, tearOff, dumpsters[], ventilation, sealing }), as the stand-in shape.
 * Anything else comes back as null (the caller then uses its built-in defaults).
 */
export function adaptSafety(raw) {
  if (!isObj(raw)) return null;
  const out = { ...raw };
  const fp = raw.fallProtection;
  if (isObj(fp) && Array.isArray(fp.rules)) {
    out.fallProtection = {
      triggerFt: fp.thresholdFt, steepOver: fp.slope?.steepOverRiseIn12 ?? fp.slope?.lowSlopeMaxRiseIn12,
      citations: fp.rules.map((r) => ({ id: `29 CFR ${r.cite}`, text: `${r.title}: ${r.text}`, url: r.url ?? r.source?.url ?? null, valueLabel: r.valueLabel, status: normStatus(r.status), fetched_at: r.fetched_at ?? null })),
      bands: arr(fp.setups).map((s) => ({ rise: s.rise, label: s.label, setup: s.setup, note: s.note, valueLabel: s.valueLabel })),
      note: fp.setupNote ?? null,
    };
  }
  const cd = raw.crewDays;
  if (isObj(cd) && Array.isArray(cd.bands)) {
    out.crew = {
      referenceCrew: cd.crewSize, valueLabel: cd.valueLabel, note: cd.note ?? null,
      bands: cd.bands.map((b) => ({ maxPitch: b.riseMax ?? null, label: b.label, tearOffSqPerDay: b.tearOff, installSqPerDay: b.install, valueLabel: b.valueLabel ?? cd.valueLabel })),
      extraLayerTearOffMultiplier: cd.extraLayer?.tearOffFactor, extraLayerInstallMultiplier: cd.extraLayer?.installFactor, extraLayerNote: cd.extraLayer?.note ?? null,
    };
  }
  const tw = raw.tearOffWeights;
  if (isObj(tw) && Array.isArray(tw.items)) {
    const by = Object.fromEntries(tw.items.map((i) => [i.id, i]));
    const pick = (...ids) => ids.map((i) => by[i]).find(Boolean);
    const m = { threeTab: pick('asphalt-3tab'), architectural: pick('asphalt-architectural'), shake: pick('wood-shake'), underlayment: pick('underlayment') };
    out.tearOff = {
      weightsLbPerSq: Object.fromEntries(Object.entries(m).filter(([, v]) => v && isNum(v.value)).map(([k, v]) => [k, v.value])),
      ranges: Object.fromEntries(Object.entries(m).filter(([, v]) => v && Array.isArray(v.range)).map(([k, v]) => [k, v.range])),
      labels: Object.fromEntries(Object.entries(m).filter(([, v]) => v).map(([k, v]) => [k, v.valueLabel])),
      notes: Object.fromEntries(Object.entries(m).filter(([, v]) => v?.note).map(([k, v]) => [k, v.note])),
      sources: tw.items.filter((i) => i.source?.name).map((i) => ({ name: `${i.label}: ${i.source.name}`, url: i.source.url ?? null })),
      wetFactor: isNum(tw.wetFactor?.value) ? { value: tw.wetFactor.value, range: tw.wetFactor.range ?? null, note: tw.wetFactor.note ?? null } : null,
      valueLabel: tw.items.some((i) => i.valueLabel === 'Illustrative') ? 'Illustrative' : (tw.items.some((i) => i.valueLabel === 'Draft') ? 'Draft' : 'Inferred'), note: tw.note ?? null,
    };
  }
  const ds = raw.dumpsters;
  if (isObj(ds) && Array.isArray(ds.sizes)) {
    out.dumpsters = ds.sizes.filter((s) => isNum(s.yards) && Array.isArray(s.tonsTypical) && s.tonsTypical.every(isNum)).map((s) => ({
      yd: s.yards, minTons: Math.min(...s.tonsTypical), maxTonsHi: Math.max(...s.tonsTypical), maxTons: Math.min(...s.tonsTypical), // plan on the lower included weight
      valueLabel: s.valueLabel ?? 'Draft', note: s.note ?? null, sources: arr(s.limits).map((l) => l.source).filter(Boolean),
    })).sort((a, b) => a.yd - b.yd);
    out.dumpsterNote = ds.note ?? null; out.dumpsterSources = arr(ds.sources);
  }
  const v = raw.ventilation;
  if (isObj(v) && isObj(v.ratio)) {
    out.ventilation = {
      ratio: v.ratio.standard, balancedRatio: v.ratio.reduced, valueLabel: v.valueLabel, status: normStatus(v.status),
      citation: { id: v.cite ?? 'IRC R806.2', text: [v.rule, v.reducedRule].filter(Boolean).join(' '), url: v.source?.url ?? null, note: v.note ?? null },
    };
  }
  const sw = raw.shingleWeather;
  if (isObj(sw) && isNum(sw.coldWeatherBelowF)) {
    out.sealing = { minF: sw.coldWeatherBelowF, source: [sw.maker, sw.product].filter(Boolean).join(' '), text: sw.summary ?? null, url: sw.quotes?.[0]?.source?.url ?? null, valueLabel: sw.valueLabel };
  }
  out.credits = normCredits(raw.credits);
  return out;
}

// ---------------------------------------------------------------------------
// code-sheet.json

/** Areas with the three statuses normalised, unknown placeholder values nulled, credits as objects. */
export function adaptCode(raw) {
  if (!isObj(raw) || !Array.isArray(raw.areas)) return null;
  const areas = raw.areas.filter(isObj).map((a) => ({
    ...a,
    facts: arr(a.facts).filter(isObj).map((f) => {
      const status = normStatus(f.status);
      const v = f.value;
      const placeholder = typeof v === 'string' && /^(to[- ]confirm|owner[- ]entry|unknown|n\/a|)$/i.test(v.trim());
      return { ...f, status, value: placeholder ? null : (v ?? null) };
    }),
  }));
  return { ...raw, areas, credits: normCredits(raw.credits), labels: isObj(raw.labels) ? raw.labels : null };
}

// ---------------------------------------------------------------------------
// storm-history.json

const evDate = (e) => e?.date ?? e?.d ?? null;
const adaptEvents = (list) => arr(list).map((e) => ({ ...e, date: evDate(e) }));
/** Counties with hail.maxSizeIn (also read from maxIn), events carrying `date` (also read from `d`), credits as objects. */
export function adaptStorm(raw) {
  if (!isObj(raw) || !Array.isArray(raw.counties)) return null;
  const counties = raw.counties.filter(isObj).map((c) => ({
    ...c, fips: String(c.fips ?? ''),
    hail: { ...(c.hail || {}), maxSizeIn: c.hail?.maxSizeIn ?? c.hail?.maxIn ?? null, recent: adaptEvents(c.hail?.recent) },
    wind: { ...(c.wind || {}), maxKt: c.wind?.maxKt ?? null, recent: adaptEvents(c.wind?.recent) },
    winter: { ...(c.winter || {}), recent: adaptEvents(c.winter?.recent) },
  }));
  return { ...raw, counties, credits: normCredits(raw.credits), notes: arr(raw.notes) };
}

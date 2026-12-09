// Unit tests for the job-tools maths (node --test jobtools.test.mjs): js/jobtools-math.js has no DOM and no three.js.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const site = path.join(here, '..', '..', '..', '..', '..', 'handoffs', 'studio-lab', 'site');
const M = await import(path.join(site, 'js', 'jobtools-math.js'));
const rd = (f) => JSON.parse(fs.readFileSync(path.join(site, 'catalog', 'jobtools', f), 'utf8'));
const safety = M.normalizeSafety(rd('safety.json'));
const close = (a, b, eps = 1e-6) => assert.ok(Math.abs(a - b) <= eps, `${a} vs ${b}`);

const face = (pitch12, areaFt2, label = 'F') => ({ label, dir: 'S', pitch12, areaFt2 });
const deskMeasure = { tier: 'desk-estimate', doc: { summary: { areaRange: { plusMinusPct: 8.8 } } } };
const mkHouse = (faces, o = {}) => M.buildHouse({ faces, areaM2: faces.reduce((a, f) => a + f.areaFt2, 0) * M.FT2_M2, entry: { id: 'h', label: 'H', ...(o.entry || {}) }, measure: o.measure === undefined ? deskMeasure : o.measure, detail: o.detail });

test('labels: the weakest label wins; unknown labels count as Illustrative', () => {
  assert.equal(M.weakest('Measured', 'Inferred'), 'Inferred');
  assert.equal(M.weakest('Measured', 'Draft', 'Inferred'), 'Draft');
  assert.equal(M.weakest('Measured', 'Illustrative'), 'Illustrative');
  assert.equal(M.weakest('Measured', 'nonsense'), 'Illustrative');
  assert.equal(M.weakest(['Measured', 'Measured']), 'Measured');
});

test('house: a desk estimate is +-8.8% area (from the file) and +-1/12 pitch, labelled Inferred', () => {
  const H = mkHouse([face(4, 1500), face(6, 1500)]);
  close(H.squares, 30, 1e-9); assert.equal(H.areaPct, 8.8); assert.equal(H.pitchPm, 1); assert.equal(H.valueLabel, 'Inferred'); assert.equal(H.tier, 'desk-estimate');
  close(H.mainPitch12, 5);
});
test('house: a desk estimate with no stated range falls back to 9%', () => {
  const H = mkHouse([face(4, 1000)], { measure: { tier: 'desk-estimate', doc: {} } });
  assert.equal(H.areaPct, 9);
});
test('house: field-confirmed uses its own range, or an assumed one it says so about', () => {
  const own = mkHouse([face(5, 1000)], { measure: { tier: 'field-confirmed', result: { areaRange: { plusMinusPct: 2.5 } } } });
  assert.equal(own.areaPct, 2.5); assert.equal(own.valueLabel, 'Measured'); assert.match(own.rangeNote, /^field-confirmed range/);
  const assumed = mkHouse([face(5, 1000)], { measure: { tier: 'field-confirmed', result: {} } });
  assert.equal(assumed.areaPct, M.FIELD_AREA_PCT); assert.match(assumed.rangeNote, /assumed/);
});
test('house: Sioux Falls test house takes its range from the model fit; a preset house has no range and is Illustrative', () => {
  const detail = { verified: { areaM2: 221.9 }, sigma: { areaM2: 3.5 }, pitch: { main: '5.95/12 ± 0.05', garage: '5.9/12 ± 0.15' } };
  const H = mkHouse([face(6, 1000)], { measure: null, detail });
  close(H.areaPct, 3.5 / 221.9 * 100); assert.equal(H.pitchPm, 0.15); assert.equal(H.valueLabel, 'Measured');
  const P = M.buildHouse({ faces: [face(6, 1000)], areaM2: 92.9, entry: null, measure: null });
  assert.equal(P.valueLabel, 'Illustrative'); assert.equal(P.areaPct, null);
});
test('house: unknown stays null, never 0', () => {
  const H = M.buildHouse({ faces: [], areaM2: null, entry: null, measure: null });
  assert.equal(H.squares, null); assert.equal(H.areaFt2, null); assert.equal(H.mainPitch12, null); assert.equal(H.edges, null); assert.equal(H.plan, null);
  const E = M.buildHouse({ faces: [face(5, 1000)], edgesM: { eaveM: 30.48, rakeM: null, ridgeM: 15.24, hipM: 0, valleyM: undefined }, entry: null, measure: null });
  close(E.edges.eaveFt, 100); assert.equal(E.edges.rakeFt, null); assert.equal(E.edges.valleyFt, null); assert.equal(E.edges.hipFt, 0);
});
test('house: face areas are rescaled to the studio area', () => {
  const H = M.buildHouse({ faces: [face(5, 1000), face(5, 1000)], areaM2: 200 * M.FT2_M2 * 10, entry: null, measure: null });
  close(H.faces[0].areaFt2 + H.faces[1].areaFt2, 2000, 1e-6);
});

test('safety.json: a missing file gives defaults, missing keys are filled, bands are sorted with the open band last', () => {
  const none = M.normalizeSafety(null);
  assert.equal(none.missing, true); assert.equal(none.crew.valueLabel, 'Illustrative'); assert.ok(none.crew.bands.length >= 1);
  const part = M.normalizeSafety({ crew: { bands: [{ maxPitch: null, tearOffSqPerDay: 5, installSqPerDay: 4 }, { maxPitch: 6, tearOffSqPerDay: 20, installSqPerDay: 15 }] } });
  assert.deepEqual(part.crew.bands.map((b) => b.maxPitch), [6, null]); assert.equal(part.fallProtection.steepOver, 4); assert.equal(part.tearOff.weightsLbPerSq.threeTab, 240);
  assert.equal(safety.missing, false); assert.equal(safety.fallProtection.citations.length, 3);
});
test('bands: 4/12 is low slope, just over is steep; bandIndex follows maxPitch inclusive', () => {
  const b = [{ maxPitch: 4 }, { maxPitch: 7 }, { maxPitch: null }];
  assert.equal(M.bandIndex(b, 4), 0); assert.equal(M.bandIndex(b, 4.01), 1); assert.equal(M.bandIndex(b, 7), 1); assert.equal(M.bandIndex(b, 12), 2);
  assert.equal(M.bandName(b, 0), 'up to 4/12'); assert.equal(M.bandName(b, 1), 'over 4 to 7/12'); assert.equal(M.bandName(b, 2), 'over 7/12');
});

test('fall protection: steep is over 4/12; a +- that reaches across the line is flagged and takes the steep setup', () => {
  assert.deepEqual(M.faceClass(4, 0), { cls: 'low-slope', straddles: false });
  assert.deepEqual(M.faceClass(4.5, 0), { cls: 'steep', straddles: false });
  assert.deepEqual(M.faceClass(3.8, 1), { cls: 'low-slope', straddles: true });
  assert.deepEqual(M.faceClass(5, 1), { cls: 'steep', straddles: true }); // 5 - 1 = 4 is not over 4, so it could be low slope
  assert.deepEqual(M.faceClass(5.5, 1), { cls: 'steep', straddles: false });
  assert.deepEqual(M.faceClass(null, 1), { cls: null, straddles: false });
  const H = mkHouse([face(3.8, 1000, 'A'), face(8, 1000, 'B')]);
  const fp = M.fallProtection(H, safety);
  assert.equal(fp[0].cls, 'low-slope'); assert.equal(fp[0].straddles, true); assert.equal(fp[0].band, 1); // steep setup for a straddling face
  assert.equal(fp[1].cls, 'steep'); assert.equal(fp[1].band, 2); assert.equal(fp[1].valueLabel, 'Draft'); // weakest of Inferred and Draft is Draft
});

test('crew bands: typed rates override the file and turn the label to Measured; zero or blank do not', () => {
  const none = M.effectiveCrewBands(safety.crew, {});
  assert.ok(none.every((b) => b.valueLabel === 'Illustrative'));
  const own = M.effectiveCrewBands(safety.crew, { 1: { tear: 30, install: 22 }, 2: { tear: 0 }, 3: { tear: 9 } });
  assert.equal(own[1].tear, 30); assert.equal(own[1].install, 22); assert.equal(own[1].valueLabel, 'Measured');
  assert.equal(own[2].tear, safety.crew.bands[2].tearOffSqPerDay); assert.equal(own[2].valueLabel, 'Illustrative');
  assert.equal(own[3].tear, 9); assert.equal(own[3].install, safety.crew.bands[3].installSqPerDay); assert.equal(own[3].valueLabel, 'Illustrative'); // one of the two typed: still Illustrative
});
test('crew-days: squares / rate per face, install and tear-off, extra layers, crew size, range', () => {
  const bands = [{ maxPitch: 7, tear: 20, install: 15, valueLabel: 'Illustrative' }, { maxPitch: null, tear: 10, install: 8, valueLabel: 'Illustrative' }];
  const H = { ...mkHouse([face(5, 1000), face(9, 1000)]), areaPct: 10, pitchPm: 0 };
  const r = M.crewDays({ house: H, bands, extraLayers: 0, crewSize: 4, referenceCrew: 4 });
  close(r.tearDays, 10 / 20 + 10 / 10); close(r.installDays, 10 / 15 + 10 / 8); close(r.crewDays, r.tearDays + r.installDays);
  close(r.low, r.crewDays * 0.9, 1e-9); close(r.high, r.crewDays * 1.1, 1e-9); close(r.personDays, r.crewDays * 4); close(r.calendarDays, r.crewDays);
  const two = M.crewDays({ house: H, bands, extraLayers: 1, extraLayerFactor: 0.5, crewSize: 2, referenceCrew: 4 });
  close(two.tearDays, r.tearDays * 1.5); close(two.installDays, r.installDays); close(two.calendarDays, two.crewDays * 2);
  assert.equal(r.valueLabel, 'Illustrative'); assert.deepEqual(r.usedBands, [0, 1]);
});
test('crew-days: pitch +- can move a face into a slower band and widen the range', () => {
  const bands = [{ maxPitch: 7, tear: 20, install: 15, valueLabel: 'Measured' }, { maxPitch: null, tear: 10, install: 8, valueLabel: 'Measured' }];
  const H = { ...mkHouse([face(6.5, 2000)]), areaPct: 0, pitchPm: 1 };
  const r = M.crewDays({ house: H, bands, crewSize: 4, referenceCrew: 4 });
  assert.ok(r.high > r.crewDays * 1.5, `high ${r.high} vs ${r.crewDays}`); close(r.low, r.crewDays);
  assert.equal(r.valueLabel, 'Inferred'); // house is Inferred, rates Measured: the weakest
});
test('crew-days: no roof, no number', () => {
  assert.equal(M.crewDays({ house: M.buildHouse({}), bands: M.effectiveCrewBands(safety.crew, {}) }), null);
});

// ---------------------------------------------------------------------------
// step 2: calculators

test('pitch factor: rise 6 gives 1.118 and 26.57 degrees; 0 gives 1; the +- gives a range; bad input gives null', () => {
  const p = M.pitchCalc(6, 1);
  close(p.factor, Math.sqrt(1.25)); close(p.degrees, 26.565051, 1e-5); close(p.factorLow, Math.sqrt(1 + (5 / 12) ** 2)); close(p.factorHigh, Math.sqrt(1 + (7 / 12) ** 2)); assert.equal(p.hasPm, true);
  close(M.pitchCalc(0).factor, 1); assert.equal(M.pitchCalc(0, 1).factorLow, 1); // a +- never takes the rise below flat
  assert.equal(M.pitchCalc(null), null); assert.equal(M.pitchCalc(-2), null); assert.equal(M.pitchCalc(5).hasPm, false);
  close(M.pitchFactor(12), Math.SQRT2); close(M.pitchDegrees(12), 45);
});
const U = { ridge: { nfaPerFt: 18, lengthFt: 4 }, intake: { nfaPerFt: 9, lengthFt: 8 } };
test('attic area: typed wins, then the state footprint, then the roof plan (flagged high); none gives null', () => {
  const H = { ...mkHouse([face(6, 2000)]), footprintFt2: 1800, footprintPct: 7 };
  assert.deepEqual([M.atticArea(H, 1500).source, M.atticArea(H, 1500).ft2, M.atticArea(H, 1500).pct, M.atticArea(H, 1500).valueLabel], ['typed', 1500, null, 'Draft']);
  const f = M.atticArea(H, null); assert.equal(f.source, 'footprint'); assert.equal(f.ft2, 1800); assert.equal(f.pct, 7);
  const P = M.atticArea({ ...H, footprintFt2: null }, null); assert.equal(P.source, 'roof-plan'); close(P.ft2, 2000 * Math.cos(Math.atan(0.5))); assert.match(P.note, /reads high/);
  assert.equal(M.atticArea({ plan: null }, null), null); assert.equal(M.atticArea({ plan: null }, 0), null);
});
test('ventilation: 2000 sq ft at 1/150 = 13.33 sq ft = 1920 sq in, split 50/50, 4 ft ridge pieces and 8 ft intake strips', () => {
  const v = M.ventilation({ atticFt2: 2000, ratio: 150, ridge: U.ridge, intake: U.intake, ridgeAvailFt: 60 });
  close(v.nfaFt2, 2000 / 150); close(v.nfaIn2, 1920); close(v.exhaustIn2, 960); close(v.intakeIn2, 960);
  close(v.ridgeFt, 960 / 18); assert.equal(v.ridgePieces, Math.ceil(960 / 72)); assert.equal(v.intakePieces, Math.ceil(960 / 72));
  assert.equal(v.ridgeShort, false); assert.equal(v.hasPm, false);
  const b = M.ventilation({ atticFt2: 2000, balanced: true, balancedRatio: 300, ridge: U.ridge, intake: U.intake });
  close(b.nfaIn2, 960); assert.equal(b.ratio, 300); assert.equal(b.ridgeShort, null); // unknown ridge length: not checked, not zero
  const s = M.ventilation({ atticFt2: 2000, intakeShare: 0.6, ridge: U.ridge, intake: U.intake, ridgeAvailFt: 40 });
  close(s.intakeIn2, 1152); close(s.exhaustIn2, 768); assert.equal(s.ridgeShort, true); // 42.7 ft needed, 40 ft on the roof
  assert.equal(M.ventilation({ atticFt2: null, ridge: U.ridge, intake: U.intake }), null);
});
test('ventilation: the area +- becomes a range of vents, never narrower than the middle value', () => {
  const v = M.ventilation({ atticFt2: 2000, pct: 10, ridge: U.ridge, intake: U.intake });
  assert.equal(v.hasPm, true); close(v.low.nfaIn2, 1920 * 0.9); close(v.high.nfaIn2, 1920 * 1.1);
  assert.ok(v.low.ridgePieces <= v.ridgePieces && v.ridgePieces <= v.high.ridgePieces);
});
test('tear-off weight: squares x layers x (shingle + underlayment) / 2000, with the range', () => {
  const w = { threeTab: 240, architectural: 320, underlayment: 20 };
  const t = M.tearOffWeight({ squares: 30, pct: 10, layers: 2, type: 'architectural', weights: w });
  close(t.tons, 30 * 2 * 340 / 2000); close(t.low, 27 * 2 * 340 / 2000); close(t.high, 33 * 2 * 340 / 2000); assert.equal(t.lbPerSq, 340); assert.equal(t.layers, 2);
  close(M.tearOffWeight({ squares: 10, layers: 1, type: 'threeTab', weights: w }).tons, 10 * 260 / 2000);
  assert.equal(M.tearOffWeight({ squares: null, weights: w }), null); assert.equal(M.tearOffWeight({ squares: 10, type: 'slate', weights: w }), null); // unknown type: unknown, not zero
  assert.equal(M.tearOffWeight({ squares: 10, layers: 0, type: 'threeTab', weights: w }).layers, 1);
});
test('dumpster: the smallest single one that holds the tons, else that many of the biggest', () => {
  const d = [{ yd: 30, maxTons: 5 }, { yd: 10, maxTons: 2 }, { yd: 20, maxTons: 4 }];
  assert.deepEqual(M.suggestDumpsters(1.5, d), { count: 1, yd: 10, maxTons: 2, totalTons: 2, valueLabel: 'Illustrative' });
  assert.equal(M.suggestDumpsters(2, d).yd, 10); assert.equal(M.suggestDumpsters(2.01, d).yd, 20); assert.equal(M.suggestDumpsters(5, d).yd, 30);
  const big = M.suggestDumpsters(11, d); assert.equal(big.count, 3); assert.equal(big.yd, 30); assert.equal(big.totalTons, 15);
  assert.equal(M.suggestDumpsters(null, d), null); assert.equal(M.suggestDumpsters(3, []), null);
});

// ---------------------------------------------------------------------------
// step 3: code sheet and storm history

const code = rd('code-sheet.json'), storm = rd('storm-history.json');
const MSO = { city: 'Missoula', county: 'Missoula', countyFips: '30063', state: 'MT' };
const SF = { city: 'Sioux Falls', county: 'Minnehaha', countyFips: '46099', state: 'SD' };

test('code sheet: areas match by city, county and state, most specific first', () => {
  assert.deepEqual(M.matchAreas(code.areas, MSO).map((a) => a.id), ['mt-missoula-city', 'mt-missoula-county', 'mt-state']);
  assert.deepEqual(M.matchAreas(code.areas, { ...MSO, city: 'Frenchtown' }).map((a) => a.id), ['mt-missoula-county', 'mt-state']); // county and state, not the city
  assert.deepEqual(M.matchAreas(code.areas, { ...MSO, city: 'MISSOULA' }).map((a) => a.id)[0], 'mt-missoula-city'); // case does not matter
  assert.deepEqual(M.matchAreas(code.areas, SF).map((a) => a.id), ['sd-sioux-falls']);
});
test('code sheet: a place with no county does not match a county area; no place matches nothing; an area with no keys matches nothing', () => {
  assert.deepEqual(M.matchAreas(code.areas, { state: 'MT' }).map((a) => a.id), ['mt-state']);
  assert.deepEqual(M.matchAreas(code.areas, {}).map((a) => a.id), []);
  assert.deepEqual(M.matchAreas(code.areas, null).map((a) => a.id), []);
  assert.deepEqual(M.matchAreas([{ id: 'x', match: {} }, { id: 'y' }], MSO), []);
  assert.deepEqual(M.matchAreas(code.areas, { ...MSO, countyFips: '30001' }).map((a) => a.id), ['mt-state']); // wrong county FIPS: only the state area
  assert.deepEqual(M.matchAreas(null, MSO), []);
});
test('code sheet facts: status falls back to to confirm; a you-enter fact is unknown until typed, then Draft', () => {
  assert.equal(M.factStatus({ status: 'confirmed' }), 'confirmed'); assert.equal(M.factStatus({ status: 'made up' }), 'to confirm'); assert.equal(M.factStatus({}), 'to confirm');
  const f = { key: 'wind', unit: 'mph', status: 'you enter', value: 999 };
  assert.deepEqual(M.factValue(f, {}), { value: null, text: null, entered: false, valueLabel: null }); // the file's value is ignored, and unknown is not 0
  assert.deepEqual(M.factValue(f, { wind: 115 }), { value: 115, text: '115 mph', entered: true, valueLabel: 'Draft' });
  assert.equal(M.factValue(f, { wind: 0 }).text, '0 mph'); // a typed zero is a typed zero
  const c = M.factValue({ key: 'snow', unit: 'psf', status: 'confirmed', value: 30, valueLabel: 'Measured' }, {});
  assert.deepEqual([c.text, c.valueLabel, c.entered], ['30 psf', 'Measured', false]);
  assert.equal(M.factValue({ key: 'k', status: 'to confirm', value: null }, {}).text, null);
  assert.equal(M.factValue({ key: 'k', status: 'confirmed', value: 'text', unit: 'psf' }, {}).text, 'text'); // a unit only follows a number
});
test('storm history: the county is found by FIPS, then by name and state; a missing county is null', () => {
  assert.equal(M.stormCounty(storm, MSO).name, 'Missoula'); assert.equal(M.stormCounty(storm, SF).name, 'Minnehaha');
  assert.equal(M.stormCounty(storm, { county: 'minnehaha', state: 'sd' }).fips, '46099');
  assert.equal(M.stormCounty(storm, { countyFips: '99999', county: 'Nowhere', state: 'MT' }), null); assert.equal(M.stormCounty(storm, {}), null); assert.equal(M.stormCounty(null, MSO), null);
});
test('storm history: the per-year series covers every year in the range; a year with no entry is missing, not zero', () => {
  const m = M.stormCounty(storm, MSO);
  const s = M.stormSeries(m, storm.years);
  assert.equal(s.length, 7); assert.equal(s[0].year, 2018); assert.equal(s.at(-1).year, 2024);
  for (const k of ['hail', 'wind', 'winter']) assert.equal(s.reduce((a, y) => a + y[k], 0), m[k].count, `${k} per-year counts add up to the county total`);
  const gap = M.stormSeries({ byYear: { 2020: { hail: 1, wind: 0, winter: 0 }, 2022: { hail: 0, wind: 2, winter: 0 } } }, [2020, 2022]);
  assert.deepEqual(gap.map((y) => [y.year, y.missing]), [[2020, false], [2021, true], [2022, false]]);
  assert.deepEqual(M.stormSeries({ byYear: { 2019: { hail: 1 }, 2021: { hail: 1 } } }, null).map((y) => y.year), [2019, 2020, 2021]); // no range given: the years present
  assert.deepEqual(M.stormSeries(null, null), []); assert.deepEqual(M.stormSeries({}, [2024, 2020]), []);
});
test('storm history: recent events of all kinds, newest first, capped', () => {
  const ev = M.stormEvents(M.stormCounty(storm, MSO), 3);
  assert.equal(ev.length, 3); assert.deepEqual(ev.map((e) => e.date), ['2024-06-20', '2024-01-12', '2023-07-14']);
  assert.match(ev[0].text, /52 kt wind \(60 mph\)/); assert.match(ev[2].text, /1 in hail/);
  assert.deepEqual(M.stormEvents({}, 5), []); assert.match(M.stormEvents({ hail: { recent: [{ date: '2020-01-01' }] } })[0].text, /size not recorded/);
});

// ---------------------------------------------------------------------------
// step 4: daylight planner and the presentation hash
const Solar = await import(path.join(site, 'js', 'solar.js'));
const MSO_LL = [46.8294, -114.0348, 'America/Denver'];

test('daylight: Missoula on the December solstice has about 8.5 h of sun and 9.8 h of working daylight, twilight about 35 min each end', () => {
  const d = M.daylightDay(2026, 12, 21, ...MSO_LL);
  assert.ok(d.sunMin > 505 && d.sunMin < 520, `sun ${d.sunMin}`); assert.ok(d.workMin > 580 && d.workMin < 600, `work ${d.workMin}`);
  const twi = (d.sunrise - d.dawn) / 60000; assert.ok(twi > 30 && twi < 45, `twilight ${twi}`);
  assert.ok(d.dawn < d.sunrise && d.sunrise < d.sunset && d.sunset < d.dusk);
  assert.equal(d.dow, 1); // 21 December 2026 is a Monday
});
test('daylight: the sun is 6 degrees below the horizon at civil dawn and dusk', () => {
  const d = M.daylightDay(2026, 6, 20, ...MSO_LL);
  for (const ms of [d.dawn, d.dusk]) close(Solar.sunAt(ms, MSO_LL[0], MSO_LL[1]).exoElevation, M.CIVIL_DEG, 0.01);
  assert.ok(d.workMin > d.sunMin);
});
test('daylight: June is longer than December; the equator is about 12 h of sun all year', () => {
  const jun = M.daylightDay(2026, 6, 21, ...MSO_LL), dec = M.daylightDay(2026, 12, 21, ...MSO_LL);
  assert.ok(jun.workMin > dec.workMin + 400, `${jun.workMin} vs ${dec.workMin}`);
  const eq = M.daylightDay(2026, 3, 20, 0, -78.5, 'America/Guayaquil');
  assert.ok(Math.abs(eq.sunMin - 727) < 8, `equator ${eq.sunMin}`);
});
test('daylight: the next 14 days are consecutive local dates across a month end and a clock change; the day length changes smoothly', () => {
  const a = M.daylightDays(Date.UTC(2026, 11, 25, 18), 14, ...MSO_LL);
  assert.equal(a.length, 14); assert.deepEqual([a[0].m, a[0].d, a[13].m, a[13].d, a[13].y], [12, 25, 1, 7, 2027]);
  const b = M.daylightDays(Date.UTC(2026, 2, 3, 18), 14, ...MSO_LL); // US clocks go forward on 8 March 2026
  assert.deepEqual(b.map((d) => d.d), [3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16]);
  assert.equal(Solar.formatLocal(b[0].sunrise, MSO_LL[2]).abbr, 'MST'); assert.equal(Solar.formatLocal(b[13].sunrise, MSO_LL[2]).abbr, 'MDT');
  assert.equal((b[5].dayEnd - b[5].dayStart) / 3600000, 23); // 8 March is 23 hours long
  for (let i = 1; i < b.length; i++) assert.ok(Math.abs(b[i].workMin - b[i - 1].workMin) < 6, `jump at ${i}`);
});
test('daylight: no place, no days; polar night has no sun and no number of zero twilight pretended', () => {
  assert.deepEqual(M.daylightDays(Date.now(), 14, null, null, null), []); assert.deepEqual(M.daylightDays(Date.now(), 14, 46, -114, ''), []);
  const n = M.daylightDay(2026, 12, 21, 78, 15, 'Arctic/Longyearbyen'); assert.equal(n.polar, 'night'); assert.equal(n.sunMin, 0); assert.equal(n.sunrise, null);
  const dayp = M.daylightDay(2026, 6, 21, 78, 15, 'Arctic/Longyearbyen'); assert.equal(dayp.polar, 'day'); assert.equal(dayp.sunMin, 1440); assert.equal(dayp.dawn, null);
});
test('hm: minutes as h:mm; unknown stays unknown', () => { assert.equal(M.hm(581), '9:41'); assert.equal(M.hm(600), '10:00'); assert.equal(M.hm(5), '0:05'); assert.equal(M.hm(null), null); });

test('presentation hash: parse, build, keep other keys, off removes it', () => {
  assert.deepEqual(M.parsePresentHash('#present=1'), { on: true, before: false }); assert.deepEqual(M.parsePresentHash('#present'), { on: true, before: false });
  assert.deepEqual(M.parsePresentHash('#present=1&view=before'), { on: true, before: true }); assert.deepEqual(M.parsePresentHash('#present=0'), { on: false, before: false });
  assert.deepEqual(M.parsePresentHash(''), { on: false, before: false }); assert.deepEqual(M.parsePresentHash(null), { on: false, before: false }); assert.deepEqual(M.parsePresentHash('#view=before'), { on: false, before: true });
  assert.equal(M.presentHash('', { on: true }), '#present=1'); assert.equal(M.presentHash('', { on: true, before: true }), '#present=1&view=before');
  assert.equal(M.presentHash('#a=1', { on: true }), '#a=1&present=1'); assert.equal(M.presentHash('#a=1&present=1&view=before', { on: false }), '#a=1'); assert.equal(M.presentHash('#present=1', { on: false }), '');
  assert.deepEqual(M.parsePresentHash(M.presentHash('#x=2', { on: true, before: true })), { on: true, before: true }); // round trip
});

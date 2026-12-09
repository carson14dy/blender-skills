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

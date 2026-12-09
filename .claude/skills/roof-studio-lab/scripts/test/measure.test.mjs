// Unit tests for js/measure.js (node --test measure.test.mjs): the field-confirm maths must equal the Python reference
// (rooftec-roof-measure tests/fixtures/mt/field-cases.json, made by roofmeasure/mt_field.py), and the GLB it builds must
// carry the same area.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const skill = path.join(here, '..', '..', '..', 'rooftec-roof-measure');
const site = path.join(here, '..', '..', '..', '..', '..', 'handoffs', 'studio-lab', 'site');
const M = await import(path.join(site, 'js', 'measure.js'));
const doc = JSON.parse(fs.readFileSync(path.join(skill, 'references', 'office-example', 'roof.json'), 'utf8'));
const cases = JSON.parse(fs.readFileSync(path.join(skill, 'tests', 'fixtures', 'mt', 'field-cases.json'), 'utf8'));

const rel = (a, b) => Math.abs(a - b) / Math.max(Math.abs(b), 1e-9);

for (const c of cases) {
  test(`recompute equals the Python reference: ${c.name}`, () => {
    const gauges = Object.fromEntries(Object.entries(c.gauges).map(([k, v]) => [Number(k), v]));
    const r = M.recompute(doc, gauges, c.tapes);
    for (const [k, v] of Object.entries(c.expect)) assert.ok(rel(r.totals[k], v) < 2e-4 || Math.abs(r.totals[k] - v) < 1e-3, `${k}: js ${r.totals[k]} python ${v}`);
    assert.equal(r.complete, c.complete);
    assert.deepEqual(r.conflicts.map((x) => x.what).sort(), c.conflicts);
    assert.deepEqual(r.rules, c.rules);
    assert.ok(Math.abs(r.uncertainty.areaPct - c.areaPct) < 0.01, `areaPct ${r.uncertainty.areaPct} vs ${c.areaPct}`);
    assert.ok(Math.abs(r.uncertainty.areaSquaresPm - c.areaSquaresPm) < 0.01);
    assert.ok(Math.abs(r.scale.s1 - c.scale.s1) < 1e-4 && Math.abs(r.scale.s2 - c.scale.s2) < 1e-4);
    r.planes.forEach((p, i) => {
      assert.ok(Math.abs(p.pitchDeg - c.pitches[i]) < 1e-3);
      if (c.azimuths[i] === null) assert.equal(p.azimuthDeg, null); else assert.ok(Math.abs(p.azimuthDeg - c.azimuths[i]) < 0.01, `azimuth ${p.azimuthDeg} vs ${c.azimuths[i]}`);
    });
  });
}

test('identity readings reproduce the desk numbers', () => {
  const g = Object.fromEntries(doc.planes.map((p) => [p.id, p.pitchIn12]));
  const t = doc.fieldConfirm.tapes.map((x) => ({ edgeId: x.edgeId, lengthFt: x.modelLengthFt }));
  const r = M.recompute(doc, g, t);
  assert.ok(rel(r.totals.squares, doc.summary.squares) < 0.003);
  assert.ok(rel(r.totals.eaveM, doc.summary.edgeTotals.eave.lengthM) < 0.01);
  assert.ok(r.complete);
});

test('warnings never block: a tape 50% off is applied with a conflict; 3x is ignored with a warning', () => {
  const g = Object.fromEntries(doc.planes.map((p) => [p.id, 4]));
  const mk = (k) => doc.fieldConfirm.tapes.map((x) => ({ edgeId: x.edgeId, lengthFt: x.modelLengthFt * k }));
  const r = M.recompute(doc, g, mk(1.5));
  assert.equal(r.complete, true);
  assert.equal(r.conflicts.filter((c) => c.what.startsWith('tape')).length, 2);
  const r3 = M.recompute(doc, g, mk(3));
  assert.equal(r3.complete, false);
  assert.equal(r3.scale.s1, 1);
  assert.ok(r3.warnings.length);
  assert.equal(M.recompute(doc, { 0: 4 }, []).complete, false);
});

test('fusion: working pitch is the gauge, conflict past 3 sigma, low-slope rule follows the gauge', () => {
  const t = doc.fieldConfirm.tapes.map((x) => ({ edgeId: x.edgeId, lengthFt: x.modelLengthFt }));
  const four = M.recompute(doc, Object.fromEntries(doc.planes.map((p) => [p.id, 4])), t);
  assert.equal(four.conflicts.filter((c) => c.what.startsWith('face')).length, 0);
  assert.ok(four.fused[0].dsmIn12 < four.fused[0].fusedIn12 && four.fused[0].fusedIn12 < 4);
  assert.ok(Math.abs(four.planes[0].pitchIn12 - 4) < 1e-9);
  assert.equal(four.rules.lowSlopeUnderlayment, false);
  const six = M.recompute(doc, Object.fromEntries(doc.planes.map((p) => [p.id, 6])), t);
  assert.equal(six.conflicts.filter((c) => c.what.startsWith('face')).length, 4);
  assert.equal(M.recompute(doc, Object.fromEntries(doc.planes.map((p) => [p.id, 3.5])), t).rules.lowSlopeUnderlayment, true);
  assert.equal(M.recompute(doc, Object.fromEntries(doc.planes.map((p) => [p.id, 7])), t).rules.steepChargeUnknown.length, 4);
});

test('feetFromParts', () => {
  assert.equal(M.feetFromParts('', ''), null);
  assert.equal(M.feetFromParts('32', '6'), 32.5);
  assert.equal(M.feetFromParts('', '9'), 0.75);
  assert.equal(M.feetFromParts(null, undefined), null);
});

function glbParts(buf) {
  const dv = new DataView(buf);
  assert.equal(dv.getUint32(0, true), 0x46546c67);
  const jl = dv.getUint32(12, true);
  const json = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 20, jl)));
  const bo = 20 + jl;
  const bl = dv.getUint32(bo, true);
  return { json, bin: new Float32Array(buf.slice(bo + 8, bo + 8 + bl)) };
}

test('the GLB has a Roof and a Walls mesh and the roof area equals the recompute', () => {
  const g = Object.fromEntries(doc.planes.map((p) => [p.id, 4.5]));
  const t = doc.fieldConfirm.tapes.map((x) => ({ edgeId: x.edgeId, lengthFt: x.modelLengthFt * 1.02 }));
  const r = M.recompute(doc, g, t);
  const { json, bin } = glbParts(M.buildGlb(doc, r, { tier: 'field-confirmed' }));
  assert.deepEqual(json.meshes.map((m) => m.name), ['Roof', 'Walls']);
  assert.equal(json.scenes[0].extras.tier, 'field-confirmed');
  const posAcc = json.accessors[json.meshes[0].primitives[0].attributes.POSITION];
  const view = json.bufferViews[posAcc.bufferView];
  const off = view.byteOffset / 4, n = posAcc.count;
  let area = 0;
  for (let i = 0; i < n; i += 3) {
    const a = [bin[off + i * 3], bin[off + i * 3 + 1], bin[off + i * 3 + 2]], b = [bin[off + (i + 1) * 3], bin[off + (i + 1) * 3 + 1], bin[off + (i + 1) * 3 + 2]], c = [bin[off + (i + 2) * 3], bin[off + (i + 2) * 3 + 1], bin[off + (i + 2) * 3 + 2]];
    const u = [b[0] - a[0], b[1] - a[1], b[2] - a[2]], v = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
    area += 0.5 * Math.hypot(u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]);
  }
  assert.ok(rel(area, r.totals.areaM2) < 0.012, `glb ${area} vs ${r.totals.areaM2}`);
});

test('plan diagram numbers the main faces and marks both tapes', () => {
  const d = { ...doc, aerial: { ...doc.aerial, file: 'aerial.jpg', dir: 'x/' } };
  const svg = M.planSvg(d);
  assert.equal((svg.match(/<polygon/g) || []).length, doc.planes.length);
  assert.ok(svg.includes('F1') && svg.includes('F4') && svg.includes('T1') && svg.includes('T2'));
  assert.ok(svg.includes('houses/x/aerial.jpg'));
});

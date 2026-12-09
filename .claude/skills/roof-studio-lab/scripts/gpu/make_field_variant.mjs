// The Missoula office "field-example" variant: 4/12 on every face and both tapes 3 % longer than the desk model,
// recomputed with the studio's own js/measure.js (recompute + buildGlb), so the GLB is what the studio shows after
// the field-confirm form is applied with those readings.
//   node make_field_variant.mjs SITE_DIR OUT_DIR
// writes OUT_DIR/missoula-field.glb and OUT_DIR/missoula-field.json (readings, totals, planes, edges).
import fs from 'node:fs';
import path from 'node:path';

const [site, out] = process.argv.slice(2);
if (!site || !out) { console.error('usage: node make_field_variant.mjs SITE_DIR OUT_DIR'); process.exit(2); }
const M = await import(path.resolve(site, 'js', 'measure.js'));
const doc = JSON.parse(fs.readFileSync(path.join(site, 'houses', 'missoula-office', 'roof.json'), 'utf8'));
const GAUGE = 4, TAPE_FACTOR = 1.03;
const gauges = Object.fromEntries(doc.planes.map((p) => [p.id, GAUGE]));
const tapes = doc.fieldConfirm.tapes.map((t) => ({ edgeId: t.edgeId, lengthFt: +(t.modelLengthFt * TAPE_FACTOR).toFixed(3) }));
const r = M.recompute(doc, gauges, tapes);
fs.mkdirSync(out, { recursive: true });
const glb = M.buildGlb(doc, r, { tier: 'field-confirmed' });
fs.writeFileSync(path.join(out, 'missoula-field.glb'), Buffer.from(glb));
// build_glb centres the roof bbox on the origin (x, z); report the shift so the roof.json frame can be recovered
const xs = r.planes.flatMap((p) => p.polygon.map((q) => q[0])), ys = r.planes.flatMap((p) => p.polygon.map((q) => q[1]));
const centre = [(Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...ys) + Math.max(...ys)) / 2];
fs.writeFileSync(path.join(out, 'missoula-field.json'), JSON.stringify({
  variant: 'field-example', gauges, tapes, tapeFactor: TAPE_FACTOR, glbCentreXY: centre, totals: r.totals, scale: r.scale,
  complete: r.complete, conflicts: r.conflicts.map((c) => c.what), planes: r.planes.map((p) => ({ id: p.id, pitchIn12: p.pitchIn12, pitchDeg: p.pitchDeg, azimuthDeg: p.azimuthDeg, areaM2: p.areaM2, polygon: p.polygon })),
  edges: r.edges.map((e) => ({ id: e.id, type: e.type, lengthM: e.lengthM })) }, null, 1));
console.log(JSON.stringify({ areaM2: r.totals.areaM2, areaFt2: r.totals.areaFt2, squares: r.totals.squares, scale: r.scale, complete: r.complete }));

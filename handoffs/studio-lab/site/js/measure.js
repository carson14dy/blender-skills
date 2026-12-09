// Missoula measurement tiers in the studio: the desk estimate (from a 2019 survey) and the field-confirmed roof.
//
// A desk estimate loads like any measured house but is labelled, and the List tab shows quantities without prices. The
// field-confirm form (a pitch-gauge reading on every main face and two tape lengths) replaces the raster pitches,
// rescales the outline, recomputes the area and the lines, rebuilds the 3D roof and unlocks the priced list.
//
// `recompute` is a line-for-line port of roofmeasure/mt_field.py (the Python reference); test/measure.test.mjs checks
// the two agree on tests/fixtures/mt/field-cases.json. No DOM in the maths, so it also runs under node.

export const FT_M = 0.3048;
export const SQFT_M2 = FT_M * FT_M;
export const SCALE_MIN = 0.7;
export const SCALE_MAX = 1.3;
const LEVEL_TYPES = ['eave', 'ridge', 'top', 'headwall'];
export const TIER_DESK = 'desk-estimate';
export const TIER_FIELD = 'field-confirmed';
export const FIELD_LABEL = 'Field-confirmed: pitch-gauge readings and two tape lengths entered on site';

const hyp = Math.hypot;
const rad = (d) => (d * Math.PI) / 180;
const deg = (r) => (r * 180) / Math.PI;
const unit = (v) => { const n = hyp(v[0], v[1]); return n > 1e-12 ? [v[0] / n, v[1] / n] : [0, 0]; };
const down = (az) => [Math.sin(rad(az)), Math.cos(rad(az))];
const shoelace = (poly) => {
  let a = 0;
  for (let i = 0; i < poly.length; i++) { const p = poly[i], q = poly[(i + 1) % poly.length]; a += p[0] * q[1] - q[0] * p[1]; }
  return Math.abs(a) / 2;
};
export const pitchFromIn12 = (x) => deg(Math.atan(x / 12));
const has = (g) => g !== undefined && g !== null && g !== '' && Number.isFinite(Number(g));

/**
 * @param doc    roof.json (planes[].polygon in local metres, azimuthDeg true north, edges[].a/b, fieldConfirm)
 * @param gauges { planeId: inches of rise per 12 }
 * @param tapes  [{ edgeId, lengthFt }, { edgeId, lengthFt }]
 */
export function recompute(doc, gauges = {}, tapes = []) {
  const planes = new Map(doc.planes.map((p) => [p.id, p]));
  const edges = new Map(doc.edges.map((e) => [e.id, e]));
  const warnings = [];
  const gv = (pid) => (has(gauges[pid]) ? Number(gauges[pid]) : null);
  const pitch = new Map();
  for (const [pid, p] of planes) pitch.set(pid, gv(pid) !== null ? pitchFromIn12(gv(pid)) : p.pitchDeg);
  const d0 = new Map();
  for (const [pid, p] of planes) d0.set(pid, p.azimuthDeg === null || p.azimuthDeg === undefined ? null : down(p.azimuthDeg));

  // plan scale from the tapes
  let S = [[1, 0], [0, 1]];
  const sc = { s1: 1, s2: 1, applied: false };
  if (tapes.length >= 2 && has(tapes[0].lengthFt) && has(tapes[1].lengthFt)) {
    const eA = edges.get(tapes[0].edgeId), eB = edges.get(tapes[1].edgeId);
    const planTarget = (e, ft) => {
      const L = ft * FT_M;
      if (LEVEL_TYPES.includes(e.type)) return L;
      const u = unit([e.b[0] - e.a[0], e.b[1] - e.a[1]]);
      const ss = e.planes.filter((q) => d0.get(q)).map((q) => Math.tan(rad(pitch.get(q))) * Math.abs(d0.get(q)[0] * u[0] + d0.get(q)[1] * u[1]));
      const s = ss.length ? ss.reduce((a, b) => a + b, 0) / ss.length : 0;
      return L / Math.sqrt(1 + s * s);
    };
    const vA = [eA.b[0] - eA.a[0], eA.b[1] - eA.a[1]], vB = [eB.b[0] - eB.a[0], eB.b[1] - eB.a[1]];
    const tA = planTarget(eA, Number(tapes[0].lengthFt)), tB = planTarget(eB, Number(tapes[1].lengthFt));
    const uA = unit(vA), uP = [-uA[1], uA[0]];
    let s1 = tA / hyp(vA[0], vA[1]), s2;
    const bA = vB[0] * uA[0] + vB[1] * uA[1], bP = vB[0] * uP[0] + vB[1] * uP[1];
    if (Math.abs(bP) < 0.5 * hyp(vB[0], vB[1])) {
      warnings.push('The two taped edges run nearly the same way, so the scale across the roof could not be set; it is taken equal to the first.');
      s2 = s1;
    } else {
      s2 = Math.sqrt(Math.max(tB * tB - (s1 * bA) ** 2, 0)) / Math.abs(bP);
    }
    if (!(s1 >= SCALE_MIN && s1 <= SCALE_MAX && s2 >= SCALE_MIN && s2 <= SCALE_MAX)) {
      warnings.push(`A taped length is more than 30% away from the model (scale ${s1.toFixed(2)} along, ${s2.toFixed(2)} across): check that the right edge was taped. The outline was not rescaled.`);
      s1 = s2 = 1;
    } else sc.applied = true;
    sc.s1 = s1; sc.s2 = s2;
    S = [[s1 * uA[0] * uA[0] + s2 * uP[0] * uP[0], s1 * uA[0] * uA[1] + s2 * uP[0] * uP[1]],
      [s1 * uA[0] * uA[1] + s2 * uP[0] * uP[1], s1 * uA[1] * uA[1] + s2 * uP[1] * uP[1]]];
  }
  const all = [...planes.values()].flatMap((p) => p.polygon);
  const cx = all.reduce((a, c) => a + c[0], 0) / all.length, cy = all.reduce((a, c) => a + c[1], 0) / all.length;
  const mp = (x, y) => { const dx = x - cx, dy = y - cy; return [cx + S[0][0] * dx + S[0][1] * dy, cy + S[1][0] * dx + S[1][1] * dy]; };
  const mv = (v) => [S[0][0] * v[0] + S[0][1] * v[1], S[1][0] * v[0] + S[1][1] * v[1]];

  // new downslope direction: perpendicular to the mapped contour direction, on the side of the mapped downslope
  const d1 = new Map();
  for (const [pid, d] of d0) {
    if (!d) { d1.set(pid, null); continue; }
    const c = mv([-d[1], d[0]]);
    let n = unit([-c[1], c[0]]);
    const m = mv(d);
    if (n[0] * m[0] + n[1] * m[1] < 0) n = [-n[0], -n[1]];
    d1.set(pid, n);
  }
  // heights and areas
  const zkey = new Map();
  const keyOf = (c) => `${c[0].toFixed(3)}|${c[1].toFixed(3)}|${c[2].toFixed(3)}`;
  const newPlanes = [];
  for (const [pid, p] of planes) {
    const poly = p.polygon.map((c) => mp(c[0], c[1]));
    const zOld = p.polygon.map((c) => c[2]);
    let k0 = 0;
    for (let i = 1; i < zOld.length; i++) if (zOld[i] < zOld[k0]) k0 = i;
    const t = Math.tan(rad(pitch.get(pid)));
    const z = poly.map(([x, y]) => (d1.get(pid) === null ? zOld[k0] : zOld[k0] - t * ((x - poly[k0][0]) * d1.get(pid)[0] + (y - poly[k0][1]) * d1.get(pid)[1])));
    const planArea = shoelace(poly) - (p.holes || []).reduce((a, h) => a + shoelace(h.map((c) => mp(c[0], c[1]))), 0);
    newPlanes.push({
      id: pid, pitchDeg: pitch.get(pid), pitchIn12: 12 * Math.tan(rad(pitch.get(pid))),
      azimuthDeg: d1.get(pid) === null ? null : (deg(Math.atan2(d1.get(pid)[0], d1.get(pid)[1])) + 360) % 360,
      planAreaM2: planArea, areaM2: planArea / Math.cos(rad(pitch.get(pid))),
      polygon: poly.map(([x, y], i) => [x, y, z[i]]), gauged: gv(pid) !== null,
    });
    p.polygon.forEach((c, i) => { const k = keyOf(c); if (!zkey.has(k)) zkey.set(k, []); zkey.get(k).push(z[i]); });
  }
  const zavg = new Map([...zkey].map(([k, v]) => [k, v.reduce((a, b) => a + b, 0) / v.length]));
  [...planes.values()].forEach((p, i) => p.polygon.forEach((c, j) => { newPlanes[i].polygon[j][2] = zavg.get(keyOf(c)); }));

  // lines
  const tot = { ridge: 0, hip: 0, valley: 0, eave: 0, rake: 0, step_flashing: 0, headwall: 0, top: 0 };
  const newEdges = [];
  for (const [eid, e] of edges) {
    const a = mp(e.a[0], e.a[1]), b = mp(e.b[0], e.b[1]);
    const plan = hyp(b[0] - a[0], b[1] - a[1]);
    const u = unit([b[0] - a[0], b[1] - a[1]]);
    let s = 0;
    if (!LEVEL_TYPES.includes(e.type)) {
      const ss = e.planes.filter((q) => d1.get(q)).map((q) => Math.tan(rad(pitch.get(q))) * Math.abs(d1.get(q)[0] * u[0] + d1.get(q)[1] * u[1]));
      s = ss.length ? ss.reduce((x, y) => x + y, 0) / ss.length : 0;
    }
    const L = plan * Math.sqrt(1 + s * s);
    tot[e.type] += L;
    newEdges.push({ id: eid, type: e.type, lengthM: L, a, b, planes: e.planes });
  }
  const areaM2 = newPlanes.reduce((a, p) => a + p.areaM2, 0);
  const totals = {
    areaM2, areaFt2: areaM2 / SQFT_M2, squares: areaM2 / SQFT_M2 / 100, planAreaM2: newPlanes.reduce((a, p) => a + p.planAreaM2, 0),
    eaveM: tot.eave, rakeM: tot.rake, ridgeM: tot.ridge, hipM: tot.hip, valleyM: tot.valley, stepFlashingM: tot.step_flashing, headwallM: tot.headwall,
  };
  const need = (doc.fieldConfirm?.faces || []).map((f) => f.planeId);
  const complete = need.every((pid) => gv(pid) !== null) && tapes.length >= 2 && has(tapes[0].lengthFt) && has(tapes[1].lengthFt) && sc.applied;
  return { planes: newPlanes, edges: newEdges, totals, scale: sc, warnings, complete };
}

/** feet + inches as typed by someone with a tape -> feet, or null when both are empty. */
export function feetFromParts(ft, inch) {
  const f = ft === '' || ft == null ? null : Number(ft);
  const i = inch === '' || inch == null ? null : Number(inch);
  if ((f === null || Number.isNaN(f)) && (i === null || Number.isNaN(i))) return null;
  return (Number.isFinite(f) ? f : 0) + (Number.isFinite(i) ? i : 0) / 12;
}

export const fmtFtIn = (ft) => {
  const total = Math.round(ft * 12);
  return `${Math.floor(total / 12)} ft ${total % 12} in`;
};

// --------------------------------------------------------------------------- GLB for the studio (same layout as roofmeasure/export.write_glb)

function triangulate(poly2) {
  // ear clipping on a simple polygon (counter-clockwise or clockwise), returns index triples
  const n = poly2.length;
  const idx = [...Array(n).keys()];
  let area = 0;
  for (let i = 0; i < n; i++) { const p = poly2[i], q = poly2[(i + 1) % n]; area += p[0] * q[1] - q[0] * p[1]; }
  if (area < 0) idx.reverse();
  const cross = (a, b, c) => (poly2[b][0] - poly2[a][0]) * (poly2[c][1] - poly2[a][1]) - (poly2[b][1] - poly2[a][1]) * (poly2[c][0] - poly2[a][0]);
  const inside = (p, a, b, c) => cross(a, b, p) >= -1e-12 && cross(b, c, p) >= -1e-12 && cross(c, a, p) >= -1e-12;
  const out = [];
  let guard = 0;
  while (idx.length > 3 && guard++ < 10000) {
    let cut = false;
    for (let i = 0; i < idx.length; i++) {
      const a = idx[(i + idx.length - 1) % idx.length], b = idx[i], c = idx[(i + 1) % idx.length];
      if (cross(a, b, c) <= 1e-12) continue;
      if (idx.some((p) => p !== a && p !== b && p !== c && inside(p, a, b, c))) continue;
      out.push([a, b, c]); idx.splice(i, 1); cut = true; break;
    }
    if (!cut) { out.push([idx[0], idx[1], idx[2]]); idx.splice(1, 1); }
  }
  if (idx.length === 3) out.push([idx[0], idx[1], idx[2]]);
  return out;
}

/** Binary glTF (metres, Y up) with the meshes `Roof` and `Walls`, from a recomputed roof. Returns an ArrayBuffer. */
export function buildGlb(doc, result, extras = {}) {
  const roof = [], walls = [];
  const edgeUse = new Map();
  const keyOf = (c) => `${c[0].toFixed(3)}|${c[1].toFixed(3)}|${c[2].toFixed(3)}`;
  doc.planes.forEach((p) => {
    for (let i = 0; i < p.polygon.length; i++) {
      const a = keyOf(p.polygon[i]), b = keyOf(p.polygon[(i + 1) % p.polygon.length]);
      const k = a < b ? `${a}>${b}` : `${b}>${a}`;
      edgeUse.set(k, (edgeUse.get(k) || 0) + 1);
    }
  });
  result.planes.forEach((np, pi) => {
    const op = doc.planes[pi];
    for (const [a, b, c] of triangulate(np.polygon.map((q) => [q[0], q[1]]))) {
      let t = [np.polygon[a], np.polygon[b], np.polygon[c]];
      const nz = (t[1][0] - t[0][0]) * (t[2][1] - t[0][1]) - (t[1][1] - t[0][1]) * (t[2][0] - t[0][0]);
      if (nz < 0) t = [t[0], t[2], t[1]];
      roof.push(...t);
    }
    for (let i = 0; i < op.polygon.length; i++) {
      const j = (i + 1) % op.polygon.length;
      const ka = keyOf(op.polygon[i]), kb = keyOf(op.polygon[j]);
      if (edgeUse.get(ka < kb ? `${ka}>${kb}` : `${kb}>${ka}`) > 1) continue;      // shared with another plane: not an outer edge
      const A = np.polygon[i], B = np.polygon[j];
      walls.push(A, B, [B[0], B[1], 0], A, [B[0], B[1], 0], [A[0], A[1], 0]);
    }
  });
  const yup = (pts) => { const f = new Float32Array(pts.length * 3); pts.forEach((p, i) => { f[i * 3] = p[0]; f[i * 3 + 1] = p[2]; f[i * 3 + 2] = -p[1]; }); return f; };
  const normals = (pos) => {
    const n = new Float32Array(pos.length);
    for (let i = 0; i < pos.length; i += 9) {
      const u = [pos[i + 3] - pos[i], pos[i + 4] - pos[i + 1], pos[i + 5] - pos[i + 2]], v = [pos[i + 6] - pos[i], pos[i + 7] - pos[i + 1], pos[i + 8] - pos[i + 2]];
      let c = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
      const l = hyp(c[0], c[1], c[2]) || 1; c = c.map((x) => x / l);
      for (let k = 0; k < 3; k++) { n[i + k * 3] = c[0]; n[i + k * 3 + 1] = c[1]; n[i + k * 3 + 2] = c[2]; }
    }
    return n;
  };
  const R = yup(roof);
  let minx = Infinity, maxx = -Infinity, minz = Infinity, maxz = -Infinity;
  for (let i = 0; i < R.length; i += 3) { minx = Math.min(minx, R[i]); maxx = Math.max(maxx, R[i]); minz = Math.min(minz, R[i + 2]); maxz = Math.max(maxz, R[i + 2]); }
  const cx = (minx + maxx) / 2, cz = (minz + maxz) / 2;
  const meshes = [], nodes = [], views = [], accessors = [], chunks = [];
  let offset = 0;
  const push = (arr, target, withMinMax) => {
    const bytes = new Uint8Array(arr.buffer, arr.byteOffset, arr.byteLength);
    views.push({ buffer: 0, byteOffset: offset, byteLength: bytes.length, target });
    chunks.push(bytes); offset += bytes.length;
    const acc = { bufferView: views.length - 1, componentType: 5126, count: arr.length / 3, type: 'VEC3' };
    if (withMinMax) {
      const mn = [Infinity, Infinity, Infinity], mx = [-Infinity, -Infinity, -Infinity];
      for (let i = 0; i < arr.length; i += 3) for (let k = 0; k < 3; k++) { mn[k] = Math.min(mn[k], arr[i + k]); mx[k] = Math.max(mx[k], arr[i + k]); }
      acc.min = mn; acc.max = mx;
    }
    accessors.push(acc);
    return accessors.length - 1;
  };
  for (const [name, pts, mat] of [['Roof', roof, 0], ['Walls', walls, 1]]) {
    if (!pts.length) continue;
    const pos = yup(pts);
    for (let i = 0; i < pos.length; i += 3) { pos[i] -= cx; pos[i + 2] -= cz; }
    const attrs = { POSITION: push(pos, 34962, true), NORMAL: push(normals(pos), 34962, false) };
    meshes.push({ name, primitives: [{ attributes: attrs, material: mat, mode: 4 }] });
    nodes.push({ name, mesh: meshes.length - 1 });
  }
  const gltf = {
    asset: { version: '2.0', generator: 'rooftec studio measure.js', copyright: (doc.attribution || [])[0] || '' },
    scene: 0, scenes: [{ name: 'House', nodes: nodes.map((_, i) => i), extras: { ...extras } }],
    nodes, meshes, accessors, bufferViews: views, buffers: [{ byteLength: offset }],
    materials: [
      { name: 'Roof', pbrMetallicRoughness: { baseColorFactor: [0.25, 0.25, 0.27, 1], metallicFactor: 0, roughnessFactor: 0.9 } },
      { name: 'Wall', pbrMetallicRoughness: { baseColorFactor: [0.82, 0.8, 0.76, 1], metallicFactor: 0, roughnessFactor: 0.95 }, doubleSided: true }],
  };
  const enc = new TextEncoder().encode(JSON.stringify(gltf));
  const jl = (enc.length + 3) & ~3, bl = (offset + 3) & ~3;
  const out = new ArrayBuffer(12 + 8 + jl + 8 + bl);
  const dv = new DataView(out), u8 = new Uint8Array(out);
  dv.setUint32(0, 0x46546c67, true); dv.setUint32(4, 2, true); dv.setUint32(8, out.byteLength, true);
  dv.setUint32(12, jl, true); dv.setUint32(16, 0x4e4f534a, true);
  u8.fill(0x20, 20, 20 + jl); u8.set(enc, 20);
  const bo = 20 + jl;
  dv.setUint32(bo, bl, true); dv.setUint32(bo + 4, 0x004e4942, true);
  let p = bo + 8;
  for (const c of chunks) { u8.set(c, p); p += c.length; }
  return out;
}

// --------------------------------------------------------------------------- plan diagram (aerial + faces + the two taped edges)

const FACE_COLORS = ['#e64a3c', '#33b35a', '#2f7ee0', '#e9c522', '#b64fd0', '#25b9b9', '#f08c2a'];

/** SVG markup, viewBox in the aerial's pixels. Faces are numbered by plane id; tapes are T1 and T2. */
export function planSvg(doc, result = null) {
  const a = doc.aerial;
  if (!a) return null;
  const px = (x, y) => [((x - a.x0) / a.mPerPx), ((a.y0 - y) / a.mPerPx)];
  const planes = result ? result.planes : doc.planes;
  const faces = new Set((doc.fieldConfirm?.faces || []).map((f) => f.planeId));
  let s = `<svg class="mf-svg" viewBox="0 0 ${a.widthPx} ${a.heightPx}" role="img" aria-label="Roof faces and the two taped edges on the 2026 aerial" xmlns="http://www.w3.org/2000/svg">`;
  s += `<image href="${a.file ? `houses/${a.dir || ''}${a.file}` : ''}" width="${a.widthPx}" height="${a.heightPx}"/>`;
  for (const p of planes) {
    const pts = p.polygon.map((c) => px(c[0], c[1]).map((v) => v.toFixed(1)).join(',')).join(' ');
    const col = FACE_COLORS[p.id % FACE_COLORS.length];
    s += `<polygon points="${pts}" fill="${col}" fill-opacity="0.28" stroke="${col}" stroke-width="1.6" stroke-linejoin="round"/>`;
  }
  for (const p of planes) {
    if (!faces.has(p.id)) continue;
    const c = p.polygon.reduce((acc, q) => [acc[0] + q[0] / p.polygon.length, acc[1] + q[1] / p.polygon.length], [0, 0]);
    const [x, y] = px(c[0], c[1]);
    s += `<g class="mf-badge"><circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="9"/><text x="${x.toFixed(1)}" y="${(y + 4).toFixed(1)}" text-anchor="middle">F${p.id + 1}</text></g>`;
  }
  (doc.fieldConfirm?.tapes || []).forEach((t, i) => {
    const e = (result ? result.edges : doc.edges).find((q) => q.id === t.edgeId) || t;
    const A = px(e.a[0], e.a[1]), B = px(e.b[0], e.b[1]);
    s += `<line class="mf-tape" x1="${A[0].toFixed(1)}" y1="${A[1].toFixed(1)}" x2="${B[0].toFixed(1)}" y2="${B[1].toFixed(1)}"/>`;
    s += `<g class="mf-badge mf-tbadge"><rect x="${((A[0] + B[0]) / 2 - 11).toFixed(1)}" y="${((A[1] + B[1]) / 2 - 8).toFixed(1)}" width="22" height="16" rx="4"/><text x="${((A[0] + B[0]) / 2).toFixed(1)}" y="${((A[1] + B[1]) / 2 + 4).toFixed(1)}" text-anchor="middle">T${i + 1}</text></g>`;
  });
  return `${s}</svg>`;
}

// --------------------------------------------------------------------------- the UI

const esc = (t) => String(t ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const compass = (az) => (az === null || az === undefined ? 'flat' : ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'][Math.floor((az + 22.5) / 45) % 8]);
const fmt1 = (x) => (Math.round(x * 10) / 10).toLocaleString('en-US');
const fmtN = (x, d = 0) => x.toLocaleString('en-US', { maximumFractionDigits: d, minimumFractionDigits: d });

/**
 * ctx: { S, toast, selectTab, loadModel(url, opts) -> Promise, onChange() }
 * Owns S.measure = { id, label, doc, tier, field: { gauges, tapes }, result, glbToken }.
 */
export function createMeasureUI(ctx) {
  const { S } = ctx;
  const $ = (id) => document.getElementById(id);
  let blobUrl = null;

  const active = () => !!(S.measure && S.glb && S.measure.glbToken === S.glb);
  const locked = () => active() && S.measure.tier !== TIER_FIELD;

  async function open(h, detailVerified) {
    let doc = null;
    try { doc = await (await fetch(h.measure, { cache: 'no-store' })).json(); } catch (_) { doc = null; }
    if (!doc || !doc.planes) { S.measure = null; render(); return false; }
    doc.aerial = doc.aerial ? { ...doc.aerial, dir: `${h.id}/` } : null;
    S.measure = { id: h.id, label: h.label, doc, tier: TIER_DESK, field: { gauges: {}, tapes: [] }, result: null, glbToken: S.glb, verified: detailVerified || null, deskUrl: h.glb };
    render();
    return true;
  }

  function close() { S.measure = null; render(); }

  function totalsToVerified(t) {
    return { areaM2: t.areaM2, eaveM: t.eaveM, rakeM: t.rakeM, ridgeM: t.ridgeM, hipM: t.hipM, valleyM: t.valleyM, stepFlashingM: t.stepFlashingM, headwallM: t.headwallM };
  }

  async function apply({ gauges, tapes }) {
    const m = S.measure;
    const res = recompute(m.doc, gauges, tapes);
    if (!res.complete) return { ok: false, result: res };
    const glb = buildGlb(m.doc, res, { tier: TIER_FIELD, tierLabel: FIELD_LABEL });
    if (blobUrl) URL.revokeObjectURL(blobUrl);
    blobUrl = URL.createObjectURL(new Blob([glb], { type: 'model/gltf-binary' }));
    m.tier = TIER_FIELD; m.field = { gauges: { ...gauges }, tapes: tapes.map((t) => ({ ...t })) }; m.result = res;
    await ctx.loadModel(blobUrl, { verified: totalsToVerified(res.totals), label: m.label });
    m.glbToken = S.glb;          // the reloaded model is this measurement's model
    S.glb.verified = totalsToVerified(res.totals);
    render();
    ctx.onChange?.();
    return { ok: true, result: res };
  }

  async function revert() {
    const m = S.measure;
    if (!m) return;
    m.tier = TIER_DESK; m.result = null; m.field = { gauges: {}, tapes: [] };
    await ctx.loadModel(m.deskUrl, { verified: m.verified, label: m.label });
    m.glbToken = S.glb;
    render();
    ctx.onChange?.();
  }

  function save() {
    const m = S.measure;
    if (!active() || !m) return null;
    return { id: m.id, tier: m.tier, gauges: m.field.gauges, tapes: m.field.tapes };
  }

  async function load(p) {
    if (!p || !active() || S.measure.id !== p.id || p.tier !== TIER_FIELD) return false;
    const r = await apply({ gauges: p.gauges || {}, tapes: p.tapes || [] });
    return r.ok;
  }

  // ----- banner, chip and form
  function render() {
    const bar = $('measureBar'), chip = $('chipTier');
    const m = active() ? S.measure : null;
    if (bar) bar.hidden = !m;
    if (chip) chip.hidden = !m;
    const pane = $('measurePane');
    if (pane) { pane.hidden = !m; if (!m) pane.innerHTML = ''; }
    if (!m) return;
    const desk = m.tier !== TIER_FIELD;
    const label = desk ? m.doc.measurement.label : FIELD_LABEL;
    if (bar) {
      bar.className = `measure-bar ${desk ? 'tier-desk' : 'tier-field'}`;
      bar.innerHTML = `<div class="mb-head"><span class="mb-tier" data-tier="${m.tier}">${desk ? 'Desk estimate' : 'Field-confirmed'}</span>`
        + `<button type="button" class="btn mb-go" id="mbGo">${desk ? 'Field confirm' : 'Edit readings'}</button></div>`
        + `<p class="mb-label">${esc(label)}</p>`
        + (desk ? '<p class="mb-sub">The List tab shows quantities only. The priced order list unlocks when the field-confirm form is filled.</p>' : '');
      $('mbGo').onclick = () => { ctx.selectTab('list'); $('measurePane')?.scrollIntoView?.({ block: 'start' }); };
    }
    if (chip) {
      chip.className = `chip ${desk ? 'tier-desk' : 'tier-field'}`;
      chip.innerHTML = `<span class="k">Tier</span><span class="v">${desk ? 'Desk estimate' : 'Field-confirmed'}</span>`;
    }
    if (pane) renderForm(pane, m, desk);
  }

  function renderForm(pane, m, desk) {
    const doc = m.doc, fc = doc.fieldConfirm || { faces: [], tapes: [] };
    const g = m.field.gauges, tp = m.field.tapes;
    const s = doc.summary;
    const svg = planSvg(doc, m.result);
    const faceRow = (f) => {
      const v = g[f.planeId] ?? '';
      return `<div class="mf-row"><label for="mfG${f.planeId}"><b>F${f.planeId + 1}</b> ${esc(f.label)} <span class="hint">raster ${fmt1(f.rasterPitchIn12)}/12, ${fmtN(f.areaFt2)} sq ft</span></label>`
        + `<span class="mf-in"><input id="mfG${f.planeId}" data-plane="${f.planeId}" type="number" min="0" max="24" step="0.25" inputmode="decimal" value="${v}" aria-label="Gauge reading for face ${f.planeId + 1}, inches of rise per 12"><span class="hint">/12</span></span></div>`;
    };
    const tapeRow = (t, i) => {
      const ft = tp[i]?.lengthFt;
      const whole = ft != null ? Math.floor(ft + 1e-9) : '';
      const inch = ft != null ? Math.round((ft - Math.floor(ft + 1e-9)) * 12 * 4) / 4 : '';
      return `<div class="mf-row"><label for="mfT${i}ft"><b>T${i + 1}</b> the ${esc(t.type)} marked on the plan <span class="hint">model ${fmt1(t.modelLengthFt)} ft</span></label>`
        + `<span class="mf-in"><input id="mfT${i}ft" data-tape="${i}" data-part="ft" type="number" min="0" step="1" inputmode="numeric" value="${whole}" aria-label="Tape ${i + 1}, feet"><span class="hint">ft</span>`
        + `<input id="mfT${i}in" data-tape="${i}" data-part="in" type="number" min="0" max="11.75" step="0.25" inputmode="decimal" value="${inch}" aria-label="Tape ${i + 1}, inches"><span class="hint">in</span></span></div>`;
    };
    const done = !desk && m.result;
    let summary = '';
    if (done) {
      const r = m.result, t = r.totals;
      summary = `<div class="mf-result" id="mfResult"><p><b>${fmtN(t.squares, 1)} squares</b> (${fmtN(t.areaFt2)} sq ft) after the field readings, against ${fmtN(s.squares, 1)} squares from the 2019 survey. `
        + `Outline scaled ${r.scale.s1.toFixed(3)} along T1 and ${r.scale.s2.toFixed(3)} across.</p>`
        + `<p class="hint">Eaves ${fmtN(t.eaveM / FT_M)} ft · rakes ${fmtN(t.rakeM / FT_M)} ft · ridges ${fmtN(t.ridgeM / FT_M)} ft · hips ${fmtN(t.hipM / FT_M)} ft · valleys ${fmtN(t.valleyM / FT_M)} ft</p></div>`;
    }
    pane.innerHTML = `<section class="mf sf" aria-labelledby="mfTitle">`
      + `<h3 id="mfTitle">Field confirm</h3>`
      + `<p class="mf-label"><span class="mf-tier-pill ${desk ? 'tier-desk' : 'tier-field'}">${desk ? 'Desk estimate' : 'Field-confirmed'}</span> ${esc(desk ? doc.measurement.label : FIELD_LABEL)}</p>`
      + `<p class="hint">${esc(fc.text || '')} The readings replace the raster pitches, rescale the outline, and recompute the area and the line lengths.</p>`
      + (svg ? `<div class="mf-plan" id="mfPlan">${svg}</div>` : '')
      + `<fieldset class="mf-set"><legend>Pitch gauge, inches of rise per 12 in. of run</legend>${fc.faces.map(faceRow).join('')}</fieldset>`
      + `<fieldset class="mf-set"><legend>Tape lengths, ground to ground along the edge</legend>${fc.tapes.map(tapeRow).join('')}</fieldset>`
      + `<div class="mf-msg" id="mfMsg" role="status" aria-live="polite"></div>`
      + `<div class="row mf-btns"><button type="button" class="btn primary" id="mfApply">${done ? 'Apply again' : 'Apply field readings'}</button>`
      + `${done ? '<button type="button" class="btn" id="mfClear">Back to the desk estimate</button>' : ''}</div>${summary}</section>`;
    $('mfApply').onclick = onApply;
    if ($('mfClear')) $('mfClear').onclick = async () => { await revert(); };
    pane.querySelectorAll('input').forEach((i) => i.addEventListener('input', () => { $('mfMsg').textContent = ''; }));
  }

  function readForm() {
    const pane = $('measurePane');
    const gauges = {};
    pane.querySelectorAll('input[data-plane]').forEach((i) => { if (i.value !== '') gauges[Number(i.dataset.plane)] = Number(i.value); });
    const tapes = [];
    (S.measure.doc.fieldConfirm.tapes || []).forEach((t, i) => {
      const ft = feetFromParts(pane.querySelector(`#mfT${i}ft`).value, pane.querySelector(`#mfT${i}in`).value);
      tapes.push({ edgeId: t.edgeId, lengthFt: ft });
    });
    return { gauges, tapes };
  }

  async function onApply() {
    const msg = $('mfMsg');
    const { gauges, tapes } = readForm();
    const fc = S.measure.doc.fieldConfirm;
    const missingFaces = fc.faces.filter((f) => !has(gauges[f.planeId])).map((f) => `F${f.planeId + 1}`);
    const missingTapes = tapes.map((t, i) => (t.lengthFt === null || !(t.lengthFt > 0) ? `T${i + 1}` : null)).filter(Boolean);
    if (missingFaces.length || missingTapes.length) {
      msg.className = 'mf-msg bad';
      msg.textContent = `Still needed: ${[...missingFaces.map((f) => `a gauge reading on ${f}`), ...missingTapes.map((t) => `the ${t} tape length`)].join(', ')}.`;
      return;
    }
    const bad = fc.faces.filter((f) => Number(gauges[f.planeId]) < 0.5 || Number(gauges[f.planeId]) > 24);
    if (bad.length) { msg.className = 'mf-msg bad'; msg.textContent = `A gauge reading must be between 0.5 and 24 in 12 (${bad.map((f) => `F${f.planeId + 1}`).join(', ')}).`; return; }
    const r = await apply({ gauges, tapes });
    if (!r.ok) {
      const w = r.result.warnings;
      msg.className = 'mf-msg bad';
      msg.textContent = w.length ? w.join(' ') : 'These readings could not be applied.';
      return;
    }
    ctx.toast(`Field-confirmed: ${fmtN(r.result.totals.squares, 1)} squares. The priced list is unlocked.`);
  }

  return { open, close, render, locked, active, apply, revert, save, load, recompute, state: () => S.measure };
}

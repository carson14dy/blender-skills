// Missoula measurement tiers in the studio: the desk estimate (from a 2019 survey) and the field-confirmed roof.
//
// A desk estimate loads like any measured house but is labelled, and the List tab shows quantities without prices. The
// field-confirm form (a pitch-gauge reading on every main face and two tape lengths) replaces the raster pitches,
// rescales the outline, recomputes the area and the lines, rebuilds the 3D roof and unlocks the priced list.
//
// `recompute` is a line-for-line port of roofmeasure/mt_field.py (the Python reference); test/measure.test.mjs checks
// the two agree on tests/fixtures/mt/field-cases.json. No DOM in the maths, so it also runs under node.
import { resolveHouseId } from './legacy-names.js';


export const FT_M = 0.3048;
export const SQFT_M2 = FT_M * FT_M;
// One rule for what may be priced (coordinator, 2026-12-09): a quantity is Measured, and so priceable, when its plus-minus meets a tolerance, from ANY source
// (a tape, or a remote method whose sigma was checked against answer keys: `doc.precision[quantityId] = { pct, validated: true, source }`).
// Area within 3%; a line within 6 in or 2% of its total, whichever is larger; a pitch from a gauge, or from a checked method within 0.25 in 12.
// Until then the quantity stays Inferred and unpriced, and the shortfall is shown.
export const TOLERANCE = { areaPct: 3.0, lineInches: 6, linePct: 2.0, pitchIn12: 0.25 };
export function toleranceFor(qid, totalM) {
  if (qid === 'slopedArea') return TOLERANCE.areaPct;
  const m = TOLERANCE.lineInches * 0.0254;
  return totalM > 0 ? Math.max(TOLERANCE.linePct, (100 * m) / totalM) : TOLERANCE.linePct;
}
export const SCALE_MIN = 0.5;           // sanity limit only: outside it the tapes are ignored (a warning, never a block)
export const SCALE_MAX = 2.0;
export const GAUGE_SIGMA_IN12 = 0.25;   // accuracy budget: a pitch gauge reading, 1 sigma, inches per 12
export const DSM_SIGMA_FLOOR_IN12 = 0.3;
export const TAPE_SIGMA_M = 0.01;
export const OUTLINE_SIGMA_M = 0.15;
export const OUTLINE_AFTER_TAPES_M = 0.10;
export const CONFLICT_SIGMAS = 3;
export const LOW_SLOPE_IN12 = 4;
export const STEEP_IN12 = 7;
export const VALUE_LABELS = {
  Draft: 'from the outline only (footprint or traced outline), nothing fitted',
  Inferred: 'fitted from public data (the desk estimate)',
  Measured: 'entered by the owner with a gauge or a tape on site, or recomputed from those entries; only Measured values may price',
  Illustrative: 'the 3D look only, not a quantity',
};
export const CREDITS = 'Aerial: City of Missoula 2026. Lidar surface: Montana State Library 2019 (3-ft). Footprints: Montana State Library. Parcel and building record: Montana State Library cadastral. Not a survey.';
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
  const conflicts = [];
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
      warnings.push(`A taped length is far from the model (scale ${s1.toFixed(2)} along, ${s2.toFixed(2)} across): check that the right edge was taped. The tapes were not used to rescale the outline.`);
      s1 = s2 = 1;
    } else {
      sc.applied = true;
      [[hyp(vA[0], vA[1]), s1], [hyp(vB[0], vB[1]), s2]].forEach(([L, sx], k) => {
        const sig = OUTLINE_SIGMA_M / Math.max(L, 1e-9);
        if (Math.abs(sx - 1) > CONFLICT_SIGMAS * sig) {
          conflicts.push({ what: `tape ${k + 1}`, scale: sx, limit: CONFLICT_SIGMAS * sig,
            text: `Tape ${k + 1} is ${(100 * (sx - 1)).toFixed(1)}% away from the model; the desk outline is good to about ${(100 * sig).toFixed(1)}% there (3 sigma ${(300 * sig).toFixed(1)}%). Applied as typed; check the taped edge.` });
        }
      });
    }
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
      // the face's own plane, z = a x + b y + c: eave anchor fixed, tilted to the working pitch. buildGlb makes every corner lie on it.
      eq: d1.get(pid) === null ? [0, 0, zOld[k0]]
        : [-t * d1.get(pid)[0], -t * d1.get(pid)[1], zOld[k0] + t * (poly[k0][0] * d1.get(pid)[0] + poly[k0][1] * d1.get(pid)[1])],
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
  // fusion: the gauge and the DSM fit are two observations of one pitch. The owner's reading is the working value; the pair gives the
  // cross-check, the post-fit sigma and the conflict test.
  const fused = {};
  newPlanes.forEach((np, i) => {
    const p = doc.planes[i];
    if (!np.gauged) return;
    const se = p.pitchFit?.pitchSeDeg;
    const sd = Math.max(DSM_SIGMA_FLOOR_IN12, se ? 12 * (1 + Math.tan(rad(p.pitchDeg)) ** 2) * rad(2 * se) : 0);
    const g = Number(gauges[p.id]);
    const w1 = 1 / GAUGE_SIGMA_IN12 ** 2, w2 = 1 / sd ** 2;
    fused[p.id] = { gaugeIn12: g, dsmIn12: p.pitchIn12, dsmSigmaIn12: sd, gaugeSigmaIn12: GAUGE_SIGMA_IN12, fusedIn12: (g * w1 + p.pitchIn12 * w2) / (w1 + w2), fusedSigmaIn12: Math.sqrt(1 / (w1 + w2)) };
    const lim = CONFLICT_SIGMAS * hyp(GAUGE_SIGMA_IN12, sd);
    if (Math.abs(g - p.pitchIn12) > lim) {
      conflicts.push({ what: `face ${p.id + 1}`, planeId: p.id, gauge: g, dsm: p.pitchIn12, limit: lim,
        text: `Face ${p.id + 1}: gauge ${g.toFixed(2)} in 12 against ${p.pitchIn12.toFixed(2)} from the 2019 survey, ${Math.abs(g - p.pitchIn12).toFixed(2)} apart (3 sigma is ${lim.toFixed(2)}). Applied as read; check the gauge and the face.` });
    }
  });
  const planTotal = newPlanes.reduce((a, p) => a + p.planAreaM2, 0);
  const openM = newEdges.filter((e) => ['eave', 'rake', 'top'].includes(e.type)).reduce((a, e) => a + hyp(e.b[0] - e.a[0], e.b[1] - e.a[1]), 0);
  const outlinePct = (100 * openM * (sc.applied ? OUTLINE_AFTER_TAPES_M : 0.3)) / planTotal;
  let pitchSum = 0;
  const perPlane = newPlanes.map((np, i) => {
    const p = doc.planes[i];
    let pm, src;
    if (np.gauged) { pm = 2 * GAUGE_SIGMA_IN12; src = 'gauge'; } else {
      const se = p.pitchFit?.pitchSeDeg || 0;
      let tolDeg = Math.max(1, 2 * se);
      if ((p.pitchFit?.cells ?? 99) < 30) tolDeg = Math.max(tolDeg, deg(0.5 / 12 / (1 + (np.pitchIn12 / 12) ** 2)));   // a face fitted to few cells: at least 0.5 in 12
      pm = 12 * (1 + Math.tan(rad(np.pitchDeg)) ** 2) * rad(tolDeg); src = 'desk';
    }
    const dth = pm / 12 / (1 + (np.pitchIn12 / 12) ** 2);
    pitchSum += np.areaM2 * Math.tan(rad(np.pitchDeg)) * dth;
    return { id: np.id, pitchPmIn12: pm, source: src };
  });
  const pitchPct = (100 * pitchSum) / Math.max(areaM2, 1e-9);
  const areaPct = hyp(outlinePct, pitchPct);
  const uncertainty = { areaPct, outlinePct, pitchPct, areaSquaresPm: (totals.squares * areaPct) / 100, perPlane, tapeSigmaM: TAPE_SIGMA_M };
  const lows = newPlanes.filter((np) => np.pitchIn12 >= 2 && np.pitchIn12 < LOW_SLOPE_IN12).map((np) => np.id);
  const rules = {
    lowSlopeUnderlayment: lows.length > 0, lowSlopePlanes: lows,
    steepChargeUnknown: newPlanes.filter((np, i) => Math.abs(np.pitchIn12 - STEEP_IN12) <= perPlane[i].pitchPmIn12).map((np) => np.id),
    steepCharge: newPlanes.filter((np, i) => np.pitchIn12 - perPlane[i].pitchPmIn12 > STEEP_IN12).map((np) => np.id),
  };
  return { planes: newPlanes, edges: newEdges, totals, scale: sc, warnings, conflicts, fused, uncertainty, rules, complete };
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
  // Planar faces. Each face keeps its own plane (eave line fixed, tilted to the working pitch). A corner shared by faces is the exact
  // intersection of their planes: two faces slide the corner along the plan projection of their crossing line, three or more are solved
  // together, and only where they do not meet in one point (or the move is over 0.75 m) is it a least-squares point, which is counted in
  // the glb extras as approxCorners. Without this the shared corners were averaged and the faces came out up to 13 mm off plane.
  const cornerPlanes = new Map();
  doc.planes.forEach((p, pi) => p.polygon.forEach((c) => { const k = keyOf(c); if (!cornerPlanes.has(k)) cornerPlanes.set(k, new Set()); cornerPlanes.get(k).add(pi); }));
  const zAt = (eq, x, y) => eq[0] * x + eq[1] * y + eq[2];
  let approxCorners = 0;
  const fixed = new Map();
  const solveCorner = (k, x, y) => {
    if (fixed.has(k)) return fixed.get(k);
    const ids = [...cornerPlanes.get(k)];
    const eqs = ids.map((i) => result.planes[i].eq);
    let out;
    if (ids.length === 1) out = [x, y, zAt(eqs[0], x, y)];
    else {
      let sol = null;
      if (ids.length >= 3) {
        // normal equations of  a x + b y - z = -c  over all faces
        const M = [[0, 0, 0], [0, 0, 0], [0, 0, 0]], r = [0, 0, 0];
        for (const e of eqs) { const row = [e[0], e[1], -1]; for (let i = 0; i < 3; i++) { for (let j = 0; j < 3; j++) M[i][j] += row[i] * row[j]; r[i] += row[i] * -e[2]; } }
        const det = M[0][0] * (M[1][1] * M[2][2] - M[1][2] * M[2][1]) - M[0][1] * (M[1][0] * M[2][2] - M[1][2] * M[2][0]) + M[0][2] * (M[1][0] * M[2][1] - M[1][1] * M[2][0]);
        if (Math.abs(det) > 1e-9) {
          const cof = (i, j) => { const m = [0, 1, 2].filter((q) => q !== i), n = [0, 1, 2].filter((q) => q !== j); return ((i + j) % 2 ? -1 : 1) * (M[m[0]][n[0]] * M[m[1]][n[1]] - M[m[0]][n[1]] * M[m[1]][n[0]]); };
          sol = [0, 1, 2].map((i) => (cof(0, i) * r[0] + cof(1, i) * r[1] + cof(2, i) * r[2]) / det);
        }
      }
      if (!sol) {
        const dx = eqs[0][0] - eqs[1][0], dy = eqs[0][1] - eqs[1][1], rhs = eqs[1][2] - eqs[0][2], n2 = dx * dx + dy * dy;
        if (n2 > 1e-12) { const t = ((dx * x + dy * y) - rhs) / n2; const nx = x - dx * t, ny = y - dy * t; sol = [nx, ny, zAt(eqs[0], nx, ny)]; }
      }
      const resid = sol ? Math.max(...eqs.map((e) => Math.abs(zAt(e, sol[0], sol[1]) - sol[2]))) : Infinity;
      if (!sol || Math.hypot(sol[0] - x, sol[1] - y) > 0.75) {
        approxCorners++;
        out = [x, y, eqs.reduce((a, e) => a + zAt(e, x, y), 0) / eqs.length];
      } else {
        if (resid > 1e-6) approxCorners++;
        out = sol;
      }
    }
    fixed.set(k, out);
    return out;
  };
  const planar = result.planes.map((np, pi) => ({ ...np, polygon: doc.planes[pi].polygon.map((c, i) => solveCorner(keyOf(c), np.polygon[i][0], np.polygon[i][1])) }));
  planar.forEach((np, pi) => {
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
    scene: 0, scenes: [{ name: 'House', nodes: nodes.map((_, i) => i), extras: { ...extras, approxCorners } }],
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
const fmt1 = (x) => (Math.round(x * 10) / 10).toLocaleString('en-US');
const fmtN = (x, d = 0) => x.toLocaleString('en-US', { maximumFractionDigits: d, minimumFractionDigits: d });
const badge = (label) => `<span class="vl vl-${label.toLowerCase()}" title="${esc(VALUE_LABELS[label] || '')}">${label}</span>`;

/**
 * ctx: { S, toast, selectTab, loadModel(url, opts) -> Promise, onChange() }
 * Owns S.measure = { id, label, doc, tier, field: { gauges, tapes }, result, glbToken, entries, log, version }.
 * Owner entries are kept apart from the fitted roof: a new pipeline run replaces roof.json, never the entries.
 */
export function createMeasureUI(ctx) {
  const { S } = ctx;
  const $ = (id) => document.getElementById(id);
  let blobUrl = null;

  const active = () => !!(S.measure && S.glb && S.measure.glbToken === S.glb);
  const locked = () => active() && S.measure.tier !== TIER_FIELD;
  /** A precision method's result for this roof: { quantityId: { pct, validated: true, source } }. Only a validated one counts (checked against answer keys). */
  function setPrecision(p) {
    if (!active()) return false;
    S.measure.doc.precision = p || undefined;
    render();
    ctx.onChange?.();
    return true;
  }
  const desk = () => active() && S.measure.tier !== TIER_FIELD;
  /** Prices stay locked until at least one quantity has met its tolerance (see TOLERANCE); lines that have not are left out of the total one by one. */
  const priceLocked = () => active() && S.measure.lock && Object.keys(unmeasured()).length === Object.keys(SLOT_Q).length;

  async function open(h, detailVerified) {
    let doc = null;
    try { doc = await (await fetch(h.measure, { cache: 'no-store' })).json(); } catch (_) { doc = null; }
    if (!doc || !doc.planes) { S.measure = null; render(); return false; }
    doc.aerial = doc.aerial ? { ...doc.aerial, dir: `${h.id}/` } : null;
    S.measure = { id: h.id, label: h.label, doc, formOpen: false, banner: h.banner !== false, lock: h.priceLock !== false, tier: TIER_DESK, field: { gauges: {}, tapes: [] }, result: null, glbToken: S.glb, verified: detailVerified || null, deskUrl: h.glb, entries: [], log: [], version: 0 };
    render();
    return true;
  }

  function close() { S.measure = null; render(); }

  const totalsToVerified = (t) => ({ areaM2: t.areaM2, eaveM: t.eaveM, rakeM: t.rakeM, ridgeM: t.ridgeM, hipM: t.hipM, valleyM: t.valleyM, stepFlashingM: t.stepFlashingM, headwallM: t.headwallM });

  /** One validation-log entry: desk against measured, per value (area, each face pitch, each tape). Over 8 to 10 jobs these are the real error bars. */
  function logEntry(m, res, gauges, tapes) {
    const doc = m.doc, ds = doc.summary;
    const faces = doc.planes.filter((p) => gauges[p.id] != null).map((p) => ({ planeId: p.id, deskIn12: p.pitchIn12, measuredIn12: Number(gauges[p.id]), diffIn12: Number(gauges[p.id]) - p.pitchIn12 }));
    const tp = (doc.fieldConfirm?.tapes || []).map((t, i) => ({ edgeId: t.edgeId, type: t.type, deskFt: t.modelLengthFt, measuredFt: tapes[i]?.lengthFt ?? null, diffPct: tapes[i]?.lengthFt ? (100 * (tapes[i].lengthFt - t.modelLengthFt)) / t.modelLengthFt : null }));
    return {
      at: new Date().toISOString().replace(/\.\d{3}Z$/, 'Z'), version: m.version, house: m.id, profile: doc.profile, generator: doc.generator,
      area: { deskSquares: ds.squares, deskPlusMinus: ds.areaRange.plusMinusFt2 / 100, measuredSquares: res.totals.squares, measuredPlusMinus: res.uncertainty.areaSquaresPm, diffPct: (100 * (res.totals.squares - ds.squares)) / ds.squares },
      faces, tapes: tp, conflicts: res.conflicts.map((c) => c.what),
    };
  }

  async function apply({ gauges, tapes }) {
    const m = S.measure;
    const res = recompute(m.doc, gauges, tapes);
    if (!res.complete) return { ok: false, result: res };
    const glb = buildGlb(m.doc, res, { tier: TIER_FIELD, tierLabel: FIELD_LABEL });
    if (blobUrl) URL.revokeObjectURL(blobUrl);
    blobUrl = URL.createObjectURL(new Blob([glb], { type: 'model/gltf-binary' }));
    m.version += 1;
    m.formOpen = true;   // readings come from the form, so it stays open
    m.tier = TIER_FIELD; m.field = { gauges: { ...gauges }, tapes: tapes.map((t) => ({ ...t })) }; m.result = res;
    const faceAz = Object.fromEntries(m.doc.planes.map((p) => [p.id, p.azimuthDeg]));
    m.entries.push({ v: m.version, at: new Date().toISOString().replace(/\.\d{3}Z$/, 'Z'), gauges: { ...gauges }, faceAzimuthDeg: faceAz, tapes: tapes.map((t) => ({ ...t })), source: 'owner' });
    m.log.push(logEntry(m, res, gauges, tapes));
    await ctx.loadModel(blobUrl, { verified: totalsToVerified(res.totals), label: m.label });
    m.glbToken = S.glb;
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

  /** Saved in the project file: the owner entries (versioned, with the facing of each face so they survive a re-run of the pipeline) and the validation log. */
  function save() {
    const m = S.measure;
    if (!active() || !m) return null;
    return { id: m.id, tier: m.tier, version: m.version, gauges: m.field.gauges, tapes: m.field.tapes, entries: m.entries, validationLog: m.log };
  }

  async function load(p) {
    if (!p || !active() || S.measure.id !== resolveHouseId(p.id)) return false;   // a project saved under the old house id still applies
    const m = S.measure;
    m.entries = p.entries || []; m.log = p.validationLog || []; m.version = p.version || m.entries.length;
    if (p.tier !== TIER_FIELD) return true;
    // match saved readings to the faces of THIS roof.json by facing (a new pipeline run may number the planes differently)
    const last = m.entries[m.entries.length - 1];
    const gauges = {};
    const unmatched = [];
    for (const [id, g] of Object.entries(p.gauges || {})) {
      const az = last?.faceAzimuthDeg?.[id];
      let plane = m.doc.planes.find((q) => String(q.id) === String(id) && (az == null || q.azimuthDeg == null || Math.abs(((q.azimuthDeg - az) + 180) % 360 - 180) < 10));
      if (!plane && az != null) plane = m.doc.planes.find((q) => q.azimuthDeg != null && Math.abs(((q.azimuthDeg - az) + 180) % 360 - 180) < 10);
      if (plane) gauges[plane.id] = g; else unmatched.push(id);
    }
    const prevLog = m.log, prevEntries = m.entries;
    const r = await apply({ gauges, tapes: p.tapes || [] });
    m.log = prevLog; m.entries = prevEntries;          // re-applying must not add a new entry: owner entries are never rewritten
    m.unmatched = unmatched;
    return r.ok;
  }

  // ----- what each List line is worth: label, range, and what to do
  const LINE_PM_FRAC = { eave: 0.25, rake: 0.25, ridge: 0.4, hip: 0.4, valley: 0.6, ridgehip: 0.15 };
  function pctFor(qid) {
    const m = S.measure;
    if (m.tier === TIER_FIELD && m.result) {
      const u = m.result.uncertainty;
      if (qid === 'slopedArea') return u.areaPct;
      const type = qid.replace('line-', '');
      const types = type === 'ridgehip' ? ['ridge', 'hip'] : [type];
      const es = m.result.edges.filter((e) => types.includes(e.type));
      const n = Math.max(1, es.length);
      const tot = es.reduce((a, e) => a + e.lengthM, 0);
      // end points alone are not the error of a line: the accuracy study found a desk fit moves ridge and valley by tens of percent with the raster grid
      // and trades ridge for hip, so the share of the total is a floor (same as mt_export.LINE_PM_FRAC)
      return tot > 0 ? Math.max((100 * Math.sqrt(n) * 0.14) / tot, 100 * (LINE_PM_FRAC[type] ?? 0.25)) : null;
    }
    const q = m.doc.quantities?.find((x) => x.id === qid);
    return q && q.value ? (100 * q.plusMinus) / q.value : null;
  }
  /** {measured, pct, tolPct, source, shortfall} for one quantity id ('slopedArea', 'line-eave'...), from the field result or the desk file. */
  function quantityStatus(qid) {
    const m = S.measure;
    const pre = m.doc.precision?.[qid];
    const field = m.tier === TIER_FIELD && m.result;
    let totalM = null;
    if (qid.startsWith('line-')) {
      const types = qid === 'line-ridgehip' ? ['ridge', 'hip'] : [qid.replace('line-', '')];
      totalM = (m.result?.edges || []).filter((e) => types.includes(e.type)).reduce((a, e) => a + e.lengthM, 0)
        || (m.doc.quantities?.find((x) => x.id === qid)?.value ?? 0) * FT_M;
    }
    const tolPct = toleranceFor(qid, totalM);
    let pct = pctFor(qid), source = field ? 'gauges and tapes on site' : 'the desk estimate';
    if (pre?.validated && pre.pct != null && pre.pct < (pct ?? Infinity)) { pct = pre.pct; source = pre.source || 'a precision method checked against answer keys'; }
    const measured = pct != null && pct <= tolPct;
    const name = qid === 'slopedArea' ? 'area' : qid.replace('line-', '');
    return { measured, pct, tolPct, source, shortfall: measured ? null : `${name} ±${pct == null ? '?' : pct.toFixed(1)}%, needs ±${tolPct.toFixed(1)}%${qid === 'slopedArea' ? ': add the tapes or use the precision outline' : ': tape every piece of it, or use the precision outline'}` };
  }
  /** Slots of the List whose quantities have not met the tolerance, with the shortfall: those lines are shown, not priced. */
  function unmeasured() {
    if (!active() || !S.measure.lock) return {};   // a project with `priceLock: false` in houses/index.json prices every line from its quantities, like the other projects
    const out = {};
    for (const [slot, qs] of Object.entries(SLOT_Q)) {
      const bad = qs.map(quantityStatus).filter((st) => !st.measured);
      if (bad.length) out[slot] = `Not Measured yet: ${bad.map((b) => b.shortfall).join('; ')}. Left out of the total.`;
    }
    return out;
  }
  const SLOT_Q = { covering: ['slopedArea'], underlayment: ['slopedArea'], iceWater: ['slopedArea'], ridgeCap: ['line-ridgehip'], starter: ['line-eave', 'line-rake'], dripEdge: ['line-eave', 'line-rake'], valley: ['line-valley'], ridgeVent: ['line-ridge'] };

  function lineLabel(slot) {
    if (!active() || !S.measure.lock) return null;   // the List shows no per-line tier label when nothing is locked; the report keeps every range
    const m = S.measure, qs = SLOT_Q[slot];
    if (!qs) return null;
    const stat0 = qs.map(quantityStatus);
    const pcts = stat0.map((x) => x.pct).filter((v) => v != null);
    const pct = pcts.length ? Math.max(...pcts) : null;
    // After a field confirm only what the readings actually measured is Measured: the area (gauges plus the tape-rescaled outline). A line length
    // is still the desk fit's line on a rescaled outline (nobody taped the ridge or the valley), so it stays Inferred, and a value in CONFLICT
    // (applied as entered, warnings never block) is never Measured.
    const isArea = qs.every((q) => q === 'slopedArea');
    const conflict = !!(m.tier === TIER_FIELD && m.result?.conflicts?.length);
    const stat = qs.map(quantityStatus);
    const label = stat.every((x) => x.measured) && !conflict ? 'Measured' : 'Inferred';
    const pc = pct != null ? ` ± ${pct.toFixed(1)}%` : '';
    return { label, pct, text: label === 'Measured' ? `Measured${pc}`
      : m.tier !== TIER_FIELD ? `Inferred${pc}, measure on site, not in any total`
        : conflict && stat.every((x) => x.measured) ? `Inferred${pc}, CONFLICT applied as entered, not Measured`
          : `Inferred${pc}, ${stat.find((x) => !x.measured)?.shortfall || 'not measured'}` };
  }

  function currentRules() {
    const m = S.measure;
    if (m.tier === TIER_FIELD && m.result) return m.result.rules;
    const ids = (m.doc.takeoffRules || []).map((r) => r.id);
    return { lowSlopeUnknown: (m.doc.takeoffRules || []).find((r) => r.id === 'low-slope-underlayment-unknown')?.planes || [],
      lowSlopeUnderlayment: ids.includes('low-slope-underlayment'), lowSlopePlanes: (m.doc.takeoffRules || []).find((r) => r.id === 'low-slope-underlayment')?.planes || [],
      steepChargeUnknown: (m.doc.takeoffRules || []).find((r) => r.id === 'steep-charge-unknown')?.planes || [], steepCharge: (m.doc.takeoffRules || []).find((r) => r.id === 'steep-charge')?.planes || [] };
  }
  const LOW_TEXT = (m) => (m.doc.takeoffRules || []).find((r) => r.id === 'low-slope-underlayment')?.text
    || 'Pitch under 4 in 12: low-slope underlayment. Two layers of underlayment (IRC R905.1.1), or ice and water over the whole deck, as the shingle maker requires.';

  function lineWarnings(slot) {
    if (!active()) return [];
    const m = S.measure, r = currentRules(), out = [];
    if (slot === 'underlayment' && r.lowSlopeUnknown?.length && m.tier !== TIER_FIELD) out.push((m.doc.takeoffRules || []).find((x) => x.id === 'low-slope-underlayment-unknown')?.text
      || 'The pitch range includes 4 in 12: one layer of underlayment at 4 in 12 or more, two layers under it. Unknown until gauged.');
    if (slot === 'underlayment' && r.lowSlopeUnderlayment) out.push(m.tier === TIER_FIELD ? `${LOW_TEXT(m)} The list below counts two layers.` : `${LOW_TEXT(m)} Counted as one layer here until a gauge confirms the pitch.`);
    if ((slot === 'covering' || slot === 'ridgeCap') && r.steepChargeUnknown.length) out.push(`Steep-charge tier: unknown. The pitch range of face ${r.steepChargeUnknown.map((i) => i + 1).join(', ')} includes 7 in 12; gauge it.`);
    if (slot === 'covering' && m.tier === TIER_FIELD && m.result?.conflicts.length) out.push(`CONFLICT: ${m.result.conflicts.map((c) => c.text).join(' ')}`);
    return out;
  }
  /** Counted items and flashing for the List, from roof.json: penetrations (owner photo counts, to confirm on the roof), step and headwall flashing
   *  from the geometry (0 when the geometry says 0), box vents and the ridge vent (unknown: nothing in the data says what a 2022 roof has). */
  function extraLines() {
    if (!active()) return [];
    const m = S.measure, doc = m.doc, out = [];
    const pen = (k) => (doc.penetrations || []).find((p) => p.kind === k && p.count != null);
    const rows = [['pipe', 'Pipe boots'], ['chimney', 'Chimney flashing kits'], ['flue', 'Flue collars']];
    for (const [k, label] of rows) { const p = pen(k); out.push({ label, value: p ? String(p.count) : 'unknown', note: p ? `(${p.note})` : '(no count in the data)' }); }
    const tot = m.tier === TIER_FIELD && m.result ? { step: m.result.totals.stepFlashingM, head: m.result.totals.headwallM }
      : { step: doc.summary.edgeTotals.step_flashing?.lengthM ?? 0, head: doc.summary.edgeTotals.headwall?.lengthM ?? 0 };
    out.push({ label: 'Step flashing', value: `${(tot.step / FT_M).toFixed(1)} ft`, note: tot.step === 0 ? '(the geometry has no roof-to-wall step)' : '(from the geometry; confirm on the roof)' });
    out.push({ label: 'Headwall flashing', value: `${(tot.head / FT_M).toFixed(1)} ft`, note: tot.head === 0 ? '(the geometry has no headwall)' : '(from the geometry; confirm on the roof)' });
    out.push({ label: 'Box vents', value: 'unknown', note: '(the survey cannot see them; count on the roof)' });
    out.push({ label: 'Ridge vent', value: 'unknown', note: `(not a length here: ${doc.givenFacts?.reroofYear ? `the roof was redone in ${doc.givenFacts.reroofYear}, so ` : ''}check what is installed before ordering one)` });
    return out;
  }
  const lowSlope = () => active() && S.measure.tier === TIER_FIELD && !!currentRules().lowSlopeUnderlayment;

  const creditText = () => (active() ? S.measure.doc.credits || CREDITS : null);
  function drawCredit(c2d, w, h) {
    const t = creditText();
    if (!t) return;
    const fs = Math.max(11, Math.round(h / 70));
    c2d.save();
    c2d.font = `500 ${fs}px system-ui, sans-serif`;
    const pad = fs * 0.5, wrap = [];
    let line = '';
    for (const word of t.split(' ')) { if (c2d.measureText(`${line} ${word}`).width > w - 4 * pad) { wrap.push(line); line = word; } else line = line ? `${line} ${word}` : word; }
    wrap.push(line);
    const bh = wrap.length * fs * 1.3 + pad * 1.5;
    c2d.fillStyle = 'rgba(15,19,24,0.72)'; c2d.fillRect(0, h - bh, w, bh);
    c2d.fillStyle = '#fff';
    wrap.forEach((l, i) => c2d.fillText(l, pad * 2, h - bh + pad + (i + 1) * fs * 1.2));
    c2d.restore();
  }

  // ----- banner, chip, credit line and form
  function render() {
    const bar = $('measureBar'), chip = $('chipTier');
    const m = active() ? S.measure : null;
    if (bar) bar.hidden = !(m && m.banner);   // `banner: false` in houses/index.json: no tier banner and no TIER chip, like the other projects
    if (chip) chip.hidden = !(m && m.banner);
    const pane = $('measurePane');
    if (pane) { pane.hidden = !m; if (!m) pane.innerHTML = ''; }
    if (!m) return;
    const isDesk = m.tier !== TIER_FIELD;
    const label = isDesk ? m.doc.measurement.label : FIELD_LABEL;
    if (bar) {
      bar.className = `measure-bar ${isDesk ? 'tier-desk' : 'tier-field'}`;
      bar.innerHTML = `<div class="mb-head"><span class="mb-tier" data-tier="${m.tier}">${isDesk ? 'Desk estimate' : 'Field-confirmed'}</span>`
        + `<button type="button" class="btn mb-go" id="mbGo">${isDesk ? 'Field confirm' : 'Edit readings'}</button></div>`
        + `<p class="mb-label">${esc(label)}</p>`
        + `<p class="mb-sub">${isDesk ? `${badge('Inferred')} The List tab shows quantities only. The priced order list unlocks when the field-confirm form is filled.` : `${badge('Measured')} Prices are unlocked.`} 3D view: ${badge('Illustrative')}</p>`;
      $('mbGo').onclick = () => openForm();
    }
    if (chip) {
      chip.className = `chip ${isDesk ? 'tier-desk' : 'tier-field'}`;
      chip.innerHTML = `<span class="k">Tier</span><span class="v">${isDesk ? 'Desk estimate' : 'Field-confirmed'}</span>`;
    }
    if (pane) (m.formOpen ? renderForm : renderClosed)(pane, m, isDesk);
  }

  /** The form opens when the user asks (the banner's button or this one), never on its own: opening a project only moves the camera, like the others. */
  function openForm() {
    if (!active()) return;
    S.measure.formOpen = true;
    render();
    ctx.selectTab('list');
    $('measurePane')?.scrollIntoView?.({ block: 'start' });
  }

  function renderClosed(pane, m, isDesk) {
    pane.innerHTML = `<section class="mf mf-closed sf" aria-labelledby="mfTitle"><h3 id="mfTitle">Field confirm</h3>`
      + `<p class="hint">${isDesk ? (m.lock ? 'A pitch gauge reading on each face and two tape lengths turn this desk estimate into a measured one and unlock the priced list. Open the form when you are on the roof.' : 'Optional. A pitch gauge reading on each face and two tape lengths tighten the area, pitch and line lengths of this desk estimate. Open the form when you are on the roof.') : 'Field readings are applied.'}</p>`
      + `<div class="row mf-btns"><button type="button" class="btn primary" id="mfOpen">Field confirm</button></div></section>`;
    $('mfOpen').onclick = () => openForm();
  }

  const q = (m, id) => m.doc.quantities?.find((x) => x.id === id);
  const pmText = (v, pm, d = 1) => `${fmtN(v, d)} ± ${fmtN(pm, d)}`;

  function renderForm(pane, m, isDesk) {
    const doc = m.doc, fc = doc.fieldConfirm || { faces: [], tapes: [] };
    const g = m.field.gauges, tp = m.field.tapes;
    const res = m.result;
    const svg = planSvg(doc, res);
    const weak = {};
    for (const f of doc.flags || []) if (f.planes && /weak|rms|unfitted|tree/.test(f.code)) for (const id of f.planes) (weak[id] = weak[id] || []).push(f.message);
    const faceRow = (f) => {
      const v = g[f.planeId] ?? '';
      const pq = q(m, `pitch-${f.planeId}`);
      const meas = res ? res.planes.find((p) => p.id === f.planeId) : null;
      const unc = res ? res.uncertainty.perPlane.find((p) => p.id === f.planeId) : null;
      const fz = res?.fused?.[f.planeId];
      const conflict = res?.conflicts.find((c) => c.planeId === f.planeId);
      return `<div class="mf-row" data-face="${f.planeId}"><label for="mfG${f.planeId}"><b>F${f.planeId + 1}</b> ${esc(f.label)} <span class="hint">${fmtN(f.areaFt2)} sq ft${doc.planes[f.planeId]?.givenTag ? ` · ${esc(doc.planes[f.planeId].givenTag.role)}` : ''}</span>`
        + `<span class="hint">${badge('Inferred')} ${pq ? pmText(pq.value, pq.plusMinus, 2) : fmt1(f.rasterPitchIn12)}/12 from the 2019 raster${meas ? ` · ${badge('Measured')} ${pmText(meas.pitchIn12, unc.pitchPmIn12, 2)}/12${fz ? ` (fit with the survey ${fmtN(fz.fusedIn12, 2)} ± ${fmtN(2 * fz.fusedSigmaIn12, 2)})` : ''}` : ` · ${badge('Measured')} unknown`}</span>`
        + `${(weak[f.planeId] || []).map((t) => `<span class="mf-inline">${esc(t)}</span>`).join('')}${conflict ? `<span class="mf-inline mf-conflict">CONFLICT: ${esc(conflict.text)}</span>` : ''}</label>`
        + `<span class="mf-in"><input id="mfG${f.planeId}" data-plane="${f.planeId}" type="number" min="0" max="24" step="0.25" inputmode="decimal" value="${v}" aria-label="Gauge reading for face ${f.planeId + 1}, inches of rise per 12"><span class="hint">/12</span></span></div>`;
    };
    const tapeRow = (t, i) => {
      const ft = tp[i]?.lengthFt;
      const whole = ft != null ? Math.floor(ft + 1e-9) : '';
      const inch = ft != null ? Math.round((ft - Math.floor(ft + 1e-9)) * 12 * 4) / 4 : '';
      const conflict = res?.conflicts.find((c) => c.what === `tape ${i + 1}`);
      return `<div class="mf-row"><label for="mfT${i}ft"><b>T${i + 1}</b> the ${esc(t.type)} marked on the plan <span class="hint">${badge('Inferred')} ${fmt1(t.modelLengthFt)} ft in the model · ${badge('Measured')} ${ft != null ? `${fmtFtIn(ft)} ± ${fmtN(TAPE_SIGMA_M / FT_M * 12, 1)} in` : 'unknown'}</span>${conflict ? `<span class="mf-inline mf-conflict">CONFLICT: ${esc(conflict.text)}</span>` : ''}</label>`
        + `<span class="mf-in"><input id="mfT${i}ft" data-tape="${i}" data-part="ft" type="number" min="0" step="1" inputmode="numeric" value="${whole}" aria-label="Tape ${i + 1}, feet"><span class="hint">ft</span>`
        + `<input id="mfT${i}in" data-tape="${i}" data-part="in" type="number" min="0" max="11.75" step="0.25" inputmode="decimal" value="${inch}" aria-label="Tape ${i + 1}, inches"><span class="hint">in</span></span></div>`;
    };
    // desk against measured, side by side
    const area = q(m, 'slopedArea');
    const row = (label, deskV, deskPm, measV, measPm, unit, d = 1, fieldLabel = 'Measured') => `<tr><th scope="row">${esc(label)}</th><td>${badge('Inferred')} ${pmText(deskV, deskPm, d)} ${unit}</td><td>${measV != null ? `${badge(fieldLabel)} ${pmText(measV, measPm, d)} ${unit}${fieldLabel === 'Inferred' ? ' (rescaled, not measured)' : ''}` : `${badge('Measured')} unknown`}</td></tr>`;
    let rows = row('Roof area', area.value, area.plusMinus, res ? res.totals.squares : null, res ? res.uncertainty.areaSquaresPm : null, 'squares');
    const lineRows = [['eave', 'eaveM', 'Eaves'], ['rake', 'rakeM', 'Rakes'], ['ridge', 'ridgeM', 'Ridges'], ['valley', 'valleyM', 'Valleys']];
    for (const [t, key, lab] of lineRows) {
      const lq = q(m, `line-${t}`);
      if (!lq) continue;
      const n = Math.max(1, res ? res.edges.filter((e) => e.type === t).length : 1);
      const totFt = res ? res.totals[key] / FT_M : null;
      rows += row(lab, lq.value, lq.plusMinus, totFt, res ? Math.max((Math.sqrt(n) * 0.14) / FT_M, totFt * (LINE_PM_FRAC[t] ?? 0.25)) : null, 'ft', 1, 'Inferred');
    }
    const rules = currentRules();
    const ruleLines = [];
    if (rules.lowSlopeUnderlayment) ruleLines.push(`<li class="mf-rule"><b>Low-slope underlayment</b> (face ${rules.lowSlopePlanes.map((i) => i + 1).join(', ')}): ${esc(LOW_TEXT(m))} ${isDesk ? 'Shown as a flag now; the List counts two layers once the roof is field-confirmed.' : 'The List below counts two layers.'}</li>`);
    if (rules.steepChargeUnknown.length) ruleLines.push(`<li class="mf-rule"><b>Steep-charge tier: unknown.</b> The pitch range of face ${rules.steepChargeUnknown.map((i) => i + 1).join(', ')} includes 7 in 12. It stays unknown until a gauge reading settles it.</li>`);
    if (rules.steepCharge.length) ruleLines.push(`<li class="mf-rule"><b>Steep charge applies</b> (face ${rules.steepCharge.map((i) => i + 1).join(', ')}, over 7 in 12).</li>`);
    const pen = (doc.penetrations || []).filter((p) => p.count != null);
    const penHtml = pen.length ? `<div class="mf-pen"><h4>Roof penetrations ${badge('Inferred')}</h4><ul>${pen.map((p) => `<li>${esc(p.item)}: ${p.count} <span class="hint">${esc(p.note)}</span></li>`).join('')}</ul><p class="hint">Not priced: counts are the owner's from a photo until someone counts them on the roof.</p></div>` : '';
    // every warning, always visible in one collapsible summary that cannot be dismissed (collapsing is not acknowledging)
    const warns = [];
    for (const f of doc.flags || []) if (f.severity !== 'info' || /regularised|desk|artifacts/.test(f.code)) warns.push(`<li class="mf-w mf-w-${f.severity}"><b>${esc(f.code)}</b> (${esc(f.severity)}): ${esc(f.message)}</li>`);
    for (const c of res?.conflicts || []) warns.push(`<li class="mf-w mf-w-conflict"><b>CONFLICT</b>: ${esc(c.text)}</li>`);
    for (const w of res?.warnings || []) warns.push(`<li class="mf-w mf-w-review">${esc(w)}</li>`);
    if (m.unmatched?.length) warns.push(`<li class="mf-w mf-w-review">Saved readings for face ${m.unmatched.join(', ')} match no face of this roof (the pipeline was re-run): they are kept in the project file and not applied.</li>`);
    const done = !isDesk && res;
    const own = (doc.photoCheck || []).length ? `<details class="mf-owner"><summary>Owner photo check (${doc.photoCheck.filter((r) => r.result === 'matches').length} of ${doc.photoCheck.length} match)</summary><table class="mf-tbl"><tbody>${doc.photoCheck.map((r) => `<tr><th scope="row">${esc(r.item)}</th><td>${esc(r.desk)}</td><td><b>${esc(r.result)}</b></td></tr>`).join('')}</tbody></table></details>` : '';
    pane.innerHTML = `<section class="mf sf" aria-labelledby="mfTitle">`
      + `<h3 id="mfTitle">Field confirm</h3>`
      + `<p class="mf-label"><span class="mf-tier-pill ${isDesk ? 'tier-desk' : 'tier-field'}">${isDesk ? 'Desk estimate' : 'Field-confirmed'}</span> ${esc(isDesk ? doc.measurement.label : FIELD_LABEL)}</p>`
      + `<p class="hint">${esc(fc.text || '')} The readings replace the raster pitches, rescale the outline, and recompute the area and the line lengths. Unknown is never shown as zero.</p>`
      + `<p class="mf-legend">${Object.keys(VALUE_LABELS).map(badge).join(' ')}</p>`
      + (svg ? `<div class="mf-plan" id="mfPlan">${svg}</div>` : '')
      + `<table class="mf-tbl mf-cmp" id="mfCmp"><caption class="sf-vh">Desk estimate and field readings side by side</caption><tbody>${rows}</tbody></table>`
      + `<fieldset class="mf-set"><legend>Pitch gauge, inches of rise per 12 in. of run</legend>${fc.faces.map(faceRow).join('')}</fieldset>`
      + `<fieldset class="mf-set"><legend>Tape lengths, ground to ground along the edge</legend>${fc.tapes.map(tapeRow).join('')}</fieldset>`
      + `<div class="mf-msg" id="mfMsg" role="status" aria-live="polite"></div>`
      + `<div class="row mf-btns"><button type="button" class="btn primary" id="mfApply">${done ? 'Apply again' : 'Apply field readings'}</button>`
      + `${done ? '<button type="button" class="btn" id="mfClear">Back to the desk estimate</button>' : ''}</div>`
      + (ruleLines.length ? `<ul class="mf-rules" id="mfRules">${ruleLines.join('')}</ul>` : '') + penHtml + own
      + `<details class="mf-warn" id="mfWarn" open><summary>Warnings (${warns.length}): they never block and need no answer</summary><ul>${warns.join('') || '<li>None.</li>'}</ul></details>`
      + (m.log.length ? `<p class="hint" id="mfLog">Validation log: ${m.log.length} field confirmation${m.log.length > 1 ? 's' : ''} saved in the project file, desk against measured for the area, each face and each tape.</p>` : '')
      + `<p class="hint mf-credit">${esc(creditText())}</p></section>`;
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
      msg.textContent = `Still unknown: ${[...missingFaces.map((f) => `a gauge reading on ${f}`), ...missingTapes.map((t) => `the ${t} tape length`)].join(', ')}. ${S.measure.lock ? 'The List stays quantity-only until every reading is in; nothing is filled in for you.' : 'Nothing is filled in for you.'}`;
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
    const t = r.result.totals;
    ctx.toast(`Field-confirmed: ${fmtN(t.squares, 1)} ± ${fmtN(r.result.uncertainty.areaSquaresPm, 1)} squares${r.result.conflicts.length ? ` (${r.result.conflicts.length} conflict warning${r.result.conflicts.length > 1 ? 's' : ''})` : ''}.${S.measure.lock ? ' The priced list is unlocked.' : ' The List uses the new numbers.'}`);
  }

  return { open, close, openForm, render, locked, active, apply, revert, save, load, recompute, state: () => S.measure, lineLabel, lineWarnings, lowSlope, extraLines, unmeasured, priceLocked, setPrecision, quantityStatus, creditText, drawCredit, currentRules };
}

// "Sunlight by roof face" (Project tab, under Sun): cloudless-day sunlight on every roof plane, a ranking, a monthly
// chart, and an optional colour overlay on the roof (off by default, so the 3D view stays clean).
// The maths is js/irradiance.js; this file reads the roof planes, the place and the sun file, and draws.
//
// Labels: every figure here is "Cloudless day, not a forecast" and "Estimate only, confirmed on site". A yearly sum
// of cloudless days is an upper limit and is never shown as an expected yield.
//
// Near-field shading hook: when lab/data/sun-<house>.json carries
//   shading: { source, year, faces: { "<plane index>": [12 monthly factors 0..1] } }
// the factors multiply into each face (irradiance.js `shade`) and the label changes to "includes tree shading
// (lidar, <year>)". Until then the screen says plainly that trees and neighbours are not counted.

import * as THREE from 'three';
import { MONTHS, DEFAULT_TL, fitTurbidity, dailyComponents, faceIrradiation, faceOrientation, DAYS } from './irradiance.js';

const SVGNS = 'http://www.w3.org/2000/svg';
const el = (name, attrs = {}, text) => { const e = document.createElement(name); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); if (text != null) e.textContent = text; return e; };
const sv = (name, attrs = {}, text) => { const e = document.createElementNS(SVGNS, name); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); if (text != null) e.textContent = text; return e; };
const COMPASS8 = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'];
const compass8 = (az) => COMPASS8[Math.round((((az % 360) + 360) % 360) / 45) % 8];
const FT2 = 10.7639;
export const CLOUDLESS_LABEL = 'Cloudless day, not a forecast';
export const ESTIMATE_LABEL = 'Estimate only, confirmed on site';
// sequential ramp, dark to light = less to more sunlight (viridis stops: readable in light and dark and for colour-blind viewers)
const RAMP = ['#440154', '#3b528b', '#21908d', '#5dc863', '#fde725'];
const rampColor = (t) => {
  const x = Math.min(Math.max(t, 0), 1) * (RAMP.length - 1), i = Math.min(Math.floor(x), RAMP.length - 2);
  return new THREE.Color(RAMP[i]).lerp(new THREE.Color(RAMP[i + 1]), x - i);
};

export function createSolarUI({ $, S, scene, getPlanes, trueFacing, invalidate }) {
  const root = $('solarBody');
  let overlay = null, outline = null, key = '', data = null, selected = 0, wasOpen = false;
  let dataKey = '';
  let wantOn = false, suspended = false; // the checkbox, and the Layers (explode) view, which hides the overlay while it is on
  const fitCache = { key: '', v: null };

  function turbidity(info) {
    const r = info?.clearSkyRef;
    const elev = info?.elevationM ?? r?.gridCell?.lonLatElevationM?.[2] ?? 0;
    if (!(r?.ghi?.length === 12)) return { tl: DEFAULT_TL, calibrated: false, elev };
    const k = `${S.sun.lat}|${S.sun.lon}|${r.fetched}|${r.ghi.join()}`;
    if (fitCache.key === k) return fitCache.v;
    const cellElev = r.gridCell?.lonLatElevationM?.[2] ?? elev;
    const fit = fitTurbidity(r.ghi, S.sun.lat, S.sun.lon, cellElev);
    const dni = [], dhi = [];
    for (let m = 0; m < 12; m++) { const c = dailyComponents(m, S.sun.lat, S.sun.lon, cellElev, fit.tl[m]); dni.push((c.dni / r.dni[m] - 1) * 100); dhi.push((c.dhi / r.dhi[m] - 1) * 100); }
    const mean = (a) => a.reduce((x, y) => x + y, 0) / a.length;
    const v = { tl: fit.tl, calibrated: true, elev, ref: r, dniMean: mean(dni), dniMin: Math.min(...dni), dniMax: Math.max(...dni), dhiMean: mean(dhi) };
    fitCache.key = k; fitCache.v = v;
    return v;
  }

  function compute() {
    const planes = getPlanes();
    if (!planes?.length) return null;
    const info = S.sun.info;
    const tb = turbidity(info);
    const tf = trueFacing();
    const shading = info?.shading?.faces ? info.shading : null;
    const faces = planes.map((p, i) => {
      const o = faceOrientation(p.n, tf);
      const rise = Math.tan(p.slope) * 12;
      return { id: String(i), index: i, plane: p, tiltDeg: o.tiltDeg, azDeg: o.azDeg, areaFt2: p.area * FT2, label: `Plane ${i + 1}`, pitch: `${rise.toFixed(rise < 10 ? 1 : 0)}/12`, dir: compass8(o.azDeg) };
    });
    const res = faceIrradiation(faces, {
      lat: S.sun.lat, lon: S.sun.lon, elevationM: tb.elev, tl: tb.tl, horizon: S.sun.horizon, albedo: 0.2,
      shade: shading ? (id, m) => shading.faces[id]?.[m] ?? 1 : null,
    });
    faces.forEach((f, i) => { f.res = res[i]; });
    if (S.sun.horizon) { // the same faces on open ground: the ratio is the terrain's effect, used by the solar estimate
      const flat = faceIrradiation(faces, { lat: S.sun.lat, lon: S.sun.lon, elevationM: tb.elev, tl: tb.tl, horizon: null, albedo: 0.2, shade: shading ? (id, m) => shading.faces[id]?.[m] ?? 1 : null });
      faces.forEach((f, i) => { f.resFlat = flat[i]; });
    }
    const ranked = [...faces].sort((a, b) => b.res.annual - a.res.annual);
    return { faces, ranked, tb, shading, best: ranked[0].res.annual, worst: ranked[ranked.length - 1].res.annual };
  }

  // ---- drawing ------------------------------------------------------------------------------------------------
  function monthChart(f) {
    const W = 320, H = 118, L = 30, R = 6, T = 8, B = 18;
    const svg = sv('svg', { class: 'sun-chart', viewBox: `0 0 ${W} ${H}`, role: 'img' });
    const vals = f.res.monthly;
    const top = Math.max(1, Math.ceil(Math.max(...vals) / 50) * 50);
    const bw = (W - L - R) / 12;
    const Y = (v) => T + (1 - v / top) * (H - T - B);
    for (const t of [0, top / 2, top]) { svg.append(sv('line', { class: 'axis', x1: L, x2: W - R, y1: Y(t), y2: Y(t) })); svg.append(sv('text', { x: L - 4, y: Y(t) + 3, 'text-anchor': 'end' }, String(Math.round(t)))); }
    vals.forEach((v, m) => {
      const bar = sv('rect', { class: 'bar', x: L + m * bw + 2, y: Y(v), width: bw - 4, height: Math.max(0, Y(0) - Y(v)), rx: 2 });
      bar.append(sv('title', {}, `${MONTHS[m]}: ${v.toFixed(0)} kWh/m² if every day were cloudless (${f.res.daily[m].toFixed(1)} per day)`));
      svg.append(bar, sv('text', { x: L + m * bw + bw / 2, y: H - 5, 'text-anchor': 'middle' }, MONTHS[m][0]));
    });
    svg.setAttribute('aria-label', `${f.label}: cloudless-day sunlight by month, kWh per square metre per month, from ${Math.min(...vals).toFixed(0)} to ${Math.max(...vals).toFixed(0)}.`);
    return svg;
  }

  function render() {
    const d = data = compute(); dataKey = stateKey();
    if (!d) { root.replaceChildren(el('p', { class: 'hint' }, 'No roof planes to measure yet.')); clearOverlay(); return; }
    if (selected >= d.faces.length) selected = 0;
    const kids = [];
    const tags = el('div', { class: 'sun-tags' });
    for (const t of [CLOUDLESS_LABEL, ESTIMATE_LABEL]) tags.append(el('span', { class: 'sun-tag' }, t));
    kids.push(tags);
    kids.push(el('p', { class: 'hint' }, 'Sunlight on each roof face if every day were cloudless. Real sunlight is lower (clouds, haze, snow): the weather comes in a later step. A yearly sum of cloudless days is an upper limit, not an expected yield.'));

    // ranking
    const tbl = el('table', { class: 'solar-table' });
    tbl.append(el('caption', {}, 'Faces ranked for solar, best first (kWh per m² per year, every day cloudless)'));
    const head = el('tr'); for (const h of ['#', 'Face', 'kWh/m²/yr', 'vs best']) head.append(el('th', { scope: 'col' }, h));
    const thead = el('thead'); thead.append(head); tbl.append(thead);
    const body = el('tbody');
    d.ranked.forEach((f, r) => {
      const tr = el('tr', { class: f.index === selected ? 'sel' : '', tabindex: '0', 'aria-selected': String(f.index === selected) });
      const pick = () => { selected = f.index; render(); };
      tr.onclick = pick; tr.onkeydown = (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pick(); } };
      const sw = el('span', { class: 'swatch' }); sw.style.background = `#${faceColor(d, f).getHexString()}`;
      const nm = el('td', {}); nm.append(sw, document.createTextNode(`${f.label} · ${f.dir} · ${f.pitch} · ${Math.round(f.areaFt2).toLocaleString('en-US')} ft²`));
      tr.append(el('td', {}, String(r + 1)), nm, el('td', { class: 'num' }, Math.round(f.res.annual).toLocaleString('en-US')), el('td', { class: 'num' }, `${Math.round((f.res.annual / d.best) * 100)}%`));
      body.append(tr);
    });
    tbl.append(body);
    kids.push(tbl);

    // monthly chart for the selected face
    const f = d.faces[selected];
    kids.push(el('h4', { class: 'solar-h' }, `${f.label} (${f.dir}, ${f.pitch}): cloudless sunlight by month, kWh/m²`));
    kids.push(monthChart(f));
    const grid = el('div', { class: 'solar-months' });
    f.res.monthly.forEach((v, m) => grid.append(el('span', {}, MONTHS[m]), el('b', {}, v.toFixed(0))));
    kids.push(grid);
    kids.push(el('p', { class: 'hint' }, `Per day, averaged over the month: ${f.res.daily.map((v, m) => `${MONTHS[m]} ${v.toFixed(1)}`).join(', ')} kWh/m². Share of the year's cloudless sunlight: direct sun ${Math.round((f.res.parts.beam / f.res.annual) * 100)}%, sky ${Math.round((f.res.parts.diffuse / f.res.annual) * 100)}%, ground reflection ${Math.round((f.res.parts.ground / f.res.annual) * 100)}%.`));

    // overlay toggle + legend
    const row = el('label', { class: 'solar-toggle' });
    const cb = el('input', { type: 'checkbox', id: 'solarOverlayOn' });
    cb.checked = wantOn;
    cb.onchange = () => { setOverlay(cb.checked); };
    row.append(cb, document.createTextNode(' Colour the roof by sunlight'));
    kids.push(row);
    const leg = el('div', { class: 'solar-legend' });
    const bar = el('i'); bar.style.background = `linear-gradient(90deg, ${RAMP.join(', ')})`;
    leg.append(el('span', {}, `${Math.round(d.worst)}`), bar, el('span', {}, `${Math.round(d.best)}`), el('em', {}, 'kWh/m² per year, cloudless'));
    kids.push(leg);

    // what is in the numbers
    const tb = d.tb, notes = [];
    notes.push(tb.calibrated
      ? `Clear sky: Ineichen-Perez model, Linke turbidity ${Math.min(...tb.tl).toFixed(1)}-${Math.max(...tb.tl).toFixed(1)} by month, fitted so its daily clear-sky global sunlight equals NASA POWER's ${tb.ref.period} clear-sky climatology for this grid cell. Check, not fitted: its direct beam is ${tb.dniMean >= 0 ? '+' : ''}${tb.dniMean.toFixed(0)}% on average (${tb.dniMin.toFixed(0)}% to ${tb.dniMax >= 0 ? '+' : ''}${tb.dniMax.toFixed(0)}% by month) against POWER's, and its diffuse ${tb.dhiMean >= 0 ? '+' : ''}${tb.dhiMean.toFixed(0)}% on average, so treat the sky/sun split as uncertain.`
      : 'Clear sky: Ineichen-Perez model with a typical continental turbidity (no satellite climatology is loaded for this place, so it is not calibrated).');
    notes.push('Faces: Hay-Davies sky transposition, ground reflection 0.2, no glass or incidence-angle loss.');
    notes.push(S.sun.horizon ? `Terrain horizon on (USGS 3DEP bare earth to ${S.sun.horizon.radiusKm} km): the direct sun is cut while it is behind terrain.` : 'No terrain horizon loaded: flat horizon.');
    notes.push(d.shading
      ? `Includes tree shading (lidar, ${d.shading.year}).`
      : 'Trees and neighbouring buildings are NOT counted yet, so shaded roofs are overstated. Bare-earth terrain only.');
    kids.push(el('p', { class: 'hint' }, notes.join(' ')));
    root.replaceChildren(...kids);
    buildOverlay(d);
    drawOutline(f);
  }

  // ---- overlay ------------------------------------------------------------------------------------------------
  const faceColor = (d, f) => rampColor(d.best > d.worst ? (f.res.annual - d.worst) / (d.best - d.worst) : 0.5);
  const OFF = 0.06; // metres above the plane, over the top shingle layer
  function clearOverlay() { for (const o of [overlay, outline]) if (o) { scene.remove(o); o.traverse((c) => { c.geometry?.dispose(); c.material?.dispose(); }); } overlay = null; outline = null; }
  function buildOverlay(d) {
    clearOverlay();
    overlay = new THREE.Group(); overlay.name = 'SolarOverlay'; overlay.visible = wantOn && !suspended; // not an RT_layer_*: never exported or counted
    for (const f of d.faces) {
      const p = f.plane, pos = [];
      for (const t of p.tris) for (const [u, v] of t) { const q = p.to3(u, v, OFF); pos.push(q.x, q.y, q.z); }
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.computeVertexNormals();
      const m = new THREE.MeshBasicMaterial({ color: faceColor(d, f), transparent: true, opacity: 0.86, side: THREE.DoubleSide, toneMapped: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });
      const mesh = new THREE.Mesh(g, m); mesh.userData.face = f.index; mesh.raycast = () => {}; // taps still reach the roof planes
      overlay.add(mesh);
    }
    scene.add(overlay);
    invalidate();
  }
  function drawOutline(f) {
    if (outline) { scene.remove(outline); outline.geometry.dispose(); outline.material.dispose(); outline = null; }
    if (!overlay?.visible) { invalidate(); return; }
    const pts = [];
    for (const e of f.plane.edges) for (const q of [e.A, e.B]) { const c = q.clone().addScaledVector(f.plane.n, OFF + 0.01); pts.push(c.x, c.y, c.z); }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pts, 3));
    outline = new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: 0xffffff, toneMapped: false, depthTest: false }));
    outline.renderOrder = 10; outline.raycast = () => {};
    scene.add(outline); invalidate();
  }
  function setOverlay(on) {
    wantOn = on;
    if (overlay) overlay.visible = wantOn && !suspended;
    if (data) drawOutline(data.faces[selected]);
    invalidate();
  }

  // ---- when to recompute ------------------------------------------------------------------------------------
  function stateKey() {
    const planes = getPlanes();
    return [planes?.length, planes?.[0]?.id, planes?.map((p) => p.area.toFixed(2)).join(), S.sun.lat, S.sun.lon, S.sun.headingDeg, S.sun.facing, S.sun.horizon?.built, S.sun.info?.generated, S.sun.info?.clearSkyRef?.fetched, S.sun.info?.shading?.year].join('|');
  }
  /** Recompute if the roof, the place or the data changed and the section is open (the overlay follows the roof either way). */
  function refresh({ force = false } = {}) {
    const open = $('solarSec').open;
    const k = stateKey();
    if (!force && k === key && (open === wasOpen)) return;
    if (!open && !wantOn) { key = ''; wasOpen = open; return; }
    key = k; wasOpen = open;
    render();
  }
  $('solarSec').addEventListener('toggle', () => refresh({ force: true }));
  /** The Layers (explode) view pulls the roof apart, so the overlay is hidden while it is on and comes back after. */
  function suspend(on) { suspended = on; if (overlay) overlay.visible = wantOn && !suspended; if (data) drawOutline(data.faces[selected]); invalidate(); }
  return { refresh, suspend, compute: () => { const k = stateKey(); if (!data || dataKey !== k) { data = compute(); dataKey = k; } return data; }, results: () => data, setOverlay: (on) => { const cb = $('solarOverlayOn'); if (cb) cb.checked = on; setOverlay(on); } };
}

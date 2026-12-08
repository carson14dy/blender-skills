// Cloudless-day sunlight on a roof face: Ineichen-Perez clear sky + Hay-Davies transposition.
// No dependencies beyond solar.js, so node can test it (scripts/sun/test_irradiance.mjs).
//
//   clear sky   Ineichen & Perez (2002), "A new airmass independent formulation for the Linke turbidity
//               coefficient", Solar Energy 73(3); with Perez's enhancement of GHI. Kasten & Young (1989)
//               airmass, pressure from the site elevation. Needs a Linke turbidity for each month.
//   turbidity   fitted here, in the browser, so the model's monthly clear-sky GHI equals a satellite-based
//               clear-sky climatology (NASA POWER CLRSKY_SFC_SW_DWN, 25 years) shipped in the sun file. The
//               direct and diffuse parts are then compared with POWER's own (not fitted: a check).
//   on a face   Hay & Davies (1980) sky-diffuse transposition, isotropic ground reflection (albedo 0.2).
//   terrain     direct sun (and the circumsolar part) is cut while the sun is behind the terrain horizon
//               profile; sky diffuse is scaled by the horizon's sky-view factor.
//
// Every figure is a CLOUDLESS-DAY figure (the sky is assumed clear all day, every day), not a forecast, and a
// yearly sum of them is an upper limit, never an expected yield. Near-field shading (trees, neighbours) is not in
// here: each face carries a `shade` multiplier (1 = none) per month so lidar shading can multiply in later.

import { sunAt, sunVisibility } from './solar.js';

const rad = (d) => (d * Math.PI) / 180;
export const SOLAR_CONSTANT = 1361; // W/m2, total solar irradiance at 1 AU
export const KLEIN_DAYS = [17, 47, 75, 105, 135, 162, 198, 228, 258, 288, 318, 344]; // day of year that represents each month (Klein 1977)
const DAYS_IN_MONTH = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
export const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
export const DEFAULT_TL = [2.6, 2.8, 3.1, 3.4, 3.6, 3.8, 3.9, 3.8, 3.5, 3.1, 2.8, 2.6]; // typical rural continental Linke turbidity, used only when no climatology is shipped
const REF_YEAR = 2026;

/** Extraterrestrial direct normal irradiance (W/m2) on a day of the year (Spencer 1971). */
export function extraterrestrial(doy) {
  const g = (2 * Math.PI * (doy - 1)) / 365;
  return SOLAR_CONSTANT * (1.00011 + 0.034221 * Math.cos(g) + 0.00128 * Math.sin(g) + 0.000719 * Math.cos(2 * g) + 0.000077 * Math.sin(2 * g));
}

/** Relative airmass for an apparent (refracted) elevation in degrees (Kasten & Young 1989). */
export function airmass(elevDeg) {
  const z = 90 - elevDeg;
  return 1 / (Math.cos(rad(z)) + 0.50572 * Math.pow(96.07995 - z, -1.6364));
}
export const pressure = (elevM) => 101325 * Math.pow(1 - 2.25577e-5 * elevM, 5.25588); // Pa, standard atmosphere

/**
 * Ineichen-Perez clear sky for one instant.
 * @param {number} elevDeg apparent sun elevation (degrees, refraction included)
 * @returns {{ghi:number, dni:number, dhi:number}} W/m2 on a horizontal plane / normal to the sun
 */
export function ineichenPerez(elevDeg, doy, elevM, tl) {
  if (elevDeg <= 0) return { ghi: 0, dni: 0, dhi: 0 };
  const cosZ = Math.max(Math.sin(rad(elevDeg)), 0);
  const am = airmass(elevDeg) * (pressure(elevM) / 101325);
  const i0 = extraterrestrial(doy);
  const fh1 = Math.exp(-elevM / 8000), fh2 = Math.exp(-elevM / 1250);
  const cg1 = 5.09e-5 * elevM + 0.868, cg2 = 3.92e-5 * elevM + 0.0387;
  let ghi = Math.exp(-cg2 * am * (fh1 + fh2 * (tl - 1)));
  ghi *= Math.exp(0.01 * Math.pow(am, 1.8)); // Perez enhancement
  ghi = Math.max(cg1 * i0 * cosZ * ghi, 0);
  const b = 0.664 + 0.163 / fh1;
  const bnci = i0 * Math.max(b * Math.exp(-0.09 * am * (tl - 1)), 0);
  const bnci2 = (1 - (0.1 - 0.2 * Math.exp(-tl)) / (0.1 + 0.882 / fh1)) / cosZ; // the paper's empirical correction
  const dni = Math.min(bnci, ghi * Math.min(Math.max(bnci2, 0), 1e20));
  const dhi = Math.max(ghi - dni * cosZ, 0);
  return { ghi, dni, dhi };
}

/** Haurwitz (1945) clear-sky GHI, W/m2: a simple second opinion that needs no turbidity. */
export const haurwitz = (elevDeg) => { const c = Math.sin(rad(elevDeg)); return c > 0 ? 1098 * c * Math.exp(-0.057 / c) : 0; };

/** Sky-view factor of a flat surface from a horizon profile: mean of cos^2(horizon elevation). 1 = open sky. */
export function skyViewFactor(profile) {
  if (!profile?.elevDeg?.length) return 1;
  let s = 0;
  for (const e of profile.elevDeg) s += Math.cos(rad(Math.max(e, 0))) ** 2;
  return s / profile.elevDeg.length;
}

/**
 * Hay-Davies plane-of-array irradiance (W/m2) for a face.
 * @param face {tiltDeg, azDeg} slope from horizontal, and the true bearing it faces (downhill, clockwise from north)
 * @param sky  {ghi, dni, dhi, i0}
 * @param sun  {azimuth, elevation}   direct: whether the direct beam reaches the house
 */
export function planeOfArray(face, sky, sun, { direct = true, albedo = 0.2, svf = 1 } = {}) {
  const b = rad(face.tiltDeg), cosZ = Math.sin(rad(sun.elevation));
  const cosTheta = cosZ * Math.cos(b) + Math.cos(rad(sun.elevation)) * Math.sin(b) * Math.cos(rad(sun.azimuth - face.azDeg));
  const ai = Math.min(Math.max(sky.dni / sky.i0, 0), 1); // anisotropy index
  const rb = Math.max(cosTheta, 0) / Math.max(cosZ, Math.cos(rad(85)));
  const beam = direct ? sky.dni * Math.max(cosTheta, 0) : 0;
  const circumsolar = direct ? sky.dhi * ai * rb : 0;
  const isotropic = sky.dhi * (1 - ai) * 0.5 * (1 + Math.cos(b)) * svf;
  const ground = sky.ghi * albedo * 0.5 * (1 - Math.cos(b));
  return { total: beam + circumsolar + isotropic + ground, beam, circumsolar, isotropic, diffuse: circumsolar + isotropic, ground };
}

const doyOf = (m, d) => Math.round((Date.UTC(REF_YEAR, m, d) - Date.UTC(REF_YEAR, 0, 0)) / 864e5);

/**
 * One representative day: sky and sun at every `stepMin` minutes across the solar day (solar midnight to solar
 * midnight, so the whole day of sunshine is counted whatever the time zone). Shared by every face.
 */
export function daySamples(month, lat, lon, elevM, tl, horizon, stepMin = 10, doy = KLEIN_DAYS[month]) {
  const d = new Date(Date.UTC(REF_YEAR, 0, doy));
  const start = Date.UTC(REF_YEAR, d.getUTCMonth(), d.getUTCDate()) - (lon / 15) * 3600000;
  const i0 = extraterrestrial(doy), out = [];
  for (let t = 0; t < 1440; t += stepMin) {
    const ms = start + (t + stepMin / 2) * 60000;
    const sun = sunAt(ms, lat, lon);
    if (sun.elevation <= 0) continue;
    const cs = ineichenPerez(sun.elevation, doy, elevM, tl);
    out.push({ sun, sky: { ...cs, i0 }, direct: horizon ? sunVisibility(sun, horizon).visible : true });
  }
  return { samples: out, hours: stepMin / 60 };
}

/** Daily total on a horizontal surface, kWh/m2/day (the quantity the turbidity is fitted to). */
export function dailyGhi(month, lat, lon, elevM, tl, stepMin = 10) {
  const { samples, hours } = daySamples(month, lat, lon, elevM, tl, null, stepMin);
  return samples.reduce((s, x) => s + x.sky.ghi, 0) * hours / 1000;
}
export function dailyComponents(month, lat, lon, elevM, tl, stepMin = 10) {
  const { samples, hours } = daySamples(month, lat, lon, elevM, tl, null, stepMin);
  let ghi = 0, dni = 0, dhi = 0;
  for (const x of samples) { ghi += x.sky.ghi; dni += x.sky.dni; dhi += x.sky.dhi; }
  return { ghi: ghi * hours / 1000, dni: dni * hours / 1000, dhi: dhi * hours / 1000 };
}

/**
 * Fit the Linke turbidity of each month so the modelled daily clear-sky GHI equals `refGhi` (12 values, kWh/m2/day).
 * `elevM` is the elevation the REFERENCE applies to (a POWER grid cell averages its ground: 1501 m for the cell
 * holding Missoula's valley), not the house's. The fitted turbidity is then used at the house's own elevation, and
 * Ineichen-Perez's altitude terms make the valley floor's thicker air count.
 * @returns {{tl:number[], residual:number[], clamped:boolean[]}} residual = modelled - reference, kWh/m2/day
 */
export function fitTurbidity(refGhi, lat, lon, elevM) {
  const tl = [], residual = [], clamped = [];
  for (let m = 0; m < 12; m++) {
    let lo = 1.2, hi = 9; // GHI falls as turbidity rises
    const f = (t) => dailyGhi(m, lat, lon, elevM, t) - refGhi[m];
    if (f(lo) < 0) { tl.push(lo); residual.push(f(lo)); clamped.push(true); continue; }
    if (f(hi) > 0) { tl.push(hi); residual.push(f(hi)); clamped.push(true); continue; }
    for (let i = 0; i < 40; i++) { const mid = (lo + hi) / 2; if (f(mid) > 0) lo = mid; else hi = mid; }
    const t = (lo + hi) / 2; tl.push(t); residual.push(f(t)); clamped.push(false);
  }
  return { tl, residual, clamped };
}

/**
 * Cloudless-day sunlight on each roof face, month by month.
 * @param faces   [{ id, tiltDeg, azDeg, areaM2 }]
 * @param site    { lat, lon, elevationM, tl: number[12], horizon, albedo, shade }
 *   shade: optional (faceId, month) => 0..1 multiplier from near-field shading (trees, neighbours); default none.
 * @returns [{ id, daily: kWh/m2/day per month (cloudless average day), monthly: kWh/m2 per month, annual: kWh/m2/yr,
 *            base: unshaded annual, shade: [12], parts: {beam, diffuse, ground} annual }]
 */
export function faceIrradiation(faces, site) {
  const { lat, lon, elevationM = 0, tl = DEFAULT_TL, horizon = null, albedo = 0.2, shade = null } = site;
  const svf = skyViewFactor(horizon);
  const stats = horizontalStats(lat, lon, elevationM, tl); // open-sky clear-sky horizontal beam, diffuse, global and anisotropy per month
  const res = faces.map((f) => ({ id: f.id, stats, daily: [], monthly: [], annual: 0, base: 0, shade: [], parts: { beam: 0, diffuse: 0, ground: 0 }, partsDaily: { beam: [], circ: [], iso: [], ground: [] } }));
  for (let m = 0; m < 12; m++) {
    const { samples, hours } = daySamples(m, lat, lon, elevationM, tl[m], horizon);
    faces.forEach((f, i) => {
      let tot = 0, beam = 0, dif = 0, gr = 0, circ = 0, iso = 0;
      for (const x of samples) {
        const p = planeOfArray(f, x.sky, x.sun, { direct: x.direct, albedo, svf });
        tot += p.total; beam += p.beam; dif += p.diffuse; gr += p.ground; circ += p.circumsolar; iso += p.isotropic;
      }
      const k = hours / 1000, s = shade ? Math.min(Math.max(shade(f.id, m), 0), 1) : 1;
      const r = res[i];
      r.partsDaily.beam.push(beam * k); r.partsDaily.circ.push(circ * k); r.partsDaily.iso.push(iso * k); r.partsDaily.ground.push(gr * k); // kWh/m2/day before shading
      r.daily.push(tot * k * s); r.shade.push(s);
      r.monthly.push(tot * k * s * DAYS_IN_MONTH[m]);
      r.base += tot * k * DAYS_IN_MONTH[m];
      r.annual += tot * k * s * DAYS_IN_MONTH[m];
      r.parts.beam += beam * k * s * DAYS_IN_MONTH[m]; r.parts.diffuse += dif * k * s * DAYS_IN_MONTH[m]; r.parts.ground += gr * k * s * DAYS_IN_MONTH[m];
    });
  }
  return res;
}

/** Tilt and downhill bearing of a RoofPlane normal. `trueFacingDeg` is the true bearing of the model's front (+Z). */
export function faceOrientation(n, trueFacingDeg) {
  const tiltDeg = (Math.acos(Math.min(1, Math.max(-1, n.y))) * 180) / Math.PI;
  const az = ((((Math.atan2(-n.x, n.z) * 180) / Math.PI + trueFacingDeg) % 360) + 360) % 360;
  return { tiltDeg, azDeg: tilt0(tiltDeg) ? 180 : az };
}
const tilt0 = (t) => t < 0.5; // a flat roof has no downhill direction: treat as facing south (it makes no difference to a horizontal surface)

export const DAYS = DAYS_IN_MONTH;

/**
 * Clear-sky horizontal quantities per month on an open horizon (kWh/m2/day): beam (DNI cos z), diffuse, global, and the
 * diffuse-weighted anisotropy index. They are the base that real weather is scaled from (weatherAdjusted).
 */
export function horizontalStats(lat, lon, elevM, tl) {
  const out = { bhi: [], dhi: [], ghi: [], ai: [] };
  for (let m = 0; m < 12; m++) {
    const { samples, hours } = daySamples(m, lat, lon, elevM, tl[m], null);
    let b = 0, d = 0, g = 0, ad = 0;
    for (const x of samples) {
      const cz = Math.sin(rad(x.sun.elevation)), ai = Math.min(Math.max(x.sky.dni / x.sky.i0, 0), 1);
      b += x.sky.dni * cz; d += x.sky.dhi; g += x.sky.ghi; ad += ai * x.sky.dhi;
    }
    const k = hours / 1000;
    out.bhi.push(b * k); out.dhi.push(d * k); out.ghi.push(g * k); out.ai.push(d > 0 ? ad / d : 0);
  }
  return out;
}

/**
 * Typical-year sunlight on a face from real weather. The weather gives, per month, the actual horizontal global light
 * (ghi) and its diffuse part (dhi), kWh/m2/day. The cloudless model is rescaled so its horizontal plane reproduces
 * both exactly: the beam by (ghi - dhi) / clear-sky beam, the diffuse by dhi / clear-sky diffuse, the anisotropy index
 * (how much of the sky light comes from near the sun) falls with the beam, and ground reflection follows the global
 * light. A face inherits those factors on its own beam, circumsolar, isotropic and ground parts. Monthly-mean
 * approximation, checked against NREL PVWatts in test_irradiance.mjs. Shading (res.shade) multiplies in as before.
 * @param wx { ghi:[12], dhi:[12] }
 * @returns {{daily:number[], monthly:number[], annual:number, horizontal:number[]}} kWh/m2 per day, per month, per year
 */
export function weatherAdjusted(res, wx) {
  const pd = res.partsDaily, st = res.stats, daily = [], monthly = [];
  let annual = 0;
  for (let m = 0; m < 12; m++) {
    const kb = st.bhi[m] > 1e-6 ? Math.max(wx.ghi[m] - wx.dhi[m], 0) / st.bhi[m] : 0;
    const kd = st.dhi[m] > 1e-6 ? wx.dhi[m] / st.dhi[m] : 0;
    const kg = st.ghi[m] > 1e-6 ? wx.ghi[m] / st.ghi[m] : 0;
    const aiA = Math.min(st.ai[m] * kb, 0.95);
    const kIso = st.ai[m] < 0.999 ? kd * (1 - aiA) / (1 - st.ai[m]) : 0;
    const d = (pd.beam[m] * kb + pd.circ[m] * kd * kb + pd.iso[m] * kIso + pd.ground[m] * kg) * (res.shade?.[m] ?? 1);
    daily.push(d); monthly.push(d * DAYS_IN_MONTH[m]); annual += d * DAYS_IN_MONTH[m];
  }
  return { daily, monthly, annual, horizontal: wx.ghi.slice() };
}

/** Annual sum of a monthly mean per-day series (kWh/m2/day x days in month). */
export const yearSum = (daily) => daily.reduce((s, v, m) => s + v * DAYS_IN_MONTH[m], 0);

/** Erythemal UV dose, kJ/m2, of a month from the 24 h mean UV index (UVI = erythemal W/m2 x 40): UVI/40 W/m2 x 86400 s. */
export const uvDoseKjPerDay = (uviMean) => (uviMean / 40) * 86.4;

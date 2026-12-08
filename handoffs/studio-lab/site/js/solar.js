// Sun position, sunrise and sunset, house-local clock time and the terrain horizon.
// No dependencies, so the same file runs in the page and under node (scripts/sun/test_solar.mjs).
//
// Algorithm: NOAA Global Monitoring Laboratory solar calculator (after Meeus, "Astronomical
// Algorithms"), the same equations as https://gml.noaa.gov/grad/solcalc/ . Accuracy about 0.01 deg for
// 1800-2100 ("Calculated" in the UI). Longitude is positive EAST here, and azimuth is clockwise from
// true north.
//
// Clock time: the house's IANA zone (from lab/data/sun-<house>.json) through Intl, so DST follows the
// real rules for any date. The time slider steps in UTC, in minutes after the local midnight that
// starts the chosen day, so a day with a clock change is 23 or 25 hours long and nothing repeats.

const rad = (d) => (d * Math.PI) / 180;
const deg = (r) => (r * 180) / Math.PI;
const MS_DAY = 86400000;

// ---------------------------------------------------------------------------
// solar geometry (NOAA)

const julianCentury = (jd) => (jd - 2451545.0) / 36525.0;
const jdFromMs = (ms) => ms / MS_DAY + 2440587.5;

function geomMeanLongSun(t) {
  let l0 = 280.46646 + t * (36000.76983 + t * 0.0003032);
  l0 %= 360; if (l0 < 0) l0 += 360;
  return l0;
}
const geomMeanAnomalySun = (t) => 357.52911 + t * (35999.05029 - 0.0001537 * t);
const eccentricityEarthOrbit = (t) => 0.016708634 - t * (0.000042037 + 0.0000001267 * t);
function sunEqOfCenter(t) {
  const m = rad(geomMeanAnomalySun(t));
  return Math.sin(m) * (1.914602 - t * (0.004817 + 0.000014 * t)) + Math.sin(2 * m) * (0.019993 - 0.000101 * t) + Math.sin(3 * m) * 0.000289;
}
const sunTrueLong = (t) => geomMeanLongSun(t) + sunEqOfCenter(t);
function sunApparentLong(t) {
  const omega = 125.04 - 1934.136 * t;
  return sunTrueLong(t) - 0.00569 - 0.00478 * Math.sin(rad(omega));
}
function obliquityCorrection(t) {
  const seconds = 21.448 - t * (46.815 + t * (0.00059 - t * 0.001813));
  const e0 = 23 + (26 + seconds / 60) / 60;
  return e0 + 0.00256 * Math.cos(rad(125.04 - 1934.136 * t));
}
const sunDeclination = (t) => deg(Math.asin(Math.sin(rad(obliquityCorrection(t))) * Math.sin(rad(sunApparentLong(t)))));
function equationOfTime(t) { // minutes
  const eps = rad(obliquityCorrection(t));
  const l0 = rad(geomMeanLongSun(t));
  const e = eccentricityEarthOrbit(t);
  const m = rad(geomMeanAnomalySun(t));
  let y = Math.tan(eps / 2); y *= y;
  const E = y * Math.sin(2 * l0) - 2 * e * Math.sin(m) + 4 * e * y * Math.sin(m) * Math.cos(2 * l0)
    - 0.5 * y * y * Math.sin(4 * l0) - 1.25 * e * e * Math.sin(2 * m);
  return deg(E) * 4;
}

/** Atmospheric refraction in degrees for an apparent (unrefracted) elevation in degrees (NOAA / Saemundsson-Bennett). */
export function refractionDeg(elev) {
  if (elev > 85) return 0;
  const te = Math.tan(rad(elev));
  let c;
  if (elev > 5) c = 58.1 / te - 0.07 / te ** 3 + 0.000086 / te ** 5;
  else if (elev > -0.575) c = 1735 + elev * (-518.2 + elev * (103.4 + elev * (-12.79 + elev * 0.711)));
  else c = -20.774 / te;
  return c / 3600;
}

/**
 * Sun position at a UTC instant.
 * @param {number} ms   UTC milliseconds
 * @param {number} lat  degrees north
 * @param {number} lon  degrees EAST (Sioux Falls -96.8, Missoula -114.0)
 * @returns {{azimuth:number, elevation:number, exoElevation:number, declination:number, eqTime:number}}
 *   azimuth in degrees clockwise from true north; elevation includes refraction, exoElevation does not.
 */
export function sunAt(ms, lat, lon) {
  const t = julianCentury(jdFromMs(ms));
  const eqTime = equationOfTime(t);
  const decl = sunDeclination(t);
  const utcMin = (((ms / 60000) % 1440) + 1440) % 1440;
  let tst = utcMin + eqTime + 4 * lon; // true solar time, minutes
  tst = ((tst % 1440) + 1440) % 1440;
  let ha = tst / 4 - 180;
  if (ha < -180) ha += 360;
  const la = rad(lat), de = rad(decl), h = rad(ha);
  const csz = Math.min(1, Math.max(-1, Math.sin(la) * Math.sin(de) + Math.cos(la) * Math.cos(de) * Math.cos(h)));
  const zenith = deg(Math.acos(csz));
  const azDenom = Math.cos(la) * Math.sin(rad(zenith));
  let az;
  if (Math.abs(azDenom) > 0.001) {
    const c = Math.min(1, Math.max(-1, (Math.sin(la) * Math.cos(rad(zenith)) - Math.sin(de)) / azDenom));
    az = 180 - deg(Math.acos(c));
    if (ha > 0) az = -az;
  } else az = lat > 0 ? 180 : 0;
  if (az < 0) az += 360;
  const exo = 90 - zenith;
  return { azimuth: az, elevation: exo + refractionDeg(exo), exoElevation: exo, declination: decl, eqTime };
}

// ---------------------------------------------------------------------------
// sunrise, solar noon, sunset (NOAA, flat horizon, sun's upper limb at 0.833 deg below)

function riseSetUtcMin(rise, jd, lat, lon) {
  const t = julianCentury(jd);
  const eq = equationOfTime(t), dec = sunDeclination(t);
  const arg = Math.cos(rad(90.833)) / (Math.cos(rad(lat)) * Math.cos(rad(dec))) - Math.tan(rad(lat)) * Math.tan(rad(dec));
  if (arg > 1) return { polar: 'night' };
  if (arg < -1) return { polar: 'day' };
  let ha = Math.acos(arg);
  if (!rise) ha = -ha;
  return { min: 720 - 4 * (lon + deg(ha)) - eq };
}

/** One sunrise or sunset for the UTC date whose 0h is `jd0` (JD of 0h UT). Returns UTC ms or null. */
function riseSetMs(rise, jd0, lat, lon) {
  const a = riseSetUtcMin(rise, jd0, lat, lon);
  if (a.min == null) return { polar: a.polar };
  const b = riseSetUtcMin(rise, jd0 + a.min / 1440, lat, lon);
  if (b.min == null) return { polar: b.polar };
  return { ms: (jd0 - 2440587.5) * MS_DAY + b.min * 60000 };
}

/**
 * Sunrise, solar noon and sunset on one local civil day.
 * @returns {{sunrise:number|null, sunset:number|null, solarNoon:number, polar:null|'day'|'night'}} UTC ms
 */
export function sunTimes(y, mo, d, lat, lon, tz) {
  const day0 = Date.UTC(y, mo - 1, d);
  const out = { sunrise: null, sunset: null, solarNoon: null, polar: null };
  const sameLocalDay = (ms) => { const p = localYMD(ms, tz); return p.y === y && p.m === mo && p.d === d; };
  for (const k of [-1, 0, 1]) { // the UTC date holding the event can differ from the local date
    const jd0 = (day0 + k * MS_DAY) / MS_DAY + 2440587.5;
    const r = riseSetMs(true, jd0, lat, lon), s = riseSetMs(false, jd0, lat, lon);
    if (r.polar) out.polar = r.polar;
    if (r.ms != null && sameLocalDay(r.ms)) out.sunrise = r.ms;
    if (s.ms != null && sameLocalDay(s.ms)) out.sunset = s.ms;
    const t0 = julianCentury(jd0 + 0.5 - lon / 360);
    const eq0 = equationOfTime(t0);
    const noon1 = 720 - 4 * lon - eq0;
    const eq1 = equationOfTime(julianCentury(jd0 + noon1 / 1440));
    const nms = (jd0 - 2440587.5) * MS_DAY + (720 - 4 * lon - eq1) * 60000;
    if (sameLocalDay(nms)) out.solarNoon = nms;
  }
  if (out.sunrise != null || out.sunset != null) out.polar = null;
  return out;
}

// ---------------------------------------------------------------------------
// house-local clock (IANA zone through Intl)

const dtfCache = new Map();
function dtf(tz, opts, key) {
  const k = tz + '|' + key;
  let f = dtfCache.get(k);
  if (!f) { f = new Intl.DateTimeFormat('en-US', { timeZone: tz, ...opts }); dtfCache.set(k, f); }
  return f;
}
const PARTS = { hourCycle: 'h23', year: 'numeric', month: 'numeric', day: 'numeric', hour: 'numeric', minute: 'numeric', second: 'numeric' };

function localParts(ms, tz) {
  const o = {};
  for (const p of dtf(tz, PARTS, 'parts').formatToParts(new Date(Math.floor(ms / 1000) * 1000))) if (p.type !== 'literal') o[p.type] = Number(p.value);
  if (o.hour === 24) o.hour = 0;
  return o;
}
export function localYMD(ms, tz) { const p = localParts(ms, tz); return { y: p.year, m: p.month, d: p.day }; }

/** UTC offset of a zone at a UTC instant, in minutes east of UTC (Chicago in July: -300). */
export function zoneOffsetMin(ms, tz) {
  const p = localParts(ms, tz);
  return (Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute, p.second) - Math.floor(ms / 1000) * 1000) / 60000;
}

/**
 * Wall-clock time in a zone -> UTC ms. A time that does not exist (clock moved forward) is read with the
 * offset from before the change, so 02:30 on spring-forward day becomes 03:30; a time that happens twice
 * (clock moved back) takes the first occurrence.
 */
export function localToUtc(y, mo, d, h, mi, tz) {
  const t = Date.UTC(y, mo - 1, d, h, mi);
  const before = zoneOffsetMin(t - MS_DAY, tz), after = zoneOffsetMin(t + MS_DAY, tz);
  const cands = [...new Set([before, after])].map((o) => t - o * 60000).filter((u) => zoneOffsetMin(u, tz) === (t - u) / 60000);
  if (cands.length) return Math.min(...cands);
  return t - before * 60000; // in the gap
}

/** The local civil day as a UTC range: start (local 00:00), end (next local 00:00), length in minutes. */
export function dayBounds(y, mo, d, tz) {
  const start = localToUtc(y, mo, d, 0, 0, tz);
  const end = localToUtc(y, mo, d + 1, 0, 0, tz);
  return { start, end, minutes: Math.round((end - start) / 60000) };
}

/** "3:05 PM", "CDT" and the offset for a UTC instant, in the house's zone. */
export function formatLocal(ms, tz) {
  const p = localParts(ms, tz);
  const h12 = ((p.hour + 11) % 12) + 1;
  let abbr = '';
  for (const x of dtf(tz, { hour: 'numeric', timeZoneName: 'short' }, 'abbr').formatToParts(new Date(ms))) if (x.type === 'timeZoneName') abbr = x.value;
  return { time: `${h12}:${String(p.minute).padStart(2, '0')} ${p.hour < 12 ? 'AM' : 'PM'}`, hhmm: `${String(p.hour).padStart(2, '0')}:${String(p.minute).padStart(2, '0')}`, abbr, offsetMin: zoneOffsetMin(ms, tz), ...p };
}

/** UTC offset as text: -300 -> "UTC-5", 330 -> "UTC+5:30". */
export function offsetLabel(min) {
  const a = Math.abs(min), h = Math.floor(a / 60), m = a % 60;
  return `UTC${min < 0 ? '-' : '+'}${h}${m ? ':' + String(m).padStart(2, '0') : ''}`;
}

/** Old projects stored "solar time" (12:00 = the sun due south). The UTC instant of a solar hour on a civil date. */
export function solarHourToUtcMs(y, mo, d, solarHour, lon) {
  const eq = sunAt(Date.UTC(y, mo - 1, d, 12) - (lon / 15) * 3600000, 0, lon).eqTime;
  return Date.UTC(y, mo - 1, d) + (solarHour * 60 - 4 * lon - eq) * 60000;
}

// ---------------------------------------------------------------------------
// terrain horizon

/** Horizon elevation in degrees at an azimuth, linear between samples. profile = { stepDeg, elevDeg: [..] } starting at north. */
export function horizonElevation(profile, az) {
  if (!profile || !profile.elevDeg?.length) return 0;
  const n = profile.elevDeg.length, step = profile.stepDeg || 360 / n;
  const x = (((az % 360) + 360) % 360) / step;
  const i = Math.floor(x) % n, j = (i + 1) % n, f = x - Math.floor(x);
  return profile.elevDeg[i] * (1 - f) + profile.elevDeg[j] * f;
}

const SUN_RADIUS_DEG = 0.2666;
const STD_HORIZON_REFRACTION = 0.5667; // 34 arc minutes: the convention behind published sunrise and sunset

/**
 * Is the sun's upper limb above the horizon (flat 0 deg if no profile, else the terrain profile)?
 * The sunrise convention (centre 0.833 deg below a flat horizon) is kept exactly for a flat horizon, so it
 * agrees with NOAA's tables; over higher terrain the refraction scales down with the horizon's elevation.
 * `margin` is how far the upper limb is above (+) or below (-) the horizon, in degrees.
 */
export function sunVisibility(sun, profile) {
  const h = horizonElevation(profile, sun.azimuth);
  const refr = refractionDeg(Math.max(h, 0)) * (STD_HORIZON_REFRACTION / refractionDeg(0));
  const margin = sun.exoElevation + refr + SUN_RADIUS_DEG - h;
  return { margin, visible: margin > 0 };
}

/**
 * First and last moment the sun is above the horizon profile on one local day, scanning each minute.
 * With no profile the horizon is flat, so the result agrees with sunTimes() to within a minute.
 * @returns {{first:number|null, last:number|null, minutes:number}} UTC ms; minutes of direct sun
 */
export function sunAboveHorizon(startMs, endMs, lat, lon, profile) {
  let first = null, last = null, n = 0;
  for (let ms = startMs; ms < endMs; ms += 60000) {
    if (sunVisibility(sunAt(ms, lat, lon), profile).visible) { if (first == null) first = ms; last = ms + 60000; n++; }
  }
  return { first, last, minutes: n };
}

/** Largest horizon elevation in the profile and the azimuth where it happens. */
export function horizonMax(profile) {
  if (!profile?.elevDeg?.length) return { elev: 0, az: 0 };
  let best = 0;
  profile.elevDeg.forEach((e, i) => { if (e > profile.elevDeg[best]) best = i; });
  return { elev: profile.elevDeg[best], az: best * (profile.stepDeg || 360 / profile.elevDeg.length) };
}

// ---------------------------------------------------------------------------
// the roof model's frame

/**
 * Compass bearing of the model's front (+Z) in TRUE degrees. `facing` is the studio's "Front faces" value,
 * the bearing the front would have if the model's north were true north. `headingDeg` is how far the
 * model's north is turned from true north (site.json modelHeadingDeg: bearing in the model = true bearing +
 * heading). It already includes the grid convergence of the model's fitting projection (about +1.5 deg at
 * Sioux Falls in UTM 14, about -3.3 deg at Missoula in Montana State Plane), so nothing here is tied to a
 * city. Pass the sun's true azimuth minus this to get the azimuth in the model.
 */
export function modelFacing(facing, headingDeg = 0) { return facing - headingDeg; }

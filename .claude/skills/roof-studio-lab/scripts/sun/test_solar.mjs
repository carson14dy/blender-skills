// Tests js/solar.js against reference/sun-reference.json (NOAA tables, USNO, NREL SPA) and Python zoneinfo.
//   node test_solar.mjs            (SITE=path/to/site to test another copy)
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const site = process.env.SITE || path.resolve(here, '../../../../../handoffs/studio-lab/site');
const S = await import(pathToFileURL(path.join(site, 'js/solar.js')).href);
const ref = JSON.parse(fs.readFileSync(path.join(here, 'reference/sun-reference.json'), 'utf8'));

let fails = 0;
const stats = {};
function check(name, ok, detail = '') { if (!ok) { fails++; console.log('FAIL', name, detail); } }
function track(key, v, limit, what) {
  const s = (stats[key] ??= { max: 0, n: 0, limit, what });
  s.n++; if (Math.abs(v) > Math.abs(s.max)) s.max = v;
  if (Math.abs(v) > limit) { fails++; console.log('FAIL', key, what, 'error', v.toFixed(4), '>', limit); }
}
const localMin = (ms, tz) => { const f = S.formatLocal(ms, tz); return f.hour * 60 + f.minute + f.second / 60; };

// 1. sunrise, solar noon, sunset: every day of 2026 against NOAA's tables ------------------------------------
for (const c of ref.cities) {
  for (let m = 1; m <= 12; m++) {
    for (let d = 1; d <= new Date(Date.UTC(2026, m, 0)).getUTCDate(); d++) {
      const t = S.sunTimes(2026, m, d, c.lat, c.lon, c.tz), k = `${m}-${d}`;
      if (t.sunrise == null || t.sunset == null) { check(`${c.name} ${k} rise/set exists`, false); continue; }
      // NOAA's table prints sunrise/sunset rounded to the minute and noon to the second
      track(`NOAA sunrise ${c.name}`, localMin(t.sunrise, c.tz) - c.noaa.sunrise[k], 1.0, 'minutes');
      track(`NOAA sunset  ${c.name}`, localMin(t.sunset, c.tz) - c.noaa.sunset[k], 1.0, 'minutes');
      track(`NOAA noon    ${c.name}`, localMin(t.solarNoon, c.tz) - c.noaa.noon[k], 0.5, 'minutes');
    }
  }
}

// 2. positions against USNO (an independent almanac) ---------------------------------------------------------
for (const r of ref.positions) {
  if (!r.usno) continue;
  const p = S.sunAt(r.utcMs, r.lat, r.lon);
  track('USNO altitude (geometric)', p.exoElevation - r.usno.altitudeGeometric, 0.03, 'degrees');
  let da = p.azimuth - r.usno.azimuth; da = ((da + 540) % 360) - 180;
  track('USNO azimuth', da, 0.05, 'degrees');
}
for (const r of ref.usnoDays) {
  const c = ref.cities.find((x) => x.name === r.city);
  const t = S.sunTimes(2026, r.m, r.d, c.lat, c.lon, c.tz);
  // USNO is asked for a fixed offset (standard time + DST by date) and returns whole minutes
  track('USNO sunrise', localMin(t.sunrise, c.tz) - r.sunrise, 1.5, 'minutes');
  track('USNO sunset', localMin(t.sunset, c.tz) - r.sunset, 1.5, 'minutes');
}

// 3. the published NREL SPA test case (independent of both) --------------------------------------------------
{
  const s = ref.spa, p = S.sunAt(Date.parse(s.utc), s.lat, s.lon);
  const dz = 90 - p.exoElevation - s.zenith, dzr = 90 - p.elevation - s.zenith;
  let da = p.azimuth - s.azimuth; da = ((da + 540) % 360) - 180;
  console.log(`SPA: zenith ${(90 - p.exoElevation).toFixed(4)} (geometric) / ${(90 - p.elevation).toFixed(4)} (refracted) vs ${s.zenith}; azimuth ${p.azimuth.toFixed(4)} vs ${s.azimuth}`);
  check('SPA zenith within 0.1 deg', Math.min(Math.abs(dz), Math.abs(dzr)) < 0.1, `${dz} ${dzr}`);
  check('SPA azimuth within 0.1 deg', Math.abs(da) < 0.1, String(da));
}

// 4. the house clock: wall-clock time <-> UTC across both 2026 clock changes ---------------------------------
for (const r of ref.positions) {
  const f = S.formatLocal(r.utcMs, r.tz);
  check(`clock ${r.city} ${r.m}/${r.d} ${r.local}`, f.hhmm === r.local && f.offsetMin === r.offsetMin && f.abbr === r.abbr, `${f.hhmm} ${f.offsetMin} ${f.abbr}`);
  const [h, mi] = r.local.split(':').map(Number);
  check(`localToUtc ${r.city} ${r.m}/${r.d} ${r.local}`, S.localToUtc(r.y, r.m, r.d, h, mi, r.tz) === r.utcMs);
}
check('spring-forward gap reads as 03:30 CDT', S.localToUtc(2026, 3, 8, 2, 30, 'America/Chicago') === Date.UTC(2026, 2, 8, 8, 30));
check('fall-back overlap takes the first 01:30', S.localToUtc(2026, 11, 1, 1, 30, 'America/Chicago') === Date.UTC(2026, 10, 1, 6, 30));
check('day length 23 h on 8 Mar', S.dayBounds(2026, 3, 8, 'America/Chicago').minutes === 1380);
check('day length 25 h on 1 Nov', S.dayBounds(2026, 11, 1, 'America/Chicago').minutes === 1500);
check('day length 24 h on 21 Jun', S.dayBounds(2026, 6, 21, 'America/Denver').minutes === 1440);
check('Phoenix has no DST', S.zoneOffsetMin(Date.UTC(2026, 6, 1), 'America/Phoenix') === -420 && S.zoneOffsetMin(Date.UTC(2026, 0, 1), 'America/Phoenix') === -420);
check('offset label', S.offsetLabel(-300) === 'UTC-5' && S.offsetLabel(330) === 'UTC+5:30');

// 5. Missoula numbers quoted in the plan ---------------------------------------------------------------------
{
  const m = ref.cities.find((c) => c.name.startsWith('Missoula'));
  const n = S.sunTimes(2026, 12, 21, m.lat, m.lon, m.tz);
  const p = S.sunAt(n.solarNoon, m.lat, m.lon);
  console.log(`Missoula 21 Dec: solar noon ${S.formatLocal(n.solarNoon, m.tz).time}, elevation ${p.elevation.toFixed(2)} deg (plan: about 19.7)`);
  check('Missoula 21 Dec noon sun about 19.7 deg', Math.abs(p.elevation - 19.7) < 0.15, String(p.elevation));
}

// 6. terrain horizon -----------------------------------------------------------------------------------------
{
  const prof = { stepDeg: 1, elevDeg: Array.from({ length: 360 }, (_, i) => (i >= 90 && i <= 270 ? 12 : 0)) }; // a 12 deg wall to the south
  check('horizon interpolation', Math.abs(S.horizonElevation(prof, 89.5) - 6) < 1e-9 && S.horizonElevation(prof, 180) === 12 && S.horizonElevation(prof, 359.5) === 0);
  check('no profile = flat horizon', S.horizonElevation(null, 123) === 0 && S.horizonMax(null).elev === 0);
  const c = ref.cities[1];
  const b = S.dayBounds(2026, 12, 21, c.tz);
  const flat = S.sunAboveHorizon(b.start, b.end, c.lat, c.lon, null);
  const t = S.sunTimes(2026, 12, 21, c.lat, c.lon, c.tz);
  track('flat scan vs sunTimes (rise)', (flat.first - t.sunrise) / 60000, 1.5, 'minutes');
  track('flat scan vs sunTimes (set)', (flat.last - t.sunset) / 60000, 1.5, 'minutes');
  const wall = S.sunAboveHorizon(b.start, b.end, c.lat, c.lon, prof);
  check('a 12 deg wall to the south: sun appears later and sets earlier, noon (19.7 deg) clears it', wall.first > flat.first + 30 * 60000 && wall.last < flat.last - 30 * 60000 && wall.minutes > 0 && wall.minutes < flat.minutes, `${wall.minutes} of ${flat.minutes}`);
  const ridge = { stepDeg: 1, elevDeg: Array.from({ length: 360 }, (_, i) => (i >= 100 && i <= 150 ? 8 : 0)) }; // ridge to the south-east, where the sun rises in midwinter
  const east = S.sunAboveHorizon(b.start, b.end, c.lat, c.lon, ridge);
  check('an eastern ridge makes the sun appear later and leaves sunset alone', east.first > flat.first + 20 * 60000 && Math.abs(east.last - flat.last) < 2 * 60000, `${(east.first - flat.first) / 60000} min later`);
  console.log(`Missoula 21 Dec: flat sunrise ${S.formatLocal(flat.first, c.tz).time}, behind an 8 deg eastern ridge ${S.formatLocal(east.first, c.tz).time}`);
}

// 7. model frame ---------------------------------------------------------------------------------------------
check('modelFacing', S.modelFacing(180, 0.321) === 179.679 && S.modelFacing(180) === 180);

console.log('\nTolerances (max error observed / limit, n):');
for (const [k, s] of Object.entries(stats)) console.log(`  ${k.padEnd(30)} ${s.max.toFixed(4).padStart(9)} / ${s.limit} ${s.what}, n=${s.n}`);
console.log(fails ? `\n${fails} FAILURE(S)` : '\nall sun tests passed');
process.exit(fails ? 1 : 0);

// Tests js/irradiance.js: physical identities, calibration against NASA POWER, symmetry, terrain, the shading hook.
//   node test_irradiance.mjs     (SITE=path/to/site to test another copy)
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
const here = path.dirname(fileURLToPath(import.meta.url));
const site = process.env.SITE || path.resolve(here, '../../../../../handoffs/studio-lab/site');
const I = await import(pathToFileURL(path.join(site, 'js/irradiance.js')).href);
const S = await import(pathToFileURL(path.join(site, 'js/solar.js')).href);
const sunFile = JSON.parse(fs.readFileSync(path.join(site, 'lab/data/sun-1601-s-discovery-ave.json'), 'utf8'));

let fails = 0;
const ok = (name, cond, detail = '') => { if (!cond) { fails++; console.log('FAIL', name, detail); } else console.log('ok  ', name, detail); };
const near = (a, b, t) => Math.abs(a - b) <= t;
const R = sunFile.clearSkyRef, cellElev = R.gridCell.lonLatElevationM[2], elev = sunFile.elevationM;

// 1. clear-sky model sanity --------------------------------------------------------------------------------
{
  const c = I.ineichenPerez(90, 172, 0, 3.0);
  ok('sun overhead, sea level, TL 3: GHI 900-1100, DNI 700-950 W/m2', c.ghi > 900 && c.ghi < 1100 && c.dni > 700 && c.dni < 950, JSON.stringify({ ghi: c.ghi.toFixed(0), dni: c.dni.toFixed(0), dhi: c.dhi.toFixed(0) }));
  ok('GHI = DNI cos z + DHI exactly', near(c.ghi, c.dni + c.dhi, 1e-9));
  const lo = I.ineichenPerez(30, 80, 0, 2.0), hi = I.ineichenPerez(30, 80, 0, 5.0);
  ok('hazier sky: less direct, more diffuse share', hi.dni < lo.dni && hi.dhi / hi.ghi > lo.dhi / lo.ghi);
  ok('higher site, clearer: more direct', I.ineichenPerez(30, 80, 2000, 3).dni > I.ineichenPerez(30, 80, 0, 3).dni);
  ok('night is zero', I.ineichenPerez(-5, 80, 0, 3).ghi === 0);
  ok('Kasten-Young airmass: 1.0 overhead, 2.0 at 30 deg, about 38 at the horizon', near(I.airmass(90), 1, 0.01) && near(I.airmass(30), 2, 0.02) && near(I.airmass(0), 38, 1));
  ok('extraterrestrial (1361 W/m2 constant): about 1409 early Jan, 1316 early Jul', near(I.extraterrestrial(3), 1409, 4) && near(I.extraterrestrial(185), 1316, 4), `${I.extraterrestrial(3).toFixed(1)} ${I.extraterrestrial(185).toFixed(1)}`);
  ok('Haurwitz overhead: 1098 exp(-0.057) = 1037', near(I.haurwitz(90), 1037.2, 0.5));
}

// 2. calibration to NASA POWER ---------------------------------------------------------------------------------
const fit = I.fitTurbidity(R.ghi, sunFile.lat, sunFile.lon, cellElev);
ok('turbidity fits every month (no clamping), plausible 1.5-6', fit.clamped.every((c) => !c) && fit.tl.every((t) => t > 1.5 && t < 6), fit.tl.map((t) => t.toFixed(2)).join(' '));
ok('GHI matches POWER to 0.005 kWh/m2/day', fit.residual.every((r) => Math.abs(r) < 0.005));
let dn = [], dh = [];
for (let m = 0; m < 12; m++) { const c = I.dailyComponents(m, sunFile.lat, sunFile.lon, cellElev, fit.tl[m]); dn.push((c.dni / R.dni[m] - 1) * 100); dh.push((c.dhi / R.dhi[m] - 1) * 100); }
const mean = (a) => a.reduce((x, y) => x + y, 0) / a.length;
ok('direct beam vs POWER (not fitted): mean within 8 %, every month within 15 %', Math.abs(mean(dn)) < 8 && dn.every((x) => Math.abs(x) < 15), `mean ${mean(dn).toFixed(1)}%, ${Math.min(...dn).toFixed(0)}..${Math.max(...dn).toFixed(0)}%`);
console.log(`     info: diffuse vs POWER mean ${mean(dh).toFixed(0)}% (${Math.min(...dh).toFixed(0)}..${Math.max(...dh).toFixed(0)}%): Ineichen-Perez gives less sky light than POWER's clear-sky product`);
{ // Haurwitz is an independent clear-sky model: compare its yearly GHI with the fitted model's
  let hz = 0, ip = 0;
  for (let m = 0; m < 12; m++) { const { samples, hours } = I.daySamples(m, sunFile.lat, sunFile.lon, elev, fit.tl[m], null); hz += samples.reduce((s, x) => s + I.haurwitz(x.sun.elevation), 0) * hours / 1000 * I.DAYS[m]; ip += samples.reduce((s, x) => s + x.sky.ghi, 0) * hours / 1000 * I.DAYS[m]; }
  ok('Haurwitz yearly clear-sky GHI within 10 % of the fitted model', Math.abs(hz / ip - 1) < 0.10, `Haurwitz ${hz.toFixed(0)} vs fitted ${ip.toFixed(0)} kWh/m2/yr (${((hz / ip - 1) * 100).toFixed(1)}%)`);
  const powerYear = R.ghi.reduce((s, v, m) => s + v * I.DAYS[m], 0);
  ok('yearly clear-sky GHI equals POWER (it was fitted to it) within 0.5 %', Math.abs(ip / powerYear - 1) < 0.005, `${ip.toFixed(0)} vs ${powerYear.toFixed(0)}`);
}

// 3. faces -------------------------------------------------------------------------------------------------------------
const site0 = { lat: sunFile.lat, lon: sunFile.lon, elevationM: elev, tl: fit.tl, horizon: null };
const mk = (id, tiltDeg, azDeg) => ({ id, tiltDeg, azDeg });
const F = I.faceIrradiation([mk('flat', 0, 180), mk('S27', 26.6, 180), mk('E27', 26.6, 90), mk('W27', 26.6, 270), mk('N27', 26.6, 0), mk('S90', 90, 180), ...[10, 20, 30, 35, 40, 50, 60].map((t) => mk('S' + t, t, 180))], site0);
const A = Object.fromEntries(F.map((f) => [f.id, f]));
ok('a flat face gets exactly the horizontal GHI (no ground term)', near(A.flat.annual, R.ghi.reduce((s, v, m) => s + v * I.DAYS[m], 0), 15) && A.flat.parts.ground === 0, `${A.flat.annual.toFixed(0)}`);
ok('ranking: S > E ~ W > N for a 6/12 roof', A.S27.annual > A.E27.annual && A.E27.annual > A.N27.annual && near(A.E27.annual, A.W27.annual, A.E27.annual * 0.01), `S ${A.S27.annual.toFixed(0)} E ${A.E27.annual.toFixed(0)} W ${A.W27.annual.toFixed(0)} N ${A.N27.annual.toFixed(0)}`);
const tilts = [0, 10, 20, 30, 35, 40, 50, 60].map((t) => [t, (t === 0 ? A.flat : A['S' + t]).annual]);
const bestTilt = tilts.reduce((a, b) => (b[1] > a[1] ? b : a))[0];
ok('best fixed south tilt for cloudless sun at 43.5 N is 30-40 deg', bestTilt >= 30 && bestTilt <= 40, `best ${bestTilt} deg: ` + tilts.map((t) => `${t[0]}:${t[1].toFixed(0)}`).join(' '));
ok('winter share: a vertical south wall gets more in Dec than in Jun', A.S90.monthly[11] / 31 > A.S90.monthly[5] / 30);
ok('total = beam + sky + ground', F.every((f) => near(f.parts.beam + f.parts.diffuse + f.parts.ground, f.annual, 1e-6 * f.annual)));
{ // Klein representative days vs every day of the year, for a south 30 deg face
  let tot = 0;
  for (let doy = 1; doy <= 365; doy++) {
    const d = new Date(Date.UTC(2026, 0, doy)), m = d.getUTCMonth();
    const { samples, hours } = I.daySamples(m, sunFile.lat, sunFile.lon, elev, fit.tl[m], null, 10, doy);
    tot += samples.reduce((s, x) => s + I.planeOfArray(mk('x', 30, 180), x.sky, x.sun, { direct: true }).total, 0) * hours / 1000;
  }
  ok('Klein representative days agree with summing all 365 days within 1.5 %', Math.abs(A.S30.annual / tot - 1) < 0.015, `Klein ${A.S30.annual.toFixed(0)} vs every day ${tot.toFixed(0)} (${((A.S30.annual / tot - 1) * 100).toFixed(2)}%)`);
}

// 4. terrain horizon and the shading hook --------------------------------------------------------------------------
{
  const ridgeSE = { stepDeg: 1, built: 't', radiusKm: 40, elevDeg: Array.from({ length: 360 }, (_, i) => (i >= 90 && i <= 160 ? 15 : 0)) }; // a ridge to the east and south-east
  const T = I.faceIrradiation([mk('S27', 26.6, 180), mk('E27', 26.6, 90), mk('W27', 26.6, 270)], { ...site0, horizon: ridgeSE });
  const B = I.faceIrradiation([mk('S27', 26.6, 180), mk('E27', 26.6, 90), mk('W27', 26.6, 270)], site0);
  ok('a south-east ridge never adds sunlight', T.every((t, i) => t.annual <= B[i].annual + 1e-9));
  const loss = T.map((t, i) => 1 - t.annual / B[i].annual);
  ok('the ridge costs the east face most, the west face least', loss[1] > loss[0] && loss[0] > loss[2] && loss[1] > 0.03, `loss S ${(loss[0] * 100).toFixed(1)}% E ${(loss[1] * 100).toFixed(1)}% W ${(loss[2] * 100).toFixed(1)}%`);
  ok('sky-view factor: open 1, a 15 deg ridge across 71 of 360 degrees about 0.987', I.skyViewFactor(null) === 1 && near(I.skyViewFactor(ridgeSE), 1 - (71 / 360) * (1 - Math.cos(15 * Math.PI / 180) ** 2), 1e-3), String(I.skyViewFactor(ridgeSE)));
  const half = I.faceIrradiation([mk('S27', 26.6, 180)], { ...site0, shade: () => 0.5 })[0];
  ok('shading hook: a 0.5 multiplier halves the face and keeps the unshaded base', near(half.annual, B[0].annual * 0.5, 1e-6) && near(half.base, B[0].annual, 1e-6));
  const some = I.faceIrradiation([mk('a', 26.6, 180), mk('b', 26.6, 180)], { ...site0, shade: (id, m) => (id === 'b' && m >= 5 && m <= 7 ? 0.6 : 1) });
  ok('shading hook: per face, per month', near(some[0].annual, B[0].annual, 1e-6) && some[1].annual < some[0].annual && some[1].shade[6] === 0.6 && some[1].shade[0] === 1);
}

// 5. face orientation from a roof-plane normal --------------------------------------------------------------------
{
  const tilt = (deg, az) => ({ x: -Math.sin(az) * Math.sin(deg), y: Math.cos(deg), z: Math.cos(az) * Math.sin(deg) });
  const o1 = I.faceOrientation(tilt(Math.atan(0.5), 0), 180); // slope toward the front, which faces south
  ok('plane sloping to the front of a south-facing house faces south, tilt atan(6/12)', near(o1.azDeg, 180, 1e-6) && near(o1.tiltDeg, 26.565, 0.01), JSON.stringify(o1));
  ok('toward +x (model east) faces east', near(I.faceOrientation({ x: 0.5, y: 0.866, z: 0 }, 180).azDeg, 90, 1e-6));
  ok('model heading is carried in the true front bearing (179.679)', near(I.faceOrientation({ x: 0, y: 0.866, z: 0.5 }, S.modelFacing(180, 0.321)).azDeg, 179.679, 1e-6));
  ok('a flat roof has tilt 0 and a defined bearing', I.faceOrientation({ x: 0, y: 1, z: 0 }, 180).tiltDeg === 0);
}

// 6. a plausibility check against NREL PVWatts v8 (all-sky typical year, same house) ---------------------------------
{
  const pv = JSON.parse(fs.readFileSync(path.join(here, 'reference/pvwatts-sioux-falls.json'), 'utf8'));
  const mine = (a) => F.find((f) => f.id === a).daily;
  const rS = mine('S27').map((v, m) => v / mine('flat')[m]), rP = pv.solradMonthly.S.map((v, m) => v / pv.solradMonthly.flat[m]);
  const worst = Math.max(...rS.map((r, m) => Math.abs(r / rP[m] - 1)));
  ok('monthly south-6/12 over flat ratio within 20 % of PVWatts every month (winter differs most: cloudless vs all-sky)', worst < 0.20, `worst ${(worst * 100).toFixed(1)}%; mine ${rS.map((x) => x.toFixed(2)).join(' ')} | PVWatts ${rP.map((x) => x.toFixed(2)).join(' ')}`);
  ok('summer (Apr-Sep) ratios within 6 %', [3, 4, 5, 6, 7, 8].every((m) => Math.abs(rS[m] / rP[m] - 1) < 0.06));
  ok('cloudless winter ratio is at least the all-sky one (more direct beam)', rS[0] >= rP[0] && rS[11] >= rP[11]);
  const ann = (id) => F.find((f) => f.id === id).annual;
  console.log(`     info: ratios to the south face, mine (cloudless) vs PVWatts (all-sky): flat ${(ann('flat') / ann('S27')).toFixed(2)} vs ${(pv.annualKwhM2.flat / pv.annualKwhM2.S).toFixed(2)}, E ${(ann('E27') / ann('S27')).toFixed(2)} vs ${(pv.annualKwhM2.E / pv.annualKwhM2.S).toFixed(2)}, W ${(ann('W27') / ann('S27')).toFixed(2)} vs ${(pv.annualKwhM2.W / pv.annualKwhM2.S).toFixed(2)}, N ${(ann('N27') / ann('S27')).toFixed(2)} vs ${(pv.annualKwhM2.N / pv.annualKwhM2.S).toFixed(2)}`);
}

// 7. real weather on a face (typical year) ---------------------------------------------------------------------------
{
  const wxFile = JSON.parse(fs.readFileSync(path.join(site, 'lab/data/weather-1601-s-discovery-ave.json'), 'utf8'));
  const c = wxFile.power.climatology, wx = { ghi: c.ghi, dhi: c.dhi };
  const pv = JSON.parse(fs.readFileSync(path.join(here, 'reference/pvwatts-sioux-falls.json'), 'utf8'));
  const faces5 = [mk('flat', 0, 180), mk('S', 26.6, 180), mk('E', 26.6, 90), mk('W', 26.6, 270), mk('N', 26.6, 0)];
  const G = I.faceIrradiation(faces5, site0), T = Object.fromEntries(G.map((g) => [g.id, I.weatherAdjusted(g, wx)]));
  const st = G[0].stats;
  const clearAsWeather = I.weatherAdjusted(G[1], { ghi: st.ghi, dhi: st.dhi });
  ok('weather = the model\'s own clear sky gives back the cloudless result exactly', near(clearAsWeather.annual, G[1].annual, 1e-6 * G[1].annual), `${clearAsWeather.annual.toFixed(2)} vs ${G[1].annual.toFixed(2)}`);
  ok('a level face gets the real average GHI to within 0.1 % (it is rescaled to it; the Hay-Davies cap at 5 deg sun makes the last 0.02 %)', near(T.flat.annual, I.yearSum(c.ghi), 1e-3 * T.flat.annual), `${T.flat.annual.toFixed(1)} vs ${I.yearSum(c.ghi).toFixed(1)}`);
  const worst = Math.max(...['S', 'E', 'W', 'N', 'flat'].map((k) => Math.abs(T[k].annual / pv.annualKwhM2[k] - 1)));
  ok('typical-year faces within 6 % of NREL PVWatts (NSRDB typical year, Perez transposition)', worst < 0.06, ['S', 'E', 'W', 'N', 'flat'].map((k) => `${k} ${T[k].annual.toFixed(0)} vs ${pv.annualKwhM2[k].toFixed(0)}`).join(' | '));
  const rr = (k) => T[k].annual / T.S.annual, rp = (k) => pv.annualKwhM2[k] / pv.annualKwhM2.S;
  ok('face-to-face ratios within 3 % of PVWatts', ['E', 'W', 'N', 'flat'].every((k) => Math.abs(rr(k) / rp(k) - 1) < 0.03), ['E', 'W', 'N', 'flat'].map((k) => `${k} ${rr(k).toFixed(3)} vs ${rp(k).toFixed(3)}`).join(' '));
  ok('weather only takes sunlight away from every face', faces5.every((f, i) => T[f.id].annual < G[i].annual));
  ok('the north face loses least to weather, the south face most (cloud removes beam, adds diffuse)', 1 - T.N.annual / G[4].annual < 1 - T.S.annual / G[1].annual);
  const shaded = I.faceIrradiation([mk('S', 26.6, 180)], { ...site0, shade: () => 0.5 })[0];
  ok('shading still multiplies into the typical year', near(I.weatherAdjusted(shaded, wx).annual, T.S.annual * 0.5, 1e-6 * T.S.annual));
  ok('UV dose: UVI 1 all day is 2.16 kJ/m2', near(I.uvDoseKjPerDay(1), 2.16, 1e-9));
  const uv = c.uv.reduce((s, u, m) => s + I.uvDoseKjPerDay(u) * I.DAYS[m], 0);
  ok('yearly horizontal UV dose for Sioux Falls is plausible (500-1200 kJ/m2)', uv > 500 && uv < 1200, `${uv.toFixed(0)} kJ/m2`);
}

// 8. the real NSRDB data (25 years, 4 km) now in the weather file --------------------------------------------------------
{
  const wxFile = JSON.parse(fs.readFileSync(path.join(site, 'lab/data/weather-1601-s-discovery-ave.json'), 'utf8'));
  const n = wxFile.nsrdb;
  ok('NSRDB block is present, 20+ years, no email or URL in the file', !!n && n.years.length >= 20 && !/@|https?:\/\/[^"]*email/i.test(JSON.stringify(n).replace(/https:\/\/nsrdb\.nlr\.gov\//, '')), n ? `${n.years[0]}-${n.years[n.years.length - 1]}, ${n.years.length} years` : 'missing');
  if (n) {
    const c = wxFile.power.climatology, pv = JSON.parse(fs.readFileSync(path.join(here, 'reference/pvwatts-sioux-falls.json'), 'utf8'));
    const gap = I.yearSum(n.mean.ghi) / I.yearSum(c.ghi) - 1;
    ok('NSRDB and NASA POWER agree on annual horizontal sunlight within 3 %', Math.abs(gap) < 0.03, `NSRDB ${I.yearSum(n.mean.ghi).toFixed(0)} vs POWER ${I.yearSum(c.ghi).toFixed(0)} kWh/m2 (${(gap * 100).toFixed(2)}%)`);
    ok('every NSRDB month is clear sky above actual, and monthly GHI within 15 % of POWER', n.mean.ghi.every((v, m) => v < n.mean.csGhi[m] && Math.abs(v / c.ghi[m] - 1) < 0.15));
    ok('NSRDB year-to-year spread is plausible (+-12 % of the mean)', n.annualByYear.ghi.every((v) => Math.abs(v / (n.annualByYear.ghi.reduce((a, b) => a + b) / n.annualByYear.ghi.length) - 1) < 0.12), `${Math.min(...n.annualByYear.ghi)}..${Math.max(...n.annualByYear.ghi)}`);
    ok('NSRDB typical year ("tmy") is within 3 % of the multi-year mean', Math.abs(I.yearSum(n.tmy.ghi) / I.yearSum(n.mean.ghi) - 1) < 0.03);
    const faces5 = [mk('flat', 0, 180), mk('S', 26.6, 180), mk('E', 26.6, 90), mk('W', 26.6, 270), mk('N', 26.6, 0)];
    const G = I.faceIrradiation(faces5, site0);
    const T = Object.fromEntries(G.map((g) => [g.id, I.weatherAdjusted(g, { ghi: n.tmy.ghi, dhi: n.tmy.dhi }).annual]));
    ok('NSRDB typical year on faces: level ground within 1 % and every face within 4 % of PVWatts (same data)', Math.abs(T.flat / pv.annualKwhM2.flat - 1) < 0.01 && ['S', 'E', 'W', 'N'].every((k) => Math.abs(T[k] / pv.annualKwhM2[k] - 1) < 0.04), ['flat', 'S', 'E', 'W', 'N'].map((k) => `${k} ${T[k].toFixed(0)} vs ${pv.annualKwhM2[k].toFixed(0)}`).join(' | '));
  }
}

console.log(fails ? `\n${fails} FAILURE(S)` : '\nall irradiance tests passed');
process.exit(fails ? 1 : 0);

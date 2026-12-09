// Tests js/pv.js and the PVWatts file for the demo house (lab/data/pvwatts-<id>.json).   node test_pv.mjs
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
const here = path.dirname(fileURLToPath(import.meta.url));
const site = process.env.SITE || path.resolve(here, '../../../../../handoffs/studio-lab/site');
const P = await import(pathToFileURL(path.join(site, 'js/pv.js')).href);
const I = await import(pathToFileURL(path.join(site, 'js/irradiance.js')).href);
const pvf = JSON.parse(fs.readFileSync(path.join(site, 'lab/data/pvwatts-1601-s-discovery-ave.json'), 'utf8'));
const wx = JSON.parse(fs.readFileSync(path.join(site, 'lab/data/weather-1601-s-discovery-ave.json'), 'utf8'));
const sun = JSON.parse(fs.readFileSync(path.join(site, 'lab/data/sun-1601-s-discovery-ave.json'), 'utf8'));
let fails = 0;
const ok = (name, cond, detail = '') => { if (!cond) { fails++; console.log('FAIL', name, detail); } else console.log('ok  ', name, detail); };
const near = (a, b, t) => Math.abs(a - b) <= t;

// sizing
ok('217 ft2 roof face, 60 % covered at 190 W/m2 = 2.30 kW', near(P.defaultKw(217.1), 2.30, 0.01), P.defaultKw(217.1).toFixed(3));
ok('kW and panel ft2 convert back and forth', near(P.kwFromPanelFt2(P.panelFt2FromKw(3.7)), 3.7, 1e-9) && near(P.panelFt2FromKw(1), 56.6, 0.2), P.panelFt2FromKw(1).toFixed(1));
// arithmetic
const perKw = [50, 60, 80, 100, 120, 130, 135, 120, 100, 80, 55, 45];
const e = P.estimate({ perKw, kw: 2 });
ok('estimate scales by kW', near(e.annual, 2 * perKw.reduce((a, b) => a + b), 1e-9));
ok('annual range is +-10 % and monthly +-30 %', near(e.annualLo, e.annual * 0.9, 1e-9) && near(e.annualHi, e.annual * 1.1, 1e-9) && near(e.monthlyLo[6], e.monthly[6] * 0.7, 1e-9) && near(e.monthlyHi[6], e.monthly[6] * 1.3, 1e-9));
ok('terrain/shading factor multiplies month by month', near(P.estimate({ perKw, kw: 1, factor: Array(12).fill(0.5) }).annual, e.annual / 4, 1e-9));
const t = P.total([e, P.estimate({ perKw, kw: 1 })]);
ok('total adds faces and keeps the same ranges (errors not assumed to cancel)', near(t.annual, e.annual * 1.5, 1e-9) && near(t.annualHi, t.annual * 1.1, 1e-9));
ok('round10', P.round10(1234) === 1230 && P.round10(1235) === 1240 && P.round10(4) === 0);
// matching
ok('matchFace: same orientation', P.matchFace({ tiltDeg: 26.37, azDeg: 269.68 }, pvf.faces).label === 'Plane 1');
ok('matchFace: wraps around north (359.7 vs 0.2)', P.matchFace({ tiltDeg: 26.15, azDeg: 0.2 }, [{ tiltDeg: 26.15, azDeg: 359.7, label: 'n' }]).label === 'n');
ok('matchFace: a different roof returns null', P.matchFace({ tiltDeg: 45, azDeg: 180 }, pvf.faces) === null);
ok('matchFace: flat roofs ignore bearing', P.matchFace({ tiltDeg: 0, azDeg: 10 }, [{ tiltDeg: 0, azDeg: 200, label: 'f' }]).label === 'f');

// the real PVWatts file
ok('file: PVWatts v8, NSRDB typical year, 14.08 % losses, roof mounted, standard module, no personal data', pvf.source.model === 'pvwattsv8' && /NSRDB/.test(pvf.weather.source) && pvf.inputs.lossesTotalPct === 14.08 && pvf.inputs.array_type === 1 && pvf.inputs.module_type === 0 && !/@/.test(JSON.stringify(pvf)));
ok('file: category losses add up to 14.08 % (multiplicatively, as PVWatts does)', near(100 * (1 - Object.values(pvf.inputs.lossesByCategoryPct).reduce((p, v) => p * (1 - v / 100), 1)), 14.08, 0.01));
ok('file: every face has 12 monthly values that sum to the annual', pvf.faces.every((f) => f.acMonthlyKwhPerKw.length === 12 && near(f.acMonthlyKwhPerKw.reduce((a, b) => a + b), f.acAnnualKwhPerKw, 0.5)));
const by = Object.fromEntries(pvf.faces.map((f) => [f.label, f]));
ok('file: south best, north worst, east and west close', by['Plane 5'].acAnnualKwhPerKw > by['Plane 1'].acAnnualKwhPerKw && by['Plane 1'].acAnnualKwhPerKw > by['Plane 4'].acAnnualKwhPerKw && near(by['Plane 1'].acAnnualKwhPerKw / by['Plane 2'].acAnnualKwhPerKw, 1, 0.05), pvf.faces.map((f) => `${f.label} ${f.acAnnualKwhPerKw}`).join(' | '));
ok('file: south 6/12 roof makes 1,200-1,600 kWh per kW (a Midwest roof)', by['Plane 5'].acAnnualKwhPerKw > 1200 && by['Plane 5'].acAnnualKwhPerKw < 1600);
ok('file: AC output is 70-85 % of the sunlight on the face (losses, heat, inverter)', pvf.faces.every((f) => { const r = f.acAnnualKwhPerKw / f.poaAnnualKwhM2; return r > 0.70 && r < 0.85; }), pvf.faces.map((f) => (f.acAnnualKwhPerKw / f.poaAnnualKwhM2).toFixed(3)).join(' '));
ok('file: summer months beat winter months on a south face', by['Plane 5'].acMonthlyKwhPerKw[6] > 1.8 * by['Plane 5'].acMonthlyKwhPerKw[11]);

// the page's own sunlight vs PVWatts' (a cross-check shown on screen)
const R = sun.clearSkyRef, fit = I.fitTurbidity(R.ghi, sun.lat, sun.lon, R.gridCell.lonLatElevationM[2]);
const faces = [{ id: 'S', tiltDeg: 26.15, azDeg: 179.68 }, { id: 'W', tiltDeg: 26.37, azDeg: 269.68 }, { id: 'E', tiltDeg: 26.37, azDeg: 89.68 }, { id: 'N', tiltDeg: 26.15, azDeg: 359.68 }];
const G = I.faceIrradiation(faces, { lat: sun.lat, lon: sun.lon, elevationM: sun.elevationM, tl: fit.tl, horizon: null });
const wanted = { S: 'Plane 5', W: 'Plane 1', E: 'Plane 2', N: 'Plane 4' };
const diffs = G.map((g) => [g.id, I.weatherAdjusted(g, { ghi: wx.nsrdb.mean.ghi, dhi: wx.nsrdb.mean.dhi }).annual / by[wanted[g.id]].poaAnnualKwhM2 - 1]);
ok('the page\'s typical-year sunlight on each face is within 4 % of PVWatts\' own', diffs.every(([, d]) => Math.abs(d) < 0.04), diffs.map(([k, d]) => `${k} ${(d * 100).toFixed(1)}%`).join(' '));

console.log(fails ? `\n${fails} FAILURE(S)` : '\nall PV tests passed');
process.exit(fails ? 1 : 0);

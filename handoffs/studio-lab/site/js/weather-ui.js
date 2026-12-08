// "Real weather history" (Project tab, under Sunlight by roof face): what clouds, snow and UV do at this place, from
// lab/data/weather-<house>.json (built by scripts/sun/weather.py; the page cannot call any weather service itself).
//
//   sunlight   clear-sky vs actual horizontal sunlight by month, cloud loss, year-to-year spread
//   per face   typical-year kWh/m2 on every roof face (the cloudless model rescaled to the real weather, irradiance.js)
//   snow       days per month with at least 1 inch on the ground at the nearest airport (NOAA GHCN-Daily) - context only
//   UV         UV index by month (NASA POWER) and the yearly erythemal UV dose on the horizontal and on each face
//
// Source order: NSRDB (4 km, many years) first, NASA POWER (0.5 degree cell) as the fallback and the cross-check.
// Labels: "Estimate from N years of satellite data", "Estimate only, confirmed on site". Never a forecast.

import { MONTHS, DAYS, weatherAdjusted, yearSum, uvDoseKjPerDay } from './irradiance.js';

const SVGNS = 'http://www.w3.org/2000/svg';
const el = (name, attrs = {}, text) => { const e = document.createElement(name); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); if (text != null) e.textContent = text; return e; };
const sv = (name, attrs = {}, text) => { const e = document.createElementNS(SVGNS, name); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); if (text != null) e.textContent = text; return e; };
const fmt0 = (n) => Math.round(n).toLocaleString('en-US');
export const ESTIMATE_LABEL = 'Estimate only, confirmed on site';

/** Grouped bar chart (one bar per series per month) with optional min-max whiskers on the last series. */
export function barChart({ series, whiskers = null, top, unit, label, step = 1 }) {
  const W = 320, H = 124, L = 30, R = 6, T = 8, B = 18;
  const svg = sv('svg', { class: 'sun-chart', viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': label });
  const gw = (W - L - R) / 12, n = series.length, bw = (gw - 4) / n;
  const Y = (v) => T + (1 - Math.min(v, top) / top) * (H - T - B);
  for (const t of [0, top / 2, top]) { svg.append(sv('line', { class: 'axis', x1: L, x2: W - R, y1: Y(t), y2: Y(t) })); svg.append(sv('text', { x: L - 4, y: Y(t) + 3, 'text-anchor': 'end' }, String(+(t.toFixed(step))))); }
  series.forEach((s, k) => s.values.forEach((v, m) => {
    if (v == null) return;
    const bar = sv('rect', { class: `bar s${n === 1 ? 1 : k}`, x: L + m * gw + 2 + k * bw, y: Y(v), width: Math.max(1, bw - 1), height: Math.max(0, Y(0) - Y(v)), rx: 1.5 });
    bar.append(sv('title', {}, `${MONTHS[m]}: ${s.name} ${v.toFixed(step)} ${unit}`));
    svg.append(bar);
  }));
  if (whiskers) whiskers.forEach((w, m) => {
    if (!w) return;
    const x = L + m * gw + gw / 2;
    svg.append(sv('line', { class: 'whisker', x1: x, x2: x, y1: Y(w[0]), y2: Y(w[1]) }), sv('line', { class: 'whisker', x1: x - 3, x2: x + 3, y1: Y(w[0]), y2: Y(w[0]) }), sv('line', { class: 'whisker', x1: x - 3, x2: x + 3, y1: Y(w[1]), y2: Y(w[1]) }));
  });
  for (let m = 0; m < 12; m++) svg.append(sv('text', { x: L + m * gw + gw / 2, y: H - 5, 'text-anchor': 'middle' }, MONTHS[m][0]));
  return svg;
}

/** NSRDB first, NASA POWER otherwise: { main, other } monthly means (see render). */
export function pickSource(wx) {
  const n = wx.nsrdb, p = wx.power, c = p?.climatology;
  const span = c ? c.period.match(/(\d{4})\D+(\d{4})/) : null;
  const power = c ? { name: 'NASA POWER', ghi: c.ghi, dhi: c.dhi, dni: c.dni, csGhi: c.csGhi, nYears: span ? Number(span[2]) - Number(span[1]) + 1 : 25, period: c.period, cell: p.grid } : null;
  const nsrdb = n ? { name: 'NSRDB', ghi: n.mean.ghi, dhi: n.mean.dhi, dni: n.mean.dni, csGhi: n.mean.csGhi, nYears: n.years.length, period: `${n.years[0]}-${n.years[n.years.length - 1]}`, cell: `${n.version}, cell ${n.cell.lat.toFixed(3)}, ${n.cell.lon.toFixed(3)}` } : null;
  return { main: nsrdb || power, other: nsrdb ? power : null };
}

export function createWeatherUI({ $, S, getFaces, getHouseId }) {
  const body = $('wxBody');
  let cache = { id: null, data: null, error: null }, key = '', last = null;

  async function load(id) {
    if (cache.id === id && (cache.data || cache.error)) return cache;
    cache = { id, data: null, error: null };
    try {
      const r = await fetch(`lab/data/weather-${id}.json`, { cache: 'no-store' });
      if (!r.ok) throw new Error(r.status === 404 ? 'no weather file for this house' : `HTTP ${r.status}`);
      cache.data = await r.json();
    } catch (e) { cache.error = String(e.message || e); }
    return cache;
  }

  const pick = pickSource;

  function yearly(wx, src) {
    if (src.name === 'NSRDB') return wx.nsrdb.annualByYear.years.map((y, i) => [y, wx.nsrdb.annualByYear.ghi[i]]);
    const g = wx.power.daily.monthlyMeanByYear.ghi, dpm = wx.power.daily.daysPerMonthByYear;
    return Object.keys(g).filter((y) => dpm[y].every((d, m) => d >= DAYS[m] - 1)).map((y) => [Number(y), yearSum(g[y])]); // full years only
  }

  function render(wx) {
    const faces = getFaces();
    const { main, other } = pick(wx);
    const kids = [];
    const tags = el('div', { class: 'sun-tags' });
    for (const t of [`Estimate from ${main.nYears} years of satellite data`, ESTIMATE_LABEL, 'Not a forecast']) tags.append(el('span', { class: 'sun-tag' }, t));
    kids.push(tags);
    const stamp = `${main.name} ${main.period} (${main.cell}). Data fetched ${wx.generated}.`;
    kids.push(el('p', { class: 'hint' }, stamp + (wx.nsrdb ? '' : ' NSRDB (4 km) is not loaded for this house yet, so NASA POWER (a cell about 50 km wide) is used.')));

    // 1. clear sky vs actual
    const clear = main.csGhi, act = main.ghi;
    const lossM = act.map((v, m) => (clear[m] > 0 ? (1 - v / clear[m]) * 100 : 0));
    const lossY = (1 - yearSum(act) / yearSum(clear)) * 100;
    kids.push(el('h4', { class: 'solar-h' }, 'Clear-sky vs actual sunlight on level ground, kWh/m² per day'));
    kids.push(barChart({ series: [{ name: 'clear sky', values: clear }, { name: 'actual (average)', values: act }], top: Math.ceil(Math.max(...clear) + 0.5), unit: 'kWh/m²/day', label: `Clear-sky and actual sunlight by month. Cloud loss ${lossY.toFixed(0)}% over the year.`, step: 1 }));
    const key1 = el('div', { class: 'wx-key' }); key1.append(el('i', { class: 'k0' }), document.createTextNode(' clear sky  '), el('i', { class: 'k1' }), document.createTextNode(' actual, average year'));
    kids.push(key1);
    const grid = el('div', { class: 'solar-months wx-loss' });
    lossM.forEach((v, m) => grid.append(el('span', {}, MONTHS[m]), el('b', {}, `${v.toFixed(0)}%`)));
    kids.push(el('p', { class: 'hint' }, `Cloud loss: clouds and haze take ${lossY.toFixed(0)}% of the clear-sky sunlight over the year (${fmt0(yearSum(act))} instead of ${fmt0(yearSum(clear))} kWh/m²). By month:`));
    kids.push(grid);
    const yrs = yearly(wx, main);
    if (yrs.length > 1) {
      const v = yrs.map((x) => x[1]);
      kids.push(el('p', { class: 'hint' }, `Year to year (${yrs[0][0]}-${yrs[yrs.length - 1][0]}, ${main.name}): ${fmt0(Math.min(...v))} to ${fmt0(Math.max(...v))} kWh/m² per year, average ${fmt0(v.reduce((a, b) => a + b, 0) / v.length)}. A single year can differ from the average by ${(Math.max(...v.map((x) => Math.abs(x / (v.reduce((a, b) => a + b, 0) / v.length) - 1))) * 100).toFixed(0)}%.`));
    }
    if (other) kids.push(el('p', { class: 'hint' }, `Two sources: ${main.name} says ${fmt0(yearSum(main.ghi))}, ${other.name} says ${fmt0(yearSum(other.ghi))} kWh/m² a year (gap ${(((yearSum(other.ghi) / yearSum(main.ghi)) - 1) * 100).toFixed(1)}%).`));

    // 2. per face, typical year
    const typ = faces.map((f) => ({ f, t: weatherAdjusted(f.res, { ghi: main.ghi, dhi: main.dhi }) }));
    typ.sort((a, b) => b.t.annual - a.t.annual);
    const tbl = el('table', { class: 'solar-table' });
    tbl.append(el('caption', {}, 'Roof faces, typical year vs cloudless (kWh per m² per year)'));
    const head = el('tr'); for (const h of ['Face', 'Typical', 'Cloudless', 'Weather takes']) head.append(el('th', { scope: 'col' }, h));
    const thead = el('thead'); thead.append(head); tbl.append(thead);
    const tb = el('tbody');
    for (const { f, t } of typ) {
      const tr = el('tr');
      tr.append(el('td', {}, `${f.label} · ${f.dir} · ${f.pitch}`), el('td', { class: 'num' }, fmt0(t.annual)), el('td', { class: 'num' }, fmt0(f.res.annual)), el('td', { class: 'num' }, `${((1 - t.annual / f.res.annual) * 100).toFixed(0)}%`));
      tb.append(tr);
    }
    tbl.append(tb); kids.push(tbl);
    kids.push(el('p', { class: 'hint' }, 'Typical year: the cloudless model rescaled, month by month, so level ground gets the real average sunlight and sky light, then each face keeps its own angle (checked against NREL PVWatts: within about 4%). Trees and neighbouring buildings are still not counted unless a shading file says so.'));

    // 3. snow
    const sn = wx.snow;
    kids.push(el('h4', { class: 'solar-h' }, `Snow on the ground: days per month with at least 1 inch, ${sn.station.name.replace(/, [A-Z]{2} US$/, '')}`));
    const whis = sn.minDaysPerMonth.map((lo, m) => (lo == null ? null : [lo, sn.maxDaysPerMonth[m]]));
    kids.push(barChart({ series: [{ name: 'average days with snow on the ground', values: sn.meanDaysPerMonth }], whiskers: whis, top: 30, unit: 'days', label: 'Average days per month with at least 1 inch of snow on the ground, with the range over the years', step: 0 }));
    const snowYear = sn.meanDaysPerMonth.reduce((a, b) => a + (b || 0), 0);
    kids.push(el('p', { class: 'hint' }, `About ${snowYear.toFixed(0)} days a year (${sn.years[0]}-${sn.years[sn.years.length - 1]}; whiskers show the lowest and highest year). Measured at the airport ${sn.station.distanceKm} km away, on open ground. Context, not a loss figure: a pitched roof sheds snow sooner than the ground does.`));

    // 4. UV
    const uvClim = wx.power.climatology.uv;
    const uvYears = Object.values(wx.power.daily.monthlyMeanByYear.uv);
    const uvWhis = uvClim.map((_, m) => { const v = uvYears.map((y) => y[m]).filter((x) => x != null); return v.length ? [Math.min(...v), Math.max(...v)] : null; });
    kids.push(el('h4', { class: 'solar-h' }, 'UV index by month (24-hour average, NASA POWER)'));
    kids.push(barChart({ series: [{ name: 'UV index', values: uvClim }], whiskers: uvWhis, top: Math.ceil(Math.max(...uvWhis.map((w) => (w ? w[1] : 0)), ...uvClim) + 0.4), unit: 'UV index', label: 'Average UV index by month with the range over the last years', step: 1 }));
    const dose = uvClim.reduce((s, u, m) => s + uvDoseKjPerDay(u) * DAYS[m], 0);
    const doseRows = typ.map(({ f, t }) => {
      const kj = uvClim.reduce((s, u, m) => s + uvDoseKjPerDay(u) * DAYS[m] * (main.ghi[m] > 0 ? t.daily[m] / main.ghi[m] : 0), 0);
      return [f, kj];
    });
    const ut = el('table', { class: 'solar-table' });
    ut.append(el('caption', {}, `Yearly UV dose (erythemal, kJ/m²). Level ground: ${fmt0(dose)}. Relative comparison between faces, broadband scaling: not an absolute dose per face.`));
    const uh = el('tr'); for (const h of ['Face', 'UV (relative)', 'vs level']) uh.append(el('th', { scope: 'col' }, h));
    const uth = el('thead'); uth.append(uh); ut.append(uth);
    const utb = el('tbody');
    for (const [f, kj] of doseRows) { const tr = el('tr'); tr.append(el('td', {}, `${f.label} · ${f.dir} · ${f.pitch}`), el('td', { class: 'num' }, fmt0(kj)), el('td', { class: 'num' }, `${Math.round((kj / dose) * 100)}%`)); utb.append(tr); }
    ut.append(utb); kids.push(ut);
    kids.push(el('p', { class: 'hint' }, 'UV caveat: this is the standard sunburn-weighted (erythemal) UV that satellites report, scaled to each face by its share of the year\'s sunlight. It is only for comparing faces and years. It is NOT a shingle-life figure: shingles age from heat, moisture, wind and the asphalt itself as well as UV, and a face with more UV is not necessarily the one that fails first.'));
    kids.push(el('p', { class: 'hint' }, `Sources: ${wx.nsrdb ? 'NREL NSRDB, ' : ''}NASA POWER (UV, cloud, snow model), NOAA GHCN-Daily station ${sn.station.id}. All public data. Snow depth from NASA POWER's model is not used because the airport measures it.`));
    body.replaceChildren(...kids);
    last = { source: main.name, nYears: main.nYears, cloudLossPct: lossY, snowDays: snowYear, uvDoseKj: dose, faces: typ.map(({ f, t }) => ({ label: f.label, dir: f.dir, typical: t.annual, cloudless: f.res.annual })), station: sn.station.id, generated: wx.generated, gapPct: other ? ((yearSum(other.ghi) / yearSum(main.ghi)) - 1) * 100 : null };
  }

  async function refresh({ force = false } = {}) {
    const open = $('wxSec').open;
    if (!open) return;
    const faces = getFaces();
    const id = getHouseId();
    const k = [id, open, faces?.length, faces?.map((f) => f.res.annual.toFixed(1)).join()].join('|');
    if (!open || (!force && k === key)) return;
    key = k;
    if (!id) { body.replaceChildren(el('p', { class: 'hint' }, 'No weather file for typed or city locations. Open a measured house, or run scripts/sun/weather.py for this place.')); last = null; return; }
    if (!faces?.length) { body.replaceChildren(el('p', { class: 'hint' }, 'No roof planes to measure yet.')); return; }
    body.replaceChildren(el('p', { class: 'hint' }, 'Loading weather history…'));
    const c = await load(id);
    if (!$('wxSec').open) return;
    if (c.error) { body.replaceChildren(el('p', { class: 'hint' }, `No weather file for this house yet (${c.error}). Run scripts/sun/weather.py for it.`)); last = null; return; }
    render(c.data);
  }
  $('wxSec').addEventListener('toggle', () => refresh({ force: true }));
  return { refresh, summary: () => last, ensure: async (id) => (await load(id)).data };
}

// The Sun section of the Project tab: location, date, house-local time, "Now", play-the-day, the readout
// and the day chart. The sun maths lives in solar.js; app.js owns the light and asks this module for the
// instant (instant()) and is told when to relight (onChange).
//
// State (S.sun): lat, lon (degrees east), tz (IANA), facing, headingDeg, horizon, info, ymd {y,m,d},
// min (minutes after the local midnight that starts the day: the slider steps in real UTC time, so a day
// with a clock change is 23 or 25 hours long and every position is unique).

import * as Solar from './solar.js';

const pad = (n) => String(n).padStart(2, '0');
const NAMES16 = ['N', 'NNE', 'NE', 'ENE', 'E', 'ESE', 'SE', 'SSE', 'S', 'SSW', 'SW', 'WSW', 'W', 'WNW', 'NW', 'NNW'];
const compass = (az) => NAMES16[Math.round((((az % 360) + 360) % 360) / 22.5) % 16];
const ymdStr = ({ y, m, d }) => `${y}-${pad(m)}-${pad(d)}`;
const parseYmd = (s) => { const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s || ''); return m ? { y: +m[1], m: +m[2], d: +m[3] } : null; };
const SVG = 'http://www.w3.org/2000/svg';
const svgEl = (name, attrs = {}, text) => { const e = document.createElementNS(SVG, name); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); if (text != null) e.textContent = text; return e; };
const html = (name, attrs = {}, text) => { const e = document.createElement(name); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); if (text != null) e.textContent = text; return e; };

export const SUN_LABEL = 'Estimate only, confirmed on site';

export function createSunUI({ $, S, onChange }) {
  const st = S.sun;
  let bounds = null, boundsKey = '';
  let playing = false, raf = 0, last = 0, lastPaint = 0;
  let dayCache = { key: '', v: null };

  // ---- time ----------------------------------------------------------------------------------------------
  function dayBounds() {
    const k = `${ymdStr(st.ymd)}|${st.tz}`;
    if (k !== boundsKey) { bounds = Solar.dayBounds(st.ymd.y, st.ymd.m, st.ymd.d, st.tz); boundsKey = k; }
    return bounds;
  }
  const instant = () => dayBounds().start + st.min * 60000;
  const wallClock = () => Solar.formatLocal(instant(), st.tz);

  function setYmd(ymd, { keepWall = true, minutes } = {}) {
    const w = keepWall ? wallClock() : null;
    st.ymd = ymd;
    const b = dayBounds();
    if (minutes != null) st.min = minutes;
    else if (w) st.min = (Solar.localToUtc(ymd.y, ymd.m, ymd.d, w.hour, w.minute, st.tz) - b.start) / 60000;
    st.min = Math.max(0, Math.min(b.minutes - 1, st.min));
  }

  // ---- location --------------------------------------------------------------------------------------------
  const CITY = () => [...$('pLoc').options].find((o) => o.value !== 'custom' && Math.abs(Number(o.value) - st.lat) < 0.05 && Math.abs(Number(o.dataset.lon) - st.lon) < 0.3);
  function syncLocSelect() { const c = CITY(); $('pLoc').value = c ? c.value : 'custom'; }
  function ensureTzOption(tz) {
    const sel = $('pTz');
    if (![...sel.options].some((o) => o.value === tz)) sel.append(new Option(tz.replace(/_/g, ' '), tz));
    sel.value = tz;
  }
  function writeInputs() {
    $('pLat').value = Number(st.lat.toFixed(4)); $('pLon').value = Number(st.lon.toFixed(4)); ensureTzOption(st.tz);
    $('pDate').value = ymdStr(st.ymd); syncLocSelect();
  }

  /** Set the place. Keeps the wall-clock time and date. `info` is the sun-<house>.json for a measured house. */
  function setLocation({ lat, lon, tz, headingDeg = 0, horizon = null, info = null }) {
    const w = wallClock();
    st.lat = lat; st.lon = lon; st.headingDeg = headingDeg; st.horizon = horizon; st.info = info;
    if (tz && tz !== st.tz) st.tz = tz;
    // the same wall-clock date in the new zone
    setYmd(st.ymd, { keepWall: false, minutes: 0 });
    st.min = Math.max(0, Math.min(dayBounds().minutes - 1, (Solar.localToUtc(st.ymd.y, st.ymd.m, st.ymd.d, w.hour, w.minute, st.tz) - dayBounds().start) / 60000));
    writeInputs(); render(); onChange({ quick: false });
  }

  // ---- derived values (cached per day and place) ------------------------------------------------------
  function day() {
    const key = `${ymdStr(st.ymd)}|${st.lat}|${st.lon}|${st.tz}|${st.horizon?.built ?? ''}`;
    if (dayCache.key === key) return dayCache.v;
    const b = dayBounds();
    const times = Solar.sunTimes(st.ymd.y, st.ymd.m, st.ymd.d, st.lat, st.lon, st.tz);
    const hmax = Solar.horizonMax(st.horizon);
    const terrain = st.horizon && hmax.elev > 0.3 ? Solar.sunAboveHorizon(b.start, b.end, st.lat, st.lon, st.horizon) : null;
    const path = [];
    for (let ms = b.start; ms <= b.end; ms += 10 * 60000) {
      const p = Solar.sunAt(ms, st.lat, st.lon);
      if (p.elevation > -2) path.push({ ms, az: p.azimuth, el: p.elevation, vis: Solar.sunVisibility(p, st.horizon).visible });
    }
    dayCache = { key, v: { bounds: b, times, terrain, path, hmax } };
    return dayCache.v;
  }

  // ---- drawing ------------------------------------------------------------------------------------------------
  function chart(dv, now) {
    const W = 320, H = 132, L = 26, R = 8, T = 8, B = 22;
    const svg = svgEl('svg', { class: 'sun-chart', viewBox: `0 0 ${W} ${H}`, role: 'img' });
    const path = dv.path;
    if (!path.length) { svg.append(svgEl('text', { x: W / 2, y: H / 2, 'text-anchor': 'middle' }, 'The sun does not rise on this day')); return svg; }
    const azs = path.map((p) => p.az);
    let a0 = Math.min(...azs) - 10, a1 = Math.max(...azs) + 10;
    if (a1 - a0 > 300) { a0 = 0; a1 = 360; }
    const hmaxHere = Math.max(0, ...Array.from({ length: Math.round(a1 - a0) + 1 }, (_, i) => Solar.horizonElevation(st.horizon, a0 + i)));
    const eTop = Math.min(90, Math.ceil((Math.max(...path.map((p) => p.el), hmaxHere) + 6) / 10) * 10);
    const X = (a) => L + ((a - a0) / (a1 - a0)) * (W - L - R);
    const Y = (e) => T + (1 - e / eTop) * (H - T - B);
    // ground and terrain horizon
    const pts = [];
    for (let a = Math.floor(a0); a <= Math.ceil(a1); a += 1) pts.push(`${X(a).toFixed(1)},${Y(Solar.horizonElevation(st.horizon, a)).toFixed(1)}`);
    svg.append(svgEl('polygon', { class: 'ground', points: `${X(Math.floor(a0))},${Y(0)} ${pts.join(' ')} ${X(Math.ceil(a1))},${Y(0)}` }));
    svg.append(svgEl('line', { class: 'axis', x1: L, x2: W - R, y1: Y(0), y2: Y(0) }));
    // axes
    for (let a = Math.ceil(a0 / 45) * 45; a <= a1; a += 45) {
      svg.append(svgEl('line', { class: 'axis', x1: X(a), x2: X(a), y1: Y(0), y2: Y(0) + 3 }));
      svg.append(svgEl('text', { x: X(a), y: H - 8, 'text-anchor': 'middle' }, `${compass(a)} ${((a % 360) + 360) % 360}°`));
    }
    for (let e = 0; e <= eTop; e += eTop > 50 ? 30 : 15) svg.append(svgEl('text', { x: L - 4, y: Y(e) + 3, 'text-anchor': 'end' }, `${e}°`));
    // path: solid while the sun is up over the horizon, dashed while it is behind terrain or below it
    let seg = [], vis = null;
    const flush = () => { if (seg.length > 1) svg.append(svgEl('polyline', { class: 'path' + (vis ? '' : ' blocked'), points: seg.join(' ') })); };
    for (const p of path) {
      if (vis !== null && p.vis !== vis) { seg.push(`${X(p.az).toFixed(1)},${Y(Math.max(p.el, 0)).toFixed(1)}`); flush(); seg = []; }
      vis = p.vis; seg.push(`${X(p.az).toFixed(1)},${Y(Math.max(p.el, 0)).toFixed(1)}`);
    }
    flush();
    if (now.elevation > -2) svg.append(svgEl('circle', { class: 'now' + (now.visible ? '' : ' blocked'), cx: X(Math.min(Math.max(now.azimuth, a0), a1)), cy: Y(Math.max(now.elevation, 0)), r: 5 }));
    svg.setAttribute('aria-label', `Sun path on ${ymdStr(st.ymd)}: elevation against compass bearing, with the terrain horizon. ${now.visible ? 'The sun is up.' : 'The sun is not shining directly on the house now.'}`);
    return svg;
  }

  function render({ full = true } = {}) {
    const b = dayBounds();
    const slider = $('pHour');
    if (Number(slider.max) !== b.minutes) slider.max = b.minutes;
    slider.value = Math.round(st.min / 5) * 5 > b.minutes ? b.minutes : Math.round(st.min / 5) * 5;
    const w = wallClock();
    $('pHourV').textContent = `${w.time} ${w.abbr}`;
    const slideTxt = `${w.time} ${w.abbr}, ${ymdStr(st.ymd)}`;
    slider.setAttribute('aria-valuetext', slideTxt);
    $('pSunNote').textContent = b.minutes === 1380 ? 'A 23-hour day: the clocks go forward.' : b.minutes === 1500 ? 'A 25-hour day: the clocks go back.' : '';
    if (!full) return;

    const dv = day(), now = Solar.sunAt(instant(), st.lat, st.lon), vis = Solar.sunVisibility(now, st.horizon);
    const hz = Solar.horizonElevation(st.horizon, now.azimuth);
    const fmt = (ms) => (ms == null ? '—' : Solar.formatLocal(ms, st.tz).time);
    const out = $('sunReadout');
    const kv = html('div', { class: 'sun-kv' });
    const add = (k, v, cls) => { kv.append(html('span', {}, k), html('span', cls ? { class: cls } : {}, v)); };
    add('Sun now', `${now.azimuth.toFixed(1)}° ${compass(now.azimuth)} · ${now.elevation.toFixed(1)}° up`);
    if (!vis.visible) {
      add('', now.elevation + 0.27 < 0 ? 'Below the horizon: no direct sun.' : `Behind terrain: the ridge in this direction is ${hz.toFixed(1)}° high, so there is no direct sun.`, 'warn');
    }
    if (dv.times.polar) add('Sunrise', dv.times.polar === 'day' ? 'The sun stays up all day' : 'The sun does not rise');
    else {
      add('Sunrise', fmt(dv.times.sunrise)); add('Solar noon', fmt(dv.times.solarNoon)); add('Sunset', fmt(dv.times.sunset));
      add('Daylight', `${((dv.times.sunset - dv.times.sunrise) / 3600000).toFixed(1)} h on open ground (flat horizon, NOAA method)`);
    }
    if (st.horizon) {
      if (dv.terrain) {
        add('Direct sun', dv.terrain.first == null ? 'None: terrain blocks the sun all day' : `${fmt(dv.terrain.first)} to ${fmt(dv.terrain.last)} (${(dv.terrain.minutes / 60).toFixed(1)} h) with the terrain horizon`, dv.terrain.first == null ? 'warn' : '');
        add('Terrain', `highest ${dv.hmax.elev.toFixed(1)}° toward ${compass(dv.hmax.az)} (${dv.hmax.az}°)`);
      } else add('Terrain', `no terrain blocks the sun (highest ground ${dv.hmax.elev.toFixed(1)}°)`);
    }
    const tag = html('div', { class: 'sun-tag' });
    tag.append(html('b', {}, 'Calculated'), document.createTextNode(` · ${SUN_LABEL}`));
    const info = html('p', { class: 'hint' });
    const src = st.info;
    info.textContent = (src
      ? `Location ${st.lat.toFixed(4)}°, ${st.lon.toFixed(4)}°${src.elevationM != null ? `, ground ${Math.round(src.elevationM)} m` : ''}, ${st.tz}, from the ${src.sources?.location?.name ?? 'geocoder'}${src.sources?.elevation ? ' and USGS 3DEP' : ''}. `
      : `Location ${st.lat.toFixed(4)}°, ${st.lon.toFixed(4)}° (city centre or typed, not this house), ${st.tz}. `)
      + `Clock time follows ${st.tz} daylight saving. North is true north${st.headingDeg ? `; the model is turned ${st.headingDeg.toFixed(2)}° from it and the sun allows for that` : ''}. `
      + (st.horizon ? `Terrain horizon: USGS 3DEP bare earth to ${st.horizon.radiusKm} km. Trees, buildings and neighbours are not included. ` : 'No terrain horizon is loaded for this place: the horizon is flat. ')
      + 'Neighbour and tree shading is not modelled yet.';
    out.replaceChildren(kv, chart(dv, { ...now, visible: vis.visible }), tag, info);
  }

  // ---- play the day ----------------------------------------------------------------------------------------
  function stop() {
    if (!playing) return;
    playing = false; cancelAnimationFrame(raf);
    const b = $('pPlay'); b.setAttribute('aria-pressed', 'false'); b.textContent = '▶ Play the day';
    render(); onChange({ quick: false });
  }
  function play() {
    if (playing) { stop(); return; }
    const dv = day(), b = dv.bounds;
    const t = dv.times;
    const lo = t.sunrise != null ? (t.sunrise - b.start) / 60000 - 20 : 0, hi = t.sunset != null ? (t.sunset - b.start) / 60000 + 20 : b.minutes;
    if (st.min < lo || st.min > hi) st.min = Math.max(0, lo);
    const rate = (hi - lo) / 14; // the whole daylight span plays in 14 s
    playing = true; last = performance.now(); lastPaint = 0;
    const btn = $('pPlay'); btn.setAttribute('aria-pressed', 'true'); btn.textContent = '❚❚ Pause';
    const frame = (now) => {
      if (!playing) return;
      st.min += ((now - last) / 1000) * rate; last = now;
      if (st.min > hi) st.min = lo;
      render({ full: now - lastPaint > 120 }); if (now - lastPaint > 120) lastPaint = now;
      onChange({ quick: true });
      raf = requestAnimationFrame(frame);
    };
    raf = requestAnimationFrame(frame);
  }

  // ---- events --------------------------------------------------------------------------------------------------
  function readInputs() {
    const lat = Number($('pLat').value), lon = Number($('pLon').value);
    if (Number.isFinite(lat) && Number.isFinite(lon)) { st.lat = Math.max(-66, Math.min(66, lat)); st.lon = Math.max(-180, Math.min(180, lon)); }
  }
  $('pLoc').onchange = (e) => {
    const o = e.target.selectedOptions[0];
    if (!o || o.value === 'custom') return;
    st.info = null; st.horizon = null; st.headingDeg = 0;
    setLocation({ lat: Number(o.value), lon: Number(o.dataset.lon), tz: o.dataset.tz });
  };
  const typed = () => { stop(); readInputs(); st.info = null; st.horizon = null; st.headingDeg = 0; setLocation({ lat: st.lat, lon: st.lon, tz: $('pTz').value }); };
  $('pLat').onchange = typed; $('pLon').onchange = typed; $('pTz').onchange = typed;
  $('pDate').onchange = (e) => { const ymd = parseYmd(e.target.value); if (ymd) { stop(); setYmd(ymd); render(); onChange({ quick: false }); } };
  $('pHour').oninput = (e) => { stop(); st.min = Number(e.target.value); render(); onChange({ quick: true }); };
  $('pHour').onchange = () => onChange({ quick: false });
  $('pNow').onclick = () => {
    stop();
    const ymd = Solar.localYMD(Date.now(), st.tz);
    setYmd(ymd, { keepWall: false, minutes: 0 });
    st.min = Math.max(0, Math.min(dayBounds().minutes - 1, (Date.now() - dayBounds().start) / 60000));
    $('pDate').value = ymdStr(st.ymd); render(); onChange({ quick: false });
  };
  $('pPlay').onclick = play;

  // ---- start up ---------------------------------------------------------------------------------------------------
  st.ymd = Solar.localYMD(Date.now(), st.tz);
  st.min = (Solar.localToUtc(st.ymd.y, st.ymd.m, st.ymd.d, 15, 0, st.tz) - dayBounds().start) / 60000;
  writeInputs(); render({ full: false });

  return {
    instant, render, setLocation, stop,
    /** Project file: the day and the wall-clock time (local, in the house's zone). */
    save() { const w = wallClock(); return { date: ymdStr(st.ymd), hour: w.hour + w.minute / 60, clock: 'local', facing: st.facing }; },
    site() { return { lat: st.lat, lon: st.lon, tz: st.tz }; },
    /** Open a saved day. Old files stored "solar time" (clock !== 'local'): converted through the equation of time. */
    load(sun = {}, job = {}) {
      stop();
      if (Number.isFinite(Number(job.lat)) && Number.isFinite(Number(job.lon)) && job.tz) { st.lat = Number(job.lat); st.lon = Number(job.lon); st.tz = job.tz; st.info = null; st.horizon = null; st.headingDeg = 0; }
      else if (Number.isFinite(Number(job.lat))) { // an older project: latitude only, so take the matching city's longitude and zone
        st.lat = Number(job.lat); st.info = null; st.horizon = null; st.headingDeg = 0;
        const c = [...$('pLoc').options].find((o) => o.value !== 'custom' && Math.abs(Number(o.value) - st.lat) < 0.05);
        if (c) { st.lon = Number(c.dataset.lon); st.tz = c.dataset.tz; }
      }
      const ymd = parseYmd(sun.date) || st.ymd;
      st.ymd = ymd; boundsKey = '';
      const h = Number(sun.hour);
      let ms = null;
      if (Number.isFinite(h)) ms = sun.clock === 'local' ? Solar.localToUtc(ymd.y, ymd.m, ymd.d, Math.floor(h), Math.round((h % 1) * 60), st.tz) : Solar.solarHourToUtcMs(ymd.y, ymd.m, ymd.d, h, st.lon);
      st.min = ms == null ? st.min : Math.max(0, Math.min(dayBounds().minutes - 1, (ms - dayBounds().start) / 60000));
      writeInputs(); render();
    },
  };
}

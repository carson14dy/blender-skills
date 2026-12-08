// Browser test of the Sun section (clock, date, Now, play, DST days, Missoula, light follows the sun, labels).
//   LAB_URL=http://127.0.0.1:8765 LAB_TEST_OUT=/some/dir NODE_PATH=$(npm root -g) node test_sun_ui.js
const fs = require('fs'), path = require('path');
const { open, errors } = require('../test/lib');
const BASE = process.env.LAB_URL || 'http://127.0.0.1:8765';
const DIR = process.env.LAB_TEST_OUT || path.join(process.cwd(), 'lab-test-output');
const SH = DIR + '/shots'; fs.mkdirSync(SH, { recursive: true });
const HOUSE = process.env.LAB_HOUSE || '1601-s-discovery-ave';
let fails = 0;
const ok = (name, cond, detail = '') => { if (!cond) { fails++; console.log('FAIL', name, detail); } else console.log('ok  ', name, detail); };
const near = (a, b, t) => Math.abs(a - b) <= t;

async function setDate(page, ymd) { await page.fill('#pDate', ymd); await page.dispatchEvent('#pDate', 'change'); await page.waitForTimeout(150); }
async function setLocal(page, h, m) { // slider is minutes after local midnight (UTC steps): find it from the clock text
  await page.evaluate(([h, m]) => {
    const s = document.getElementById('pHour');
    // find the slider value whose label reads h:m by scanning in 5 minute steps
    const want = `${((h + 11) % 12) + 1}:${String(m).padStart(2, '0')} ${h < 12 ? 'AM' : 'PM'}`;
    for (let v = 0; v <= Number(s.max); v += 5) { s.value = v; s.dispatchEvent(new Event('input')); if (document.getElementById('pHourV').textContent.startsWith(want)) return; }
    throw new Error('no slider position for ' + want);
  }, [h, m]);
  await page.waitForTimeout(100);
}
const state = (page) => page.evaluate(() => window.roofStudio.sunState());

(async () => {
  const { browser, page, logs, readyMs } = await open({ url: `${BASE}/?measured=${HOUSE}` });
  page.setDefaultTimeout(120000);
  await page.click('.tab[data-tab="project"]'); await page.waitForTimeout(1500);

  // 1. the measured house brings its own location, zone, heading and terrain horizon
  let s = await state(page);
  ok('location from sun file', near(s.lat, 43.5315, 0.001) && near(s.lon, -96.8227, 0.001) && s.tz === 'America/Chicago', `${s.lat},${s.lon} ${s.tz}`);
  ok('heading from site.json', s.headingDeg === 0.321 && near(s.trueFacing, 179.679, 1e-6), `heading ${s.headingDeg} trueFacing ${s.trueFacing}`);
  ok('terrain horizon loaded', s.horizonLoaded);
  ok('label printed', (await page.innerText('#sunReadout')).includes('Estimate only, confirmed on site'));
  ok('slider reads local time with zone', /^\d{1,2}:\d\d (AM|PM) C[SD]T$/.test(await page.innerText('#pHourV')), await page.innerText('#pHourV'));
  await page.screenshot({ path: `${SH}/sun-section.png` });
  await page.locator('#sunSec').screenshot({ path: `${SH}/sun-section-panel.png` });

  // 2. summer solstice, local noon: CDT (UTC-5): the sun is high and near south, the light is on
  await setDate(page, '2026-06-21'); await setLocal(page, 13, 30);
  s = await state(page);
  ok('21 Jun 1:30 PM CDT is 18:30 UTC', s.utc === '2026-06-21T18:30:00.000Z', s.utc);
  ok('21 Jun near solar noon: azimuth near south, elevation about 69.8', near(s.azimuth, 180, 12) && near(s.elevation, 69.8, 1), `${s.azimuth.toFixed(1)} ${s.elevation.toFixed(1)}`);
  ok('light on and visible', s.visible && s.intensity > 3, String(s.intensity));
  // light direction: sun in the south sky -> model +z (front faces south), a little west of south at 1:30 PM -> x negative? (sun is west of south after noon: model east is +x, so x<0)
  ok('afternoon sun is on the front and west side of the model', s.modelDir[2] > 0 && s.modelDir[0] < 0 && s.modelDir[1] > 0.9, JSON.stringify(s.modelDir.map((v) => +v.toFixed(3))));
  await page.screenshot({ path: `${SH}/sun-summer-noon.png` });

  // 3. winter morning before sunrise: no direct sun
  await setDate(page, '2026-12-21'); await setLocal(page, 6, 0);
  s = await state(page);
  ok('21 Dec 6:00 AM CST: below horizon, light off', s.elevation < -10 && s.intensity < 0.05, `${s.elevation.toFixed(1)} ${s.intensity.toFixed(3)}`);
  ok('21 Dec 6:00 AM is 12:00 UTC', s.utc === '2026-12-21T12:00:00.000Z', s.utc);
  await page.screenshot({ path: `${SH}/sun-winter-dawn.png` });
  await setLocal(page, 12, 30);
  s = await state(page);
  ok('21 Dec 12:30 PM: elevation about 23.2 (43.5 N)', near(s.elevation, 90 - 43.53 - 23.44, 0.6), s.elevation.toFixed(2));

  // 4. the two clock changes: day lengths and the slider
  await setDate(page, '2026-03-08'); ok('8 Mar 2026 has a 23-hour slider', (await page.getAttribute('#pHour', 'max')) === '1380' && (await page.innerText('#pSunNote')).includes('23-hour'));
  await setLocal(page, 3, 30); s = await state(page); ok('3:30 AM on 8 Mar is CDT', s.local === '03:30 CDT' && s.utc === '2026-03-08T08:30:00.000Z', `${s.local} ${s.utc}`);
  await setDate(page, '2026-11-01'); ok('1 Nov 2026 has a 25-hour slider', (await page.getAttribute('#pHour', 'max')) === '1500' && (await page.innerText('#pSunNote')).includes('25-hour'));

  // 5. Now button: today in the house's zone, and the clock follows
  await page.click('#pNow'); await page.waitForTimeout(200);
  const nowOut = await page.evaluate(() => ({ date: document.getElementById('pDate').value, clock: document.getElementById('pHourV').textContent }));
  const todayChi = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Chicago' }).format(new Date());
  ok('Now sets today in Chicago', nowOut.date === todayChi, JSON.stringify(nowOut));

  // 6. play the day: the slider moves, then stops
  await setDate(page, '2026-06-21'); await setLocal(page, 6, 0);
  const t0 = await state(page);
  await page.click('#pPlay'); await page.waitForTimeout(2500);
  ok('play button pressed', (await page.getAttribute('#pPlay', 'aria-pressed')) === 'true');
  const t1 = await state(page);
  ok('play moves the sun', Date.parse(t1.utc) > Date.parse(t0.utc) + 30 * 60000, `${t0.local} -> ${t1.local}`);
  await page.screenshot({ path: `${SH}/sun-playing.png` });
  await page.click('#pPlay'); await page.waitForTimeout(300);
  ok('play stops', (await page.getAttribute('#pPlay', 'aria-pressed')) === 'false');

  // 7. Missoula: Mountain time, 19.7 deg at noon on 21 Dec, and the sun file is not the house's
  await page.selectOption('#pLoc', '46.87'); await page.waitForTimeout(300);
  await setDate(page, '2026-12-21'); await setLocal(page, 12, 30);
  s = await state(page);
  ok('Missoula: America/Denver, MST', s.tz === 'America/Denver' && s.local === '12:30 MST' && !s.horizonLoaded && s.headingDeg === 0, `${s.tz} ${s.local}`);
  ok('Missoula 21 Dec 12:30 PM: about 19.7 deg', near(s.elevation, 19.7, 0.4), s.elevation.toFixed(2));
  await page.screenshot({ path: `${SH}/sun-missoula.png` });

  // 7b. a terrain horizon: an 18 deg ridge to the south-east hides the low winter morning sun
  await page.evaluate(() => window.roofStudio.setSunLocation({ lat: 46.87, lon: -113.99, tz: 'America/Denver', horizon: { stepDeg: 1, built: 'test', radiusKm: 40, elevDeg: Array.from({ length: 360 }, (_, i) => (i >= 100 && i <= 150 ? 18 : 1)) } }));
  await setDate(page, '2026-12-21'); await setLocal(page, 9, 0);
  s = await state(page);
  ok('behind the ridge at 9:00 AM: sun is up (elevation > 0) but not visible, light is only the sky', s.elevation > 4 && !s.visible && s.intensity < 0.3, `${s.elevation.toFixed(1)} deg, intensity ${s.intensity.toFixed(2)}`);
  ok('readout says so', (await page.innerText('#sunReadout')).includes('Behind terrain'));
  await page.screenshot({ path: `${SH}/sun-behind-ridge.png` });
  await page.locator('#sunSec').screenshot({ path: `${SH}/sun-behind-ridge-panel.png` });
  await setLocal(page, 13, 0);
  s = await state(page);
  ok('at 1:00 PM the sun is above the ridge line and shining', s.visible && s.intensity > 1.5, `${s.elevation.toFixed(1)} ${s.intensity.toFixed(2)}`);
  const txt = await page.innerText('#sunReadout');
  ok('direct sun hours are listed with the terrain horizon', /Direct sun\s+\d+:\d\d (AM|PM) to \d+:\d\d (AM|PM)/.test(txt) && txt.includes('Terrain'), txt.split('\n').filter((l) => /Direct|Terrain/.test(l)).join(' | '));

  // 8. project file round trip keeps the local time and zone
  const ps = await page.evaluate(() => window.roofStudio.sunProject());
  ok('project saves local clock', ps.sun.clock === 'local' && ps.site.tz === 'America/Denver' && near(ps.site.lon, -113.99, 0.001) && ps.sun.date === '2026-12-21' && near(ps.sun.hour, 13, 0.02), JSON.stringify({ sun: ps.sun, site: ps.site }));

  // 9. back to the measured house: its own sun file returns
  await page.selectOption('#pHouse', `m:${HOUSE}`); await page.waitForTimeout(2500);
  s = await state(page);
  ok('measured house restores its sun file', s.tz === 'America/Chicago' && s.horizonLoaded && s.headingDeg === 0.321, `${s.tz} ${s.horizonLoaded} ${s.headingDeg}`);

  const errs = errors(logs);
  ok('no console errors', errs.length === 0, JSON.stringify(errs.slice(0, 5)));
  await browser.close();

  // phone width, light and dark
  for (const scheme of ['light', 'dark']) {
    const b = await open({ url: `${BASE}/?measured=${HOUSE}`, width: 390, height: 844, scheme, mobile: true });
    await b.page.click('.tab[data-tab="project"]'); await b.page.waitForTimeout(1200);
    const hs = await b.page.evaluate(() => document.documentElement.scrollWidth > innerWidth);
    ok(`phone ${scheme}: no sideways scroll`, !hs);
    await b.page.locator('#sunSec').scrollIntoViewIfNeeded(); await b.page.waitForTimeout(300);
    await b.page.screenshot({ path: `${SH}/sun-phone-${scheme}.png` });
    ok(`phone ${scheme}: no errors`, errors(b.logs).length === 0, JSON.stringify(errors(b.logs).slice(0, 3)));
    await b.browser.close();
  }
  console.log(fails ? `\n${fails} FAILURE(S)` : '\nall sun UI tests passed');
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });

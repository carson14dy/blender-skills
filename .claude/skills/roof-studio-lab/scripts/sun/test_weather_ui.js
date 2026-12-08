// Browser test of "Real weather history" and of the explode-view rule for the sunlight overlay.
//   LAB_URL=... LAB_TEST_OUT=... NODE_PATH=$(npm root -g) node test_weather_ui.js
const fs = require('fs'), path = require('path');
const { open, errors } = require('../test/lib');
const BASE = process.env.LAB_URL || 'http://127.0.0.1:8765';
const DIR = process.env.LAB_TEST_OUT || path.join(process.cwd(), 'lab-test-output');
const SH = DIR + '/shots'; fs.mkdirSync(SH, { recursive: true });
const HOUSE = process.env.LAB_HOUSE || '1601-s-discovery-ave';
let fails = 0;
const ok = (name, cond, detail = '') => { if (!cond) { fails++; console.log('FAIL', name, detail); } else console.log('ok  ', name, detail); };

(async () => {
  const { browser, page, logs } = await open({ url: `${BASE}/?measured=${HOUSE}`, width: 1280, height: 2600 });
  page.setDefaultTimeout(120000);
  await page.click('.tab[data-tab="project"]'); await page.waitForTimeout(1200);

  await page.click('#wxSec > summary'); await page.waitForSelector('#wxBody .solar-table');
  const text = await page.innerText('#wxBody');
  const w = await page.evaluate(() => window.roofStudio.weather());
  console.log('     ' + JSON.stringify({ source: w.source, nYears: w.nYears, cloudLossPct: +w.cloudLossPct.toFixed(1), snowDays: +w.snowDays.toFixed(0), uvDoseKj: Math.round(w.uvDoseKj), station: w.station, gap: w.gapPct }));
  ok('labels: estimate from N years of satellite data, estimate only, not a forecast', /Estimate from \d+ years of satellite data/.test(text) && text.includes('Estimate only, confirmed on site') && text.includes('Not a forecast'));
  ok('source and date stamp', /NASA POWER|NSRDB/.test(text) && /Data fetched \d{4}-\d{2}-\d{2}/.test(text));
  ok('NSRDB is the main source, 20+ years, and the page shows the gap to NASA POWER', w.source === 'NSRDB' && w.nYears >= 20 && w.gapPct != null && Math.abs(w.gapPct) < 3 && /Two sources: NSRDB says [\d,]+, NASA POWER says [\d,]+ kWh\/m² a year \(gap -?\d/.test(text), `${w.source} ${w.nYears} years, gap ${w.gapPct}`);
  ok('cloud loss is a sensible percentage (15-40 % at Sioux Falls)', w.cloudLossPct > 15 && w.cloudLossPct < 40, w.cloudLossPct.toFixed(1));
  ok('clear sky vs actual chart is there', (await page.$$('#wxBody svg.sun-chart')).length >= 3);
  ok('snow: days a year with at least 1 inch (Sioux Falls: 50-80)', w.snowDays > 50 && w.snowDays < 80 && text.includes('at least 1 inch') && w.station === 'USW00014944', `${w.snowDays.toFixed(0)} days, ${w.station}`);
  ok('snow is called context, not a loss', text.includes('Context, not a loss figure'));
  ok('UV: dose figure and the plain caveat', w.uvDoseKj > 500 && w.uvDoseKj < 1200 && text.includes('NOT a shingle-life figure'), `${Math.round(w.uvDoseKj)} kJ/m2`);
  ok('every roof face has a typical-year number below its cloudless number', w.faces.length >= 3 && w.faces.every((f) => f.typical < f.cloudless && f.typical > 200), w.faces.map((f) => `${f.label} ${Math.round(f.typical)}/${Math.round(f.cloudless)}`).join(' '));
  ok('per-face UV is labelled a relative comparison with broadband scaling', text.includes('Relative comparison between faces, broadband scaling'));
  ok('trees still said to be not counted', text.includes('still not counted'));
  const rows = await page.$$eval('#wxBody .solar-table:first-of-type tbody tr', (trs) => trs.map((t) => t.innerText.replace(/\s+/g, ' ')));
  ok('per-face table is ranked best typical year first', rows.length === w.faces.length && rows[0].includes(w.faces[0].label), rows[0]);
  await page.locator('#wxSec').screenshot({ path: `${SH}/weather-panel.png` });

  // the overlay hides in the Layers (explode) view and returns afterwards
  await page.click('#solarSec > summary'); await page.waitForSelector('.solar-table tbody tr');
  await page.check('#solarOverlayOn'); await page.waitForTimeout(300);
  const vis = () => page.evaluate(() => window.roofStudio.three.scene.getObjectByName('SolarOverlay').visible);
  ok('overlay on', await vis());
  await page.click('#tbExplode'); await page.waitForTimeout(800);
  ok('overlay hidden in Layers (explode) view', !(await vis()));
  ok('checkbox stays ticked', await page.isChecked('#solarOverlayOn'));
  await page.click('#tbExplode'); await page.waitForTimeout(800);
  ok('overlay back when the Layers view is off', await vis());

  // a place with no weather file says so
  await page.selectOption('#pLoc', '46.87'); await page.waitForTimeout(500);
  await page.click('#wxSec > summary'); await page.click('#wxSec > summary'); await page.waitForTimeout(300);
  ok('typed or city locations explain there is no weather file', (await page.innerText('#wxBody')).includes('No weather file for typed or city locations'));

  const errs = errors(logs);
  ok('no console errors', errs.length === 0, JSON.stringify(errs.slice(0, 5)));
  await browser.close();

  for (const scheme of ['light', 'dark']) {
    const b = await open({ url: `${BASE}/?measured=${HOUSE}`, width: 390, height: 844, scheme, mobile: true });
    await b.page.click('.tab[data-tab="project"]'); await b.page.waitForTimeout(1200);
    await b.page.click('#wxSec > summary'); await b.page.waitForSelector('#wxBody .solar-table');
    const hs = await b.page.evaluate(() => document.documentElement.scrollWidth > innerWidth || document.getElementById('wxBody').scrollWidth > document.getElementById('wxBody').clientWidth + 1);
    ok(`phone ${scheme}: no sideways scroll`, !hs);
    await b.page.locator('#wxSec').scrollIntoViewIfNeeded(); await b.page.waitForTimeout(300);
    await b.page.screenshot({ path: `${SH}/weather-phone-${scheme}.png` });
    ok(`phone ${scheme}: no errors`, errors(b.logs).length === 0, JSON.stringify(errors(b.logs).slice(0, 3)));
    await b.browser.close();
  }
  console.log(fails ? `\n${fails} FAILURE(S)` : '\nall weather UI tests passed');
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });

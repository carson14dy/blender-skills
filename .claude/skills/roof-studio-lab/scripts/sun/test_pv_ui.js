// Browser test of "Solar estimate": faces, sizes, ranges, labels, assumptions, phone layout.
//   LAB_URL=... LAB_TEST_OUT=... NODE_PATH=$(npm root -g) node test_pv_ui.js
const fs = require('fs'), path = require('path');
const { open, errors } = require('../test/lib');
const BASE = process.env.LAB_URL || 'http://127.0.0.1:8765';
const DIR = process.env.LAB_TEST_OUT || path.join(process.cwd(), 'lab-test-output');
const SH = DIR + '/shots'; fs.mkdirSync(SH, { recursive: true });
const HOUSE = process.env.LAB_HOUSE || '1601-s-discovery-ave';
let fails = 0;
const ok = (name, cond, detail = '') => { if (!cond) { fails++; console.log('FAIL', name, detail); } else console.log('ok  ', name, detail); };
const near = (a, b, t) => Math.abs(a - b) <= t;

(async () => {
  const { browser, page, logs } = await open({ url: `${BASE}/?measured=${HOUSE}`, width: 1280, height: 2800 });
  page.setDefaultTimeout(120000);
  await page.click('.tab[data-tab="project"]'); await page.waitForTimeout(1200);
  await page.click('#pvSec > summary'); await page.waitForSelector('#pvBody .pv-card');
  await page.waitForTimeout(400);
  const text = await page.innerText('#pvBody');
  const s = await page.evaluate(() => window.roofStudio.pv());
  console.log('     ' + JSON.stringify({ total: Math.round(s.totalKwh), range: [Math.round(s.totalLo), Math.round(s.totalHi)], kw: +s.kw.toFixed(1), faces: s.faces.map((f) => `${f.label} ${f.included ? 'on' : 'off'} ${f.kw.toFixed(1)}kW ${Math.round(f.annual)}`) }));
  ok('labels: estimate not a quote; estimate only; PVWatts', ['Estimate, not a quote or a guarantee', 'Estimate only, confirmed on site', 'NREL PVWatts v8'].every((t) => text.includes(t)));
  ok('ranges stated: about +-10 % for a year and +-30 % for a month', text.includes('±10%') && text.includes('±30%') && s.rangeAnnualPct === 10 && s.rangeMonthlyPct === 30);
  ok('a card per roof face (5), each with kW and panel-area inputs', (await page.$$('#pvBody .pv-card')).length === 5 && (await page.$$('#pvBody .pv-sizes input')).length === 10);
  ok('default: the better faces are ticked, the north face is not', s.faces.find((f) => f.label === 'Plane 5').included && !s.faces.find((f) => f.label === 'Plane 4').included);
  const f5 = s.faces.find((f) => f.label === 'Plane 5');
  ok('south face default size is 60 % of 217 ft2 at 190 W/m2 = 2.3 kW and makes about 3,260 kWh', near(f5.kw, 2.30, 0.02) && near(f5.annual, 2.3 * 1418, 60), `${f5.kw.toFixed(2)} kW, ${Math.round(f5.annual)} kWh`);
  ok('each face shows its own range of -10 % to +10 %', s.faces.every((f) => near(f.annualLo / f.annual, 0.9, 1e-6) && near(f.annualHi / f.annual, 1.1, 1e-6)));
  ok('total is the sum of the ticked faces', near(s.totalKwh, s.faces.filter((f) => f.included).reduce((a, f) => a + f.annual, 0), 1e-6));
  ok('numbers are rounded to 10 kWh (no false precision)', /[\d,]+0 kWh a year/.test(text));
  ok('cross-check against the page\'s own sunlight is shown per face', (text.match(/Sunlight on this face: PVWatts [\d,]+ kWh\/m²/g) || []).length === 5);
  ok('no dollars, savings or payback anywhere', !/\$|payback|savings|on your bill/i.test(text.replace('No prices, savings or payback are given.', '')));
  await page.click('#pvBody .pv-assume > summary');
  const t2 = await page.innerText('#pvBody');
  ok('assumptions listed: method, weather, system, losses 14.08 %, size, terrain, trees, snow, UV, no prices', ['PVWatts v8 models', 'typical year', 'standard module, fixed roof mounted', '14.08%', 'cover 60%', 'terrain horizon', 'NOT counted', 'snow loss is 0', 'Real weather history', 'No prices'].every((k) => t2.toLowerCase().includes(k.toLowerCase())));
  ok('UV caveat kept: relative comparison, not a shingle-life figure', t2.includes('not a shingle-life figure'));
  ok('snow is context, not subtracted', t2.includes('Not subtracted'));
  await page.locator('#pvSec').screenshot({ path: `${SH}/pv-panel.png` });

  // editing a size: kW and panel area stay linked and the numbers follow
  const card = page.locator('#pvBody .pv-card', { hasText: 'Plane 5' });
  await card.locator('.pv-sizes input').first().fill('5'); await card.locator('.pv-sizes input').first().dispatchEvent('change'); await page.waitForTimeout(200);
  let s2 = await page.evaluate(() => window.roofStudio.pv());
  const f5b = s2.faces.find((f) => f.label === 'Plane 5');
  const ft = Number(await card.locator('.pv-sizes input').nth(1).inputValue());
  ok('typing 5 kW makes 5 x 1,418 kWh and updates the panel area (about 283 ft2)', near(f5b.annual, 5 * 1418, 60) && near(ft, 283, 2), `${Math.round(f5b.annual)} kWh, ${ft} ft2`);
  await card.locator('.pv-sizes input').nth(1).fill('100'); await card.locator('.pv-sizes input').nth(1).dispatchEvent('change'); await page.waitForTimeout(200);
  s2 = await page.evaluate(() => window.roofStudio.pv());
  ok('typing 100 ft2 of panels gives 1.77 kW', near(s2.faces.find((f) => f.label === 'Plane 5').kw, 1.766, 0.01), String(s2.faces.find((f) => f.label === 'Plane 5').kw));
  await page.evaluate(() => window.roofStudio.pvInclude(3, true)); await page.waitForTimeout(150);
  const s3 = await page.evaluate(() => window.roofStudio.pv());
  ok('ticking the north face adds it to the total', s3.totalKwh > s2.totalKwh && s3.faces.find((f) => f.label === 'Plane 4').included);
  const cover = page.locator('#pvBody .pv-cover input'); await cover.fill('30'); await cover.dispatchEvent('change'); await page.waitForTimeout(200);
  const s4 = await page.evaluate(() => window.roofStudio.pv());
  ok('covering 30 % of each face resets typed sizes and halves the default size', near(s4.faces.find((f) => f.label === 'Plane 4').kw, s3.faces.find((f) => f.label === 'Plane 4').kw / 2, 0.02) && s4.cover === 0.3);

  // a typed or city place has no PVWatts file: say so
  await page.selectOption('#pLoc', '46.87'); await page.waitForTimeout(500);
  await page.click('#pvSec > summary'); await page.click('#pvSec > summary'); await page.waitForTimeout(300);
  ok('a city location says there is no solar estimate instead of guessing', (await page.innerText('#pvBody')).includes('No solar estimate for typed or city locations'));

  const errs = errors(logs);
  ok('no console errors', errs.length === 0, JSON.stringify(errs.slice(0, 5)));
  await browser.close();

  for (const scheme of ['light', 'dark']) {
    const b = await open({ url: `${BASE}/?measured=${HOUSE}`, width: 390, height: 844, scheme, mobile: true });
    await b.page.click('.tab[data-tab="project"]'); await b.page.waitForTimeout(1200);
    await b.page.click('#pvSec > summary'); await b.page.waitForSelector('#pvBody .pv-card');
    const hs = await b.page.evaluate(() => document.documentElement.scrollWidth > innerWidth || document.getElementById('pvBody').scrollWidth > document.getElementById('pvBody').clientWidth + 1);
    ok(`phone ${scheme}: no sideways scroll`, !hs);
    await b.page.locator('#pvSec').scrollIntoViewIfNeeded(); await b.page.waitForTimeout(300);
    await b.page.screenshot({ path: `${SH}/pv-phone-${scheme}.png` });
    ok(`phone ${scheme}: no errors`, errors(b.logs).length === 0, JSON.stringify(errors(b.logs).slice(0, 3)));
    await b.browser.close();
  }
  console.log(fails ? `\n${fails} FAILURE(S)` : '\nall solar estimate UI tests passed');
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });

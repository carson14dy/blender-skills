// Browser test of "Sunlight by roof face": ranking, labels, overlay (off by default, aligned with the roof), the near-field
// shading hook, phone layout.   LAB_URL=... LAB_TEST_OUT=... NODE_PATH=$(npm root -g) node test_solar_ui.js
const fs = require('fs'), path = require('path');
const { open, errors } = require('../test/lib');
const BASE = process.env.LAB_URL || 'http://127.0.0.1:8765';
const DIR = process.env.LAB_TEST_OUT || path.join(process.cwd(), 'lab-test-output');
const SH = DIR + '/shots'; fs.mkdirSync(SH, { recursive: true });
const HOUSE = process.env.LAB_HOUSE || '1601-s-discovery-ave';
let fails = 0;
const ok = (name, cond, detail = '') => { if (!cond) { fails++; console.log('FAIL', name, detail); } else console.log('ok  ', name, detail); };

(async () => {
  const { browser, page, logs } = await open({ url: `${BASE}/?measured=${HOUSE}` });
  page.setDefaultTimeout(120000);
  await page.click('.tab[data-tab="project"]'); await page.waitForTimeout(1200);

  ok('section is collapsed at first', !(await page.$eval('#solarSec', (d) => d.open)));
  ok('no overlay visible before opening', await page.evaluate(() => { const o = window.roofStudio.three.scene.getObjectByName('SolarOverlay'); return !o || !o.visible; }));
  const t0 = Date.now();
  await page.click('#solarSec > summary'); await page.waitForSelector('.solar-table tbody tr'); const ms = Date.now() - t0;
  const faces = await page.evaluate(() => window.roofStudio.solar());
  ok('every roof plane has a result', faces.length >= 3 && faces.every((f) => f.annual > 300 && f.annual < 3000 && f.monthly.length === 12), `${faces.length} planes, ${ms} ms to open and compute`);
  console.log('     ' + faces.map((f) => `${f.label} ${f.dir} ${f.pitch} ${Math.round(f.areaFt2)}ft2 -> ${Math.round(f.annual)}`).join(' | '));
  const rows = await page.$$eval('.solar-table tbody tr', (trs) => trs.map((t) => t.innerText.replace(/\s+/g, ' ')));
  const order = [...faces].sort((a, b) => b.annual - a.annual).map((f) => f.label);
  ok('table is ranked best first', rows.every((r, i) => r.includes(order[i])) && rows.length === faces.length, rows[0]);
  const text = await page.innerText('#solarBody');
  ok('labels: cloudless day and estimate', text.includes('Cloudless day, not a forecast') && text.includes('Estimate only, confirmed on site'));
  ok('says trees and neighbours are not counted yet', text.includes('NOT counted yet'));
  ok('says upper limit, not expected yield', text.includes('upper limit, not an expected yield'));
  ok('names the model and the satellite fit', text.includes('Ineichen-Perez') && text.includes('NASA POWER') && text.includes('Hay-Davies'));
  ok('terrain note present', text.includes('Terrain horizon on'));
  const best = faces.reduce((a, b) => (b.annual > a.annual ? b : a));
  ok('the demo house: its best face faces within 90 deg of south', Math.abs(((best.azDeg - 180 + 540) % 360) - 180) <= 90, `${best.label} ${best.dir}`);
  await page.locator('#solarSec').screenshot({ path: `${SH}/solar-panel.png` });

  // overlay: off by default, then on, aligned with the roof
  ok('overlay checkbox is off by default', !(await page.isChecked('#solarOverlayOn')));
  ok('overlay is hidden', await page.evaluate(() => !window.roofStudio.three.scene.getObjectByName('SolarOverlay').visible));
  await page.screenshot({ path: `${SH}/solar-overlay-off.png` });
  await page.check('#solarOverlayOn'); await page.waitForTimeout(500);
  const ov = await page.evaluate(() => { const o = window.roofStudio.three.scene.getObjectByName('SolarOverlay'); return { visible: o.visible, meshes: o.children.length }; });
  ok('overlay shows one mesh per plane', ov.visible && ov.meshes === faces.length, JSON.stringify(ov));
  const align = await page.evaluate(() => {
    const { THREE, scene } = window.roofStudio.three; const o = scene.getObjectByName('SolarOverlay');
    const roofBox = new THREE.Box3(); scene.traverse((c) => { if (c.isMesh && /RT_layer/.test(c.name) && c.visible) roofBox.expandByObject(c); });
    const b = new THREE.Box3().setFromObject(o);
    const r = (v) => v.toArray().map((x) => +x.toFixed(2));
    return { overlay: [r(b.min), r(b.max)], roof: [r(roofBox.min), r(roofBox.max)], dc: b.getCenter(new THREE.Vector3()).distanceTo(roofBox.getCenter(new THREE.Vector3())) };
  });
  ok('overlay sits on the roof (centres within 1.5 m)', align.dc < 1.5, JSON.stringify(align));
  await page.evaluate(() => window.roofStudio.settle());
  await page.screenshot({ path: `${SH}/solar-overlay-on.png` });

  // choosing a row picks the face and redraws the chart
  const rowsEl = await page.$$('.solar-table tbody tr'); await rowsEl[rowsEl.length - 1].click(); await page.waitForTimeout(200);
  ok('clicking a row selects it', (await page.$eval('.solar-table tbody tr:last-child', (t) => t.classList.contains('sel'))) && (await page.innerText('.solar-h')).includes(order[order.length - 1]));
  await page.screenshot({ path: `${SH}/solar-overlay-selected.png` });
  ok('overlay stays on after redraw', await page.isChecked('#solarOverlayOn'));
  await page.uncheck('#solarOverlayOn'); await page.waitForTimeout(200);
  ok('overlay can be switched off', await page.evaluate(() => !window.roofStudio.three.scene.getObjectByName('SolarOverlay').visible));

  // near-field shading hook: a sun file that carries shading factors changes the label and the numbers
  const before = faces.find((f) => f.label === 'Plane 1').annual;
  await page.evaluate(() => {
    const info = { elevationM: 457, generated: 'x', shading: { source: 'test lidar', year: 2019, faces: { '0': Array(12).fill(0.5) } } };
    window.roofStudio.setSunLocation({ lat: 43.5315, lon: -96.8227, tz: 'America/Chicago', headingDeg: 0.321, horizon: null, info });
  });
  await page.waitForTimeout(500);
  const after = await page.evaluate(() => window.roofStudio.solar());
  const t2 = await page.innerText('#solarBody');
  const a1 = after.find((f) => f.label === 'Plane 1').annual;
  ok('shading factors multiply into the face', a1 < before * 0.75, `${before.toFixed(0)} -> ${a1.toFixed(0)} (no calibration data and no horizon here, so it also changes)`);
  ok('label says includes tree shading (lidar, 2019)', t2.includes('Includes tree shading (lidar, 2019)') && !t2.includes('NOT counted yet'));
  ok('no calibration data -> says not calibrated', t2.includes('not calibrated'));

  const errs = errors(logs);
  ok('no console errors', errs.length === 0, JSON.stringify(errs.slice(0, 5)));
  await browser.close();

  for (const scheme of ['light', 'dark']) {
    const b = await open({ url: `${BASE}/?measured=${HOUSE}`, width: 390, height: 844, scheme, mobile: true });
    await b.page.click('.tab[data-tab="project"]'); await b.page.waitForTimeout(1200);
    await b.page.click('#solarSec > summary'); await b.page.waitForSelector('.solar-table tbody tr');
    await b.page.check('#solarOverlayOn'); await b.page.waitForTimeout(500);
    const hs = await b.page.evaluate(() => document.documentElement.scrollWidth > innerWidth || document.getElementById('solarBody').scrollWidth > document.getElementById('solarBody').clientWidth + 1);
    ok(`phone ${scheme}: no sideways scroll`, !hs);
    await b.page.locator('#solarSec').scrollIntoViewIfNeeded(); await b.page.waitForTimeout(300);
    await b.page.screenshot({ path: `${SH}/solar-phone-${scheme}.png` });
    ok(`phone ${scheme}: no errors`, errors(b.logs).length === 0, JSON.stringify(errors(b.logs).slice(0, 3)));
    await b.browser.close();
  }
  console.log(fails ? `\n${fails} FAILURE(S)` : '\nall solar UI tests passed');
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });

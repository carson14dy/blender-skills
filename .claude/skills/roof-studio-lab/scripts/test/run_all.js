// End-to-end check of the Roof Studio Lab page in headless Chromium (SwiftShader, no real GPU).
// node run_all.js [part]   parts: tabs, suppliers, prices, list, measure, jobtools, lab, wasm, phone, dark, webgpu, iframe (default: all)
const fs = require('fs');
const { open, errors } = require('./lib');
// LAB_URL: where serve.py runs; LAB_TEST_OUT: results and screenshots (default ./lab-test-output);
// LAB_HOUSE: the measured house id from houses/index.json that the Lab tools use.
const path = require('path');
const BASE = process.env.LAB_URL || 'http://127.0.0.1:8765';
const DIR = process.env.LAB_TEST_OUT || path.join(process.cwd(), 'lab-test-output');
const OUT = DIR + '/results';
const SH = DIR + '/shots';
fs.mkdirSync(SH, { recursive: true });
const HOUSE = process.env.LAB_HOUSE || '1601-s-discovery-ave';
fs.mkdirSync(OUT, { recursive: true });
const save = (n, o) => fs.writeFileSync(`${OUT}/${n}.json`, JSON.stringify(o, null, 1));
const only = process.argv[2];
const want = (p) => !only || only.split(',').includes(p);

async function tabs() {
  const { browser, page, logs, readyMs } = await open({ url: `${BASE}/?measured=${HOUSE}` });
  page.setDefaultTimeout(240000);
  const out = { readyMs, tabs: {} };
  for (const t of ['materials', 'layers', 'list', 'build', 'render', 'project', 'lab']) {
    await page.click(`.tab[data-tab="${t}"]`);
    await page.waitForTimeout(400);
    out.tabs[t] = await page.evaluate((t) => { const p = document.querySelector(`.pane[data-pane="${t}"]`); return { visible: !p.hidden, text: p.innerText.length, controls: p.querySelectorAll('button,input,select').length }; }, t);
    await page.screenshot({ path: `${SH}/tab-${t}.png` });
  }
  // toolbar: layers view, cutaway, before, build playback, tap
  await page.click('#tbExplode'); await page.waitForTimeout(1500); await page.screenshot({ path: `${SH}/tool-explode.png` });
  await page.click('#tbExplode'); await page.click('#tbCut'); await page.waitForTimeout(1500); await page.screenshot({ path: `${SH}/tool-cutaway.png` });
  await page.click('#tbCut'); await page.click('#tbBefore'); await page.waitForTimeout(1000); await page.screenshot({ path: `${SH}/tool-before.png` });
  await page.click('#tbBefore');
  out.build = await page.evaluate(async () => { const s = window.roofStudio; s.seek(0.4); await new Promise((r) => setTimeout(r, 300)); const st = s.state; s.seek(1); return { t: st.t, duration: st.duration, layers: st.layers.length }; });
  // product change, layer option, takeoff present
  out.product = await page.evaluate(async () => { const before = window.roofStudio.state.product; await window.roofStudio.setProduct('arch-charcoal'); return { before, after: window.roofStudio.state.product }; });
  out.takeoffRows = await page.evaluate(() => document.querySelectorAll('#takeoff tr').length);
  // snapshot (small), GLB export button state
  out.snapshot = await page.evaluate(async () => { const u = await window.roofStudio.snapshot(640, 360); document.getElementById('dlgSnap').close(); return !!u; });
  out.glbButtonDisabled = await page.evaluate(() => document.getElementById('btnGlb').disabled);
  // switch to a preset and back to the measured house
  await page.click('.tab[data-tab="project"]');
  await page.selectOption('#pHouse', 'ranch-hip'); await page.waitForTimeout(1500);
  out.preset = await page.evaluate(() => window.roofStudio.state.measure.squares);
  await page.selectOption('#pHouse', `m:${HOUSE}`); await page.waitForTimeout(3000);
  out.measured = await page.evaluate(() => window.roofStudio.state.measure.squares);
  out.errors = errors(logs); out.logs = logs.slice(0, 60);
  save('tabs', out); console.log('tabs', JSON.stringify({ readyMs, errors: out.errors, snap: out.snapshot, preset: out.preset, measured: out.measured }));
  await browser.close();
}

async function lab(path = '', name = 'lab') {
  const { browser, page, logs, readyMs } = await open({ url: `${BASE}${path}/?measured=${HOUSE}&tab=lab`, width: 1280, height: 800 });
  page.setDefaultTimeout(300000);
  const res = { readyMs };
  for (const k of ['mvTest', 'compareTest', 'tilesTest', 'splatTest']) {
    const t0 = Date.now();
    res[k] = await page.evaluate(async (k) => { try { return await window.roofStudio.lab.tests[k](); } catch (e) { return { error: e.message }; } }, k);
    res[k + 'WallMs'] = Date.now() - t0;
    const sec = { mvTest: 'lab-modelViewer', compareTest: 'lab-webgpu', tilesTest: 'lab-tiles', splatTest: 'lab-splat' }[k];
    await page.evaluate((id) => document.getElementById(id).scrollIntoView(), sec);
    await page.waitForTimeout(500);
    await page.screenshot({ path: `${SH}/${name}-${k}.png`, timeout: 240000 });
    if (k === 'compareTest') await page.evaluate(() => window.roofStudio.lab.tests.compareToggle(false));
    console.log(name, k, 'done in', res[k + 'WallMs'], 'ms', res[k]?.error || '');
  }
  res.resultsJson = await page.evaluate(() => window.roofStudio.lab.results);
  // a wide view with tiles + splats on, after the sort settles
  await page.evaluate(() => { const { camera, controls } = window.roofStudio.three; camera.position.set(45, 38, 75); controls.target.set(0, 2, 0); controls.update(); window.roofStudio.lab.invalidate(2000); });
  await page.waitForTimeout(25000);
  await page.evaluate(() => window.roofStudio.lab.invalidate(800));
  await page.waitForTimeout(6000);
  await page.screenshot({ path: `${SH}/${name}-context.png`, timeout: 240000 });
  res.errors = errors(logs); res.logs = logs.filter((l) => !/Merged metalnessMap/.test(l)).slice(0, 80);
  save(name, res); console.log(name, 'errors', JSON.stringify(res.errors));
  await browser.close();
}

async function phone(scheme) {
  const { browser, page, logs } = await open({ url: `${BASE}/wasm/?measured=${HOUSE}&tab=lab`, width: 390, height: 844, mobile: true, scheme });
  page.setDefaultTimeout(300000);
  await page.screenshot({ path: `${SH}/phone-${scheme}-lab.png` });
  const tabs = await page.evaluate(() => [...document.querySelectorAll('.tab')].map((t) => ({ t: t.textContent, w: t.getBoundingClientRect().width, clipped: t.scrollWidth > t.clientWidth })));
  const hscroll = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  // the studio's phone drawer: tap the handle to hide, tap again to show
  let drawer = null;
  if (await page.$('#sheetHandle')) {
    await page.click('#sheetHandle'); await page.waitForTimeout(500);
    const hidden = await page.evaluate(() => document.getElementById('panel').classList.contains('collapsed'));
    await page.screenshot({ path: `${SH}/phone-${scheme}-drawer-hidden.png` });
    await page.click('#sheetHandle'); await page.waitForTimeout(500);
    const shown = await page.evaluate(() => !document.getElementById('panel').classList.contains('collapsed'));
    drawer = { hidden, shown };
  }
  await page.evaluate(async () => { await window.roofStudio.lab.tests.tilesToggle(true); document.getElementById('tlOn').checked = true; await window.roofStudio.lab.tests.splatToggle(true); document.getElementById('spOn').checked = true; });
  await page.evaluate(() => { const { camera, controls } = window.roofStudio.three; camera.position.set(40, 45, 70); controls.target.set(0, 2, 0); controls.update(); window.roofStudio.lab.invalidate(2000); });
  await page.waitForTimeout(25000);
  await page.evaluate(() => window.roofStudio.lab.invalidate(800));
  await page.waitForTimeout(5000);
  await page.screenshot({ path: `${SH}/phone-${scheme}-context.png`, timeout: 240000 });
  await page.evaluate(() => document.getElementById('lab-tiles').scrollIntoView());
  await page.screenshot({ path: `${SH}/phone-${scheme}-tiles.png`, timeout: 240000 });
  await page.click('.tab[data-tab="materials"]'); await page.waitForTimeout(500);
  await page.screenshot({ path: `${SH}/phone-${scheme}-materials.png`, timeout: 240000 });
  const out = { tabs, hscroll, drawer, errors: errors(logs) };
  save(`phone-${scheme}`, out); console.log('phone', scheme, JSON.stringify(out));
  await browser.close();
}

async function dark() {
  const { browser, page, logs } = await open({ url: `${BASE}/?measured=${HOUSE}&tab=lab`, scheme: 'dark' });
  page.setDefaultTimeout(300000);
  await page.evaluate(async () => { document.getElementById('tlOn').checked = true; await window.roofStudio.lab.tests.tilesToggle(true); });
  await page.waitForTimeout(4000);
  await page.screenshot({ path: `${SH}/desktop-dark-lab.png` });
  await page.evaluate(() => { document.querySelectorAll('#labPane details').forEach((d) => { d.open = true; }); document.getElementById('lab-tiles').scrollIntoView(); });
  await page.screenshot({ path: `${SH}/desktop-dark-findings.png` });
  save('dark', { errors: errors(logs) }); console.log('dark', JSON.stringify(errors(logs)));
  await browser.close();
}

async function webgpu() {
  const { browser, page, logs } = await open({ url: `${BASE}/?measured=${HOUSE}&tab=lab&quality=standard`, width: 1100, height: 700, webgpu: true });
  page.setDefaultTimeout(300000);
  const r = await page.evaluate(async () => { try { return await window.roofStudio.lab.tests.compareTest(); } catch (e) { return { error: e.message, partial: window.roofStudio.lab.results.webgpu }; } });
  await page.waitForTimeout(1500);
  await page.evaluate(() => document.getElementById('lab-webgpu').scrollIntoView());
  await page.screenshot({ path: `${SH}/webgpu-swiftshader.png`, timeout: 240000 });
  save('webgpu-swiftshader', { r, errors: errors(logs), logs: logs.slice(0, 40) }); console.log('webgpu', JSON.stringify(r).slice(0, 600));
  await browser.close();
}


// Supplier directory (default) and the Home Depot products and prices: region switch, city dropdown, radius, centre, filters, map.
async function suppliers() {
  const res = { steps: {} };
  const shot = (page, n) => page.screenshot({ path: `${SH}/sup-${n}.png` });
  const view = (page) => page.evaluate(() => { const v = window.roofStudio.directory().view(); return { n: v.list.length, outside: v.outside.length, names: v.list.slice(0, 4).map((s) => s.name), cards: document.querySelectorAll('#supDir .dir-card').length }; });
  const { browser, page, logs } = await open({ url: `${BASE}/?measured=${HOUSE}&tab=materials`, width: 1280, height: 900 });
  page.setDefaultTimeout(120000);
  await page.waitForSelector('#supDir .dir-card');
  res.region = await page.evaluate(() => window.roofStudio.region());
  res.steps.radius30 = await view(page); await shot(page, 'desktop-radius30');
  await page.click('#supDir .sf-seg button:has-text("50 mi")'); res.steps.radius50 = await view(page);
  await page.click('#supDir .sf-seg button:has-text("100 mi")'); res.steps.radius100 = await view(page); await shot(page, 'desktop-radius100');
  await page.selectOption('#dirCentre', 'missoula'); res.steps.cityCentre100 = await view(page);
  await page.selectOption('#dirCentre', 'office');
  await page.click('#supDir .dir-filters summary'); // filters and sort sit in a closed details
  await page.click('#supDir .sf-seg button:has-text("Total only")'); res.steps.totalOnly100 = await view(page); await shot(page, 'desktop-total-only');
  res.ownerOverrides = await page.evaluate(() => ({ notes: [...document.querySelectorAll('#supDir .dir-own')].map((e) => e.innerText), lowConfidence: [...document.querySelectorAll('#supDir .dir-low')].map((e) => e.innerText.slice(0, 60)) }));
  await page.click('#supDir .sf-seg button:has-text("Total + semi")');
  await page.click('#supDir .sf-seg button:has-text("By city")');
  await page.selectOption('#dirCity', 'Missoula'); res.steps.cityMissoula = await view(page); await shot(page, 'desktop-city-missoula');
  const opts = await page.evaluate(() => [...document.querySelectorAll('#dirCity option')].map((o) => o.textContent));
  res.cityOptions = opts; res.unincorporatedInDropdown = opts.filter((o) => /unincorporated/.test(o)).length;
  await page.selectOption('#dirCity', 'Lolo'); res.steps.cityLolo = await view(page);
  await page.selectOption('#dirCity', 'Helena'); res.steps.cityHelena = await view(page);
  await page.click('#supDir .sf-seg button:has-text("Within a radius")');
  await page.click('#supDir .sf-seg button:has-text("30 mi")');
  // satellite map (MapLibre over the packed USGS tiles); the dot map is the fallback
  await page.waitForSelector('#dirSat .maplibregl-canvas'); await page.waitForTimeout(6000);
  res.sat = await page.evaluate(() => { const st = window.roofStudio.directory().satStats(); return { ...st, workerBlob: performance.getEntriesByType('resource').filter((r) => /blob:/.test(r.name)).length, canvas: !!document.querySelector('#dirSat canvas'), credit: document.querySelector('#dirSat .maplibregl-ctrl-attrib')?.innerText }; });
  await shot(page, 'desktop-sat30');
  await page.click('#supDir .sf-seg button:has-text("100 mi")'); await page.waitForTimeout(5000); await shot(page, 'desktop-sat100');
  await page.click('#supDir .sf-seg button:has-text("30 mi")'); await page.waitForTimeout(3000);
  res.pinsVisible = await page.evaluate(() => [...document.querySelectorAll('#dirSat .dir-pin')].filter((p) => p.style.display !== 'none').length);
  await page.evaluate(() => document.querySelector('#dirSat .dir-pin.total:not([style*="none"])').click()); await page.waitForSelector('.maplibregl-popup');
  res.popup = await page.evaluate(() => document.querySelector('.maplibregl-popup')?.innerText);
  await shot(page, 'desktop-sat-popup');
  await page.click('.maplibregl-popup .btn'); await page.waitForTimeout(800);
  res.cardFlash = await page.evaluate(() => !!document.querySelector('#supDir .dir-card.flash'));
  res.unverified = await page.evaluate(() => document.querySelector('#dirUnver summary')?.innerText);
  await page.evaluate(() => { document.querySelector('#dirUnver').open = true; document.querySelector('#dirUnver').scrollIntoView(); }); await shot(page, 'desktop-unverified');
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.click('#supDir .sf-seg button:has-text("Dots")'); await page.waitForSelector('#supDir .dir-svg');
  res.mapDots = await page.evaluate(() => document.querySelectorAll('#supDir .dir-dot').length); await shot(page, 'desktop-map');
  await page.click('#supDir .sf-seg button:has-text("Satellite")'); await page.waitForSelector('#dirSat .maplibregl-canvas');
  // typed point (a Missoula job address as lat, lon)
  await page.click('#supDir .dir-point summary'); await page.fill('#dirPoint', '46.80, -114.10'); await page.click('#supDir .dir-point button:has-text("Use this point")');
  res.steps.typedPoint = await view(page);
  res.typedEstimated = await page.evaluate(() => document.querySelector('#supDir .dir-dist')?.innerText);
  await page.selectOption('#dirCentre', 'office');
  // a card: delivery placeholder is labelled, phone link, logo
  res.card = await page.evaluate(() => { const c = document.querySelector('#supDir .dir-card'); return { del: c.querySelector('.dir-del')?.innerText, tel: c.querySelector('a[href^="tel:"]')?.getAttribute('href'), logo: !!c.querySelector('.dir-logo img'), imgOk: c.querySelector('.dir-logo img')?.complete && c.querySelector('.dir-logo img').naturalWidth > 0 }; });
  res.brokenLogos = await page.evaluate(() => [...document.querySelectorAll('#supDir .dir-logo img')].filter((i) => i.complete && i.naturalWidth === 0).length);
  // switch to Sioux Falls and back
  await page.click('#region-products'); await page.waitForTimeout(300);
  res.productsRegion = await page.evaluate(() => ({ region: window.roofStudio.region(), text: document.querySelector('#storePicker').innerText.slice(0, 200), dir: !!document.querySelector('#supDir .dir-card') }));
  await shot(page, 'desktop-products');
  res.hdProducts = await page.evaluate(async () => { window.roofStudio.materialsNav({ level: 2, supplier: 'homedepot-3102' }); await new Promise((r) => setTimeout(r, 200)); return document.querySelector('#matBody').innerText.slice(0, 120); });
  await page.evaluate(() => window.roofStudio.materialsNav({ level: 1 }));
  await page.click('#region-missoula'); await page.waitForSelector('#supDir .dir-card');
  res.backToMissoula = await page.evaluate(() => window.roofStudio.region());
  res.tabsStillWork = await page.evaluate(() => { document.querySelector('.tab[data-tab="list"]').click(); return !document.querySelector('.pane[data-pane="list"]').hidden; });
  res.errors = errors(logs); res.logs = logs.slice(0, 40);
  save('suppliers-desktop', res); console.log('suppliers desktop', JSON.stringify({ steps: res.steps, errors: res.errors }).slice(0, 900));
  await browser.close();
  for (const scheme of ['light', 'dark']) {
    const p = await open({ url: `${BASE}/?measured=${HOUSE}&tab=materials`, width: 390, height: 844, mobile: true, scheme });
    p.page.setDefaultTimeout(120000);
    await p.page.waitForSelector('#supDir .dir-card');
    const o = await p.page.evaluate(() => ({ hscroll: document.documentElement.scrollWidth > window.innerWidth, panelScroll: (() => { const e = document.querySelector('#supDir'); return e.scrollWidth > e.clientWidth; })(), cards: document.querySelectorAll('#supDir .dir-card').length }));
    await p.page.screenshot({ path: `${SH}/sup-phone-${scheme}.png` });
    await p.page.evaluate(() => document.querySelector('#supDir .dir-card').scrollIntoView({ block: 'start' })); await p.page.waitForTimeout(300);
    await p.page.screenshot({ path: `${SH}/sup-phone-${scheme}-card.png` });
    await p.page.waitForSelector('#dirSat .maplibregl-canvas'); await p.page.waitForTimeout(6000);
    await p.page.evaluate(() => document.querySelector('#dirSat').scrollIntoView({ block: 'center' }));
    o.pins = await p.page.evaluate(() => document.querySelectorAll('#dirSat .dir-pin').length);
    await p.page.screenshot({ path: `${SH}/sup-phone-${scheme}-map.png` });
    o.errors = errors(p.logs); save(`suppliers-phone-${scheme}`, o); console.log('suppliers phone', scheme, JSON.stringify(o));
    await p.browser.close();
  }
}

// Missoula shelf prices on the supplier cards: panel, $/sq math, badges for non-public suppliers, estimate, no external requests.
async function prices() {
  const res = { steps: {} };
  const shot = (page, n) => page.screenshot({ path: `${SH}/px-${n}.png` });
  const cardSel = (slug) => `#supDir .dir-card[data-slug="${slug}"]`;
  const { browser, page, logs } = await open({ url: `${BASE}/?measured=${HOUSE}&tab=materials`, width: 1280, height: 900 });
  page.setDefaultTimeout(120000);
  const ext = [];
  page.on('request', (r) => { try { const u = new URL(r.url()); if (/^https?:$/.test(u.protocol) && !/^(127\.0\.0\.1|localhost)$/.test(u.hostname)) ext.push(r.url()); } catch (_) { /* data: or blob: */ } });
  await page.waitForSelector('#supDir .dir-card');
  await page.click('#supDir .sf-seg button:has-text("100 mi")');
  await page.waitForTimeout(500);
  // 1. no card is blank: each has a price panel (public) or a one-line badge
  res.cards = await page.evaluate(() => [...document.querySelectorAll('#supDir .dir-card')].map((c) => ({ slug: c.dataset.slug, panel: !!c.querySelector('.dir-price'), badge: c.querySelector('.dir-nopx .px-badge')?.innerText || null, pricing: c.querySelector('.dir-nopx')?.dataset.pricing || (c.querySelector('.dir-price') ? 'public' : null) })));
  res.blank = res.cards.filter((c) => !c.panel && !c.badge).map((c) => c.slug);
  res.badgeTexts = [...new Set(res.cards.filter((c) => c.badge).map((c) => c.pricing + ': ' + c.badge))];
  res.byPricing = res.cards.reduce((o, c) => { o[c.pricing] = (o[c.pricing] || 0) + 1; return o; }, {});
  // 2. a Home Depot card: panel text, labels, rows, $/sq recomputed from the numbers on screen
  const hd = cardSel('home-depot-missoula');
  await page.evaluate((sel) => { const c = document.querySelector(sel); c.scrollIntoView({ block: 'start' }); c.querySelector('details.dir-price').open = true; }, hd);
  await page.waitForTimeout(300);
  res.hd = await page.evaluate((sel) => {
    const c = document.querySelector(sel); const d = c.querySelector('details.dir-price');
    const num = (t) => Number(String(t).replace(/[^0-9.]/g, ''));
    const rows = [...d.querySelectorAll('tr.px-r')].map((r) => ({ line: r.dataset.line, role: r.dataset.role, price: r.querySelector('.px-price b')?.innerText, norm: r.querySelector('.px-norm b')?.innerText, cov: r.querySelector('.px-norm .dir-dim')?.innerText, bulk: r.querySelector('.px-bulk')?.innerText || null, stock: r.querySelector('.px-stock')?.innerText, fetched: r.querySelector('.px-fa')?.innerText, ub: !!r.querySelector('.px-ub'), href: r.querySelector('a')?.href }));
    const bad = rows.filter((r) => /\/sq$/.test(r.norm || '') && r.cov && Math.abs(num(r.norm) - Math.round((num(r.price) / num(r.cov)) * 10000) / 100) > 0.011).map((r) => r.line + ' ' + r.price + ' ' + r.norm + ' ' + r.cov);
    return { summary: d.querySelector('summary').innerText, label: d.querySelector('.px-label').innerText, notes: [...d.querySelectorAll('.px-note')].map((n) => n.innerText), lines: [...d.querySelectorAll('tbody.px-line')].length, rows: rows.length, mathBad: bad, ubRows: rows.filter((r) => r.ub).map((r) => r.line), iceWater: rows.filter((r) => r.line === 'iceWater'), shingles: rows.filter((r) => r.line === 'architecturalShingle'), allHaveFetched: rows.every((r) => /\d{4}$/.test(r.fetched || '')), allLinksStore: rows.every((r) => /^https:\/\/www\.homedepot\.com\//.test(r.href || '')) };
  }, hd);
  await shot(page, 'desktop-hd-table');
  await page.evaluate((sel) => document.querySelector(sel + ' tbody[data-line="iceWater"]').scrollIntoView({ block: 'center' }), hd); await shot(page, 'desktop-hd-icewater');
  // 3. basket estimate: studio squares are the default; type 25 squares, 10% waste, 300 sq ft ice and water
  res.studioSquares = await page.evaluate(() => window.roofStudio.state.measure.squares);
  await page.evaluate((sel) => { const e = document.querySelector(sel + ' details.px-est'); e.open = true; e.scrollIntoView({ block: 'center' }); }, hd);
  await page.waitForTimeout(400);
  res.estDefault = await page.evaluate((sel) => ({ squares: document.querySelector(sel + ' input[data-k="squares"]').value, waste: document.querySelector(sel + ' input[data-k="waste"]').value, text: document.querySelector(sel + ' .px-eout').innerText.slice(0, 400) }), hd);
  await page.fill(hd + ' input[data-k="squares"]', '25'); await page.fill(hd + ' input[data-k="ice"]', '300'); await page.fill(hd + ' input[data-k="waste"]', '10'); await page.selectOption(hd + ' select[data-k="mode"]', 'cheapest'); await page.waitForTimeout(200);
  res.est = await page.evaluate((sel) => ({ total: document.querySelector(sel + ' .px-etotal').innerText, rows: [...document.querySelectorAll(sel + ' .px-etable tbody tr[data-line]')].map((r) => r.innerText.replace(/\s+/g, ' ')), text: document.querySelector(sel + ' .px-est').innerText, waste: document.querySelector(sel + ' input[data-k="waste"]').value }), hd);
  await shot(page, 'desktop-hd-estimate');
  await page.fill(hd + ' input[data-k="waste"]', '0'); await page.waitForTimeout(150);
  res.estWaste0 = await page.evaluate((sel) => document.querySelector(sel + ' .px-etotal').innerText, hd);
  await page.fill(hd + ' input[data-k="waste"]', '10');
  // 4. Murdoch's (online price, three lines) and the three kinds of badge
  const mu = cardSel('murdochs-missoula');
  await page.evaluate((sel) => { const c = document.querySelector(sel); c.scrollIntoView({ block: 'start' }); c.querySelector('details.dir-price').open = true; }, mu); await page.waitForTimeout(200);
  res.murdochs = await page.evaluate((sel) => { const d = document.querySelector(sel + ' details.dir-price'); return { summary: d.querySelector('summary').innerText, lines: [...d.querySelectorAll('tbody.px-line')].map((t) => t.dataset.line), label: d.querySelector('.px-label').innerText, noEstimate: !d.querySelector('.px-est') }; }, mu);
  await shot(page, 'desktop-murdochs');
  res.badges = await page.evaluate(() => Object.fromEntries(['abc-supply-missoula', 'lowes-missoula', 'tractor-supply-lolo', 'power-townsend-helena', 'epic-steel'].map((s) => { const n = document.querySelector(`#supDir .dir-card[data-slug="${s}"] .dir-nopx`); return [s, n ? n.innerText.replace(/\s+/g, ' ') : null]; })));
  await page.evaluate(() => document.querySelector('#supDir .dir-card[data-slug="abc-supply-missoula"]').scrollIntoView({ block: 'center' })); await shot(page, 'desktop-badge-private');
  await page.evaluate(() => document.querySelector('#supDir .dir-card[data-slug="lowes-missoula"]').scrollIntoView({ block: 'center' })); await shot(page, 'desktop-badge-blocked');
  // 5. Helena and Kalispell stores have their own panels and dates
  res.otherStores = await page.evaluate(() => Object.fromEntries(['hd-helena', 'hd-kalispell'].map((s) => { const d = document.querySelector(`#supDir .dir-card[data-slug="${s}"] details.dir-price`); return [s, d ? d.querySelector('summary').innerText : null]; })));
  // 6. nothing went to another site while all this ran, and no store page was fetched
  res.externalRequests = ext;
  res.storeHostsInResources = await page.evaluate(() => performance.getEntriesByType('resource').map((r) => { try { return new URL(r.name).hostname; } catch (_) { return ''; } }).filter((h) => /homedepot|murdochs|lowes|tractorsupply|doitbest/.test(h)));
  res.hscroll = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  res.errors = errors(logs); res.logs = logs.slice(0, 30);
  save('prices-desktop', res);
  console.log('prices desktop', JSON.stringify({ blank: res.blank, byPricing: res.byPricing, hdRows: res.hd.rows, mathBad: res.hd.mathBad, estTotal: res.est.total, ext: res.externalRequests.length, errors: res.errors }));
  await browser.close();
  for (const scheme of ['light', 'dark']) {
    const p = await open({ url: `${BASE}/?measured=${HOUSE}&tab=materials`, width: 390, height: 844, mobile: true, scheme });
    p.page.setDefaultTimeout(120000);
    await p.page.waitForSelector('#supDir .dir-card');
    await p.page.click('#supDir .sf-seg button:has-text("100 mi")'); await p.page.waitForTimeout(400);
    await p.page.evaluate((sel) => { const c = document.querySelector(sel); c.scrollIntoView({ block: 'start' }); c.querySelector('details.dir-price').open = true; }, hd);
    await p.page.waitForTimeout(300);
    const o = { hscroll: await p.page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth), panelOverflow: await p.page.evaluate((sel) => { const e = document.querySelector(sel + ' .px-scroll'); return e.scrollWidth > e.clientWidth + 1; }, hd) };
    await p.page.screenshot({ path: `${SH}/px-phone-${scheme}-table.png` });
    await p.page.evaluate((sel) => { const e = document.querySelector(sel + ' details.px-est'); e.open = true; e.scrollIntoView({ block: 'start' }); }, hd);
    await p.page.fill(hd + ' input[data-k="squares"]', '25'); await p.page.waitForTimeout(200);
    o.estTotal = await p.page.evaluate((sel) => document.querySelector(sel + ' .px-etotal')?.innerText, hd);
    o.hscrollAfter = await p.page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    await p.page.screenshot({ path: `${SH}/px-phone-${scheme}-estimate.png` });
    await p.page.evaluate(() => document.querySelector('#supDir .dir-card[data-slug="abc-supply-missoula"]').scrollIntoView({ block: 'center' }));
    await p.page.screenshot({ path: `${SH}/px-phone-${scheme}-badge.png` });
    o.errors = errors(p.logs); save(`prices-phone-${scheme}`, o); console.log('prices phone', scheme, JSON.stringify(o));
    await p.browser.close();
  }
}

// The priced List tab (Home Depot Missoula, Helena, Kalispell): store picker, header, substitutes, bulk tier, no-price lines, nails hints,
// agreement with the supplier card basket estimate, no Sioux Falls price, screenshots (desktop and phone, light and dark).
async function list() {
  const res = { steps: {} };
  const money = (t) => Number(String(t).replace(/[^0-9.]/g, ''));
  const open1 = async (scheme, width, height, mobile) => {
    const o = await open({ url: `${BASE}/?measured=${HOUSE}&tab=list`, width, height, scheme, mobile });
    o.page.setDefaultTimeout(120000);
    o.reqs = []; o.page.on('request', (r) => o.reqs.push(r.url()));
    await o.page.waitForSelector('#sfListBody .sf-card');
    return o;
  };
  const { browser, page, logs, reqs } = await open1('light', 1280, 900, false);
  const read = () => page.evaluate(() => {
    const q = window.roofStudio.quote();
    return { header: document.querySelector('#sfLHead .sf-hd')?.innerText, age: document.querySelector('#sfLHead .hint')?.innerText, text: document.querySelector('#quotePane').innerText,
      stores: q.stores.map((s) => s.id), shown: q.shownStore, totals: Object.fromEntries(q.stores.map((s) => [s.id, q.totals[s.id].text])),
      lines: q.lines.map((l) => { const c = l.cells[q.shownStore]; return { slot: l.slot, status: c.status, product: c.name, qty: c.qty, unit: c.unit, unitPrice: c.unitPrice, total: c.lineTotal, substitute: !!c.substitute, bulk: c.bulkApplied, fetched: c.fetched, why: c.why }; }) };
  });
  res.picker = await page.evaluate(() => [...document.querySelectorAll('#sfLCtl .sf-roofsw button')].map((b) => b.innerText));
  res.missoula = await read();
  await page.screenshot({ path: `${SH}/list-desktop-light.png` });
  await page.evaluate(() => document.querySelector('#sfListBody .sf-card').scrollIntoView());
  // 1. every store: header names the store, every product line priced from that store, counts of exact / substitute / no price
  res.byStore = {};
  for (const [id, label] of [['homedepot-3102', 'Missoula'], ['homedepot-3106', 'Helena'], ['homedepot-3105', 'Kalispell']]) {
    await page.click(`#sfLCtl .sf-roofsw button:has-text("${label}")`); await page.waitForTimeout(400);
    const r = await read();
    const prod = r.lines.filter((l) => !['nails', 'deckRepair'].includes(l.slot));
    res.byStore[id] = { header: r.header, shown: r.shown, stores: r.stores, exact: prod.filter((l) => l.status === 'priced' && !l.substitute).length, substitute: prod.filter((l) => l.substitute).length,
      noPrice: prod.filter((l) => l.status !== 'priced').length, lines: prod.map((l) => `${l.slot}:${l.status}${l.substitute ? ':sub' : ''}${l.bulk ? ':bulk' : ''}`), fetched: prod.every((l) => /^2026-12-0[89]$/.test(l.fetched || '')), total: r.totals[id], menards: /Menards|#4301/.test(r.text) };
  }
  await page.click('#sfLCtl .sf-roofsw button:has-text("Missoula")'); await page.waitForTimeout(300);
  // 2. a Browse Only shingle: the line says no online price and stays out of the total
  const hdzId = await page.evaluate(() => window.roofStudio.suppliers().then((c) => c.products.find((p) => p.store === 'homedepot-3102' && /Timberline HDZ Charcoal/.test(p.name))?.id));
  await page.evaluate(async (id) => { await window.roofStudio.pickStore('covering', id); }, hdzId); await page.waitForTimeout(500);
  res.hdz = await read();
  res.hdzCard = await page.evaluate(() => document.querySelector('#sfListBody .sf-card[aria-label="Shingles / panels"]').innerText);
  await page.evaluate(() => document.querySelector('#sfListBody .sf-card[aria-label="Shingles / panels"]').scrollIntoView({ block: 'start' })); await page.screenshot({ path: `${SH}/list-desktop-noprice.png` });
  res.twinFollows = await page.evaluate(async () => { const q = window.roofStudio.project(); return Object.fromEntries(['homedepot-3102', 'homedepot-3106', 'homedepot-3105'].map((s) => [s, q.selections.covering[s]?.productId])); });
  // 2b. brand follow (owner rule): HDZ is GAF, so hip and ridge cap and starter became GAF at every store; picking the
  // Owens Corning default back brings Owens Corning ones back
  const brandsNow = () => page.evaluate(async () => {
    const c = await window.roofStudio.suppliers(); const q = window.roofStudio.project();
    const b = (id) => c.products.find((p) => p.id === id)?.brand || null;
    return Object.fromEntries(['homedepot-3102', 'homedepot-3106', 'homedepot-3105'].map((s) => [s, ['covering', 'ridgeCap', 'starter'].map((k) => b(q.selections[k][s]?.productId))]));
  });
  res.brandFollow = { gaf: await brandsNow() };
  res.brandFollow.toast = await page.evaluate(() => document.getElementById('toast')?.innerText || '');
  const ocId = await page.evaluate(() => window.roofStudio.suppliers().then((c) => c.products.find((p) => p.store === 'homedepot-3102' && /Oakridge Onyx Black Algae/.test(p.name))?.id));
  await page.evaluate(async (id) => { await window.roofStudio.pickStore('covering', id); }, ocId); await page.waitForTimeout(400);
  res.brandFollow.oc = await brandsNow();
  res.brandFollow.ok = Object.values(res.brandFollow.gaf).every((v) => v.every((x) => /^gaf$/i.test(x || ''))) && Object.values(res.brandFollow.oc).every((v) => v.every((x) => /owens/i.test(x || '')));
  if (!res.brandFollow.ok) logs.push(`[error] brand-follow failed: ${JSON.stringify(res.brandFollow)}`);
  await page.evaluate(async (id) => { await window.roofStudio.pickStore('covering', id); }, hdzId); await page.waitForTimeout(300); // back to HDZ for the steps below
  // 3. nails: the two reference prices, Murdoch's labelled online price; using one fills the typed amount
  await page.evaluate(() => document.querySelector('#sfListBody .sf-card[aria-label="Fasteners"]').scrollIntoView({ block: 'center' }));
  res.nails = await page.evaluate(() => [...document.querySelectorAll('#sfListBody .sf-nailrow')].map((n) => n.innerText));
  await page.click('#sfListBody .sf-nailrow[data-store="murdochs-online"] button'); await page.waitForTimeout(300);
  res.nailsUsed = await page.evaluate(() => { const q = window.roofStudio.quote(); const l = q.lines.find((x) => x.slot === 'nails'); const c = l.cells[q.shownStore]; return { status: c.status, total: c.lineTotal, text: c.totalText }; });
  await page.screenshot({ path: `${SH}/list-desktop-nails.png` });
  // 4. no Sioux Falls: no request for its catalog, nothing from the store sites, the list text names none of it
  res.requests = await page.evaluate(() => { const n = performance.getEntriesByType('resource').map((r) => r.name); return { siouxCatalog: n.filter((u) => /sioux-falls/.test(u)).length, missoulaCatalog: n.filter((u) => /missoula-products\.json/.test(u)).length, storeSites: n.filter((u) => { try { return /homedepot\.com|murdochs\.com/.test(new URL(u).hostname); } catch (_) { return false; } }).length }; });
  res.noSioux = await page.evaluate(() => ({ list: !/Menards|#4301|menards/.test(document.querySelector('#quotePane').innerText), materials: !/Menards|menards-3064/.test(document.querySelector('.pane[data-pane="materials"]').innerText) }));
  res.errors = errors(logs);
  await browser.close();
  // 5. agreement: a fresh page, the supplier card estimate (the List's choices, the studio roof and the List's waste) vs the List lines
  const a = await open1('light', 1280, 900, false);
  await a.page.click('#sfLCtl .sf-roofsw button:has-text("Missoula")');
  const listLines = await a.page.evaluate(() => { const q = window.roofStudio.quote(); const c = (s) => q.lines.find((l) => l.slot === s)?.cells[q.shownStore]; return { covering: c('covering').lineTotal, underlayment: c('underlayment').lineTotal, iceWater: c('iceWater').lineTotal }; });
  await a.page.click('.tab[data-tab="materials"]'); await a.page.waitForSelector('#supDir .dir-card');
  await a.page.click('#supDir .sf-seg button:has-text("100 mi")'); await a.page.waitForTimeout(300);
  const sel = '#supDir .dir-card[data-slug="home-depot-missoula"]';
  await a.page.evaluate((s) => { const c = document.querySelector(s); c.querySelector('details.dir-price').open = true; const e = c.querySelector('details.px-est'); e.open = true; e.scrollIntoView({ block: 'center' }); }, sel);
  await a.page.waitForTimeout(500);
  res.agreement = await a.page.evaluate((s) => ({ mode: document.querySelector(s + ' select[data-k="mode"]').value, squares: document.querySelector(s + ' input[data-k="squares"]').value, waste: document.querySelector(s + ' input[data-k="waste"]').value, ice: document.querySelector(s + ' input[data-k="ice"]').value,
    lines: Object.fromEntries([...document.querySelectorAll(s + ' .px-etable tbody tr[data-line]')].map((r) => [r.dataset.line, r.querySelector('td[data-l="Cost"]').innerText])), total: document.querySelector(s + ' .px-etotal').innerText }), sel);
  res.agreement.list = listLines;
  res.agreement.listSum = Math.round((listLines.covering + listLines.underlayment + listLines.iceWater) * 100) / 100;
  res.agreement.estimateSum = money(res.agreement.total);
  await a.page.screenshot({ path: `${SH}/list-agreement-card.png` });
  res.agreement.errors = errors(a.logs);
  await a.browser.close();
  // 6. screenshots of the List tab: desktop dark, phone light and dark
  for (const [scheme, w, h, mobile, name] of [['dark', 1280, 900, false, 'list-desktop-dark'], ['light', 390, 844, true, 'list-phone-light'], ['dark', 390, 844, true, 'list-phone-dark']]) {
    const o = await open1(scheme, w, h, mobile);
    await o.page.waitForTimeout(400);
    const hs = await o.page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    await o.page.screenshot({ path: `${SH}/${name}.png` });
    await o.page.evaluate(() => document.querySelector('#sfListBody .sf-card').scrollIntoView({ block: 'start' })); await o.page.waitForTimeout(300);
    await o.page.screenshot({ path: `${SH}/${name}-lines.png` });
    res.steps[name] = { hscroll: hs, errors: errors(o.logs) };
    await o.browser.close();
  }
  save('list', res);
  console.log('list', JSON.stringify({ brandFollow: res.brandFollow.ok, picker: res.picker, byStore: Object.fromEntries(Object.entries(res.byStore).map(([k, v]) => [k, [v.exact, v.substitute, v.noPrice]])), requests: res.requests, noSioux: res.noSioux, agreement: [res.agreement.listSum, res.agreement.estimateSum], errors: res.errors, steps: res.steps }));
}

// Missoula measurement tiers: the desk estimate (tier label, quantities without prices, locked basket), the field-confirm form
// (refusals, then a good set of readings that recomputes the roof, rebuilds the 3D model and unlocks the priced list), the
// project file, and the Sioux Falls test house still working. Screenshots: desktop and phone, light and dark, desk and field.
async function measure() {
  const MH = 'missoula-office';
  const res = { steps: {}, checks: {} };
  const ok = (name, cond, detail) => { res.checks[name] = !!cond; if (!cond) res.failed = [...(res.failed || []), `${name}: ${JSON.stringify(detail)}`]; };
  const open1 = async (scheme, width, height, mobile, house = MH, tab = 'list') => {
    const o = await open({ url: `${BASE}/?measured=${house}&tab=${tab}`, width, height, scheme, mobile });
    o.page.setDefaultTimeout(120000);
    o.reqs = []; o.page.on('request', (r) => o.reqs.push(r.url()));
    await o.page.waitForSelector('#quotePane .sf-card');
    return o;
  };
  const LABEL = 'Desk estimate from a 2019 survey: area within about 5 to 10%, pitch within about one step in twelve';
  const { browser, page, logs, reqs } = await open1('light', 1280, 900, false);
  const read = () => page.evaluate(() => ({
    bar: document.getElementById('measureBar').innerText, barHidden: document.getElementById('measureBar').hidden, chip: document.getElementById('chipTier').innerText,
    pane: document.getElementById('measurePane').innerText, list: document.getElementById('quotePane').innerText, locked: window.roofStudio.measure.locked(),
    tier: window.roofStudio.measure.state()?.tier, squares: window.roofStudio.state.measure.squares, eaveM: window.roofStudio.state.measure.eaveM,
    planes: document.querySelectorAll('#mfPlan polygon').length, faces: document.querySelectorAll('#measurePane input[data-plane]').length, tapes: document.querySelectorAll('#measurePane input[data-tape]').length }));
  // 1. desk estimate
  const d = await read();
  res.desk = { bar: d.bar, chip: d.chip, tier: d.tier, squares: d.squares, planes: d.planes, faces: d.faces, tapes: d.tapes, listHead: d.list.slice(0, 200) };
  ok('desk label visible', d.bar.includes(LABEL) && !d.barHidden, d.bar);
  ok('desk chip', /Desk estimate/.test(d.chip), d.chip);
  ok('desk is locked', d.locked && d.tier === 'desk-estimate', d.tier);
  ok('desk list has quantities and no price', /measured/.test(d.list) && !/\$/.test(d.list) && /Prices are locked/.test(d.list), d.list.slice(0, 300));
  ok('desk form has 4 faces and 2 tapes', d.faces === 4 && d.tapes === 4 && d.planes === 4, { f: d.faces, t: d.tapes, p: d.planes });
  ok('desk squares near 29', d.squares > 27.5 && d.squares < 30.5, d.squares);
  res.desk.csvButtons = await page.evaluate(() => [...document.querySelectorAll('#sfLBtns button')].map((b) => b.innerText));
  ok('no office CSV or full list while locked', !res.desk.csvButtons.some((t) => /Download CSV|Open full list/.test(t)), res.desk.csvButtons);
  res.desk.copyText = await page.evaluate(async () => { let t = ''; navigator.clipboard.writeText = async (x) => { t = x; }; [...document.querySelectorAll('#sfLBtns button')].find((b) => /Copy as text/.test(b.innerText)).click(); await new Promise((r) => setTimeout(r, 200)); return t; });
  ok('copied list has no price', res.desk.copyText.length > 50 && !/\$/.test(res.desk.copyText), res.desk.copyText.slice(0, 200));
  await page.screenshot({ path: `${SH}/measure-desktop-light-desk.png` });
  await page.evaluate(() => document.getElementById('measurePane').scrollIntoView({ block: 'start' })); await page.waitForTimeout(200);
  await page.screenshot({ path: `${SH}/measure-desktop-light-desk-form.png` });
  // the Materials tab basket estimate is locked too
  await page.click('.tab[data-tab="materials"]'); await page.waitForSelector('#supDir .dir-card');
  await page.click('#supDir .sf-seg button:has-text("100 mi")'); await page.waitForTimeout(300);
  const sel = '#supDir .dir-card[data-slug="home-depot-missoula"]';
  await page.evaluate((s) => { const c = document.querySelector(s); c.querySelector('details.dir-price').open = true; const e = c.querySelector('details.px-est'); e.open = true; e.scrollIntoView({ block: 'center' }); }, sel);
  await page.waitForTimeout(400);
  res.desk.basket = await page.evaluate((s) => ({ locked: document.querySelector(s + ' .px-locked')?.innerText || null, total: document.querySelector(s + ' .px-etotal')?.innerText || null }), sel);
  ok('basket estimate locked on a desk estimate', /Locked/.test(res.desk.basket.locked || '') && !res.desk.basket.total, res.desk.basket);
  await page.click('.tab[data-tab="list"]');
  // 2. refusals: missing readings, then a wrong tape
  await page.click('#mfApply'); await page.waitForTimeout(200);
  res.steps.missing = await page.evaluate(() => document.getElementById('mfMsg').innerText);
  ok('missing readings are named', /gauge reading on F1/.test(res.steps.missing) && /T1 tape/.test(res.steps.missing), res.steps.missing);
  const spec = await page.evaluate(() => { const m = window.roofStudio.measure.state(); return { tapes: m.doc.fieldConfirm.tapes.map((t) => t.modelLengthFt), faces: m.doc.fieldConfirm.faces.map((f) => ({ id: f.planeId, raster: f.rasterPitchIn12 })) }; });
  const fillTapes = async (k) => { for (let i = 0; i < 2; i++) { const ft = spec.tapes[i] * k; await page.fill(`#mfT${i}ft`, String(Math.floor(ft))); await page.fill(`#mfT${i}in`, String(Math.round((ft - Math.floor(ft)) * 12 * 4) / 4)); } };
  for (const f of spec.faces) await page.fill(`#mfG${f.id}`, String(Math.round(f.raster * 4) / 4));
  await fillTapes(1.5); await page.click('#mfApply'); await page.waitForTimeout(300);
  res.steps.wrongTape = await page.evaluate(() => ({ msg: document.getElementById('mfMsg').innerText, locked: window.roofStudio.measure.locked() }));
  ok('a tape 50% off is refused', /more than 30% away/.test(res.steps.wrongTape.msg) && res.steps.wrongTape.locked, res.steps.wrongTape);
  // 3. a good set of readings: 4/12 on every face, the two tapes 3% longer than the model
  for (const f of spec.faces) await page.fill(`#mfG${f.id}`, '4');
  await fillTapes(1.03);
  const before = await read();
  await page.click('#mfApply'); await page.waitForFunction(() => !window.roofStudio.measure.locked(), null, { timeout: 60000 }); await page.waitForTimeout(1200);
  const f = await read();
  const expect = await page.evaluate(() => { const m = window.roofStudio.measure.state(); return m.result.totals; });
  res.field = { bar: f.bar, chip: f.chip, tier: f.tier, squares: f.squares, expectSquares: expect.squares, eaveM: f.eaveM, expectEaveM: expect.eaveM, before: before.squares, result: await page.evaluate(() => document.getElementById('mfResult')?.innerText) };
  ok('field tier shown', /Field-confirmed/.test(f.bar) && /Field-confirmed/.test(f.chip) && f.tier === 'field-confirmed' && !f.locked, { bar: f.bar, tier: f.tier });
  ok('studio roof area matches the recompute', Math.abs(f.squares - expect.squares) / expect.squares < 0.01, [f.squares, expect.squares]);
  ok('studio eaves match the recompute', Math.abs(f.eaveM - expect.eaveM) / expect.eaveM < 0.001, [f.eaveM, expect.eaveM]);
  ok('area grew with 4/12 and 3% longer tapes', f.squares > before.squares * 1.05, [before.squares, f.squares]);
  ok('priced list is unlocked', /\$/.test(f.list) && !/Prices are locked/.test(f.list), f.list.slice(0, 300));
  res.field.totals = await page.evaluate(() => { const q = window.roofStudio.quote(); return Object.fromEntries(q.stores.map((s) => [s.id, q.totals[s.id].text])); });
  res.field.buttons = await page.evaluate(() => [...document.querySelectorAll('#sfLBtns button')].map((b) => b.innerText));
  ok('office CSV is back', res.field.buttons.some((t) => /Download CSV/.test(t)), res.field.buttons);
  await page.screenshot({ path: `${SH}/measure-desktop-light-field.png` });
  await page.evaluate(() => document.getElementById('measurePane').scrollIntoView({ block: 'start' })); await page.waitForTimeout(200);
  await page.screenshot({ path: `${SH}/measure-desktop-light-field-form.png` });
  // 4. the basket estimate unlocks on the Materials tab
  await page.click('.tab[data-tab="materials"]'); await page.waitForTimeout(300);
  await page.evaluate((s) => { const e = document.querySelector(s + ' details.px-est'); e.open = false; e.open = true; e.scrollIntoView({ block: 'center' }); }, sel); await page.waitForTimeout(500);
  res.field.basket = await page.evaluate((s) => document.querySelector(s + ' .px-etotal')?.innerText || null, sel);
  ok('basket estimate unlocked after field confirm', !!res.field.basket, res.field.basket);
  await page.click('.tab[data-tab="list"]');
  // 5. the project file carries the readings
  res.field.project = await page.evaluate(() => { const p = window.roofStudio.project(); return p.measure || null; });
  ok('project file keeps tier, gauges and tapes', res.field.project?.tier === 'field-confirmed' && Object.keys(res.field.project.gauges).length === 4 && res.field.project.tapes.length === 2, res.field.project);
  // 6. back to the desk estimate
  await page.click('#mfClear'); await page.waitForFunction(() => window.roofStudio.measure.locked(), null, { timeout: 60000 }); await page.waitForTimeout(800);
  const b = await read();
  ok('back to the desk estimate', b.locked && Math.abs(b.squares - before.squares) < 0.05 && !/\$/.test(b.list), [b.squares, before.squares]);
  // 7. leaving for a preset house hides the tier; the Sioux Falls test house keeps its priced list
  await page.click('.tab[data-tab="project"]'); await page.selectOption('#pHouse', 'ranch-hip'); await page.waitForTimeout(1200);
  res.steps.preset = await page.evaluate(() => ({ barHidden: document.getElementById('measureBar').hidden, locked: window.roofStudio.measure.locked() }));
  ok('a preset house has no tier', res.steps.preset.barHidden && !res.steps.preset.locked, res.steps.preset);
  res.errors = errors(logs);
  const ext = reqs.filter((u) => { if (/^(blob|data):/.test(u)) return false; try { const h = new URL(u).hostname; return !/^(127\.0\.0\.1|localhost)$/.test(h) && !/jsdelivr|fonts\.g|unpkg|cdnjs/.test(h); } catch (_) { return false; } });
  ok('no request outside the site and the pinned CDNs', ext.length === 0, ext.slice(0, 5));
  await browser.close();
  // 8. the Sioux Falls test house still works
  const sf = await open1('light', 1280, 900, false, '1601-s-discovery-ave');
  res.siouxFalls = await sf.page.evaluate(() => ({ barHidden: document.getElementById('measureBar').hidden, chipHidden: document.getElementById('chipTier').hidden, paneHidden: document.getElementById('measurePane').hidden,
    locked: window.roofStudio.measure.locked(), list: document.getElementById('quotePane').innerText.slice(0, 400), hasPrice: /\$/.test(document.getElementById('quotePane').innerText), squares: window.roofStudio.state.measure.squares }));
  ok('Sioux Falls house: no tier, priced list', res.siouxFalls.barHidden && res.siouxFalls.chipHidden && res.siouxFalls.paneHidden && !res.siouxFalls.locked && res.siouxFalls.hasPrice && Math.abs(res.siouxFalls.squares - 23.9) < 0.6, res.siouxFalls);
  res.siouxFalls.errors = errors(sf.logs);
  await sf.page.screenshot({ path: `${SH}/measure-siouxfalls.png` });
  await sf.browser.close();
  // 9. screenshots: desktop dark and phone light and dark, desk and field
  for (const [scheme, w, h, mobile, name] of [['dark', 1280, 900, false, 'desktop-dark'], ['light', 390, 844, true, 'phone-light'], ['dark', 390, 844, true, 'phone-dark']]) {
    const o = await open1(scheme, w, h, mobile);
    await o.page.waitForTimeout(500);
    const hs = () => o.page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    const deskHs = await hs();
    await o.page.screenshot({ path: `${SH}/measure-${name}-desk.png` });
    await o.page.evaluate(() => document.getElementById('measurePane').scrollIntoView({ block: 'start' })); await o.page.waitForTimeout(300);
    await o.page.screenshot({ path: `${SH}/measure-${name}-desk-form.png` });
    const sp = await o.page.evaluate(() => window.roofStudio.measure.state().doc.fieldConfirm);
    for (const fc of sp.faces) await o.page.fill(`#mfG${fc.planeId}`, '4');
    for (let i = 0; i < 2; i++) { await o.page.fill(`#mfT${i}ft`, String(Math.floor(sp.tapes[i].modelLengthFt))); await o.page.fill(`#mfT${i}in`, String(Math.round((sp.tapes[i].modelLengthFt - Math.floor(sp.tapes[i].modelLengthFt)) * 12 * 4) / 4)); }
    await o.page.click('#mfApply'); await o.page.waitForFunction(() => !window.roofStudio.measure.locked(), null, { timeout: 60000 }); await o.page.waitForTimeout(1200);
    const fieldHs = await hs();
    await o.page.screenshot({ path: `${SH}/measure-${name}-field.png` });
    await o.page.evaluate(() => document.querySelector('#sfListBody .sf-card').scrollIntoView({ block: 'start' })); await o.page.waitForTimeout(300);
    await o.page.screenshot({ path: `${SH}/measure-${name}-field-list.png` });
    res.steps[name] = { deskHscroll: deskHs, fieldHscroll: fieldHs, errors: errors(o.logs) };
    ok(`${name}: no horizontal scroll`, !deskHs && !fieldHs, res.steps[name]);
    await o.browser.close();
  }
  save('measure', res);
  console.log('measure', JSON.stringify({ failed: res.failed || [], checks: Object.keys(res.checks).length, desk: res.desk.squares ?? res.desk.bar.slice(0, 30), field: [res.field.squares, res.field.expectSquares], errors: res.errors, siouxFalls: [res.siouxFalls.locked, res.siouxFalls.squares], steps: res.steps }));
  if (res.failed) process.exitCode = 1;
}

// Job tools tab (js/jobtools*.js): every card for both houses, the owner's entries in the project file, presentation mode without a "$",
// no request outside the site, missing data files tolerated, and screenshots at desktop and phone width in light and dark.
async function jobtools() {
  const res = { checks: {}, houses: {}, steps: {} };
  const ok = (name, cond, detail) => { res.checks[name] = !!cond; if (!cond) res.failed = [...(res.failed || []), `${name}: ${JSON.stringify(detail)}`]; };
  const HOUSES = { '1601-s-discovery-ave': { faces: 5, city: 'City of Sioux Falls', county: 'Minnehaha County', tier: 'Measured', steep: true }, 'missoula-office': { faces: 4, city: 'City of Missoula', county: 'Missoula County', tier: 'Inferred', steep: false } };
  const CARDS = ['jtCrew', 'jtCalc', 'jtCode', 'jtStorm', 'jtDaylight'];
  const CAMERA_ERR = /Failed to load resource/;
  const openJ = async (scheme, width, height, mobile, house, hash = '') => {
    const o = await open({ url: `${BASE}/?measured=${house}&tab=jobs${hash}`, width, height, scheme, mobile });
    o.page.setDefaultTimeout(120000);
    o.reqs = []; o.page.on('request', (r) => o.reqs.push(r.url()));
    await o.page.waitForSelector('#jtCrew .jt-row, #jtCrew .jt-out p', { state: 'attached' });
    await o.page.waitForFunction(() => document.querySelectorAll('#jtDays tbody tr').length === 14 && document.querySelector('#jtAreas h4'), null, { timeout: 60000 });
    return o;
  };
  const paneText = (page) => page.evaluate(() => document.getElementById('jobPane').innerText);
  const outside = (page, extra) => page.evaluate((extra) => {
    const urls = [...performance.getEntriesByType('resource').map((e) => e.name), ...extra];
    return [...new Set(urls)].filter((u) => { if (/^(blob|data):/.test(u)) return false; try { const h = new URL(u).hostname; return !/^(127\.0\.0\.1|localhost)$/.test(h) && !/jsdelivr|fonts\.g|unpkg|cdnjs/.test(h); } catch (_) { return false; } });
  }, extra);

  for (const [house, X] of Object.entries(HOUSES)) {
    const { browser, page, logs, reqs } = await openJ('light', 1280, 900, false, house);
    const R = (res.houses[house] = {});
    const T = await paneText(page);
    // 1. every card renders with content
    R.cards = await page.evaluate((ids) => Object.fromEntries(ids.map((id) => { const e = document.getElementById(id); return [id, e ? e.innerText.length : -1]; })), CARDS);
    ok(`${house}: all five cards render`, Object.values(R.cards).every((n) => n > 150), R.cards);
    ok(`${house}: no NaN, undefined, Infinity, null or [object Object] in the text`, !/NaN|undefined|Infinity|\bnull\b|\[object Object\]/.test(T), T.match(/.{0,30}(NaN|undefined|Infinity|\bnull\b|\[object Object\]).{0,30}/)?.[0]);
    ok(`${house}: no "$" in the job tools (no prices)`, !/\$/.test(T), T.match(/.{0,30}\$.{0,30}/)?.[0]);
    // 2. crew and safety
    R.crew = await page.evaluate(() => ({ faces: document.querySelectorAll('#jtCrew .jt-face').length, steep: document.querySelectorAll('#jtCrew .jt-face.is-steep').length, warn: document.querySelectorAll('#jtCrew .jt-face .jt-warn').length,
      cites: document.querySelectorAll('#jtCrew .jt-cite').length, out: document.querySelector('#jtCrew .jt-out').innerText, head: document.getElementById('jtHead').innerText, rows: document.querySelectorAll('#jtCrew .jt-rates tbody tr').length,
      chips: [...document.querySelectorAll('#jtCrew .jt-out .jt-chip')].map((c) => c.textContent), rateChips: [...document.querySelectorAll('#jtCrew .jt-rates tbody .jt-chip')].map((c) => c.textContent) }));
    ok(`${house}: ${X.faces} roof faces each with a class and a setup`, R.crew.faces === X.faces && R.crew.cites >= 3, R.crew);
    ok(`${house}: fall class is ${X.steep ? 'steep on every face' : 'flagged where the ± crosses 4/12'}`, X.steep ? R.crew.steep === X.faces && R.crew.warn === 0 : R.crew.warn === X.faces, R.crew);
    ok(`${house}: crew-days show a ± range and the house label`, /crew-days/.test(R.crew.out) && /\(\d+(\.\d+)? to \d+(\.\d+)?\)/.test(R.crew.out) && R.crew.chips.includes(X.tier), R.crew);
    ok(`${house}: default rates are Illustrative`, R.crew.chips.filter((c) => c === 'Illustrative').length >= 3 && R.crew.rateChips.length === R.crew.rows && R.crew.rateChips.every((c) => c === 'Illustrative'), R.crew);
    ok(`${house}: the house line names its label and its ±`, new RegExp(X.tier).test(R.crew.head) && /±|own range|range/.test(R.crew.head), R.crew.head);
    // 3. calculators
    R.calc = await page.evaluate(() => ({ pitch: document.getElementById('jtPitchOut').innerText, vent: document.getElementById('jtVentOut').innerText, tear: document.getElementById('jtTearOut').innerText }));
    ok(`${house}: pitch factor, ventilation and tear-off results`, /Factor\n1\.\d{3}/.test(R.calc.pitch) && /Net free area/.test(R.calc.vent) && /Ridge vent/.test(R.calc.vent) && /tons/.test(R.calc.tear) && /yd/.test(R.calc.tear), R.calc);
    ok(`${house}: calculators carry the roof's ±`, /±/.test(R.calc.pitch) && /±/.test(R.calc.tear) && /Squares\n[\d.,]+ ± /.test(R.calc.tear), R.calc);
    // 4. code sheet and storm history
    R.code = await page.evaluate(() => ({ areas: [...document.querySelectorAll('#jtAreas h4')].map((h) => h.textContent), chips: [...new Set([...document.querySelectorAll('#jtAreas .jt-chip')].map((c) => c.textContent))], enter: document.querySelectorAll('#jtAreas input[type=number]').length,
      sources: document.querySelectorAll('#jtAreas .jt-fsrc').length }));
    ok(`${house}: code sheet matched ${X.city}`, R.code.areas.some((a) => a.includes(X.city)) && R.code.areas.length === 1 && R.code.sources >= 3 && R.code.enter >= 2, R.code);
    ok(`${house}: code facts carry status chips`, R.code.chips.includes('you enter') && (R.code.chips.includes('to confirm') || R.code.chips.includes('confirmed')), R.code.chips);
    R.facts = await page.evaluate(async () => {
      const sheet = await (await fetch('catalog/jobtools/code-sheet.json')).json(), kids = [...document.getElementById('jtAreas').children], out = { inputs: 0, expectInputs: 0, shownValues: 0, missing: [] };
      for (let i = 0; i < kids.length; i++) {
        if (kids[i].tagName !== 'H4') continue;
        const area = sheet.areas.find((a) => a.name === kids[i].textContent), list = kids[i + 1];
        if (!area) { out.missing.push(`area ${kids[i].textContent}`); continue; }
        for (const f of area.facts) {
          const node = list.querySelector(`.jt-fact[data-key="${f.key}"]`);
          if (!node) { out.missing.push(`${area.id}/${f.key}`); continue; }
          if (f.status === 'owner-entry') { out.expectInputs++; if (node.querySelector('input[type=number]')) out.inputs++; }
          else if (f.value != null && !/^to-confirm$/i.test(String(f.value))) { out.shownValues++; const t = node.querySelector('.jt-fv')?.textContent || ''; if (!t || t === 'unknown' || !t.includes(String(f.value))) out.missing.push(`${area.id}/${f.key}: "${t}"`); }
        }
      }
      return out;
    });
    ok(`${house}: every owner-entry fact has an input box, and every fact that has a value shows it (not "unknown")`, R.facts.expectInputs >= 2 && R.facts.inputs === R.facts.expectInputs && R.facts.shownValues >= 3 && !R.facts.missing.length, R.facts);
    R.storm = await page.evaluate(() => ({ county: document.getElementById('jtStormCounty').selectedOptions[0].textContent, bars: document.querySelectorAll('#jtStorm svg.jt-strip g').length, text: document.getElementById('jtStormOut').innerText, label: document.getElementById('jtStorm').innerText }));
    ok(`${house}: storm card shows the job's county and a 15-year strip with the zone caveat`, R.storm.county.includes(X.county) && R.storm.bars === 15 && /Hail reports/.test(R.storm.text) && /placed through a forecast zone/.test(R.storm.text), R.storm);
    ok(`${house}: the storm card gives the largest wind at a named place and, where higher, the mountain-zone one`, house === 'missoula-office' ? /largest wind at a named place 80 kt \(92 mph\) \(Missoula, 2012-04-26\)/.test(R.storm.text) && /109 kt \(125 mph\) was a mountain-zone event \(Bitterroot \/ Sapphire Mountains, 2021-01-13\)/.test(R.storm.text) : /largest wind at a named place 87 kt/.test(R.storm.text) && !/mountain-zone/.test(R.storm.text), R.storm.text);
    R.notes = await page.evaluate(() => ({ rows: [...document.querySelectorAll('#jtNotes .jt-note-row textarea[aria-label^="Site note"]')].map((i) => i.value), tags: [...document.querySelectorAll('#jtNotes .jt-tag')].map((t) => t.textContent) }));
    ok(`${house}: site notes ${house === 'missoula-office' ? 'list the 4 owner notes, each tagged owner' : 'are empty for this house'}`, house === 'missoula-office' ? R.notes.rows.length === 4 && R.notes.tags.every((t) => t === 'owner') && /2 stories/.test(R.notes.rows[0]) && /deck/i.test(R.notes.rows[1]) && /A\/C/.test(R.notes.rows[2]) && /steps/.test(R.notes.rows[3]) : R.notes.rows.length === 0, R.notes);
    // 5. daylight: 14 consecutive days starting today in the house's zone
    R.day = await page.evaluate(() => { const rows = [...document.querySelectorAll('#jtDays tbody tr')]; const tz = window.roofStudio.sunState().tz; const today = new Intl.DateTimeFormat('en-CA', { timeZone: tz }).format(new Date());
      return { n: rows.length, first: rows[0].dataset.day, today, work: rows.map((r) => r.lastElementChild.querySelector('.mono').textContent), tz }; });
    ok(`${house}: 14 days of daylight starting today at the house`, R.day.n === 14 && R.day.first === R.day.today && R.day.work.every((w) => /^\d+:\d\d$/.test(w)), R.day);
    // 6. the owner's entries: rates turn Measured, snow and wind are kept per area, and they survive a save and reopen
    const before = await page.evaluate(() => document.querySelector('#jtCrew .jt-out').innerText.match(/Total\n([\d.]+)/)?.[1]);
    const band = await page.evaluate(() => window.roofStudio.solarFaces()[0].pitch).then((p) => (parseFloat(p) <= 6 ? 0 : parseFloat(p) <= 9 ? 1 : 2));
    await page.evaluate(() => { document.querySelector('#jtCrew .jt-rates').open = true; });
    await page.fill(`#jtRatetear${band}`, '40'); await page.fill(`#jtRateinstall${band}`, '30'); await page.fill('#jtCrewSize', '2'); await page.press('#jtCrewSize', 'Tab');
    const areaId = await page.evaluate(() => document.querySelector('#jtAreas input[type=number]').id.replace(/^jtFact-/, '').replace(/-[a-z_]+$/, ''));
    await page.fill(`#jtFact-${areaId}-design_wind_speed`, '115'); await page.fill(`#jtFact-${areaId}-ground_snow_load`, '42'); await page.press(`#jtFact-${areaId}-ground_snow_load`, 'Tab');
    await page.fill('#jtAttic', '1800'); await page.selectOption('#jtShingle', 'threeTab'); await page.fill('#jtTearLayers', '2'); await page.press('#jtTearLayers', 'Tab');
    await page.waitForTimeout(300);
    R.entered = await page.evaluate(() => ({ out: document.querySelector('#jtCrew .jt-out').innerText, chips: [...document.querySelectorAll('#jtCrew .jt-rates tbody tr .jt-chip')].map((c) => c.textContent), project: window.roofStudio.project().jobtools,
      vent: document.getElementById('jtVentOut').innerText, tear: document.getElementById('jtTearOut').innerText }));
    const after = R.entered.out.match(/Total\n([\d.]+)/)?.[1];
    ok(`${house}: typing your own rates changes the crew-days and relabels them Measured`, R.entered.chips.includes('Measured') && after && before && after !== before && /With 2 people/.test(R.entered.out), { before, after, chips: R.entered.chips });
    ok(`${house}: rates, crew size, snow, wind and calculator inputs are in the project file`, R.entered.project?.crew?.rates?.[band]?.tear === 40 && R.entered.project.crew.size === 2 && R.entered.project.areas?.[areaId]?.design_wind_speed === 115 && R.entered.project.areas[areaId].ground_snow_load === 42
      && R.entered.project.calc.atticFt2 === 1800 && R.entered.project.calc.shingle === 'threeTab' && R.entered.project.calc.layers === 2, R.entered.project);
    ok(`${house}: typed calculator inputs are used and labelled Draft`, /1,800 sq ft/.test(R.entered.vent) && /2 layers/.test(R.entered.tear) && /Draft/.test(R.entered.vent), R.entered.vent.slice(0, 160));
    const saved = JSON.parse(JSON.stringify(R.entered.project));
    await page.evaluate(async (p) => { const proj = window.roofStudio.project(); proj.jobtools = { version: 1, crew: { size: 4, layers: 1, rates: {} }, calc: {}, areas: {} }; await window.roofStudio.loadProject(proj); }, null);
    await page.waitForTimeout(500);
    const cleared = await page.evaluate(() => window.roofStudio.project().jobtools);
    ok(`${house}: opening a project with no entries clears them`, !Object.keys(cleared.crew.rates).length && !Object.keys(cleared.areas).length && cleared.crew.size === 4, cleared);
    await page.evaluate(async (j) => { const proj = window.roofStudio.project(); proj.jobtools = j; await window.roofStudio.loadProject(proj); }, saved);
    await page.waitForTimeout(800);
    R.reopen = await page.evaluate((areaId) => ({ size: document.getElementById('jtCrewSize').value, wind: document.getElementById(`jtFact-${areaId}-design_wind_speed`)?.value, snow: document.getElementById(`jtFact-${areaId}-ground_snow_load`)?.value, attic: document.getElementById('jtAttic').value, project: window.roofStudio.project().jobtools }), areaId);
    ok(`${house}: reopening the saved project brings the entries back`, R.reopen.size === '2' && R.reopen.wind === '115' && R.reopen.snow === '42' && R.reopen.attic === '1800' && JSON.stringify(R.reopen.project) === JSON.stringify(saved), R.reopen);
    await page.fill('#jtNoteNew', 'Dog in the back yard'); await page.click('#jtNoteAdd'); await page.waitForTimeout(200);
    R.notes2 = await page.evaluate(() => ({ rows: document.querySelectorAll('#jtNotes textarea[aria-label^="Site note"]').length, project: window.roofStudio.project().jobtools.notes }));
    ok(`${house}: a typed site note is kept in the project file with the owner tag`, R.notes2.project?.items?.at(-1)?.text === 'Dog in the back yard' && R.notes2.project.items.at(-1).source === 'owner' && R.notes2.project.houseId === (house === 'missoula-office' ? 'missoula-office' : '1601-s-discovery-ave'), R.notes2);
    // 6b. non-blocking notes: more layers than the code sheet lists; a balanced attic holds the top share to 40 to 50%
    const maxLayers = await page.evaluate(async () => { const sheet = await (await fetch('catalog/jobtools/code-sheet.json')).json(); const names = [...document.querySelectorAll('#jtAreas h4')].map((h) => h.textContent);
      for (const a of sheet.areas) if (names.includes(a.name)) { const f = a.facts.find((x) => x.key === 'max_layers'); if (f && typeof f.value === 'number') return f.value; } return null; });
    await page.fill('#jtLayers', '4'); await page.press('#jtLayers', 'Tab'); await page.waitForTimeout(200);
    R.layersNote = await page.evaluate(() => ({ crew: document.getElementById('jtCrewLayersNote').innerText, out: document.querySelector('#jtCrew .jt-out').innerText }));
    ok(`${house}: ${maxLayers != null ? `4 layers draws a non-blocking note (code sheet max ${maxLayers})` : 'no max-layers fact, no note'}`, maxLayers != null ? new RegExp(`more than the ${maxLayers}`).test(R.layersNote.crew) && /crew-days/.test(R.layersNote.out) : R.layersNote.crew === '', R.layersNote);
    await page.fill('#jtLayers', '1'); await page.press('#jtLayers', 'Tab');
    await page.check('#jtBalanced'); await page.waitForTimeout(200);
    R.balanced = await page.evaluate(() => ({ disabled: document.querySelector('#jtShare option[value="0.4"]').disabled, vent: document.getElementById('jtVentOut').innerText, nfa: document.getElementById('jtVentOut').innerText.match(/Net free area\n([\d,]+) sq in/)?.[1] }));
    ok(`${house}: a balanced attic uses 1/300, disables the 60%-at-the-top split and mentions the vapor-retarder route`, /at 1\/300/.test(R.balanced.vent) && R.balanced.disabled && /vapor retarder/.test(R.balanced.vent), R.balanced);
    await page.selectOption('#jtShare', '0.6'); await page.waitForTimeout(200);
    ok(`${house}: balanced attic with 60% intake splits 60/40`, await page.evaluate(() => /Exhaust \(40%\)/.test(document.getElementById('jtVentOut').innerText) && /Intake \(60%\)/.test(document.getElementById('jtVentOut').innerText)), null);
    await page.selectOption('#jtShare', '0.5'); await page.uncheck('#jtBalanced');
    // 7. presentation mode
    await page.evaluate(() => { document.getElementById('jtPresent').scrollIntoView(); });
    const listHasPrice = await page.evaluate(() => /\$/.test(document.getElementById('quotePane').innerText));
    const stageW0 = await page.evaluate(() => document.getElementById('stage').clientWidth);
    await page.click('#jtPresent'); await page.waitForTimeout(600);
    R.present = await page.evaluate(() => ({ on: document.body.classList.contains('presenting'), hash: location.hash, text: document.body.innerText, panel: getComputedStyle(document.getElementById('panel')).display, toolbar: getComputedStyle(document.querySelector('.toolbar')).display,
      stageW: document.getElementById('stage').clientWidth, win: window.innerWidth, est: document.getElementById('presEst').innerText, cred: document.getElementById('presCred').innerText, canvasW: document.querySelector('#stage canvas').clientWidth }));
    ok(`${house}: presentation mode is on, in the hash, and the 3D view is enlarged`, R.present.on && R.present.hash === '#present=1' && R.present.panel === 'none' && R.present.toolbar === 'none' && R.present.stageW === R.present.win && R.present.stageW > stageW0 && R.present.canvasW === R.present.win, { ...R.present, text: undefined });
    ok(`${house}: presentation mode shows no "$"` + (listHasPrice ? ' (while the priced list does have one)' : ''), !/\$/.test(R.present.text) && (house !== '1601-s-discovery-ave' || listHasPrice), { dollar: R.present.text.match(/.{0,30}\$.{0,30}/)?.[0], listHasPrice });
    ok(`${house}: presentation mode hides crew, safety, code and the tier labels`, !/Crew and safety|Site notes|Fall protection|Code sheet|Storm history|Desk estimate|Field-confirmed|Illustrative|Draft|Inferred/.test(R.present.text), R.present.text.slice(0, 300));
    ok(`${house}: presentation mode says Estimate only and carries the data credits`, /^Estimate only/.test(R.present.est) && (house === '1601-s-discovery-ave' ? /City of Sioux Falls, CC BY 4\.0/.test(R.present.cred) : /City of Missoula 2026/.test(R.present.cred) && /Montana State Library/.test(R.present.cred)), { est: R.present.est, cred: R.present.cred });
    await page.screenshot({ path: `${SH}/jobtools-${house}-present-after.png` });
    await page.click('#presBefore'); await page.waitForTimeout(500);
    R.before = await page.evaluate(() => ({ t: window.roofStudio.state.t, hash: location.hash, pressed: document.getElementById('presBefore').getAttribute('aria-pressed') }));
    ok(`${house}: the Before switch shows the existing roof and goes in the hash`, R.before.t === 0 && R.before.hash === '#present=1&view=before' && R.before.pressed === 'true', R.before);
    await page.screenshot({ path: `${SH}/jobtools-${house}-present-before.png` });
    await page.click('#presAfter'); await page.waitForTimeout(500);
    R.after = await page.evaluate(() => ({ t: window.roofStudio.state.t, d: window.roofStudio.state.duration, hash: location.hash }));
    ok(`${house}: the After switch shows the finished roof`, R.after.t > 0.99 * R.after.d && R.after.hash === '#present=1', R.after);
    await page.keyboard.press('Escape'); await page.waitForTimeout(400);
    R.exit = await page.evaluate(() => ({ on: document.body.classList.contains('presenting'), hash: location.hash, panel: getComputedStyle(document.getElementById('panel')).display, pane: !document.querySelector('.pane[data-pane="jobs"]').hidden }));
    ok(`${house}: Esc leaves presentation mode and clears the hash`, !R.exit.on && R.exit.hash === '' && R.exit.panel !== 'none' && R.exit.pane, R.exit);
    await page.click('#tbPresent'); await page.waitForTimeout(300); await page.click('#presExit'); await page.waitForTimeout(300);
    ok(`${house}: the toolbar button enters and the Exit button leaves`, await page.evaluate(() => !document.body.classList.contains('presenting') && location.hash === ''), null);
    // 8. nothing left the site
    const ext = await outside(page, reqs);
    ok(`${house}: no request outside the site and the pinned CDNs`, ext.length === 0, ext.slice(0, 5));
    R.errors = errors(logs);
    ok(`${house}: no console errors`, R.errors.length === 0, R.errors);
    await browser.close();
  }

  // 9. the saved link reopens presentation mode
  {
    const { browser, page, logs } = await open({ url: `${BASE}/?measured=1601-s-discovery-ave&tab=materials#present=1&view=before`, width: 1280, height: 800 });
    await page.waitForFunction(() => document.body.classList.contains('presenting'), null, { timeout: 60000 }); await page.waitForTimeout(800);
    res.steps.reopen = await page.evaluate(() => ({ t: window.roofStudio.state.t, hash: location.hash, dollar: /\$/.test(document.body.innerText), before: document.getElementById('presBefore').getAttribute('aria-pressed') }));
    ok('a #present=1&view=before link reopens presentation mode on the existing roof, with no "$"', res.steps.reopen.t === 0 && !res.steps.reopen.dollar && res.steps.reopen.before === 'true' && res.steps.reopen.hash === '#present=1&view=before', res.steps.reopen);
    await page.evaluate(() => { location.hash = ''; }); await page.waitForTimeout(400);
    ok('clearing the hash leaves presentation mode', await page.evaluate(() => !document.body.classList.contains('presenting')), null);
    res.steps.reopenErrors = errors(logs); ok('reopen link: no console errors', !res.steps.reopenErrors.length, res.steps.reopenErrors);
    await browser.close();
  }

  // 10. Missoula after the field-confirm form: the card follows the tier and uses its own ±
  {
    const { browser, page, logs } = await openJ('light', 1280, 900, false, 'missoula-office');
    const head0 = await page.evaluate(() => document.getElementById('jtHead').innerText);
    await page.click('.tab[data-tab="list"]'); await page.waitForSelector('#mfApply');
    const sp = await page.evaluate(() => window.roofStudio.measure.state().doc.fieldConfirm);
    for (const f of sp.faces) await page.fill(`#mfG${f.planeId}`, '4');
    for (let i = 0; i < 2; i++) { const ft = sp.tapes[i].modelLengthFt; await page.fill(`#mfT${i}ft`, String(Math.floor(ft))); await page.fill(`#mfT${i}in`, String(Math.round((ft - Math.floor(ft)) * 12 * 4) / 4)); }
    await page.click('#mfApply'); await page.waitForFunction(() => !window.roofStudio.measure.locked(), null, { timeout: 60000 }); await page.waitForTimeout(1200);
    await page.click('.tab[data-tab="jobs"]'); await page.waitForTimeout(600);
    res.steps.field = await page.evaluate(() => ({ head: document.getElementById('jtHead').innerText, crew: document.querySelector('#jtCrew .jt-out').innerText, face: document.querySelector('#jtCrew .jt-face-h').innerText, chips: [...document.querySelectorAll('#jtCrew .jt-out .jt-chip')].map((c) => c.textContent) }));
    ok('desk estimate head says Inferred and +-9% / +-1/12', /Inferred/.test(head0) && /9% area/.test(head0) && /1\/12 pitch/.test(head0), head0);
    ok('after field-confirm the job tools say Field-confirmed and Measured, with the field ±', /Field-confirmed/.test(res.steps.field.head) && /Measured/.test(res.steps.field.head) && !/9% area/.test(res.steps.field.head) && /± 0\.25/.test(res.steps.field.face), res.steps.field);
    res.steps.fieldErrors = errors(logs); ok('field-confirm: no console errors', !res.steps.fieldErrors.length, res.steps.fieldErrors);
    await browser.close();
  }

  // 11. the data files are optional: with all three missing the cards say so and nothing breaks
  {
    const { browser, page, logs } = await open({ url: `${BASE}/?measured=missoula-office&tab=materials`, width: 1280, height: 900 });
    await page.route('**/catalog/jobtools/*.json', (r) => r.fulfill({ status: 404, body: 'not found' }));
    await page.reload({ waitUntil: 'load' });
    await page.waitForFunction(() => window.roofStudio && document.getElementById('loading')?.hidden, null, { timeout: 120000 });
    await page.click('.tab[data-tab="jobs"]'); await page.waitForTimeout(1500);
    res.steps.missing = await page.evaluate(() => ({ crew: document.getElementById('jtCrew').innerText, code: document.getElementById('jtAreas').innerText, storm: document.getElementById('jtStormOut').innerText, text: document.getElementById('jobPane').innerText }));
    ok('missing data files: crew-days still work with Illustrative defaults and say the file is missing', /crew-days/.test(res.steps.missing.crew) && /Illustrative/.test(res.steps.missing.crew) && /not found/.test(res.steps.missing.crew), res.steps.missing.crew.slice(-300));
    ok('missing data files: code sheet and storm say unknown, not zero', /No code sheet file/.test(res.steps.missing.code) && /unknown, not zero/.test(res.steps.missing.storm) && !/NaN|undefined/.test(res.steps.missing.text), res.steps.missing);
    const bad = errors(logs).filter((l) => !CAMERA_ERR.test(l));
    ok('missing data files: no page errors', !bad.length, bad);
    await browser.close();
  }

  // 12. screenshots and layout: desktop and phone, light and dark, both houses
  for (const [scheme, w, h, mobile, name] of [['light', 1280, 900, false, 'desktop-light'], ['dark', 1280, 900, false, 'desktop-dark'], ['light', 390, 844, true, 'phone-light'], ['dark', 390, 844, true, 'phone-dark']]) {
    for (const house of Object.keys(HOUSES)) {
      const o = await openJ(scheme, w, h, mobile, house);
      const key = `${name}-${house}`;
      const lay = () => o.page.evaluate(() => { const cards = [...document.querySelectorAll('#jobPane .jt-card')].map((c) => c.getBoundingClientRect()); const pane = document.getElementById('jobPane');
        return { hscroll: document.documentElement.scrollWidth > window.innerWidth, paneOverflow: pane.scrollWidth > pane.clientWidth + 1, minLeft: Math.min(...cards.map((r) => r.left)), maxRight: Math.max(...cards.map((r) => r.right)), win: window.innerWidth,
          wide: [...pane.querySelectorAll('*')].filter((e) => e.getBoundingClientRect().right > window.innerWidth + 1).length }; });
      await o.page.screenshot({ path: `${SH}/jobtools-${key}-top.png` });
      let L = await lay();
      for (const id of CARDS) {
        await o.page.evaluate((id) => document.getElementById(id).scrollIntoView({ block: 'start' }), id); await o.page.waitForTimeout(150);
        await o.page.screenshot({ path: `${SH}/jobtools-${key}-${id}.png` });
        const l2 = await lay(); L = { ...L, hscroll: L.hscroll || l2.hscroll, paneOverflow: L.paneOverflow || l2.paneOverflow, wide: Math.max(L.wide, l2.wide) };
      }
      ok(`${key}: no horizontal scroll, 16 px gutters`, !L.hscroll && !L.paneOverflow && L.wide === 0 && L.minLeft >= 15.5 && L.maxRight <= L.win - 15.5 + (mobile ? 0.5 : 400), L);
      await o.page.evaluate(() => document.getElementById('jtPresent').click()); await o.page.waitForTimeout(700);
      await o.page.screenshot({ path: `${SH}/jobtools-${key}-present.png` });
      const pl = await o.page.evaluate(() => { const b = document.getElementById('presBar').getBoundingClientRect(); return { left: b.left, right: b.right, win: window.innerWidth, hscroll: document.documentElement.scrollWidth > window.innerWidth, dollar: /\$/.test(document.body.innerText) }; });
      ok(`${key}: presentation view fits, no horizontal scroll, no "$"`, !pl.hscroll && !pl.dollar && pl.left >= 0 && pl.right <= pl.win + 0.5, pl);
      const e = errors(o.logs); ok(`${key}: no console errors`, !e.length, e);
      res.steps[key] = { layout: L, errors: e };
      await o.browser.close();
    }
  }
  save('jobtools', res);
  console.log('jobtools', JSON.stringify({ failed: res.failed || [], checks: Object.keys(res.checks).length, errors: [...Object.values(res.houses).map((h) => h.errors)].flat() }));
  if (res.failed) process.exitCode = 1;
}

(async () => {
  if (want('tabs')) await tabs();
  if (want('suppliers')) await suppliers();
  if (want('prices')) await prices();
  if (want('list')) await list();
  if (want('measure')) await measure();
  if (want('jobtools')) await jobtools();
  if (want('lab')) await lab('', 'lab');
  if (want('wasm')) await lab('/wasm', 'lab-wasm');
  if (want('phone')) { await phone('light'); await phone('dark'); }
  if (want('dark')) await dark();
  if (want('webgpu')) await webgpu();
})().catch((e) => { console.error(e); process.exit(1); });

// End-to-end check of the Roof Studio Lab page in headless Chromium (SwiftShader, no real GPU).
// node run_all.js [part]   parts: tabs, suppliers, prices, list, measure, house, lab, wasm, phone, dark, webgpu, iframe (default: all)
// RLS=1 node run_all.js    the Roof Layer Studio port (scripts/port_to_rls.py): parts tabs, measure, house, sioux, solar, second, rlsmobile (default: those).
//                          RLS-only parts: sioux (the Sioux Falls two-store list), solar (the rooftop designer), second (RLS's other project, found in houses/index.json), rlsmobile.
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
const RLS = !!process.env.RLS;
const RLS_PARTS = ['tabs', 'measure', 'house', 'sioux', 'solar', 'second', 'rlsmobile'];
const only = process.argv[2];
const want = (p) => (only ? only.split(',').includes(p) : RLS ? RLS_PARTS.includes(p) : !RLS_ONLY.has(p));
const RLS_ONLY = new Set(['sioux', 'solar', 'second', 'rlsmobile']);

async function tabs() {
  const { browser, page, logs, readyMs } = await open({ url: `${BASE}/?measured=${HOUSE}` });
  page.setDefaultTimeout(240000);
  const out = { readyMs, tabs: {} };
  for (const t of RLS ? ['materials', 'layers', 'list', 'build', 'render', 'project'] : ['materials', 'layers', 'list', 'build', 'render', 'project', 'lab']) {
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
  await page.selectOption('#dirCentre', 'home');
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
  await page.selectOption('#dirCentre', 'home');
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
  const MH = 'missoula-house';
  const res = { steps: {}, checks: {} };
  const ok = (name, cond, detail) => { res.checks[name] = !!cond; if (!cond) res.failed = [...(res.failed || []), `${name}: ${JSON.stringify(detail)}`]; };
  // The house ships with no tier banner, no chip and no price lock (houses/index.json banner:false, priceLock:false), like the other projects. The lock, the banner and
  // the per-line labels are still in measure.js for a project that asks for them (priceLock/banner true), and this part tests that mode: the index entry is served with both on.
  const lockedIndex = (page) => page.route('**/houses/index.json', async (route) => {
    const j = await (await fetch(`${BASE}/houses/index.json`)).json();
    for (const h of j.houses) if (h.id === MH) { h.banner = true; h.priceLock = true; }
    await route.fulfill({ json: j });
  });
  const open1 = async (scheme, width, height, mobile, house = MH, tab = 'list', form = true, shipped = false) => {
    const o = await open({ url: `${BASE}/?measured=${house}&tab=${tab}`, width, height, scheme, mobile, before: house === MH && !shipped ? lockedIndex : null });
    o.page.setDefaultTimeout(120000);
    o.reqs = []; o.page.on('request', (r) => o.reqs.push(r.url()));
    await o.page.waitForSelector('#quotePane .sf-card');
    if (form && house === MH) await o.page.click('#mfOpen');   // the field-confirm form opens when asked, never on its own
    return o;
  };
  const LABEL = 'Desk estimate from a 2019 survey: area within about 5 to 10%, pitch within about one step in twelve';
  const { browser, page, logs, reqs } = await open1('light', 1280, 900, false, MH, 'list', false);
  const closed = await page.evaluate(() => ({ open: !!document.getElementById('mfOpen'), plan: !!document.getElementById('mfPlan'), inputs: document.querySelectorAll('#measurePane input').length, pane: document.getElementById('measurePane').innerText.slice(0, 160) }));
  ok('the field-confirm form is closed until asked (a Field confirm button, no plan diagram, no inputs)', closed.open && !closed.plan && closed.inputs === 0, closed);
  await page.click('#mbGo'); await page.waitForSelector('#mfPlan');   // the banner's Field confirm button opens it too
  ok('the banner button opens the form with the plan diagram', await page.evaluate(() => !!document.getElementById('mfPlan') && !document.getElementById('mfOpen')), null);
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
  ok('desk list has quantities and no price', /Inferred/.test(d.list) && !/\$/.test(d.list) && /Prices are locked/.test(d.list), d.list.slice(0, 300));
  ok('desk form has 4 faces and 2 tapes', d.faces === 4 && d.tapes === 4 && d.planes === 4, { f: d.faces, t: d.tapes, p: d.planes });
  // the expected desk value is the one in the site's own roof.json, not a number typed here
  const refDoc = await page.evaluate(async () => { const j = await (await fetch('houses/missoula-house/roof.json')).json(); return { squares: j.summary.squares, pm: j.quantities.find((q) => q.id === 'slopedArea').plusMinus }; });
  const refTxt = `${refDoc.squares.toFixed(1)} ± ${refDoc.pm.toFixed(1)}`;
  const refRe = new RegExp(refTxt.replace(/\./g, '\\.'));
  ok('desk squares equal the site roof.json', Math.abs(d.squares - refDoc.squares) < 0.05, [d.squares, refDoc.squares]);
  res.desk.labels = await page.evaluate(() => ({ legend: [...document.querySelectorAll('#measurePane .mf-legend .vl')].map((e) => e.innerText), cmp: document.getElementById('mfCmp').innerText,
    lineLabels: [...document.querySelectorAll('#sfListBody .sf-vlline')].map((e) => e.innerText), warnLines: [...document.querySelectorAll('#sfListBody .sf-warnline')].map((e) => e.innerText),
    warnOpen: document.getElementById('mfWarn').open, warnCount: document.querySelectorAll('#mfWarn li').length, credit: document.querySelector('#measurePane .mf-credit')?.innerText || '', hasDismiss: !!document.querySelector('#mfWarn button, #mfWarn [data-dismiss]'),
    pen: document.querySelector('.mf-pen')?.innerText || '', rules: document.getElementById('mfRules')?.innerText || '', owner: document.querySelector('.mf-owner summary')?.innerText || '' }));
  const L = res.desk.labels;
  ok('four value labels shown', ['DRAFT', 'INFERRED', 'MEASURED', 'ILLUSTRATIVE'].every((x) => L.legend.map((t) => t.toUpperCase()).includes(x)), L.legend);
  ok('plus-minus on the desk numbers and Measured unknown, never 0', refRe.test(L.cmp) && /Measured\s+unknown/i.test(L.cmp) && !/Measured\s+0\b/.test(L.cmp), L.cmp.slice(0, 300));
  ok('each List line says Inferred, a range, and measure on site', L.lineLabels.length >= 5 && L.lineLabels.every((t) => /Inferred ± [0-9.]+%, measure on site/.test(t)), L.lineLabels);
  ok('low-slope underlayment warning inline on the underlayment line', L.warnLines.some((t) => /low-slope underlayment/i.test(t) && /R905\.1\.1/.test(t)), L.warnLines);
  ok('warning summary is open, has several items and no dismiss control', L.warnOpen && L.warnCount >= 4 && !L.hasDismiss, [L.warnOpen, L.warnCount, L.hasDismiss]);
  ok('data credits are in the Field confirm panel (not over the 3D view)', /Aerial: City of Missoula 2026\. Lidar surface: Montana State Library 2019 \(3-ft\)\. Footprints: Montana State Library\./.test(L.credit), L.credit);
  ok('penetrations counted as owner photo, confirm on site', /Chimney flashing kit: 2/.test(L.pen) && /Pipe boot: 3/.test(L.pen) && /Flue boot \/ storm collar: 1/.test(L.pen) && /confirm on site/.test(L.pen), L.pen);
  ok('owner photo check table', /Owner photo check \(\d+ of \d+ match\)/.test(L.owner), L.owner);
  // the rule is the definite one in the form when every pitch range is under 4 in 12, or "unknown until gauged" on the List's underlayment line when a range includes 4 in 12 (the house garage, 3.9 +- 0.5)
  ok('low-slope rule shown on the desk estimate (listed, or unknown with both options on the underlayment line)', /Low-slope underlayment/.test(L.rules) || L.warnLines.some((t) => /includes 4 in 12/.test(t) && /unknown/i.test(t)), [L.rules, L.warnLines]);
  const collapsed = await page.evaluate(() => { const d = document.getElementById('mfWarn'); d.open = false; const closed = !d.open; d.open = true; return closed && !!document.getElementById('mfWarn') && d.querySelectorAll('li').length > 0; });
  ok('collapsing the warnings is not acknowledging them', collapsed, collapsed);
  res.desk.csvButtons = await page.evaluate(() => [...document.querySelectorAll('#sfLBtns button')].map((b) => b.innerText));
  ok('no house CSV or full list while locked', !res.desk.csvButtons.some((t) => /Download CSV|Open full list/.test(t)), res.desk.csvButtons);
  res.desk.copyText = await page.evaluate(async () => { let t = ''; navigator.clipboard.writeText = async (x) => { t = x; }; [...document.querySelectorAll('#sfLBtns button')].find((b) => /Copy as text/.test(b.innerText)).click(); await new Promise((r) => setTimeout(r, 200)); return t; });
  ok('copied list has no price', res.desk.copyText.length > 50 && !/\$/.test(res.desk.copyText), res.desk.copyText.slice(0, 200));
  await page.screenshot({ path: `${SH}/measure-desktop-light-desk.png` });
  await page.evaluate(() => document.getElementById('measurePane').scrollIntoView({ block: 'start' })); await page.waitForTimeout(200);
  await page.screenshot({ path: `${SH}/measure-desktop-light-desk-form.png` });
  // the Materials tab basket estimate is locked too (the Lab's supplier directory; Roof Layer Studio has none)
  const sel = '#supDir .dir-card[data-slug="home-depot-missoula"]';
  if (!RLS) {
  await page.click('.tab[data-tab="materials"]'); await page.waitForSelector('#supDir .dir-card');
  await page.click('#supDir .sf-seg button:has-text("100 mi")'); await page.waitForTimeout(300);
  await page.evaluate((s) => { const c = document.querySelector(s); c.querySelector('details.dir-price').open = true; const e = c.querySelector('details.px-est'); e.open = true; e.scrollIntoView({ block: 'center' }); }, sel);
  await page.waitForTimeout(400);
  res.desk.basket = await page.evaluate((s) => ({ locked: document.querySelector(s + ' .px-locked')?.innerText || null, total: document.querySelector(s + ' .px-etotal')?.innerText || null }), sel);
  ok('basket estimate locked on a desk estimate', /Locked/.test(res.desk.basket.locked || '') && !res.desk.basket.total, res.desk.basket);
  }
  await page.click('.tab[data-tab="list"]');
  // 2. refusals: missing readings, then a wrong tape
  await page.click('#mfApply'); await page.waitForTimeout(200);
  res.steps.missing = await page.evaluate(() => document.getElementById('mfMsg').innerText);
  ok('missing readings are named', /gauge reading on F1/.test(res.steps.missing) && /T1 tape/.test(res.steps.missing), res.steps.missing);
  const spec = await page.evaluate(() => { const m = window.roofStudio.measure.state(); return { tapes: m.doc.fieldConfirm.tapes.map((t) => t.modelLengthFt), faces: m.doc.fieldConfirm.faces.map((f) => ({ id: f.planeId, raster: f.rasterPitchIn12 })) }; });
  const fillTapesOn = async (pg, sp, k) => { for (let i = 0; i < 2; i++) { const ft = sp.tapes[i] * k; await pg.fill(`#mfT${i}ft`, String(Math.floor(ft))); await pg.fill(`#mfT${i}in`, String(Math.round((ft - Math.floor(ft)) * 12 * 4) / 4)); } };
  const fillTapes = (k) => fillTapesOn(page, spec, k);
  for (const f of spec.faces) await page.fill(`#mfG${f.id}`, String(Math.round(f.raster * 4) / 4));
  await fillTapes(3.0); await page.click('#mfApply'); await page.waitForTimeout(300);
  res.steps.wrongTape = await page.evaluate(() => ({ msg: document.getElementById('mfMsg').innerText, locked: window.roofStudio.measure.locked() }));
  ok('tapes 3x too long are ignored with a warning and stay locked', /far from the model/.test(res.steps.wrongTape.msg) && res.steps.wrongTape.locked, res.steps.wrongTape);
  // warnings never block: tapes 30% over are applied as typed and raised as a conflict, then taken back
  await fillTapes(1.3); await page.click('#mfApply'); await page.waitForFunction(() => !window.roofStudio.measure.locked(), null, { timeout: 60000 }); await page.waitForTimeout(800);
  await page.waitForSelector('.mf-conflict', { timeout: 60000 });   // the form is redrawn once the rebuilt roof is in (slow under load)
  res.steps.conflict = await page.evaluate(() => ({ inline: [...document.querySelectorAll('.mf-conflict')].map((e) => e.innerText), summary: [...document.querySelectorAll('#mfWarn .mf-w-conflict')].map((e) => e.innerText), locked: window.roofStudio.measure.locked() }));
  ok('a tape 30% off is applied (never blocks) and shown as a CONFLICT inline and in the summary', !res.steps.conflict.locked && res.steps.conflict.inline.length >= 2 && res.steps.conflict.summary.length >= 2, res.steps.conflict);
  await page.click('#mfClear'); await page.waitForFunction(() => window.roofStudio.measure.locked(), null, { timeout: 60000 });
  // the tier flips at once; the desk model (and the house body) reload a moment later: wait for the roof before the next step
  await page.waitForFunction(async () => { const d = (await (await fetch('houses/missoula-house/roof.json')).json()).summary.squares; return Math.abs(window.roofStudio.state.measure.squares - d) < 0.05; }, null, { timeout: 60000 }); await page.waitForTimeout(600);
  // 3. a good set of readings: 4/12 on every face, the two tapes 1.5% longer than the model (a 52 ft traced eave is good to 0.9%, so 3% would be a CONFLICT)
  for (const f of spec.faces) await page.fill(`#mfG${f.id}`, '4');
  await fillTapes(1.015);
  const before = await read();
  await page.click('#mfApply'); await page.waitForFunction(() => !window.roofStudio.measure.locked(), null, { timeout: 60000 }); await page.waitForTimeout(1200);
  const f = await read();
  const expect = await page.evaluate(() => { const m = window.roofStudio.measure.state(); return m.result.totals; });
  res.field = { bar: f.bar, chip: f.chip, tier: f.tier, squares: f.squares, expectSquares: expect.squares, eaveM: f.eaveM, expectEaveM: expect.eaveM, before: before.squares, result: await page.evaluate(() => document.getElementById('mfResult')?.innerText) };
  ok('field tier shown', /Field-confirmed/.test(f.bar) && /Field-confirmed/.test(f.chip) && f.tier === 'field-confirmed' && !f.locked, { bar: f.bar, tier: f.tier });
  ok('studio roof area matches the recompute', Math.abs(f.squares - expect.squares) / expect.squares < 0.01, [f.squares, expect.squares]);
  ok('studio eaves match the recompute', Math.abs(f.eaveM - expect.eaveM) / expect.eaveM < 0.001, [f.eaveM, expect.eaveM]);
  ok('area grew with 4/12 and 1.5% longer tapes', f.squares > before.squares * 1.02, [before.squares, f.squares]);
  // the pricing rule: a quantity is Measured, and priceable, only when its plus-minus meets a tolerance (area 3%, a line 6 in or 2%). Two tapes on the traced
  // outline leave the area at about 3.3%: short of 3%, so prices stay locked and the shortfall is shown.
  res.field.status = await page.evaluate(() => ({ area: window.roofStudio.measure.status('slopedArea'), eave: window.roofStudio.measure.status('line-eave'), priceLocked: window.roofStudio.measure.priceLocked() }));
  ok('the area is short of the 3% tolerance after two tapes: prices stay locked and the shortfall is shown', res.field.status.priceLocked && !res.field.status.area.measured && /needs ±3\.0%/.test(res.field.status.area.shortfall) && /Prices are locked/.test(f.list) && !/\$/.test(f.list), [res.field.status, f.list.slice(0, 200)]);
  // a precision method that was checked against answer keys (the hook roof.json will carry) brings the area inside 3%: the area lines price, the line lengths do not
  await page.evaluate(() => window.roofStudio.measure.setPrecision({ 'slopedArea': { pct: 2.4, validated: true, source: 'test answer key' } })); await page.waitForTimeout(1200);
  const g = await read();
  res.field.afterPrecision = await page.evaluate(() => ({ locked: window.roofStudio.measure.priceLocked(), cards: [...document.querySelectorAll('#sfListBody .sf-card')].map((c) => ({ h: c.querySelector('h4')?.innerText, text: c.innerText.slice(0, 260) })) }));
  const byH = (re) => res.field.afterPrecision.cards.find((c) => re.test(c.h || ''));
  ok('with the area inside 3% the area lines are priced and the line lengths stay unpriced with their shortfall', !res.field.afterPrecision.locked && /\$/.test(byH(/Underlayment/i)?.text || '') && /Not Measured yet/.test(byH(/Starter|Drip edge/i)?.text || '') && !/\$[0-9]/.test(byH(/Drip edge/i)?.text || ''), res.field.afterPrecision.cards.map((c) => [c.h, c.text.slice(0, 120)]));
  f.list = g.list;
  res.field.labels = await page.evaluate(() => ({ cmp: document.getElementById('mfCmp').innerText, lineLabels: [...document.querySelectorAll('#sfListBody .sf-vlline')].map((e) => e.innerText), under: [...document.querySelectorAll('#sfListBody .sf-card')].find((c) => /Underlayment/i.test(c.querySelector('h4').innerText))?.innerText || '', log: document.getElementById('mfLog')?.innerText || '' }));
  ok('Measured values carry a range beside the Inferred ones', /Measured\s+2\d\.\d ± \d\.\d squares/i.test(res.field.labels.cmp) && new RegExp('Inferred\\s+' + refRe.source, 'i').test(res.field.labels.cmp), res.field.labels.cmp.slice(0, 200));
  ok('once the area meets its tolerance the area lines say Measured; line lengths stay Inferred with their shortfall', res.field.labels.lineLabels.length >= 5
    && res.field.labels.lineLabels.every((t) => /^Measured ± [0-9.]+%$/.test(t) || /^Inferred ± [0-9.]+%, \w+ ±[0-9.]+%, needs ±[0-9.]+%/.test(t))
    && res.field.labels.lineLabels.some((t) => /^Measured/.test(t)) && res.field.labels.lineLabels.some((t) => /^Inferred/.test(t)), res.field.labels.lineLabels);
  ok('4/12 on every face drops the low-slope doubling', !/two layers/.test(res.field.labels.under) && !/low-slope underlayment/i.test(res.field.labels.under), res.field.labels.under.slice(0, 300));
  ok('validation log written', /Validation log: \d+ field confirmation/.test(res.field.labels.log), res.field.labels.log);
  res.field.totals = await page.evaluate(() => { const q = window.roofStudio.quote(); return Object.fromEntries(q.stores.map((s) => [s.id, q.totals[s.id].text])); });
  res.field.buttons = await page.evaluate(() => [...document.querySelectorAll('#sfLBtns button')].map((b) => b.innerText));
  ok('house CSV is back', res.field.buttons.some((t) => /Download CSV/.test(t)), res.field.buttons);
  await page.screenshot({ path: `${SH}/measure-desktop-light-field.png` });
  await page.evaluate(() => document.getElementById('measurePane').scrollIntoView({ block: 'start' })); await page.waitForTimeout(200);
  await page.screenshot({ path: `${SH}/measure-desktop-light-field-form.png` });
  // 4. the basket estimate unlocks on the Materials tab (Lab only)
  if (!RLS) {
  await page.click('.tab[data-tab="materials"]'); await page.waitForTimeout(300);
  await page.evaluate((s) => { const e = document.querySelector(s + ' details.px-est'); e.open = false; e.open = true; e.scrollIntoView({ block: 'center' }); }, sel); await page.waitForTimeout(500);
  res.field.basket = await page.evaluate((s) => document.querySelector(s + ' .px-etotal')?.innerText || null, sel);
  ok('basket estimate unlocked after field confirm', !!res.field.basket, res.field.basket);
  }
  await page.click('.tab[data-tab="list"]');
  // 5. the project file carries the readings
  res.field.project = await page.evaluate(() => { const p = window.roofStudio.project(); return p.measure || null; });
  ok('project file keeps tier, gauges and tapes', res.field.project?.tier === 'field-confirmed' && Object.keys(res.field.project.gauges).length === 4 && res.field.project.tapes.length === 2, res.field.project);
  const vlog = res.field.project?.validationLog?.[0];
  ok('validation log has desk against measured for the area, each face and each tape', vlog && vlog.area.deskSquares > 25.5 && vlog.area.measuredSquares > 26 && vlog.faces.length === 4 && vlog.tapes.length === 2 && vlog.tapes.every((t) => t.deskFt > 0 && t.measuredFt > 0), vlog);
  ok('owner entries are versioned', res.field.project?.entries?.[0]?.v === 1 && res.field.project.entries[0].source === 'owner', res.field.project?.entries);
  // 3b. a gauge of 3.5 keeps the low-slope rule and the list counts two layers; 7 in 12 leaves the steep tier unknown
  for (const f of spec.faces) await page.fill(`#mfG${f.id}`, '3.5');
  await page.click('#mfApply'); await page.waitForTimeout(1500);
  res.field.lowSlope = await page.evaluate(() => ({ under: [...document.querySelectorAll('#sfListBody .sf-card')].find((c) => /Underlayment/i.test(c.querySelector('h4').innerText))?.innerText || '', rules: document.getElementById('mfRules')?.innerText || '' }));
  ok('gauge 3.5 keeps low-slope: two layers counted and the rule shown', /two layers/.test(res.field.lowSlope.under) && /Low-slope underlayment/.test(res.field.lowSlope.rules), res.field.lowSlope);
  for (const f of spec.faces) await page.fill(`#mfG${f.id}`, '7');
  await page.click('#mfApply'); await page.waitForTimeout(1500);
  res.field.steep = await page.evaluate(() => ({ rules: document.getElementById('mfRules')?.innerText || '', conflicts: document.querySelectorAll('.mf-conflict').length }));
  ok('7 in 12 leaves the steep-charge tier unknown and raises conflicts, without blocking', /Steep-charge tier: unknown/.test(res.field.steep.rules) && res.field.steep.conflicts >= 4 && !(await page.evaluate(() => window.roofStudio.measure.locked())), res.field.steep);
  // 6. back to the desk estimate (the injected precision result goes first: it belongs to the test, not to the roof)
  await page.evaluate(() => window.roofStudio.measure.setPrecision(null)); await page.waitForTimeout(300);
  await page.click('#mfClear'); await page.waitForFunction(() => window.roofStudio.measure.locked(), null, { timeout: 60000 });
  // the tier flips at once, the desk model (and the house body) reload a moment later: wait for the roof, not for a fixed time
  await page.waitForFunction(async () => { const d = (await (await fetch('houses/missoula-house/roof.json')).json()).summary.squares; return Math.abs(window.roofStudio.state.measure.squares - d) < 0.05; }, null, { timeout: 60000 }); await page.waitForTimeout(500);
  const b = await read();
  // the value to come back to is the desk squares in the site's own roof.json (not a number typed here), on screen, with its label and range
  const deskSq = await page.evaluate(async () => (await (await fetch('houses/missoula-house/roof.json')).json()).summary.squares);
  const deskCmp = await page.evaluate(() => document.getElementById('mfCmp')?.innerText || '');
  ok('back to the desk estimate', b.locked && Math.abs(b.squares - before.squares) < 0.05 && Math.abs(b.squares - deskSq) < 0.05 && !/\$/.test(b.list)
    && /Measured\s+unknown/i.test(deskCmp) && /inferred/i.test(b.chip + ' ' + deskCmp), [b.squares, before.squares, deskSq, deskCmp.slice(0, 120)]);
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
  // 8b. the house as shipped: no banner, no chip, no lock; the List is priced from the first view; the form is an optional tool that refines the numbers
  {
    const sh = await open1('light', 1280, 900, false, MH, 'list', false, true);
    const p = sh.page;
    const st = () => p.evaluate(() => ({ barHidden: document.getElementById('measureBar').hidden, chipHidden: document.getElementById('chipTier').hidden, locked: window.roofStudio.measure.priceLocked(),
      list: document.getElementById('quotePane').innerText, buttons: [...document.querySelectorAll('#sfLBtns button')].map((b) => b.innerText), vl: document.querySelectorAll('#sfListBody .sf-vlline').length, squares: window.roofStudio.state.measure.squares,
      totals: (() => { const q = window.roofStudio.quote(); return q.stores.map((x) => q.totals[x.id].text); })(), formStub: !!document.getElementById('mfOpen') }));
    const a0 = await st();
    ok('as shipped: no tier banner and no TIER chip', a0.barHidden && a0.chipHidden, [a0.barHidden, a0.chipHidden]);
    ok('as shipped: the List is priced at once, nothing locked or left out (no "Not Measured yet" lines)', !a0.locked && /\$/.test(a0.list) && !/Prices are locked|Quantities \(desk estimate\)|Not Measured yet/.test(a0.list) && a0.totals.every((t) => /\$/.test(t)), { locked: a0.locked, totals: a0.totals, head: a0.list.slice(0, 200) });
    ok('as shipped: full list and CSV are there and no per-line tier label', a0.buttons.some((t) => /Download CSV/.test(t)) && a0.buttons.some((t) => /Open full list/.test(t)) && a0.vl === 0, [a0.buttons, a0.vl]);
    ok('as shipped: the Field confirm tool is on the List tab, closed', a0.formStub, a0.formStub);
    res.steps.shipped = { desk: a0 };
    await p.click('#mfOpen'); await p.waitForSelector('#mfPlan');
    for (const f of spec.faces) await p.fill(`#mfG${f.id}`, '4');
    await fillTapesOn(p, spec, 1.015);
    await p.click('#mfApply'); await p.waitForFunction(() => window.roofStudio.measure.state().tier === 'field-confirmed', null, { timeout: 60000 }); await p.waitForTimeout(1500);
    const a1 = await st();
    ok('as shipped: field readings refine the numbers and nothing locks', a1.squares > a0.squares * 1.02 && !a1.locked && /\$/.test(a1.list) && a1.barHidden && a1.chipHidden, { before: a0.squares, after: a1.squares, locked: a1.locked });
    await p.click('#mfClear'); await p.waitForFunction(() => window.roofStudio.measure.state().tier === 'desk-estimate', null, { timeout: 60000 });
    await p.waitForFunction(async () => { const d = (await (await fetch('houses/missoula-house/roof.json')).json()).summary.squares; return Math.abs(window.roofStudio.state.measure.squares - d) < 0.05; }, null, { timeout: 60000 });
    const a2 = await st();
    ok('as shipped: back to the desk numbers, still priced', Math.abs(a2.squares - a0.squares) < 0.05 && !a2.locked && /\$/.test(a2.list), { desk: a0.squares, back: a2.squares });
    res.steps.shipped.field = { squares: a1.squares }; res.steps.shipped.errors = errors(sh.logs);
    ok('as shipped: no page errors', res.steps.shipped.errors.length === 0, res.steps.shipped.errors);
    await p.screenshot({ path: `${SH}/measure-shipped-list.png` });
    await sh.browser.close();
  }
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


// The Missoula house as a project: its card (summary read from roof.json, report and renders links), the report page with the render
// slots, the house body next to the roof when the site has one, the desk-estimate banner and the price lock, and the Sioux Falls card unchanged.
async function house() {
  const MH = 'missoula-house';
  const res = { checks: {}, steps: {} };
  const ok = (name, cond, detail) => { res.checks[name] = !!cond; if (!cond) res.failed = [...(res.failed || []), `${name}: ${JSON.stringify(detail)}`]; };
  const getJson = async (u) => (await fetch(`${BASE}/${u}`)).json();
  const entry = (await getJson('houses/index.json')).houses.find((h) => h.id === MH);
  const media = await getJson(`houses/${MH}/media.json`);   // the card has no Renders button, so the index entry no longer names it
  const roofDoc = await getJson(entry.measure);
  const hasBody = !!entry.body;
  res.state = { body: hasBody, media: media.status, stills: media.stills.map((x) => x.status), crops: media.crops.map((x) => x.status), video: media.video.status };
  const bodyOf = () => { const R = window.roofStudio; let body = null; R.three.scene.traverse((o) => { if (o.name === 'HouseBody') body = o; }); let n = 0; body?.traverse((o) => { if (o.isMesh) n += 1; }); return { has: !!body, meshes: n }; };
  for (const [name, w, h, mobile, scheme] of [['desktop-light', 1280, 900, false, 'light'], ['phone-dark', 390, 844, true, 'dark']]) {
    const o = await open({ url: `${BASE}/?measured=${MH}&tab=project`, width: w, height: h, scheme, mobile });
    const { page } = o; page.setDefaultTimeout(120000);
    await page.waitForSelector('#measuredList .measured-card');
    await page.waitForFunction(() => window.roofStudio.measure.state() && window.roofStudio.state.measure.squares > 0, null, { timeout: 60000 });
    const card = await page.evaluate((id) => {
      const c = document.querySelector(`#measuredList .measured-card[data-id="${id}"]`);
      return { text: c.innerText, rows: [...c.querySelectorAll('.mc-table tr')].map((r) => r.innerText.replace(/\s+/g, ' ')), report: c.querySelector('a[data-link="report"]')?.getAttribute('href'),
        renders: c.querySelector('a[data-link="renders"]')?.getAttribute('href'), thumb: c.querySelector('.mc-thumb img')?.getAttribute('src'), thumbHidden: c.querySelector('.mc-thumb')?.hidden,
        sub: c.querySelector('.hint')?.innerText, active: c.classList.contains('active') };
    }, MH);
    const sf = await page.evaluate(() => { const c = document.querySelector('#measuredList .measured-card[data-id="1601-s-discovery-ave"]'); return { report: !!c.querySelector('a[data-link="report"]'), renders: !!c.querySelector('a[data-link="renders"]') }; });
    res.steps[name] = { card, sf };
    ok(`${name}: the house card is the open project`, card.active, card.active);
    ok(`${name}: card summary shows the final roof.json numbers, not the stale 29.1`, card.rows.some((r) => r.includes(roofDoc.summary.squares.toFixed(1))) && !card.rows.some((r) => /29\.1|2,911/.test(r)), card.rows);
    ok(`${name}: card rows in the other projects' style (area with ±, pitch, ridge cap / valley, eaves / rakes, squares) and no tier, renders or body rows`, JSON.stringify(card.rows.map((r) => r.split(' ')[0] + ' ' + (r.split(' ')[1] || '')))
      && card.rows.length === 5 && /^Roof area [0-9,]+ ± [0-9,]+ ft² · 2\d\.\d ± \d\.\d sq$/.test(card.rows[0]) && /^Squares 2\d\.\d sq · \d\d\.\d sq with 12 % waste$/.test(card.rows[1]) && /^Pitch \d\.\d\/12 main · \d\.\d\/12 garage$/.test(card.rows[2])
      && /^Ridge cap \/ valley [0-9.]+ ft \/ [0-9.]+ ft$/.test(card.rows[3]) && /^Eaves \/ rakes [0-9.]+ ft \/ [0-9.]+ ft$/.test(card.rows[4])
      && !card.rows.some((r) => /^(Tier|Renders|House body|Wall flashing)/.test(r)), card.rows);
    ok(`${name}: card subtitle says desk estimate`, /Desk estimate from a 2019 survey/.test(card.sub), card.sub);
    ok(`${name}: card has the Report button and, like the other projects, no Renders button`, card.report === entry.report && card.renders == null && !('media' in entry), [card.report, card.renders, entry.media]);
    ok(`${name}: Sioux Falls card keeps its report and has no renders link`, sf.report && !sf.renders, sf);
    const thumbPx = await page.evaluate(() => { const i = document.querySelector('#measuredList .measured-card.active .mc-thumb img'); return i ? [i.naturalWidth, i.naturalHeight] : null; });
    ok(`${name}: thumbnail is the drone render, 800x600, like the other projects`, card.thumb === entry.thumb && /\/drone\.jpg$/.test(card.thumb) && !card.thumbHidden && thumbPx && thumbPx[0] === 800 && thumbPx[1] === 600, [card.thumb, card.thumbHidden, thumbPx]);
    ok(`${name}: no street address in the card rows or subtitle`, !/\b\d{2,5} (?:[NSEW]\.? )?[A-Z0-9][A-Za-z0-9.]*(?: [A-Z][A-Za-z0-9.]*)? (?:St|Ave|Rd|Dr|Ln|Blvd|Way|Ct|Hwy)\b/.test(`${card.rows.join(' ')} ${card.sub}`), card);
    ok(`${name}: card has no owner name`, !/de\s?young|carson/i.test(card.text), card.text.slice(0, 200));
    await page.evaluate(() => document.querySelector('#measuredList .measured-card.active').scrollIntoView({ block: 'center' })); await page.waitForTimeout(250);
    await page.screenshot({ path: `${SH}/house-${name}-card.png` });
    if (name === 'desktop-light') {
      const s = await page.evaluate(() => { const R = window.roofStudio; return { barHidden: document.getElementById('measureBar').hidden, chipHidden: document.getElementById('chipTier').hidden, locked: R.measure.locked(), priceLocked: R.measure.priceLocked(), tier: R.measure.state().tier, squares: R.state.measure.squares, planes: R.state.measure.planes }; });
      const b = await page.evaluate(bodyOf);
      res.steps.studio = { ...s, body: b };
      ok('no tier banner, no TIER chip and no price lock (like the other projects); the numbers are still the desk estimate', s.barHidden && s.chipHidden && !s.priceLocked && s.tier === 'desk-estimate', s);
      ok('the roof is the final one: 4 planes, squares equal roof.json', s.planes === 4 && Math.abs(s.squares - roofDoc.summary.squares) < 0.05, [s.planes, s.squares]);
      ok('house body in the scene exactly when the project has one', b.has === hasBody && (!hasBody || b.meshes > 0), [b, hasBody]);
      // opening the project behaves like the other projects: the camera flies to the saved view; no credits strip over the 3D view, no measure form open
      const camView = () => page.evaluate(async () => {
        const R = window.roofStudio; await new Promise((r) => setTimeout(r, 1200)); R.settle();
        const v = R.three.camera.position.clone().sub(R.three.controls.target);
        const tf = R.sunState ? R.sunState().trueFacing : Number(document.getElementById('pFacing').value);   // the Roof Layer Studio port has no sun state: Front faces, and the model's turn is 0 for this house
        const bearing = ((Math.atan2(-v.x, v.z) * 180 / Math.PI + tf) % 360 + 360) % 360;
        return { bearing, elevation: Math.asin(v.y / v.length()) * 180 / Math.PI };
      });
      const angDiff = (a, b2) => Math.abs((((a - b2) % 360) + 540) % 360 - 180);
      const cv = await camView();
      ok('opening flies to the saved view (bearing and elevation of index.json view)', angDiff(cv.bearing, entry.view.bearing) < 1.5 && Math.abs(cv.elevation - entry.view.elevation) < 1.5, [cv, entry.view]);
      const quiet = await page.evaluate(() => ({ credit: !!document.querySelector('#measureCredit, .measure-credit'), aerial: [...document.images].some((i) => /aerial\.jpg/.test(i.currentSrc || i.src)),
        plan: !!document.getElementById('mfPlan'), inputs: document.querySelectorAll('#measurePane input').length, start: document.getElementById('mfOpen') ? 'closed' : 'open', tab: document.querySelector('.tab[aria-selected="true"]')?.dataset.tab }));
      ok('no credits strip over the 3D view, no aerial image, no plan diagram, no inputs on open', !quiet.credit && !quiet.aerial && !quiet.plan && quiet.inputs === 0 && quiet.start === 'closed', quiet);
      // clicking the thumbnail flies back to that same view
      await page.evaluate(() => { const R = window.roofStudio; R.three.camera.position.set(40, 9, -35); R.three.controls.update(); });
      const away = await camView();
      await page.click('#measuredList .measured-card.active .mc-thumb');
      let back = await camView();
      for (let i = 0; i < 12 && angDiff(back.bearing, entry.view.bearing) > 1.5; i++) back = await camView();   // the model reloads first (a few seconds in software GL), then the camera flies
      ok('the thumbnail flies the camera to the saved view', angDiff(away.bearing, entry.view.bearing) > 20 && angDiff(back.bearing, entry.view.bearing) < 1.5 && Math.abs(back.elevation - entry.view.elevation) < 1.5, [away, back]);
      // the form is still reachable: on the List tab and from the banner, only when the user opens it
      await page.click('.tab[data-tab="list"]'); await page.click('#mfOpen');
      ok('Field confirm button on the List tab opens the form', await page.evaluate(() => !!document.getElementById('mfPlan') && document.querySelectorAll('#measurePane input[data-plane]').length === 4), null);
      res.steps.quiet = { cv, quiet, away, back };
      await page.click('.tab[data-tab="list"]'); await page.waitForSelector('#quotePane .sf-card');
      const list = await page.evaluate(() => document.getElementById('quotePane').innerText);
      ok('the List is priced at once: Home Depot Missoula prices, no lock note', /\$/.test(list) && /Home Depot Missoula/.test(list) && !/Prices are locked|quantities, no prices/.test(list.replace('one store, quantities only, no prices', '')), list.slice(0, 200));
      if (hasBody) {
        const sp = await page.evaluate(() => window.roofStudio.measure.state().doc.fieldConfirm);
        for (const fc of sp.faces) await page.fill(`#mfG${fc.planeId}`, '4');
        for (let i = 0; i < 2; i++) { const ft = sp.tapes[i].modelLengthFt; await page.fill(`#mfT${i}ft`, String(Math.floor(ft))); await page.fill(`#mfT${i}in`, String(Math.round((ft - Math.floor(ft)) * 12 * 4) / 4)); }
        await page.click('#mfApply'); await page.waitForFunction(() => window.roofStudio.measure.state().tier === 'field-confirmed', null, { timeout: 60000 }); await page.waitForTimeout(800);
        const f = await page.evaluate(() => ({ planes: window.roofStudio.state.measure.planes }));
        const fb = await page.evaluate(bodyOf);
        ok('the body survives a field-confirm rebuild of the roof', fb.has && fb.meshes === b.meshes && f.planes === 4, [fb, f]);
      }
      await page.evaluate(() => window.scrollTo(0, 0)); await page.waitForTimeout(300);
      await page.screenshot({ path: `${SH}/house-${name}-studio.png` });
    }
    res.steps[name].errors = errors(o.logs);
    ok(`${name}: no page errors`, res.steps[name].errors.length === 0, res.steps[name].errors);
    await o.browser.close();
  }
  { // the Sioux Falls project has no body and no tier
    const o = await open({ url: `${BASE}/?measured=1601-s-discovery-ave` });
    const s = await o.page.evaluate((fn) => ({ body: (0, eval)(`(${fn})`)().has, tier: window.roofStudio.measure.state()?.tier ?? null }), bodyOf.toString());
    ok('Sioux Falls house: no body, no tier', !s.body && s.tier === null, s);
    await o.browser.close();
  }
  { // the report page in a browser: slots, images, video, no console errors, no horizontal scroll on a phone
    const { chromium } = require('playwright');
    const browser = await chromium.launch({ args: ['--disable-features=WebGPU,Vulkan', '--use-angle=swiftshader'], proxy: process.env.HTTPS_PROXY ? { server: process.env.HTTPS_PROXY, bypass: '127.0.0.1,localhost' } : undefined });
    for (const [name, w, h, mobile, scheme] of [['desktop-light', 1280, 900, false, 'light'], ['phone-dark', 390, 844, true, 'dark']]) {
      const ctx = await browser.newContext({ viewport: { width: w, height: h }, colorScheme: scheme, isMobile: mobile, hasTouch: mobile });
      const page = await ctx.newPage(); const logs = [];
      page.on('pageerror', (e) => logs.push(e.message)); page.on('requestfailed', (r) => { if (!/fonts\.(googleapis|gstatic)/.test(r.url())) logs.push(`reqfail ${r.url()}`); });
      page.on('response', (r) => { if (r.status() >= 400 && !/fonts\.(googleapis|gstatic)/.test(r.url())) logs.push(`${r.status()} ${r.url()}`); });
      await page.goto(`${BASE}/${entry.report}`, { waitUntil: 'load' }); await page.waitForTimeout(600);
      await page.evaluate(async () => { for (const i of document.querySelectorAll('section.renders img')) { i.scrollIntoView(); await new Promise((r) => (i.complete ? r() : i.addEventListener('load', r, { once: true })));} const v = document.querySelector('video'); if (v) { v.scrollIntoView(); if (!v.videoWidth) await new Promise((r) => { v.addEventListener('loadedmetadata', r, { once: true }); setTimeout(r, 8000); }); } window.scrollTo(0, 0); });
      const r = await page.evaluate(() => ({ title: document.title, banner: document.querySelector('.warn')?.innerText || '', sections: [...document.querySelectorAll('section')].map((x) => x.id),
        slots: [...document.querySelectorAll('[data-slot]')].map((x) => x.dataset.slot), imgs: [...document.querySelectorAll('section.renders img')].map((i) => ({ src: i.getAttribute('src'), w: i.naturalWidth })),
        video: document.querySelector('video') ? { w: document.querySelector('video').videoWidth, src: document.querySelector('video').getAttribute('src') } : null, hscroll: document.documentElement.scrollWidth > window.innerWidth, text: document.body.innerText }));
      res.steps[`report-${name}`] = { title: r.title, sections: r.sections, slots: r.slots, imgs: r.imgs, video: r.video, hscroll: r.hscroll, errors: logs };
      ok(`report ${name}: status keeps the ranges, no price lock, no desk-estimate tier`, /Area within about 5 to 10%, pitch within about one step in twelve/.test(r.banner) && !/lock|desk.estimate|not priced/i.test(r.banner) && /27\.4 sq/.test(r.text) && ['s-status', 's-lines', 's-planes', 's-numbers', 's-renders', 's-body', 's-sources'].every((i) => r.sections.includes(i)), [r.banner, r.sections]);
      const pendingNames = [...media.stills, ...media.crops].filter((x) => x.status === 'pending').map((x) => x.name).concat(media.video.status === 'pending' ? ['turntable'] : []);
      ok(`report ${name}: pending slots are shown as placeholders, ready renders load`, JSON.stringify([...r.slots].sort()) === JSON.stringify([...pendingNames].sort()) && r.imgs.every((i) => i.w > 0) && r.imgs.length === [...media.stills, ...media.crops].filter((x) => x.status === 'ready').length, [r.slots, pendingNames, r.imgs]);
      ok(`report ${name}: turntable video present exactly when ready`, (media.video.status === 'ready') === !!r.video && (!r.video || r.video.w === 1920), r.video);
      ok(`report ${name}: no price, no owner name, no horizontal scroll, no errors`, !/\$\s?\d/.test(r.text) && !/de\s?young|carson/i.test(r.text) && !r.hscroll && logs.length === 0, { hscroll: r.hscroll, logs });
      await page.screenshot({ path: `${SH}/house-report-${name}.png`, fullPage: true });
      await ctx.close();
    }
    await browser.close();
  }
  { // the old names keep working: a link with the old house id, a project saved under the old id and model file, a saved directory centre
    const OLD = 'missoula-office';   // the alias map (js/legacy-names.js) is the only place the site keeps this word
    const o = await open({ url: `${BASE}/?measured=${OLD}&tab=list` });
    const { page } = o; page.setDefaultTimeout(120000);
    await page.waitForSelector('#quotePane .sf-card');
    const a = await page.evaluate((id) => ({ active: document.querySelector('.measured-card.active')?.dataset.id, tier: window.roofStudio.measure.state()?.tier, id: window.roofStudio.measure.state()?.id, squares: window.roofStudio.state.measure.squares, pHouse: document.getElementById('pHouse').value, ids: [...document.querySelectorAll('.measured-card')].map((c) => c.dataset.id) }), MH);
    res.steps.oldLink = a;
    ok('?measured=<old id> opens the house', a.active === MH && a.id === MH && a.tier === 'desk-estimate' && a.pHouse === `m:${MH}` && a.ids.every((x) => x !== OLD), a);
    // a project file saved before the rename: old house id in `measure`, old model file name in `house`
    const saved = await page.evaluate(() => JSON.stringify(window.roofStudio.project()));
    const old = JSON.parse(saved.split('missoula-house').join('missoula-office'));
    ok('the saved project really carries the old words (test input)', old.measure?.id === OLD && old.house?.fileName === `${OLD}.gltf.json`, [old.measure?.id, old.house?.fileName]);
    await page.evaluate(async (p) => { await window.roofStudio.loadProject(p); }, old);
    await page.waitForTimeout(1500);
    const b = await page.evaluate(() => ({ tier: window.roofStudio.measure.state()?.tier, id: window.roofStudio.measure.state()?.id, toast: document.getElementById('toast')?.innerText || '', notice: document.getElementById('quotePane').innerText.includes('Load it again') }));
    res.steps.oldProject = b;
    ok('a project saved under the old id and model file opens the house, with no "load it again" notice', b.id === MH && b.tier === 'desk-estimate' && !b.notice, b);
    // the CSV view name used before the rename
    const csv = await page.evaluate(async () => { const m = await import('./js/quote.js'); return [m.csvFileName('Job', '2026-12-10', 'office'), m.csvFileName('Job', '2026-12-10', 'priced')]; });
    ok('the old CSV view name gives the priced file name', csv[0] === csv[1], csv);
    res.steps.oldLink.errors = errors(o.logs).filter((l) => !/WebAssembly/.test(l));
    ok('no page errors with the old names', res.steps.oldLink.errors.length === 0, res.steps.oldLink.errors);
    await o.browser.close();
    if (!RLS) {
      const d = await open({ url: `${BASE}/?measured=${MH}&tab=materials` });
      await d.page.evaluate(() => localStorage.setItem('rls.dir', JSON.stringify({ centre: 'office', mode: 'radius', radius: 30 })));
      await d.page.reload({ waitUntil: 'load' }); await d.page.waitForFunction(() => window.roofStudio && document.getElementById('loading')?.hidden, null, { timeout: 120000 });
      await d.page.waitForSelector('#supDir .dir-card');
      const c = await d.page.evaluate(() => ({ value: document.querySelector('#supDir select')?.value, options: [...document.querySelectorAll('#supDir select option')].map((x) => `${x.value}=${x.textContent}`).filter((t) => /^(home|missoula)=/.test(t)), text: document.getElementById('supDir').innerText }));
      res.steps.oldCentre = { value: c.value, options: c.options };
      ok('a saved directory centre under the old name selects Home', c.options.some((t) => t === 'home=Home') && !/office/i.test(c.text) && /Home/.test(c.text), c.options);
      await d.page.evaluate(() => localStorage.removeItem('rls.dir'));
      await d.browser.close();
    }
  }
  save('house', res);
  console.log('house', JSON.stringify({ failed: res.failed || [], checks: Object.keys(res.checks).length, state: res.state }));
  if (res.failed) process.exitCode = 1;
}


// ---------------------------------------------------------------------------
// Roof Layer Studio parts (RLS=1): what the port must not change, and the pieces only RLS has.

/** Sioux Falls house, RLS's own priced list: two stores side by side, Menards and Home Depot #4301, RLS wording, crew view, project round trip. */
async function sioux() {
  const res = { checks: {}, steps: {} };
  const ok = (name, cond, detail) => { res.checks[name] = !!cond; if (!cond) res.failed = [...(res.failed || []), `${name}: ${JSON.stringify(detail)}`]; };
  const o = await open({ url: `${BASE}/?measured=1601-s-discovery-ave&tab=list` });
  const { page } = o; page.setDefaultTimeout(120000);
  await page.waitForSelector('#quotePane .sf-card');
  const r = await page.evaluate(() => {
    const R = window.roofStudio, q = R.quote();
    return { region: R.region(), head: document.getElementById('quotePane').innerText.slice(0, 260), stores: q.stores.map((s) => s.id), totals: Object.fromEntries(q.stores.map((s) => [s.id, q.totals[s.id].text])), header: q.status.header, age: q.status.age.text,
      roofsw: [...document.querySelectorAll('.sf-roofsw button')].map((b) => b.innerText), lines: q.lines.length, locked: R.measure.priceLocked(), barHidden: document.getElementById('measureBar').hidden, buttons: [...document.querySelectorAll('#sfLBtns button')].map((b) => b.innerText) };
  });
  res.steps.list = r;
  ok('region is sioux-falls, stores are Menards and Home Depot #4301', r.region === 'sioux-falls' && r.stores.join() === 'menards-3064,homedepot-4301', [r.region, r.stores]);
  ok('RLS wording: Internal estimate, Prices captured Nov 15 (Menards)', /Internal estimate from store snapshots\. Not a quote\./.test(r.header) && /Prices captured Nov 15, 2026 \(Menards\)/.test(r.age), [r.header, r.age]);
  ok('both stores priced with a total', Object.values(r.totals).every((t) => /\$[0-9]/.test(t)), r.totals);
  ok('roof switch is Menards / Home Depot, no tier, no lock', r.roofsw.join() === 'Menards,Home Depot' && !r.locked && r.barHidden, [r.roofsw, r.locked, r.barHidden]);
  ok('house buttons present (full list, CSV)', r.buttons.some((t) => /Open full list/.test(t)) && r.buttons.some((t) => /Download CSV/.test(t)), r.buttons);
  // the other store on the roof, then back
  const before = await page.evaluate(() => window.roofStudio.state.product);
  await page.click('.sf-roofsw button:has-text("Home Depot")'); await page.waitForTimeout(2500);
  const hd = await page.evaluate(() => ({ product: window.roofStudio.state.product, shown: window.roofStudio.quote().shownStore }));
  await page.click('.sf-roofsw button:has-text("Menards")'); await page.waitForTimeout(2500);
  const back = await page.evaluate(() => window.roofStudio.state.product);
  ok('switching the roof store changes the product on the roof and back', hd.shown === 'homedepot-4301' && hd.product !== before && back === before, [before, hd, back]);
  // crew view: one store, no price
  await page.evaluate(() => window.roofStudio.setCrewView(true)); await page.waitForTimeout(600);
  const crew = await page.evaluate(() => document.getElementById('sfListBody').innerText);
  ok('crew view has quantities and no price', crew.length > 100 && !/\$/.test(crew), crew.slice(0, 160));
  await page.evaluate(() => window.roofStudio.setCrewView(false));
  // project file round trip
  const rt = await page.evaluate(async () => { const R = window.roofStudio; const p = R.project(); const t1 = R.quote().totals; await R.loadProject(JSON.parse(JSON.stringify(p))); const t2 = R.quote().totals; return { same: JSON.stringify(t1) === JSON.stringify(t2), format: p.format, stores: Object.keys(p.selections.covering) }; });
  ok('project file saves and reopens to the same totals', rt.same && rt.format === 'rooftec-studio-project' && rt.stores.includes('menards-3064'), rt);
  // Materials: RLS's suppliers only
  await page.click('.tab[data-tab="materials"]'); await page.waitForTimeout(500);
  const cards = await page.evaluate(() => [...document.querySelectorAll('#matGrid .mat-card')].map((c) => c.innerText.replace(/\s+/g, ' ')));
  ok('Materials suppliers: Menards, The Home Depot #4301, All, Studio; none of the Montana stores', cards.length === 4 && /Menards/.test(cards[0]) && /#4301/.test(cards[1]) && !cards.some((c) => /Missoula|Helena|Kalispell/.test(c)), cards);
  await page.screenshot({ path: `${SH}/rls-sioux-materials.png` });
  await page.click('.tab[data-tab="list"]'); await page.waitForTimeout(400);
  await page.screenshot({ path: `${SH}/rls-sioux-list.png` });
  res.steps.errors = errors(o.logs).filter((l) => !/WebAssembly/.test(l));
  ok('no page errors', res.steps.errors.length === 0, res.steps.errors);
  await o.browser.close();
  save('sioux', res); console.log('sioux', JSON.stringify({ failed: res.failed || [], checks: Object.keys(res.checks).length, totals: r.totals }));
  if (res.failed) process.exitCode = 1;
}

/** The rooftop solar designer (Materials > Solar): starts on RLS's own house and on the Missoula house, panels sit on the roof, summary gives a size. */
async function solar() {
  const res = { checks: {}, steps: {} };
  const ok = (name, cond, detail) => { res.checks[name] = !!cond; if (!cond) res.failed = [...(res.failed || []), `${name}: ${JSON.stringify(detail)}`]; };
  const o = await open({ url: `${BASE}/?measured=1601-s-discovery-ave&tab=materials` });
  const { page } = o; page.setDefaultTimeout(120000);
  // through the UI: All suppliers > Solar project > the designer card
  await page.click('#matGrid [data-key="all"]'); await page.waitForTimeout(500);
  await page.click('.mat-card[data-key="solar"]'); await page.waitForTimeout(1200);
  const ui = await page.evaluate(() => ({ card: !!document.getElementById('solarCard'), text: document.getElementById('solarCard')?.innerText.slice(0, 200) || '' }));
  ok('Solar project opens the designer card', ui.card, ui);
  await page.screenshot({ path: `${SH}/rls-solar-card.png` });
  const designer = (R) => { R.solar.start(); const sum = R.solar.summary ? R.solar.summary() : null; let panels = 0; R.three.scene.getObjectByName('solar')?.traverse((x) => { if (x.isMesh) panels += 1; }); return { arrays: R.solar.state.arrays.length, kw: sum?.kw ?? null, panelMeshes: panels, watts: R.solar.state.panel?.watts }; };
  const sf = await page.evaluate(`(${designer.toString()})(window.roofStudio)`);
  res.steps.sioux = sf;
  ok('Sioux Falls house: panels placed, size above 0 kW, meshes in the scene', sf.arrays >= 1 && sf.kw > 0 && sf.panelMeshes > 0, sf);
  await page.click('.tab[data-tab="project"]'); await page.selectOption('#pHouse', 'm:missoula-house'); await page.waitForTimeout(4500);
  const mt = await page.evaluate(`(${designer.toString()})(window.roofStudio)`);
  res.steps.house = mt;
  ok('Missoula house: the designer runs on its roof planes', mt.arrays >= 1 && mt.kw > 0 && mt.panelMeshes > 0, mt);
  await page.screenshot({ path: `${SH}/rls-solar-house.png` });
  res.errors = errors(o.logs).filter((l) => !/WebAssembly/.test(l));
  ok('no page errors', res.errors.length === 0, res.errors);
  await o.browser.close();
  save('solar', res); console.log('solar', JSON.stringify({ failed: res.failed || [], checks: Object.keys(res.checks).length, sioux: sf, house: mt }));
  if (res.failed) process.exitCode = 1;
}

/** RLS's other project (its id is read from houses/index.json: the entry that is neither 1601 S Discovery nor the house): opens, the roof the studio finds equals its report, report page, renders and turntable load. */
async function second() {
  const res = { checks: {}, steps: {} };
  const ok = (name, cond, detail) => { res.checks[name] = !!cond; if (!cond) res.failed = [...(res.failed || []), `${name}: ${JSON.stringify(detail)}`]; };
  const idx = await (await fetch(`${BASE}/houses/index.json`)).json();
  const other = idx.houses.find((h) => !['1601-s-discovery-ave', 'missoula-house'].includes(h.id));
  ok('RLS has its other project in houses/index.json', !!other, idx.houses.map((h) => h.id));
  if (!other) { save('second', res); console.log('second', JSON.stringify(res.failed)); process.exitCode = 1; return; }
  const detail = await (await fetch(`${BASE}/${other.detail}`)).json();
  const media = other.media ? await (await fetch(`${BASE}/${other.media}`)).json() : null;
  const o = await open({ url: `${BASE}/?measured=${other.id}&tab=project` });
  const { page } = o; page.setDefaultTimeout(120000);
  await page.waitForSelector('#measuredList .measured-card');
  const r = await page.evaluate((id) => { const c = document.querySelector(`#measuredList .measured-card[data-id="${id}"]`); return { squares: window.roofStudio.state.measure.squares, planes: window.roofStudio.state.measure.planes, active: c.classList.contains('active'), report: c.querySelector('a[data-link="report"]')?.getAttribute('href'), renders: c.querySelector('a[data-link="renders"]')?.getAttribute('href'), rows: [...c.querySelectorAll('.mc-table tr')].map((x) => x.innerText.replace(/\s+/g, ' ')), region: window.roofStudio.region(), tier: window.roofStudio.measure.state()?.tier ?? null, barHidden: document.getElementById('measureBar').hidden }; }, other.id);
  res.steps.card = { ...r, id: undefined };
  const wantSq = detail.verified.areaM2 / 9.290304;
  ok('opens, finds roof planes, and the squares equal its own report within 1%', r.active && r.planes > 0 && Math.abs(r.squares - wantSq) / wantSq < 0.01, [r.planes, r.squares, wantSq]);
  ok('card rows are its own, its report link is kept, region and tier are unchanged', r.rows.length >= 4 && r.report === other.report && r.region === 'sioux-falls' && r.tier === null && r.barHidden && (!media || r.renders === `${other.report}#s-renders`), { rows: r.rows.length, report: r.report, renders: r.renders, region: r.region, tier: r.tier });
  const rep = await (await fetch(`${BASE}/${r.report}`)).text();
  ok('its report page is served', rep.length > 1000 && (!media || /id="s-renders"/.test(rep)), rep.length);
  if (media) {
    const rp = await o.browser.newContext({ viewport: { width: 1280, height: 900 } });
    const pg = await rp.newPage(); const logs = [];
    pg.on('pageerror', (e) => logs.push(e.message)); pg.on('response', (x) => { if (x.status() >= 400 && !/fonts\.(googleapis|gstatic)/.test(x.url())) logs.push(`${x.status()} ${x.url()}`); });
    await pg.goto(`${BASE}/${r.report}`, { waitUntil: 'load' });
    const loaded = await pg.evaluate(async () => { for (const i of document.querySelectorAll('section.renders img')) { i.scrollIntoView(); await new Promise((res) => (i.complete ? res() : i.addEventListener('load', res, { once: true }))); } const v = document.querySelector('video'); if (v && !v.videoWidth) await new Promise((res) => { v.addEventListener('loadedmetadata', res, { once: true }); setTimeout(res, 8000); }); return { imgs: [...document.querySelectorAll('section.renders img')].map((i) => i.naturalWidth), video: document.querySelector('video')?.videoWidth || 0 }; });
    res.steps.report = { loaded, logs };
    ok('report renders: every still and the turntable load', loaded.imgs.length === (media.stills || []).length && loaded.imgs.every((w) => w > 0) && (!media.video || loaded.video > 0) && logs.length === 0, { loaded, logs });
    await pg.screenshot({ path: `${SH}/rls-second-report.png` }); await rp.close();
  }
  await page.screenshot({ path: `${SH}/rls-second-card.png` });
  res.errors = errors(o.logs).filter((l) => !/WebAssembly/.test(l));
  ok('no page errors', res.errors.length === 0, res.errors);
  await o.browser.close();
  save('second', res); console.log('second', JSON.stringify({ failed: res.failed || [], checks: Object.keys(res.checks).length, squares: r.squares }));
  if (res.failed) process.exitCode = 1;
}

/** Phone width: 6 tabs unclipped, no horizontal scroll, the drawer, on the house (tier banner) and on the Sioux Falls house, light and dark. */
async function rlsmobile() {
  const res = { checks: {}, steps: {} };
  const ok = (name, cond, detail) => { res.checks[name] = !!cond; if (!cond) res.failed = [...(res.failed || []), `${name}: ${JSON.stringify(detail)}`]; };
  const otherId = (await (await fetch(`${BASE}/houses/index.json`)).json()).houses.find((h) => !['1601-s-discovery-ave', 'missoula-house'].includes(h.id))?.id;
  for (const [house, scheme] of [['missoula-house', 'light'], ['missoula-house', 'dark'], ['1601-s-discovery-ave', 'light'], [otherId, 'dark']].filter(([h]) => h)) {
    const o = await open({ url: `${BASE}/?measured=${house}&tab=list`, width: 390, height: 844, mobile: true, scheme });
    const { page } = o; page.setDefaultTimeout(120000);
    await page.waitForSelector('#quotePane .sf-card'); await page.waitForTimeout(1500);
    const m = await page.evaluate(() => ({ tabs: [...document.querySelectorAll('.tab')].map((t) => ({ t: t.textContent, clipped: t.scrollWidth > t.clientWidth })), hscroll: document.documentElement.scrollWidth > window.innerWidth, bar: document.getElementById('measureBar').hidden ? null : document.getElementById('measureBar').innerText.slice(0, 40) }));
    let drawer = null;
    await page.click('#sheetHandle'); await page.waitForTimeout(500);
    const hidden = await page.evaluate(() => document.getElementById('panel').classList.contains('collapsed'));
    await page.click('#sheetHandle'); await page.waitForTimeout(500);
    drawer = { hidden, shown: await page.evaluate(() => !document.getElementById('panel').classList.contains('collapsed')) };
    await page.screenshot({ path: `${SH}/rls-phone-${scheme}-${house}.png` });
    const key = `${house}-${scheme}`;
    res.steps[key] = { ...m, drawer, errors: errors(o.logs).filter((l) => !/WebAssembly/.test(l)) };
    ok(`${key}: 6 tabs, none clipped, no horizontal scroll, drawer works, no errors`, m.tabs.length === 6 && m.tabs.every((t) => !t.clipped) && !m.hscroll && drawer.hidden && drawer.shown && res.steps[key].errors.length === 0, res.steps[key]);
    if (house === 'missoula-house') ok(`${key}: no tier banner on the phone, like the other projects`, m.bar === null, m.bar);
    await o.browser.close();
  }
  save('rlsmobile', res); console.log('rlsmobile', JSON.stringify({ failed: res.failed || [], checks: Object.keys(res.checks).length }));
  if (res.failed) process.exitCode = 1;
}

(async () => {
  if (want('tabs')) await tabs();
  if (want('suppliers')) await suppliers();
  if (want('prices')) await prices();
  if (want('list')) await list();
  if (want('measure')) await measure();
  if (want('house') || (only && only.split(',').includes('office'))) await house();   // 'office' is the old part name
  if (want('sioux')) await sioux();
  if (want('solar')) await solar();
  if (want('second')) await second();
  if (want('rlsmobile')) await rlsmobile();
  if (want('lab')) await lab('', 'lab');
  if (want('wasm')) await lab('/wasm', 'lab-wasm');
  if (want('phone')) { await phone('light'); await phone('dark'); }
  if (want('dark')) await dark();
  if (want('webgpu')) await webgpu();
})().catch((e) => { console.error(e); process.exit(1); });

// Differential test for the port of the Missoula house into Roof Layer Studio (scripts/port_to_rls.py).
//   node rls_compare.js ORIG_URL PORT_URL LAB_URL
//     ORIG_URL  the published Roof Layer Studio files, served as they are (serve.py FOLDER PORT)
//     PORT_URL  the same files after port_to_rls.py
//     LAB_URL   the Roof Studio Lab site
// Part 1, RLS's own projects must not change: for every project in RLS's houses/index.json, the priced list (quote), the project file, the
//   list text, the Materials suppliers, the solar designer's start and summary, and the roof the studio draws are equal in ORIG and PORT.
// Part 2, the house in PORT must equal the Lab: the desk-estimate quote (priced at once, no lock), then the same field-confirm readings, then the quote again.
// Part 3, the house project is complete in PORT: three projects listed, cards and links, banner, price lock, body slot, Missoula stores.
// Exit code 1 when anything differs. Results: LAB_TEST_OUT/results/rls-compare.json, screenshots in shots/.
const fs = require('fs');
const path = require('path');
const { open, errors } = require('./lib');
const [ORIG, PORT, LAB] = process.argv.slice(2);
const DIR = process.env.LAB_TEST_OUT || path.join(process.cwd(), 'lab-test-output');
fs.mkdirSync(`${DIR}/results`, { recursive: true }); fs.mkdirSync(`${DIR}/shots`, { recursive: true });
const res = { checks: {}, failed: [], notes: {} };
const ok = (name, cond, detail) => { res.checks[name] = !!cond; if (!cond) res.failed.push(`${name}: ${JSON.stringify(detail)?.slice(0, 600)}`); };
// null, false and a missing key are the same here: the port adds null/false fields (substitute, bulk, bulkApplied, fetched) that RLS's own lines do not have; true against missing still differs
const dropNull = (o) => JSON.parse(JSON.stringify(o, (k, v) => (v === null || (v === false && k !== '' && !/^\d+$/.test(k)) ? undefined : v)) ?? 'null');
const same = (a, b) => JSON.stringify(dropNull(a)) === JSON.stringify(dropNull(b));
const firstDiff = (a, b, p = '') => {
  if (same(a, b)) return null;
  if (typeof a === 'string' && typeof b === 'string') { const x = a.split('\n'), y = b.split('\n'); const i = x.findIndex((l, j) => l !== y[j]); return `${p} line ${i}: ${JSON.stringify(x[i])} vs ${JSON.stringify(y[i])}`; }
  if (a && b && typeof a === 'object' && typeof b === 'object') {
    for (const k of new Set([...Object.keys(a), ...Object.keys(b)])) { const d = firstDiff(a[k], b[k], `${p}.${k}`); if (d) return d; }
  }
  return `${p}: ${JSON.stringify(a)?.slice(0, 120)} vs ${JSON.stringify(b)?.slice(0, 120)}`;
};
const strip = (o) => JSON.parse(JSON.stringify(o, (k, v) => (k === 'savedAt' ? undefined : v)));

async function load(url, query, w = 1280, h = 900) {
  const o = await open({ url: `${url}/?${query}`, width: w, height: h });
  o.page.setDefaultTimeout(120000);
  await o.page.waitForTimeout(2500);
  await o.page.waitForFunction(() => window.roofStudio.state.measure && window.roofStudio.state.measure.squares > 0, null, { timeout: 60000 });
  return o;
}

async function rlsHouse(url, house) {
  const o = await load(url, `measured=${house}&tab=list`);
  const { page } = o;
  await page.waitForSelector('#quotePane .sf-card');
  const r = await page.evaluate(async () => {
    const R = window.roofStudio;
    const m = R.state.measure;
    const cat = await R.suppliers();
    const solar = (() => { try { R.solar.start(); return { arrays: R.solar.state.arrays.length, panel: R.solar.state.panel?.watts }; } catch (e) { return { error: String(e) }; } })();
    return {
      measure: { squares: m.squares, areaM2: m.areaM2, eaveM: m.eaveM, rakeM: m.rakeM, ridgeM: m.ridgeM, hipM: m.hipM, valleyM: m.valleyM, planes: m.planes },
      product: R.state.product,
      quote: R.quote(),
      project: R.project(),
      listText: document.getElementById('quotePane').innerText,
      suppliers: [...document.querySelectorAll('#measuredList .measured-card')].map((c) => c.dataset.id),
      catalogSioux: { stores: Object.keys(cat.stores).filter((s) => /menards-3064|homedepot-4301/.test(s)), products: cat.products.filter((p) => /^(menards-3064|homedepot-4301)$/.test(p.store)).length },
      solar,
    };
  });
  r.errors = errors(o.logs).filter((l) => !/WebAssembly/.test(l));
  await page.click('.tab[data-tab="materials"]'); await page.waitForTimeout(500);
  r.materials = await page.evaluate(() => [...document.querySelectorAll('#matGrid .mat-card')].map((c) => c.innerText.replace(/\s+/g, ' ')));
  await o.browser.close();
  return r;
}

async function house(url, name) {
  const o = await load(url, 'measured=missoula-house&tab=list');
  const { page } = o;
  await page.waitForSelector('#quotePane .sf-card');
  const snap = () => page.evaluate(() => {
    const R = window.roofStudio, m = R.state.measure, ms = R.measure.state();
    return { tier: ms.tier, locked: R.measure.locked(), priceLocked: R.measure.priceLocked(), squares: m.squares, eaveM: m.eaveM, rakeM: m.rakeM, ridgeM: m.ridgeM, valleyM: m.valleyM, planes: m.planes,
      quote: R.quote(), listText: document.getElementById('quotePane').innerText, bar: document.getElementById('measureBar').hidden ? '' : document.getElementById('measureBar').innerText, chip: document.getElementById('chipTier').hidden ? '' : document.getElementById('chipTier').innerText,   // hidden elements still hold text
      projectMeasure: R.project().measure ?? null, stores: [...document.querySelectorAll('.sf-roofsw button')].map((b) => b.innerText) };
  });
  const out = { desk: await snap() };
  const spec = await page.evaluate(() => { const d = window.roofStudio.measure.state().doc.fieldConfirm; return { faces: d.faces.map((f) => f.planeId), tapes: d.tapes.map((t) => t.modelLengthFt) }; });
  await page.click('#mfOpen');   // the form opens when asked
  for (const id of spec.faces) await page.fill(`#mfG${id}`, '4');
  for (let i = 0; i < 2; i++) { const ft = spec.tapes[i] * 1.03; await page.fill(`#mfT${i}ft`, String(Math.floor(ft))); await page.fill(`#mfT${i}in`, String(Math.round((ft - Math.floor(ft)) * 12 * 4) / 4)); }
  await page.click('#mfApply'); await page.waitForFunction(() => !window.roofStudio.measure.locked(), null, { timeout: 60000 }); await page.waitForTimeout(1500);
  out.field = await snap();
  await page.screenshot({ path: `${DIR}/shots/rls-compare-${name}-field.png` });
  // a precision method checked against answer keys brings the area inside 3%: the area lines price (Missoula Home Depot prices), the line lengths stay unpriced
  await page.evaluate(() => window.roofStudio.measure.setPrecision({ slopedArea: { pct: 2.4, validated: true, source: 'test answer key' } })); await page.waitForTimeout(1500);
  out.priced = await snap();
  await page.screenshot({ path: `${DIR}/shots/rls-compare-${name}-priced.png` });
  for (const store of ['Helena', 'Kalispell']) {
    await page.click(`#sfLCtl .sf-roofsw button:has-text("${store}")`); await page.waitForTimeout(1500);
    out[store.toLowerCase()] = await snap();
  }
  out.errors = errors(o.logs).filter((l) => !/WebAssembly/.test(l));
  await o.browser.close();
  return out;
}

(async () => {
  // ---- part 1: RLS's own projects unchanged
  const idx0 = await (await fetch(`${ORIG}/houses/index.json`)).json();
  const rlsIds = idx0.houses.map((h) => h.id);   // RLS's own projects, as published
  for (const house of rlsIds) {
    const [a, b] = [await rlsHouse(ORIG, house), await rlsHouse(PORT, house)];
    res.notes[house] = { squares: [a.measure.squares, b.measure.squares], solar: [a.solar, b.solar], listHead: b.listText.slice(0, 120) };
    ok(`${house}: roof the studio draws is equal`, same(a.measure, b.measure) && a.product === b.product, firstDiff(a.measure, b.measure));
    ok(`${house}: priced list (quote) is equal`, same(a.quote, b.quote), firstDiff(a.quote, b.quote));
    ok(`${house}: project file is equal (savedAt apart)`, same(strip(a.project), strip(b.project)), firstDiff(strip(a.project), strip(b.project)));
    ok(`${house}: list text is equal`, a.listText === b.listText, firstDiff(a.listText, b.listText));
    ok(`${house}: Sioux Falls catalog still has both stores and every product`, same(a.catalogSioux, b.catalogSioux) && a.catalogSioux.products > 400, [a.catalogSioux, b.catalogSioux]);
    ok(`${house}: solar designer starts and gives the same layout`, same(a.solar, b.solar) && a.solar.arrays >= 1, [a.solar, b.solar]);
    ok(`${house}: Materials suppliers are the Sioux Falls ones`, same(a.materials.map((t) => t.replace(/ · \d+ products/, '')), b.materials.map((t) => t.replace(/ · \d+ products/, ''))), [a.materials, b.materials]);
    ok(`${house}: no page errors`, a.errors.length === 0 && b.errors.length === 0, [a.errors, b.errors]);
  }
  // ---- part 2: the house equals the Lab
  const [lab, port] = [await house(LAB, 'lab'), await house(PORT, 'port')];
  for (const k of ['desk', 'field', 'priced', 'helena', 'kalispell']) {
    const [x, y] = [lab[k], port[k]];
    ok(`house ${k}: tier, lock and numbers equal the Lab`, same({ ...x, quote: 0, listText: 0, bar: 0, chip: 0, projectMeasure: 0, stores: 0 }, { ...y, quote: 0, listText: 0, bar: 0, chip: 0, projectMeasure: 0, stores: 0 }), firstDiff(x, y));
    ok(`house ${k}: quote (lines, prices, totals, notes) equals the Lab`, same(x.quote, y.quote), firstDiff(x.quote, y.quote));
    ok(`house ${k}: list text equals the Lab`, x.listText === y.listText, firstDiff(x.listText, y.listText));
    ok(`house ${k}: banner and chip equal the Lab`, x.bar === y.bar && x.chip === y.chip, [x.bar.slice(0, 100), y.bar.slice(0, 100)]);
    ok(`house ${k}: saved readings equal the Lab`, same(x.projectMeasure && { ...x.projectMeasure, entries: 0, validationLog: 0 }, y.projectMeasure && { ...y.projectMeasure, entries: 0, validationLog: 0 }), firstDiff(x.projectMeasure, y.projectMeasure));
  }
  ok('house desk: Missoula stores in the roof switch', same(port.desk.stores, ['Missoula', 'Helena', 'Kalispell']), port.desk.stores);
  ok('house priced list: the area lines carry Missoula Home Depot prices', /\$/.test(port.priced.listText) && /Home Depot Missoula/.test(port.priced.listText + JSON.stringify(port.priced.quote.stores)), port.priced.listText.slice(0, 300));
  ok('house desk is priced at once: no lock, no tier banner, no chip', !port.desk.priceLocked && /\$/.test(port.desk.listText) && port.desk.bar === '' && port.desk.chip === '', [port.desk.priceLocked, port.desk.bar, port.desk.chip]);
  ok('house desk squares = roof.json 27.37', Math.abs(port.desk.squares - 27.365) < 0.02, port.desk.squares);
  res.notes.house = { deskSquares: port.desk.squares, fieldSquares: port.field.squares, fieldPriceLocked: port.field.priceLocked, fieldHasPrice: /\$/.test(port.field.listText), labFieldHasPrice: /\$/.test(lab.field.listText) };
  ok('house: no page errors', lab.errors.length === 0 && port.errors.length === 0, [lab.errors, port.errors]);
  // ---- part 3: the project in the ported studio
  {
    const o = await load(PORT, 'measured=missoula-house&tab=project');
    const { page } = o;
    const r = await page.evaluate(() => {
      const cards = [...document.querySelectorAll('#measuredList .measured-card')].map((c) => ({ id: c.dataset.id, report: c.querySelector('a[data-link="report"]')?.getAttribute('href') || null, renders: c.querySelector('a[data-link="renders"]')?.getAttribute('href') || null, text: c.innerText }));
      return { cards, options: [...document.querySelectorAll('#pHouse optgroup option')].map((x) => x.textContent), title: document.title, brand: document.querySelector('.brand')?.innerText };
    });
    ok('RLS projects listed first, unchanged, then the house', same(r.cards.map((c) => c.id), [...rlsIds, 'missoula-house']), r.cards.map((c) => c.id));
    const withMedia = (await (await fetch(`${PORT}/houses/index.json`)).json()).houses.filter((h) => h.media).map((h) => h.id);
    ok('every project keeps its report link; exactly the projects with render media have a Renders link (the house has none: its renders are in its report)', r.cards.every((c) => c.report) && same(r.cards.filter((c) => c.renders).map((c) => c.id), withMedia) && !withMedia.includes('missoula-house'), r.cards.map((c) => [c.id, c.report, c.renders]));
    ok('still Roof Layer Studio', /Roof Layer Studio/.test(r.brand) && !/Lab/.test(r.brand), [r.brand]);
    const rep = await (await fetch(`${PORT}/${r.cards.find((c) => c.id === 'missoula-house').report}`)).text();
    ok('house report is served and says desk estimate', /Desk estimate from a 2019 survey/.test(rep) && /id="s-renders"/.test(rep), rep.length);
    await page.screenshot({ path: `${DIR}/shots/rls-compare-port-project.png` });
    ok('project tab: no page errors', errors(o.logs).filter((l) => !/WebAssembly/.test(l)).length === 0, errors(o.logs));
    await o.browser.close();
  }
  fs.writeFileSync(`${DIR}/results/rls-compare.json`, JSON.stringify(res, null, 1));
  console.log('rls-compare', JSON.stringify({ failed: res.failed, checks: Object.keys(res.checks).length, notes: res.notes }).slice(0, 2500));
  process.exit(res.failed.length ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });

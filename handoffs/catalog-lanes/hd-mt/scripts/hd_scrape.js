// Browse Home Depot category pages as a shopper with one store chosen through the site's own
// "Shop This Store" button, and save the product data each listing page loads (same method as the
// Sioux Falls work). Public pages only (/l/<store>, /b/...), robots.txt allows both. Polite pacing,
// stops a category on any error. Usage: node hd_scrape.js <storeNumber> <outDir> <categories.json>
const { chromium } = require('playwright');
const fs = require('fs');
const STORE = process.argv[2], OUT = process.argv[3];
const CATS = JSON.parse(fs.readFileSync(process.argv[4], 'utf8'));
const sleep = ms => new Promise(r => setTimeout(r, ms));
(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: 1366, height: 900 }, locale: 'en-US' });
  const p = await ctx.newPage();
  let got = [];
  const pick = start => got.find(j => (j.data.searchModel.searchReport?.startIndex ?? -1) === start) || null;
  p.on('response', async r => {
    if (r.url().includes('federation-gateway/graphql') && r.url().includes('searchModel')) {
      try { const j = await r.json(); if (j?.data?.searchModel?.products) got.push(j); } catch (e) {}
    }
  });
  const first = await p.goto('https://www.homedepot.com/l/' + STORE, { waitUntil: 'domcontentloaded', timeout: 60000 });
  console.log('store page status', first && first.status(), p.url());
  await sleep(4000);
  const store = await p.title();
  try { await p.getByText('Shop This Store', { exact: true }).first().click({ timeout: 15000 }); } catch (e) { console.log('NO Shop This Store button:', String(e).slice(0, 100)); }
  await sleep(5000);
  const loc = (await ctx.cookies()).find(c => c.name === 'THD_LOCALIZER');
  const locv = loc ? decodeURIComponent(loc.value) : '';
  console.log('store cookie:', locv.slice(0, 200));
  const log = [{ store: STORE, title: store, url: p.url(), localizer: locv.slice(0, 400), at: new Date().toISOString() }];
  for (const [name, path] of CATS) {
    let start = 0, total = null, pages = 0; const items = [];
    while (true) {
      got = [];
      const url = 'https://www.homedepot.com' + path + (start ? `?Nao=${start}` : '');
      let latest = null;
      try {
        const resp = await p.goto(url, { waitUntil: 'domcontentloaded', timeout: 60000 });
        for (let i = 0; i < 20 && !(latest = pick(start)); i++) await sleep(1000);
        if (!latest) { await p.mouse.wheel(0, 3000); for (let i = 0; i < 10 && !(latest = pick(start)); i++) await sleep(1000); }
        if (!latest) { log.push({ name, start, status: resp && resp.status(), error: 'no product data' }); console.log(name, start, 'no data, status', resp && resp.status()); break; }
      } catch (e) { log.push({ name, start, error: String(e).slice(0, 200) }); console.log(name, start, 'error', String(e).slice(0, 120)); break; }
      const sm = latest.data.searchModel;
      total = sm.searchReport.totalProducts;
      const prods = sm.products || [];
      items.push(...prods); pages++;
      console.log(`${name}: start ${start} got ${prods.length} / total ${total}`);
      start += 24;
      if (!prods.length || start >= total || pages >= 60) break;
      await sleep(3500 + Math.random() * 2000);
    }
    fs.writeFileSync(`${OUT}/${name.replace(/[^A-Za-z]+/g, '_')}.json`, JSON.stringify({ store: STORE, name, path, total, capturedAt: new Date().toISOString(), items }));
    log.push({ name, path, total, captured: items.length, pages });
    await sleep(5000);
  }
  fs.writeFileSync(`${OUT}/_log.json`, JSON.stringify(log, null, 1));
  console.log('DONE'); await b.close();
})();

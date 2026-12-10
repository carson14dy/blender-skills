// Second path for the sample re-check: open the product page itself (not the category listing) in a FRESH browser session with
// the store chosen through the site's own "Shop This Store" button, and read the page's own price / availability / stock data.
// Usage: node verify.js <sample.json> <out.json>   (resumable; >= 1.5 s between page loads; stops a store on repeated errors)
const { chromium } = require('playwright'); const fs = require('fs'); const sleep = ms => new Promise(r => setTimeout(r, ms));
const S = JSON.parse(fs.readFileSync(process.argv[2])).items; const OUT = process.argv[3];
const res = fs.existsSync(OUT) ? JSON.parse(fs.readFileSync(OUT)) : [];
const done = new Set(res.map(r => r.store + ':' + r.itemId));
(async () => {
  const b = await chromium.launch();
  for (const store of ['homedepot-3102', 'homedepot-3106', 'homedepot-3105']) {
    const items = S.filter(s => s.store === store && !done.has(s.store + ':' + s.itemId)); if (!items.length) continue;
    const num = store.split('-')[1];
    const ctx = await b.newContext({ viewport: { width: 1366, height: 900 }, locale: 'en-US' }); const p = await ctx.newPage();
    let got = [];
    p.on('response', async r => { if (r.url().includes('federation-gateway/graphql')) { try { const j = await r.json(); if (j && j.data) got.push(j.data); } catch (e) {} } });
    await p.goto('https://www.homedepot.com/l/' + num, { waitUntil: 'domcontentloaded', timeout: 60000 }); await sleep(4000);
    try { await p.getByText('Shop This Store', { exact: true }).first().click({ timeout: 15000 }); } catch (e) { console.log(store, 'no Shop This Store button'); }
    await sleep(5000);
    const loc = (await ctx.cookies()).find(c => c.name === 'THD_LOCSTORE'); const locv = loc ? decodeURIComponent(loc.value) : '';
    console.log(store, 'cookie', locv.slice(0, 60));
    let errs = 0;
    for (const it of items) {
      got = []; const rec = { store, itemId: it.itemId, type: it.type, name: it.name, url: it.url, first: it.first, cookie: locv.slice(0, 60), fetched_at: new Date().toISOString() };
      try {
        const r = await p.goto(it.url, { waitUntil: 'domcontentloaded', timeout: 60000 }); rec.httpStatus = r && r.status();
        for (let i = 0; i < 14 && !got.find(g => g.product); i++) await sleep(1000);
        const prod = got.find(g => g.product)?.product;
        if (prod) {
          const pr = prod.pricing || {}; rec.second = { value: pr.value, original: pr.original, uom: pr.unitOfMeasure, mapDetail: !!pr.mapDetail, availability: prod.availabilityType?.type };
          for (const opt of prod.fulfillment?.fulfillmentOptions || []) for (const svc of opt.services || []) for (const l of svc.locations || []) if (svc.type === 'bopis' && l.locationId === num) rec.second.inStock = l.inventory?.isInStock, rec.second.qty = l.inventory?.quantity;
        }
        rec.visible = await p.evaluate(() => { const m = document.body.innerText.match(/\$\s?\d[\d,]*\.?\d{0,2}/g); return (m || []).slice(0, 4); });
        if (!rec.second) { rec.error = 'no product data on page (status ' + rec.httpStatus + ')'; errs++; } else errs = 0;
      } catch (e) { rec.error = String(e).slice(0, 160); errs++; }
      res.push(rec); fs.writeFileSync(OUT, JSON.stringify(res));
      if (res.length % 25 === 0) console.log(store, res.length, 'rows');
      if (errs >= 8) { console.log(store, 'stopping: 8 errors in a row'); break; }
      await sleep(1500 + Math.random() * 1000);
    }
    await ctx.close(); await sleep(5000);
  }
  await b.close(); console.log('DONE');
})();

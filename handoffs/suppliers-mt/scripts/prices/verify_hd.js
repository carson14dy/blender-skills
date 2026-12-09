// Step-2 accuracy check: second, independent public path = the product page (its own productClientOnlyProduct and
// mediaPriceInventory data and visible price), in a FRESH store-scoped session (site's own "Shop This Store" button),
// run a day after the category-listing capture. Usage: node verify_hd.js <sample.json> <out.json>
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
    await p.getByText('Shop This Store', { exact: true }).first().click(); await sleep(5000);
    const loc = (await ctx.cookies()).find(c => c.name === 'THD_LOCSTORE'); const locv = loc ? decodeURIComponent(loc.value) : '';
    console.log(store, 'cookie', locv);
    for (const it of items) {
      got = []; const rec = { store, itemId: it.itemId, why: it.why, basket: it.basket, name: it.name, url: it.url, first: it.first, cookie: locv, fetched_at: new Date().toISOString() };
      try {
        const r = await p.goto(it.url, { waitUntil: 'domcontentloaded', timeout: 60000 }); rec.httpStatus = r && r.status(); await sleep(7000);
        const prod = got.find(g => g.product)?.product; const mpi = got.find(g => g.mediaPriceInventory)?.mediaPriceInventory;
        if (prod) {
          const pr = prod.pricing || {}; rec.second = { value: pr.value, original: pr.original, uom: pr.unitOfMeasure, unitBlock: pr.alternate?.unit, bulk: pr.alternate?.bulk, mapDetail: !!pr.mapDetail, availability: prod.availabilityType?.type, label: prod.identifiers?.productLabel };
          const specs = (prod.specificationGroup || []).flatMap(g => g.specifications || []); const f = n => specs.find(s => new RegExp(n, 'i').test(s.specName))?.specValue;
          rec.specs = { coverage: f('coverage area'), bundlesPerSquare: f('bundles per 100'), length: f('^product length'), width: f('^product width') };
          for (const opt of prod.fulfillment?.fulfillmentOptions || []) for (const svc of opt.services || []) for (const l of svc.locations || []) if (svc.type === 'bopis' && l.locationId === num) rec.second.inStock = l.inventory?.isInStock, rec.second.qty = l.inventory?.quantity;
        }
        if (mpi) { try { rec.mpiKeys = Object.keys(mpi); const m = Array.isArray(mpi.productReviews) ? null : mpi; rec.mpi = JSON.stringify(mpi).slice(0, 600); } catch (e) {} }
        rec.visible = await p.evaluate(() => { const t = document.body.innerText; const m = t.match(/\$\s?\d[\d,]*\.?\d{0,2}/g); return (m || []).slice(0, 6); });
        rec.ldOffer = await p.evaluate(() => { for (const s of document.querySelectorAll('script[type="application/ld+json"]')) { try { const j = JSON.parse(s.textContent); const x = (Array.isArray(j) ? j : [j]).find(y => y && y.offers); if (x) return x.offers; } catch (e) {} } return null; });
        if (!rec.second) rec.error = 'no product data on page (status ' + rec.httpStatus + ')';
      } catch (e) { rec.error = String(e).slice(0, 160); }
      res.push(rec); fs.writeFileSync(OUT, JSON.stringify(res));
      console.log(rec.itemId, rec.first.price && rec.first.price.shelf, '->', rec.second && rec.second.value, rec.error || '');
      await sleep(3000 + Math.random() * 2000);
    }
    await ctx.close(); await sleep(5000);
  }
  await b.close(); console.log('DONE');
})();

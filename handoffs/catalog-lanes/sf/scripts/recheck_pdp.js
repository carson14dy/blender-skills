// Second price path for the sample re-check: the public PRODUCT page (/p/...) of each sampled item, with the same store
// chosen through the site's own "Shop This Store" button. Reads the price the page itself loads (productClientOnlyProduct).
// robots.txt allows /p/ (it disallows only /p/qv/). >= 4 s between pages; aborts everything on any block signal, no retries.
// Usage: node recheck_pdp.js <sample.json> <out.json>
const { chromium } = require('playwright');
const fs = require('fs');
const sleep = ms => new Promise(r => setTimeout(r, ms));
const BLOCK = /access denied|pardon our interruption|unusual activity|captcha|are you a robot|verify you are human|request blocked/i;
const sample = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const OUT = process.argv[3];
(async () => {
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: 1366, height: 900 }, locale: 'en-US' });
  const p = await ctx.newPage();
  let prod = null;
  p.on('response', async r => {
    if (r.url().includes('federation-gateway/graphql') && /opname=productClientOnlyProduct/.test(r.url())) {
      try { const j = await r.json(); if (j?.data?.product) prod = j.data.product; } catch (e) {}
    }
  });
  const stop = async (why, results) => { console.log('STOP:', why); fs.writeFileSync(OUT, JSON.stringify({ stopped: why, results }, null, 1)); await b.close(); process.exit(2); };
  const results = [];
  const r0 = await p.goto('https://www.homedepot.com/l/4301', { waitUntil: 'domcontentloaded', timeout: 60000 });
  await sleep(4000);
  if (!r0 || r0.status() >= 400) await stop('store page ' + (r0 && r0.status()), results);
  await p.getByText('Shop This Store', { exact: true }).first().click();
  await sleep(5000);
  const loc = (await ctx.cookies()).find(c => c.name === 'THD_LOCALIZER');
  if (!/4301/.test(loc ? decodeURIComponent(loc.value) : '')) await stop('store cookie does not name 4301', results);
  let n = 0;
  for (const s of sample) {
    prod = null;
    const resp = await p.goto(s.url, { waitUntil: 'domcontentloaded', timeout: 60000 });
    const st = resp && resp.status();
    if (!st || st >= 400) { if (st === 404 || st === 410) { results.push({ id: s.id, status: st, gone: true }); await sleep(4000); continue; } await stop(`${s.id}: HTTP ${st}`, results); }
    for (let i = 0; i < 15 && !prod; i++) await sleep(1000);
    if (!prod) {
      const body = (await p.innerText('body').catch(() => '')).slice(0, 3000);
      if (BLOCK.test(body)) await stop(`${s.id}: challenge text`, results);
      results.push({ id: s.id, status: st, noData: true });
    } else {
      const pr = prod.pricing || {};
      results.push({ id: s.id, status: st, price: pr.value ?? null, per: pr.unitOfMeasure || '', original: pr.original ?? null,
        avail: prod.availabilityType?.type || '', discontinued: !!prod.availabilityType?.discontinued, pdpItemId: prod.itemId });
    }
    if (++n % 10 === 0) { console.log('done', n, '/', sample.length); fs.writeFileSync(OUT, JSON.stringify({ partial: true, results }, null, 1)); }
    await sleep(4000 + Math.random() * 2500);
  }
  fs.writeFileSync(OUT, JSON.stringify({ stopped: null, results }, null, 1));
  console.log('DONE', results.length);
  await b.close();
})().catch(e => { console.log('ERROR', String(e).slice(0, 300)); process.exit(1); });

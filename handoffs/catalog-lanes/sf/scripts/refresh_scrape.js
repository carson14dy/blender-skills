// Refresh Home Depot #4301 listing data the same public way the Nov 15-16 capture did:
// open the store's own page, press its "Shop This Store" button, then browse the public /b/ category
// listing pages as a shopper would and keep the product JSON the page itself loads.
// robots.txt (checked 2026-12-10) allows /l/4301 and /b/... ; it disallows /s/, Search?, /p/qv/ etc., none used here.
// Differences from the original scrape.js: aborts the WHOLE run (no retry, no workaround) on any sign of a
// bot wall / challenge / block, and refuses to continue unless the store cookie says 4301.
// Usage: node refresh_scrape.js <out_dir> <categories.json>
const { chromium } = require('playwright');
const fs = require('fs');
const OUT = process.argv[2];
const CATS = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const sleep = ms => new Promise(r => setTimeout(r, ms));
const BLOCK = /access denied|pardon our interruption|unusual activity|captcha|are you a robot|verify you are human|request blocked|temporarily blocked/i;

(async () => {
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
  const abort = async (why) => { console.log('BLOCKED/STOP:', why); fs.writeFileSync(`${OUT}/_ABORTED.txt`, why); await b.close(); process.exit(2); };
  const resp0 = await p.goto('https://www.homedepot.com/l/4301', { waitUntil: 'domcontentloaded', timeout: 60000 });
  await sleep(4000);
  if (!resp0 || resp0.status() >= 400 || BLOCK.test((await p.innerText('body')).slice(0, 3000))) await abort('store page refused: ' + (resp0 && resp0.status()));
  await p.getByText('Shop This Store', { exact: true }).first().click();
  await sleep(5000);
  const loc = (await ctx.cookies()).find(c => c.name === 'THD_LOCALIZER');
  const locTxt = loc ? decodeURIComponent(loc.value) : '';
  console.log('store cookie:', locTxt.slice(0, 90) || 'MISSING');
  if (!/4301/.test(locTxt)) await abort('store cookie does not name 4301');
  const log = [];
  for (const [name, path] of CATS) {
    let start = 0, total = null, pages = 0; const items = [];
    while (true) {
      got = [];
      const url = 'https://www.homedepot.com' + path + (start ? `?Nao=${start}` : '');
      const resp = await p.goto(url, { waitUntil: 'domcontentloaded', timeout: 60000 });
      const st = resp && resp.status();
      if (!st || st >= 400) await abort(`${name} start ${start}: HTTP ${st}`);
      let latest = null;
      for (let i = 0; i < 20 && !(latest = pick(start)); i++) await sleep(1000);
      if (!latest) { await p.mouse.wheel(0, 3000); for (let i = 0; i < 10 && !(latest = pick(start)); i++) await sleep(1000); }
      if (!latest) {
        const body = (await p.innerText('body').catch(() => '')).slice(0, 3000);
        if (BLOCK.test(body)) await abort(`${name} start ${start}: challenge text on page`);
        log.push({ name, start, status: st, error: 'no product data' }); console.log(name, start, 'no data'); break;
      }
      const sm = latest.data.searchModel;
      total = sm.searchReport.totalProducts;
      const prods = sm.products || [];
      items.push(...prods); pages++;
      console.log(`${name}: start ${start} got ${prods.length} / total ${total}`);
      start += 24;
      if (!prods.length || start >= total || pages >= 60) break;
      await sleep(3500 + Math.random() * 2000);
    }
    fs.writeFileSync(`${OUT}/${name.replace(/[^A-Za-z]+/g, '_')}.json`, JSON.stringify({ name, path, total, items }));
    log.push({ name, path, total, captured: items.length, pages });
    await sleep(5000);
  }
  fs.writeFileSync(`${OUT}/_log.json`, JSON.stringify(log, null, 1));
  console.log('DONE');
  await b.close();
})().catch(e => { console.log('ERROR', String(e).slice(0, 300)); process.exit(1); });

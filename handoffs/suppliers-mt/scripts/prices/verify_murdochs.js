// Step-2 check for Murdoch's: fresh session, second path = data-cnstrc-item-price attributes and JSON-LD offer price on the product page.
const { chromium } = require('playwright'); const fs = require('fs'); const sleep = ms => new Promise(r => setTimeout(r, ms));
const urls = JSON.parse(fs.readFileSync(process.argv[2])); const out = [];
(async () => { const b = await chromium.launch(); const ctx = await b.newContext({ viewport: { width: 1366, height: 900 }, locale: 'en-US' }); const p = await ctx.newPage();
 for (const u of urls) { const rec = { url: u, fetched_at: new Date().toISOString() };
  try { const r = await p.goto(u, { waitUntil: 'domcontentloaded', timeout: 45000 }); await sleep(5000); rec.httpStatus = r.status();
   rec.h1 = await p.evaluate(() => (document.querySelector('h1') || {}).innerText);
   rec.attr = await p.evaluate(() => [...document.querySelectorAll('[data-cnstrc-item-price]')].slice(0, 6).map(e => e.getAttribute('data-cnstrc-item-price') + ':' + (e.className.includes('strike') ? 'strike' : 'now')));
   rec.ldPrices = await p.evaluate(() => [...document.querySelectorAll('script[type="application/ld+json"]')].flatMap(s => (s.textContent.match(/"price":\s*"?([\d.]+)/g) || [])).slice(0, 6));
  } catch (e) { rec.error = String(e).slice(0, 150); }
  out.push(rec); console.log(rec.h1, rec.attr, rec.ldPrices); await sleep(5000); }
 fs.writeFileSync(process.argv[3], JSON.stringify(out, null, 1)); await b.close(); })();

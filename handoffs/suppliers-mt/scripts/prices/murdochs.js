// Murdoch's: read the public product pages for the roofing-basket items found in its public catalog sitemap.
// One page every ~5 s. Price is the online price shown to any shopper; store pick-up/stock not applied.
const { chromium } = require('playwright'); const fs = require('fs'); const sleep = ms => new Promise(r => setTimeout(r, ms));
const BASE = 'https://www.murdochs.com/products/tools-hardware/';
const URLS = JSON.parse(fs.readFileSync(process.argv[2])); const OUT = process.argv[3];
(async () => { const b = await chromium.launch(); const ctx = await b.newContext({ viewport: { width: 1366, height: 900 }, locale: 'en-US' }); const p = await ctx.newPage(); const out = [];
 for (const u of URLS) { const rec = { url: u, at: new Date().toISOString() };
  try { const r = await p.goto(u, { waitUntil: 'domcontentloaded', timeout: 45000 }); await sleep(4000); rec.status = r.status();
   rec.h1 = await p.evaluate(() => (document.querySelector('h1') || {}).innerText || ''); const t = await p.evaluate(() => document.body.innerText);
   const i = t.indexOf('Write a review'); const head = t.slice(Math.max(0, t.indexOf(rec.h1) - 200), t.indexOf(rec.h1) + 700); rec.head = head.replace(/\n+/g, ' / ');
   rec.prices = (head.match(/\$\d[\d,]*\.\d\d/g) || []); rec.sku = (t.match(/SKU #\s*([\w-]+)/) || [])[1]; rec.mpn = (t.match(/MPN #\s*([\w-]+)/) || [])[1];
   rec.inStoreOnly = /In-Store Only/i.test(head); rec.desc = (t.match(/Description\s*\/?\s*\n([\s\S]{0,500})/) || [])[1]; rec.specs = (t.match(/Specs\s*\n([\s\S]{0,400})/) || [])[1];
   rec.ld = await p.evaluate(() => { for (const sc of document.querySelectorAll('script[type="application/ld+json"]')) { try { const j = JSON.parse(sc.textContent); const pr = (Array.isArray(j) ? j : [j]).find(x => x && x['@type'] === 'Product' && x.offers); if (pr) return { name: pr.name, brand: typeof pr.brand === 'string' ? pr.brand : (pr.brand || {}).name, sku: pr.sku, mpn: pr.mpn, offers: pr.offers, image: pr.image }; } catch (e) {} } return null; });
   rec.strike = await p.evaluate(() => [...document.querySelectorAll('.strikethrough-price')].map(e => e.getAttribute('data-cnstrc-item-price') || e.textContent.trim()));
   rec.size = (t.match(/Size:\s*([^\n]+)/) || [])[1];
  } catch (e) { rec.error = String(e).slice(0, 150); }
  out.push(rec); console.log(rec.status, rec.h1, rec.prices); await sleep(5000); }
 fs.writeFileSync(OUT, JSON.stringify(out, null, 1)); await b.close(); })();

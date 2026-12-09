// Probe URLs like a shopper: status, title, bot-wall/gate signals, price hits, first text, optional link grep.
// Usage: node probe.js <out.json> <url> [url...]   (4 s between loads; default Chromium, no stealth)
const { chromium } = require('playwright'); const fs = require('fs'); const sleep = ms => new Promise(r => setTimeout(r, ms));
const out = process.argv[2]; const urls = process.argv.slice(3);
(async () => { const b = await chromium.launch(); const ctx = await b.newContext({ viewport: { width: 1366, height: 900 }, locale: 'en-US' }); const p = await ctx.newPage();
 const res = fs.existsSync(out) ? JSON.parse(fs.readFileSync(out)) : {};
 for (const u of urls) { const rec = { url: u, at: new Date().toISOString() };
  try { const r = await p.goto(u, { waitUntil: 'domcontentloaded', timeout: 45000 }); await sleep(4500); rec.status = r && r.status(); rec.finalUrl = p.url(); rec.title = await p.title();
   const t = await p.evaluate(() => document.body ? document.body.innerText : ''); rec.text = t.slice(0, 2500); rec.textLen = t.length;
   rec.prices = (t.match(/\$\s?\d[\d,]*(\.\d\d)?/g) || []).slice(0, 12); rec.priceCount = (t.match(/\$\s?\d[\d,]*(\.\d\d)?/g) || []).length;
   rec.links = await p.evaluate(() => [...new Set([...document.querySelectorAll('a[href]')].map(a => (a.innerText.trim().slice(0, 40)) + ' => ' + a.href))].filter(x => /roof|shingle|nail|sealant|metal|flashing|underlay|vent|drip|product|shop|catalog|price/i.test(x)).slice(0, 40));
  } catch (e) { rec.error = String(e).slice(0, 200); }
  res[u] = rec; fs.writeFileSync(out, JSON.stringify(res, null, 1));
  console.log('\n=== ' + u + '\n' + (rec.status || rec.error) + ' | ' + rec.title + ' | prices ' + rec.priceCount + ' ' + JSON.stringify(rec.prices));
  console.log((rec.text || '').slice(0, 700).replace(/\n+/g, ' / ')); console.log((rec.links || []).slice(0, 25).join('\n'));
  await sleep(4000); }
 await b.close(); })();

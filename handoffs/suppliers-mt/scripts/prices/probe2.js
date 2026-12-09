// Concise probe: status, title, price count, gate/bot phrases, links matching a regex. node probe2.js out.json "linkRegex" url...
const { chromium } = require('playwright'); const fs = require('fs'); const sleep = ms => new Promise(r => setTimeout(r, ms));
const out = process.argv[2], re = new RegExp(process.argv[3], 'i'), urls = process.argv.slice(4);
const GATE = /log ?in (to|for)[^.\n]{0,40}pric|sign ?in (to|for)[^.\n]{0,40}pric|request (a )?quote|call (us )?for pric|contact (us )?for pric|pric(e|es|ing)[^.\n]{0,30}(account|login|log in|sign in|quote)|create an account|account holders|contractor/ig;
(async () => { const b = await chromium.launch(); const ctx = await b.newContext({ viewport: { width: 1366, height: 900 }, locale: 'en-US' }); const p = await ctx.newPage();
 const res = fs.existsSync(out) ? JSON.parse(fs.readFileSync(out)) : {};
 for (const u of urls) { const rec = { url: u, at: new Date().toISOString() };
  try { const r = await p.goto(u, { waitUntil: 'domcontentloaded', timeout: 45000 }); await sleep(4500); rec.status = r && r.status(); rec.finalUrl = p.url(); rec.title = await p.title();
   const t = await p.evaluate(() => document.body ? document.body.innerText : ''); rec.textLen = t.length; rec.text = t.slice(0, 3000);
   rec.prices = (t.match(/\$\s?\d[\d,]*(\.\d\d)?/g) || []).slice(0, 10); rec.priceCount = (t.match(/\$\s?\d[\d,]*(\.\d\d)?/g) || []).length; rec.gates = [...new Set((t.match(GATE) || []).map(x => x.slice(0, 80)))].slice(0, 6);
   rec.links = (await p.evaluate(() => [...new Set([...document.querySelectorAll('a[href]')].map(a => a.innerText.trim().replace(/\s+/g, ' ').slice(0, 45) + ' => ' + a.href))])).filter(x => re.test(x)).slice(0, 25);
  } catch (e) { rec.error = String(e).slice(0, 200); }
  res[u] = rec; fs.writeFileSync(out, JSON.stringify(res, null, 1));
  console.log('\n=== ' + u + '\n' + (rec.status || rec.error) + ' | ' + rec.title + ' | $:' + rec.priceCount + ' ' + JSON.stringify(rec.prices.slice(0, 5)) + ' | gates ' + JSON.stringify(rec.gates));
  console.log((rec.links || []).slice(0, 14).join('\n')); await sleep(4000); }
 await b.close(); })();

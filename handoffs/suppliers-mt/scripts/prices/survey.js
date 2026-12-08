// Pass 1 of the price survey: one polite shopper-style visit per supplier website (default Chromium,
// no stealth, no user-agent change) plus robots.txt. Records status, title, price/gate/bot-wall signals.
// Usage: node survey.js <suppliers.json> <out.json> [slug,slug,...]
const { chromium } = require('playwright'); const fs = require('fs');
const sup = JSON.parse(fs.readFileSync(process.argv[2])).suppliers;
const only = process.argv[4] ? process.argv[4].split(',') : null;
const sleep = ms => new Promise(r => setTimeout(r, ms));
const BOT = /just a moment|attention required|access denied|pardon our interruption|request blocked|captcha|are you a human|unusual traffic|akamai|incapsula|perimeterx|verify you are/i;
const GATE = /log ?in to (see|view)|sign ?in to (see|view)|request (a )?quote|call for pric|contact (us )?for pric|login for pric|create an account|contractor portal|my account/i;
(async () => {
  const b = await chromium.launch(); const ctx = await b.newContext({ viewport: { width: 1366, height: 900 }, locale: 'en-US' });
  const p = await ctx.newPage(); const out = fs.existsSync(process.argv[3]) ? JSON.parse(fs.readFileSync(process.argv[3])) : {};
  const robotsSeen = {};
  for (const s of sup) {
    if (only && !only.includes(s.slug)) continue;
    if (out[s.slug]) continue;
    const u = new URL(s.website); const rec = { slug: s.slug, url: s.website, at: new Date().toISOString() };
    if (!(u.origin in robotsSeen)) {
      try { const r = await ctx.request.get(u.origin + '/robots.txt', { timeout: 20000 }); const t = await r.text(); robotsSeen[u.origin] = { status: r.status(), disallowAll: /User-agent:\s*\*[\s\S]{0,200}?Disallow:\s*\/\s*$/mi.test(t), head: t.slice(0, 600) }; }
      catch (e) { robotsSeen[u.origin] = { error: String(e).slice(0, 120) }; }
      await sleep(2000);
    }
    rec.robots = robotsSeen[u.origin];
    try {
      const r = await p.goto(s.website, { waitUntil: 'domcontentloaded', timeout: 45000 }); await sleep(4000);
      rec.status = r && r.status(); rec.finalUrl = p.url(); rec.title = await p.title();
      const t = (await p.evaluate(() => document.body ? document.body.innerText : '')).slice(0, 60000);
      rec.textLen = t.length; rec.priceHits = (t.match(/\$\s?\d[\d,]*\.\d\d/g) || []).length; rec.priceSample = (t.match(/\$\s?\d[\d,]*\.\d\d/g) || []).slice(0, 5);
      rec.botWall = BOT.test(rec.title + ' ' + t.slice(0, 1500)); rec.gateText = (t.match(GATE) || [])[0] || null;
      rec.links = await p.evaluate(() => [...document.querySelectorAll('a[href]')].map(a => [a.innerText.trim().slice(0, 40), a.href]).filter(x => /roof|shingle|shop|product|catalog|store|price|metal|building/i.test(x[0] + x[1])).slice(0, 40));
    } catch (e) { rec.error = String(e).slice(0, 200); }
    out[s.slug] = rec; fs.writeFileSync(process.argv[3], JSON.stringify(out, null, 1));
    console.log(s.slug, rec.status, rec.error ? 'ERR ' + rec.error.slice(0, 60) : '', 'prices', rec.priceHits, 'bot', rec.botWall, 'gate', rec.gateText);
    await sleep(4000);
  }
  await b.close();
})();

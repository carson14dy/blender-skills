// Chromium helper: (1) rasterise heavy SVG logos to PNG (96 px high, 2x), (2) draw the logo sheet.
// Usage: NODE_PATH=$(npm root -g) node render_logos.js raster WEB_DIR
//        NODE_PATH=$(npm root -g) node render_logos.js sheet WEB_DIR suppliers.json OUT.png
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
(async () => {
  const [mode, dir, a, b] = process.argv.slice(2);
  const browser = await chromium.launch();
  if (mode === 'raster') {
    const list = path.join(dir, 'needs_raster.txt');
    if (!fs.existsSync(list)) { console.log('nothing to do'); await browser.close(); return; }
    for (const fn of fs.readFileSync(list, 'utf8').split('\n').filter(Boolean)) {
      const svg = fs.readFileSync(path.join(dir, '..', 'logos', fn), 'utf8');
      const page = await browser.newPage({ deviceScaleFactor: 2 });
      await page.setContent(`<body style="margin:0;background:transparent"><img id=i style="height:96px;display:block" src="data:image/svg+xml;base64,${Buffer.from(svg).toString('base64')}">`);
      await page.waitForFunction(() => document.getElementById('i').complete);
      const el = await page.$('#i');
      await el.screenshot({ path: path.join(dir, fn.replace(/\.svg$/, '.png')), omitBackground: true });
      await page.close();
      console.log('rasterised', fn);
    }
    fs.unlinkSync(list);
  } else if (mode === 'sheet') {
    const data = JSON.parse(fs.readFileSync(a, 'utf8'));
    const rows = data.suppliers.filter(s => s.logo);
    const cards = data.suppliers.map(s => {
      const dark = s.logoBackground === 'dark';
      const img = s.logo ? `<img src="data:${s.logo.endsWith('.svg') ? 'image/svg+xml' : s.logo.endsWith('.jpg') ? 'image/jpeg' : 'image/png'};base64,${fs.readFileSync(path.join(dir, path.basename(s.logo))).toString('base64')}">`
        : `<div class=tile>${s.name[0]}</div>`;
      return `<div class=c><div class="l ${dark ? 'dark' : ''}">${img}</div><div class=n>${s.name}</div><div class=m>${s.city} · ${s.type} · ${s.class || s.tier}</div></div>`;
    }).join('');
    const html = `<html><body style="margin:0;font:12px system-ui;background:#f4f4f2"><div style="padding:14px 18px;font:600 16px system-ui">Supplier logos: ${data.suppliers.length} suppliers, ${rows.length} with a logo</div><div style="display:grid;grid-template-columns:repeat(6,1fr);gap:10px;padding:0 18px 18px">${cards}</div>
<style>.c{background:#fff;border:1px solid #ddd;border-radius:8px;padding:8px}.l{height:70px;display:flex;align-items:center;justify-content:center;border-radius:6px;background:#fff}.l.dark{background:#2b2b2b}.l img{max-width:150px;max-height:62px}.tile{width:52px;height:52px;border-radius:10px;background:#c9c4b8;color:#fff;font:700 26px/52px system-ui;text-align:center}.n{font-weight:600;margin-top:6px}.m{color:#666;font-size:10.5px}</style></body></html>`;
    const page = await browser.newPage({ viewport: { width: 1500, height: 900 }, deviceScaleFactor: 1 });
    await page.setContent(html);
    await page.screenshot({ path: b, fullPage: true });
  }
  await browser.close();
})();

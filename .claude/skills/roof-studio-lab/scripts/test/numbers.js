// Number guard: the studio's roof numbers must not change when files are shrunk or branches are merged.
//   LAB_URL=http://127.0.0.1:8765 node numbers.js        (serve.py must be running on the site to check)
// Sioux Falls test house 23.9 sq; Missoula office: the desk estimate is read from the site's own roof.json (27.37 sq, final roof ac5b9d9),
// 29.15 sq for the field example (4/12 on every face, both tapes 3 % longer than the model). Also prints line lengths and the pitch chip.
// Exit code 1 when a number is off.
const { open } = require('./lib');
const BASE = process.env.LAB_URL || 'http://127.0.0.1:8765';
const near = (a, b, e = 0.05) => Math.abs(a - b) <= e;
const read = (page) => page.evaluate(() => {
  const m = window.roofStudio.state.measure;
  const r = (x) => (Number.isFinite(x) ? Math.round(x * 1000) / 1000 : null);
  return { squares: r(m.squares), areaM2: r(m.areaM2), eaveM: r(m.eaveM), rakeM: r(m.rakeM), ridgeM: r(m.ridgeM), hipM: r(m.hipM), valleyM: r(m.valleyM), pitchChip: document.getElementById('chipPitch')?.innerText };
});
(async () => {
  const out = { fails: [] };
  const chk = (name, got, want) => { if (!near(got, want)) out.fails.push(`${name}: ${got} vs ${want}`); };
  let o = await open({ url: `${BASE}/?measured=1601-s-discovery-ave` });
  out.siouxFalls = await read(o.page); chk('Sioux Falls squares', out.siouxFalls.squares, 23.9);
  await o.browser.close();
  o = await open({ url: `${BASE}/?measured=missoula-office&tab=list` });
  const { page } = o; page.setDefaultTimeout(120000);
  await page.waitForSelector('#quotePane .sf-card');
  const deskRef = await page.evaluate(async () => (await (await fetch('houses/missoula-office/roof.json')).json()).summary.squares);
  out.desk = await read(page); chk('Missoula desk squares (roof.json)', out.desk.squares, deskRef);
  const spec = await page.evaluate(() => { const m = window.roofStudio.measure.state(); return { tapes: m.doc.fieldConfirm.tapes.map((t) => t.modelLengthFt), faces: m.doc.fieldConfirm.faces.map((f) => f.planeId) }; });
  for (const id of spec.faces) await page.fill(`#mfG${id}`, '4');
  for (let i = 0; i < 2; i++) { const ft = spec.tapes[i] * 1.03; await page.fill(`#mfT${i}ft`, String(Math.floor(ft))); await page.fill(`#mfT${i}in`, String(Math.round((ft - Math.floor(ft)) * 12 * 4) / 4)); }
  await page.click('#mfApply'); await page.waitForFunction(() => !window.roofStudio.measure.locked(), null, { timeout: 60000 }); await page.waitForTimeout(1200);
  out.fieldExample = await read(page); chk('Missoula field example squares', out.fieldExample.squares, 29.15);
  await o.browser.close();
  console.log(JSON.stringify(out, null, 1));
  process.exit(out.fails.length ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });

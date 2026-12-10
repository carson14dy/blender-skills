// Render a measured house's project thumbnail (houses/<id>/drone.jpg, 800x600) from the studio itself, so it shows what "Open project" shows:
// the same model, the same saved view (houses/index.json `view`), on a light neutral ground like the 1601 S Discovery Ave thumbnail.
//
//   node render_drone.js SITE_URL HOUSE_ID OUT.png [bearing] [fit]
//
// SITE_URL is a Lab (or RLS port) served by test/serve.py. bearing overrides the saved view's bearing (to try angles); fit the framing (default 1.25 in
// the studio; smaller fills the frame more). The PNG is converted to the 800x600 JPEG by house_project.py (--drone).
const fs = require('fs');
const path = require('path');
const { open } = require('./test/lib');
(async () => {
  const [url, id, out, bearing, fit] = process.argv.slice(2);
  if (!url || !id || !out) { console.error('usage: node render_drone.js SITE_URL HOUSE_ID OUT.png [bearing] [fit]'); process.exit(2); }
  const { browser, page } = await open({ url: `${url}/?measured=${id}&capture=1`, width: 1280, height: 800 });
  page.setDefaultTimeout(180000);
  await page.waitForFunction((id) => document.querySelector(`#measuredList .measured-card.active[data-id="${id}"]`) && !document.getElementById('loading').hidden === false, id, { timeout: 180000 }).catch(() => {});
  await page.waitForTimeout(4000);
  if (bearing) await page.evaluate(([id, b]) => { const h = window.roofStudio.lab.measuredHouses().find((x) => x.id === id); h.view = { ...h.view, bearing: Number(b) }; }, [id, bearing]);
  const png = await page.evaluate(async ([id, fit, bearing]) => {
    const R = window.roofStudio, { scene, THREE } = R.three;
    if (bearing) await R.lab.openMeasuredHouse(id);        // flies to the (overridden) saved view
    await new Promise((r) => setTimeout(r, 1500));
    // a clear summer afternoon (high sun, short shadow), set through the Project tab's date and time controls
    const d = document.getElementById('pDate'); d.value = '2026-06-21'; d.dispatchEvent(new Event('change'));
    const hr = document.getElementById('pHour'); hr.value = String(15 * 60); hr.dispatchEvent(new Event('input')); hr.dispatchEvent(new Event('change'));
    await new Promise((r) => setTimeout(r, 800));
    // light neutral ground and sky, no haze: the model on a plain backdrop
    const light = new THREE.Color('#e9ebec');
    scene.background = light; scene.fog = null;
    scene.traverse((o) => { if (o.isMesh && o.name === 'ground') { o.material = o.material.clone(); o.material.color.set('#e4e6e7'); o.material.map = null; o.material.needsUpdate = true; } });
    R.frameHouse(800 / 600, fit ? Number(fit) : undefined);
    R.settle();
    await new Promise((r) => setTimeout(r, 1500));
    const u = await R.snapshot(800, 600);
    const b = await (await fetch(u)).blob();
    return Array.from(new Uint8Array(await b.arrayBuffer()));
  }, [id, fit, bearing]);
  fs.mkdirSync(path.dirname(out), { recursive: true });
  fs.writeFileSync(out, Buffer.from(png));
  console.log('wrote', out, png.length, 'bytes');
  await browser.close();
})();

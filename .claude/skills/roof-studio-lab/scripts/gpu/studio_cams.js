// The studio's own default camera for each house variant, read from the live three.js page (headless Chromium under the
// artifact CSP): position, target, fov, aspect in the studio's scene frame, plus where the model sits in it.
//   NODE_PATH=$(npm root -g) node studio_cams.js SITE_DIR OUT.json [--shots DIR]
// The Blender-frame conversion (x east, y north, z up, model-local) is done in build_bundles.py from these numbers.
const { spawn } = require('child_process');
const path = require('path');
const fs = require('fs');
const lib = require(path.join(__dirname, '..', 'test', 'lib.js'));

const site = path.resolve(process.argv[2]), out = path.resolve(process.argv[3]);
const shots = process.argv.includes('--shots') ? path.resolve(process.argv[process.argv.indexOf('--shots') + 1]) : null;
const PORT = 8790 + Math.floor(Math.random() * 100);
const srv = spawn('python3', [path.join(__dirname, '..', 'test', 'serve.py'), site, String(PORT)], { stdio: 'ignore' });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

(async () => {
  await sleep(1200);
  const result = {};
  const variants = [
    { key: 'sf', id: '1601-s-discovery-ave' },
    { key: 'mo-desk', id: 'missoula-office' },
    { key: 'mo-field', id: 'missoula-office', field: true },
  ];
  for (const v of variants) {
    const { browser, page, logs } = await lib.open({ url: `http://127.0.0.1:${PORT}/`, width: 1280, height: 800 });
    try {
      await page.evaluate((id) => window.roofStudio.lab.openMeasuredHouse(id), v.id);
      await page.waitForTimeout(1500);
      if (v.field) {
        const r = await page.evaluate(async () => {
          const st = window.roofStudio.measure.state();
          const gauges = Object.fromEntries(st.doc.planes.map((p) => [p.id, 4]));
          const tapes = st.doc.fieldConfirm.tapes.map((t) => ({ edgeId: t.edgeId, lengthFt: +(t.modelLengthFt * 1.03).toFixed(3) }));
          const a = await window.roofStudio.measure.apply({ gauges, tapes });
          return { ok: a.ok, area: a.result.totals.areaM2 };
        });
        result[v.key + '_apply'] = r;
        await page.waitForTimeout(1500);
      }
      await page.evaluate(() => window.roofStudio.settle());
      await page.waitForTimeout(1200);
      await page.evaluate(() => window.roofStudio.settle());
      const info = await page.evaluate(() => {
        const t = window.roofStudio.three, cam = t.camera, ctl = t.controls;
        const root = window.roofStudio.lab.houseRoot();
        const lr = window.roofStudio.lab.layersRoot();
        const bb = new t.THREE.Box3().expandByObject(lr || root);
        const rb = new t.THREE.Box3().expandByObject(root);
        return {
          position: cam.position.toArray(), target: ctl.target.toArray(), fovV: cam.fov, aspect: cam.aspect, near: cam.near, far: cam.far,
          up: cam.up.toArray(), canvas: [t.renderer.domElement.width, t.renderer.domElement.height],
          rootPosition: root.position.toArray(), rootScale: root.scale.toArray(), rootQuat: root.quaternion.toArray(),
          layersRootPosition: lr ? lr.position.toArray() : null, layersBox: [bb.min.toArray(), bb.max.toArray()], rootBox: [rb.min.toArray(), rb.max.toArray()],
          sceneFile: window.roofStudio.lab.houseFile(),
        };
      });
      result[v.key] = info;
      if (shots) { fs.mkdirSync(shots, { recursive: true }); await page.screenshot({ path: path.join(shots, `studio_${v.key}.png`) }); }
      const errs = lib.errors(logs);
      if (errs.length) result[v.key].errors = errs.slice(0, 5);
    } finally { await browser.close(); }
  }
  fs.writeFileSync(out, JSON.stringify(result, null, 1));
  console.log(JSON.stringify(Object.fromEntries(Object.entries(result).filter(([k]) => !k.endsWith('_apply')).map(([k, v]) => [k, { pos: v.position.map((x) => +x.toFixed(2)), tgt: v.target.map((x) => +x.toFixed(2)), fov: v.fovV, aspect: +v.aspect.toFixed(3), root: v.rootPosition.map((x) => +x.toFixed(2)) }]))));
  srv.kill();
})().catch((e) => { console.error(e); srv.kill(); process.exit(1); });

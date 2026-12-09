// The studio's own render of each house variant at its default camera, with flat class colours, for the parity check
// against the Cycles ID render. No site file is edited: the page is driven from outside (headless Chromium, artifact CSP).
//   NODE_PATH=$(npm root -g) node studio_flat.js SITE_DIR OUT_DIR
// writes OUT_DIR/studio_flat_<key>.png (roof 255,0,0; walls 0,255,0; everything else 0,0,255; background black, no tone
// mapping, the studio's own material side so a face that the studio culls is NOT drawn) and studio_flat_<key>.json (camera,
// canvas, per-mesh triangle counts, roof triangles whose winding disagrees with their normal or that face down).
const { spawn } = require('child_process');
const path = require('path');
const fs = require('fs');
const lib = require(path.join(__dirname, '..', 'test', 'lib.js'));
const site = path.resolve(process.argv[2]), out = path.resolve(process.argv[3]);
fs.mkdirSync(out, { recursive: true });
const PORT = 8890 + Math.floor(Math.random() * 100);
const srv = spawn('python3', [path.join(__dirname, '..', 'test', 'serve.py'), site, String(PORT)], { stdio: 'ignore' });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

(async () => {
  await sleep(1200);
  for (const v of [{ key: 'sf', id: '1601-s-discovery-ave' }, { key: 'mo-desk', id: 'missoula-office' }, { key: 'mo-field', id: 'missoula-office', field: true }]) {
    const { browser, page } = await lib.open({ url: `http://127.0.0.1:${PORT}/`, width: 1280, height: 800 });
    try {
      await page.evaluate((id) => window.roofStudio.lab.openMeasuredHouse(id), v.id);
      await page.waitForTimeout(1500);
      if (v.field) {
        await page.evaluate(async () => {
          const st = window.roofStudio.measure.state();
          const gauges = Object.fromEntries(st.doc.planes.map((p) => [p.id, 4]));
          const tapes = st.doc.fieldConfirm.tapes.map((t) => ({ edgeId: t.edgeId, lengthFt: +(t.modelLengthFt * 1.03).toFixed(3) }));
          await window.roofStudio.measure.apply({ gauges, tapes });
        });
        await page.waitForTimeout(1500);
      }
      await page.evaluate(() => window.roofStudio.settle());
      await page.waitForTimeout(1200);
      await page.evaluate(() => window.roofStudio.settle());
      const r = await page.evaluate(() => {
        const { THREE, scene, camera, renderer } = window.roofStudio.three;
        const keep = [window.roofStudio.lab.houseRoot(), window.roofStudio.lab.layersRoot()];
        scene.children.forEach((c) => { c.visible = c.isLight || keep.includes(c); });
        scene.background = new THREE.Color(0, 0, 0);
        scene.environment = null;
        scene.fog = null;
        renderer.toneMapping = THREE.NoToneMapping;
        renderer.shadowMap.enabled = false;
        const col = { roof: [1, 0, 0], wall: [0, 1, 0], other: [0, 0, 1] };
        const stats = { meshes: [], flippedRoofTriangles: 0, downFacingRoofTriangles: 0, roofTriangles: 0 };
        const V = new THREE.Vector3(), A = new THREE.Vector3(), B = new THREE.Vector3(), N = new THREE.Vector3(), AN = new THREE.Vector3();
        keep.forEach((root) => root.traverse((o) => {
          if (!o.isMesh) return;
          const nm = (o.name || '') + '/' + (o.parent && o.parent.name || '');
          const cls = /Walls/.test(nm) ? 'wall' : (/^Roof\b|RT_layer|roofLayers/.test(nm) || o.name === 'Roof') ? 'roof' : 'other';
          const side = Array.isArray(o.material) ? o.material[0].side : o.material.side;
          o.material = new THREE.MeshBasicMaterial({ color: new THREE.Color().setRGB(col[cls][0], col[cls][1], col[cls][2], THREE.SRGBColorSpace), side });
          const g = o.geometry, pos = g.attributes.position, nor = g.attributes.normal, idx = g.index;
          const tri = idx ? idx.count / 3 : pos.count / 3;
          const rec = { name: o.name, parent: o.parent && o.parent.name, cls, triangles: tri, side, down: 0, flipped: 0 };
          stats.meshes.push(rec);
          if (cls === 'roof' && tri > 0) {
            o.updateWorldMatrix(true, false);
            for (let t = 0; t < tri; t++) {
              const i0 = idx ? idx.getX(3 * t) : 3 * t, i1 = idx ? idx.getX(3 * t + 1) : 3 * t + 1, i2 = idx ? idx.getX(3 * t + 2) : 3 * t + 2;
              A.fromBufferAttribute(pos, i0); B.fromBufferAttribute(pos, i1); V.fromBufferAttribute(pos, i2);
              N.subVectors(B, A).cross(V.sub(A)).normalize();
              if (nor) { AN.fromBufferAttribute(nor, i0); if (N.dot(AN) < 0) { stats.flippedRoofTriangles++; rec.flipped++; } }
              if (N.y < 0) { stats.downFacingRoofTriangles++; rec.down++; }
              stats.roofTriangles++;
            }
          }
        }));
        renderer.render(scene, camera);
        const url = renderer.domElement.toDataURL('image/png');
        return { url, stats, canvas: [renderer.domElement.width, renderer.domElement.height], position: camera.position.toArray(), target: window.roofStudio.three.controls.target.toArray(),
                 fovV: camera.fov, aspect: camera.aspect, root: window.roofStudio.lab.houseRoot().position.toArray() };
      });
      fs.writeFileSync(path.join(out, `studio_flat_${v.key}.png`), Buffer.from(r.url.split(',')[1], 'base64'));
      delete r.url;
      fs.writeFileSync(path.join(out, `studio_flat_${v.key}.json`), JSON.stringify(r, null, 1));
      console.log(v.key, JSON.stringify({ canvas: r.canvas, roofTris: r.stats.roofTriangles, flipped: r.stats.flippedRoofTriangles, down: r.stats.downFacingRoofTriangles }));
    } finally { await browser.close(); }
  }
  srv.kill();
})().catch((e) => { console.error(e); srv.kill(); process.exit(1); });

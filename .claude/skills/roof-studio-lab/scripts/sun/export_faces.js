// Writes the roof faces of one house (tilt and true bearing of every plane, area) so pvwatts.py can ask PVWatts about each.
//   LAB_URL=http://127.0.0.1:8765 NODE_PATH=$(npm root -g) node export_faces.js 1601-s-discovery-ave out/faces-1601-s-discovery-ave.json
// Needs the test server (serve.py) running on the site folder. The faces come from the page's own roof-plane code and
// the house's heading, so they match what the Sunlight section shows.
const fs = require('fs');
const { open } = require('../test/lib');
(async () => {
  const [house, out] = [process.argv[2], process.argv[3]];
  if (!house || !out) { console.error('usage: export_faces.js <house-id> <out.json>'); process.exit(2); }
  const { browser, page } = await open({ url: `${process.env.LAB_URL || 'http://127.0.0.1:8765'}/?measured=${house}` });
  await page.waitForTimeout(1500);
  const faces = await page.evaluate(() => window.roofStudio.solarFaces());
  const st = await page.evaluate(() => window.roofStudio.sunState());
  await browser.close();
  if (!faces?.length) { console.error('no roof planes found'); process.exit(1); }
  fs.writeFileSync(out, JSON.stringify({ houseId: house, trueFacingDeg: st.trueFacing, headingDeg: st.headingDeg, faces }, null, 1) + '\n');
  console.log(`wrote ${out}: ${faces.length} faces`);
})();

// The Missoula house project (node --test house-project.test.mjs): the card, the report, the render and body slots and the
// public-repo rules, read straight from the site folder. SITE_DIR overrides the folder. Run scripts/house_project.py to rebuild.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const SITE = process.env.SITE_DIR || path.resolve(here, '../../../../../handoffs/studio-lab/site');
const EXAMPLE_ROOF = path.resolve(here, '../../../rooftec-roof-measure/references/office-example/roof.json');   // the roof lane's example (its folder keeps the old name)
const WORDING = JSON.parse(fs.readFileSync(path.resolve(here, '..', 'house_wording.json'), 'utf8'));
const HID = 'missoula-house';
const read = (p) => fs.readFileSync(path.join(SITE, p), 'utf8');
const json = (p) => JSON.parse(read(p));
const exists = (p) => fs.existsSync(path.join(SITE, p));
const entry = json('houses/index.json').houses.find((h) => h.id === HID);
const roof = json(`houses/${HID}/roof.json`);
const media = json(`houses/${HID}/media.json`);
const report = read(`houses/${HID}/report.html`);

test('the house is a project in houses/index.json with every file it names', () => {
  assert.ok(entry, 'no missoula-house entry');
  for (const k of ['glb', 'detail', 'measure', 'thumb', 'report']) assert.ok(entry[k] && exists(entry[k]), `${k}: ${entry[k]} missing`);
  if (entry.body) assert.ok(exists(entry.body), `body ${entry.body} missing`);
  assert.equal(entry.tier, 'desk-estimate');
  assert.equal(entry.banner, false, 'no tier banner and chip, like the other projects');
  assert.equal(entry.priceLock, false, 'priced from the first view, like the other projects');
  assert.equal(entry.media, undefined, 'no Renders button on the card (the report carries the renders)');
  assert.ok(exists(`houses/${HID}/media.json`));
  assert.equal(entry.lon < -113 && entry.lon > -115 && entry.lat > 46 && entry.lat < 47.5, true);
  assert.deepEqual(json('houses/index.json').houses.map((h) => h.id).filter((x) => x === HID), [HID], 'listed twice');
});

test('the thumbnail and the opening view match the other projects: an 800x600 studio render of the model, camera at 23 degrees', () => {
  assert.equal(entry.thumb, `houses/${HID}/drone.jpg`);
  const jpg = fs.readFileSync(path.join(SITE, entry.thumb));
  assert.deepEqual([jpg[0], jpg[1]], [0xff, 0xd8], 'not a JPEG');
  let w = 0, h = 0;                                   // SOFn marker holds the size
  for (let i = 2; i < jpg.length - 9;) { if (jpg[i] !== 0xff) { i += 1; continue; } const m = jpg[i + 1]; if (m >= 0xc0 && m <= 0xc2) { h = jpg.readUInt16BE(i + 5); w = jpg.readUInt16BE(i + 7); break; } i += 2 + jpg.readUInt16BE(i + 2); }
  assert.deepEqual([w, h], [800, 600]);
  assert.ok(jpg.length < 150000, 'thumbnail too big');
  const other = json('houses/index.json').houses.find((x) => x.id === '1601-s-discovery-ave');
  assert.equal(entry.view.elevation, other.view.elevation, 'same elevation as the other projects');
  assert.ok(Number.isFinite(entry.view.bearing) && entry.view.bearing !== 200);
  assert.ok(exists(`houses/${HID}/aerial.jpg`), 'the plan diagram of the field-confirm form still needs the aerial');
});

test('no data-credit strip over the 3D view: the field-confirm panel and the report carry the credits', () => {
  const html = fs.readFileSync(path.join(SITE, 'index.html'), 'utf8'), css = fs.readFileSync(path.join(SITE, 'css/measure.css'), 'utf8'), js = fs.readFileSync(path.join(SITE, 'js/measure.js'), 'utf8');
  assert.ok(!/measureCredit|measure-credit/.test(html + css + js));
  assert.match(js, /mf-credit/);
  assert.match(report, /Aerial: City of Missoula/);
});

test('the site roof.json is the final house roof (the skill example)', () => {
  // the site copy is the lane's example with the house wording applied (scripts/house_wording.json), nothing else
  const example = JSON.parse(WORDING.replace.reduce((t, [a, b]) => t.split(a).join(b), fs.readFileSync(EXAMPLE_ROOF, 'utf8')));
  assert.deepEqual(roof, example);
  assert.equal(roof.summary.squares, 27.37);
  assert.equal(roof.summary.edgeTotals.valley.count, 2);
  assert.equal(roof.summary.edgeTotals.step_flashing.lengthM + roof.summary.edgeTotals.headwall.lengthM, 0);
  assert.deepEqual(roof.planes.map((p) => p.pitchIn12), [3.8, 3.8, 3.9, 3.9]);
});

test('labels: a desk estimate, nothing Measured, so nothing prices', () => {
  assert.equal(roof.measurement.tier, 'desk-estimate');
  assert.equal(roof.measurement.unlocksOrderList, false);
  assert.equal(roof.measurement.label, 'Desk estimate from a 2019 survey: area within about 5 to 10%, pitch within about one step in twelve');
  const labels = new Set(roof.quantities.map((q) => q.valueLabel));
  assert.ok(!labels.has('Measured'), 'a quantity is Measured on a desk estimate');
  for (const l of labels) assert.ok(['Draft', 'Inferred', 'Illustrative'].includes(l), `label ${l}`);
  assert.ok(roof.quantities.every((q) => Number.isFinite(q.plusMinus) && q.plusMinus > 0), 'every number has a plus-minus');
  assert.equal(entry.subtitle, roof.measurement.label);
});

test('the card summary is read from roof.json, not typed (no stale 29.1)', () => {
  const rows = Object.fromEntries(entry.summary.rows);
  const s = roof.summary, tot = s.edgeTotals, ft = (m) => m / 0.3048;
  assert.deepEqual(Object.keys(rows), ['Roof area', 'Squares', 'Pitch', 'Ridge cap / valley', 'Eaves / rakes'], 'the other projects\' card rows, no Tier / Renders / House body');
  assert.ok(rows['Roof area'].includes(s.squares.toFixed(1)) && /± [\d,]+ ft² ·/.test(rows['Roof area']), rows['Roof area']);
  assert.ok(Math.abs(Number(/^([\d,]+) ±/.exec(rows['Roof area'])[1].replace(/,/g, '')) - s.slopedAreaFt2) <= 1, rows['Roof area']);
  assert.match(rows.Pitch, /^3\.8\/12 main · 3\.9\/12 garage$/);
  assert.equal(rows['Ridge cap / valley'], `${(ft(tot.ridge.lengthM) + ft(tot.hip.lengthM)).toFixed(1)} ft / ${ft(tot.valley.lengthM).toFixed(1)} ft`);
  assert.equal(rows['Eaves / rakes'], `${ft(tot.eave.lengthM).toFixed(1)} ft / ${ft(tot.rake.lengthM).toFixed(1)} ft`);
  assert.equal(rows.Squares, `${s.squares.toFixed(1)} sq · ${(s.squares * 1.12).toFixed(1)} sq with 12 % waste`);
  assert.ok(!/29\.1|2,911/.test(JSON.stringify(entry)), 'stale 29.1 sq numbers');
});

test('render slots: stills, crops and the turntable are listed, ready ones exist inside the budget, pending ones have no file', () => {
  assert.deepEqual(media.stills.map((s) => s.name), ['hero_street', 'aerial_34', 'top_down']);
  assert.equal(media.crops.length, 2);
  assert.ok(media.crops.some((c) => c.name === 'eave') && media.crops.some((c) => c.name === 'valley'));
  assert.equal(media.video.src, `houses/${HID}/media/turntable_1080p.mp4`);
  let imgBytes = exists(entry.thumb) ? fs.statSync(path.join(SITE, entry.thumb)).size : 0;
  for (const s of [...media.stills, ...media.crops, media.video]) {
    assert.equal(s.label, 'Illustrative', `${s.name} must be labelled Illustrative`);
    assert.ok(['ready', 'pending'].includes(s.status));
    if (s.status === 'ready') {
      assert.ok(exists(s.src), `${s.src} missing`);
      assert.equal(fs.statSync(path.join(SITE, s.src)).size, s.bytes, `${s.src} bytes`);
      if (s !== media.video) { imgBytes += s.bytes; assert.ok(s.bytes <= 300000 && Math.max(s.width, s.height) <= 1600, `${s.name} over the image budget`); assert.match(s.src, /\.jpg$/); }
      else assert.match(s.src, /\.mp4$/);
    } else assert.ok(!exists(s.src), `${s.src} exists but the slot says pending`);
  }
  assert.ok(imgBytes <= 1500000, `images ${imgBytes} bytes, over 1.5 MB`);
  assert.equal(media.status, [...media.stills, ...media.crops, media.video].every((s) => s.status === 'ready') ? 'ready' : 'pending');
  assert.ok(!fs.readdirSync(path.join(SITE, 'houses', HID)).some((f) => /\.(png|exr|tiff?)$/i.test(f)), 'no 16-bit PNG or EXR in the site');
  const allMedia = fs.existsSync(path.join(SITE, 'houses', HID, 'media')) ? fs.readdirSync(path.join(SITE, 'houses', HID, 'media')) : [];
  assert.ok(allMedia.every((f) => /\.(jpg|mp4)$/.test(f)), allMedia.join(','));
});

test('the report page: banner, numbers, slots, no price, only local links that exist', () => {
  assert.match(report, /Area within about 5 to 10%, pitch within about one step in twelve \(2019 survey\)/);
  assert.ok(!/desk.estimate|locked|not priced/i.test(/<section class="part status"[\s\S]*?<\/section>/.exec(report)[0]), 'the report status still names a desk-estimate tier or a lock');
  assert.match(report, /27\.4 sq/);
  assert.match(report, /id="s-renders"/);
  assert.match(report, /id="s-body"/);
  assert.ok(!/\$\s?\d/.test(report), 'a price in the report');
  assert.ok(!/not priced|no prices come|No order list|unlock|locked/i.test(report), 'the report still says prices are locked');
  assert.match(report, /prices these quantities as they stand/);
  assert.match(report, /± ?[\d.]+/, 'the report keeps its ranges');
  assert.ok(!/class="lab Measured"/.test(report), 'a Measured label in a desk report');
  for (const s of [...media.stills, ...media.crops]) {
    if (s.status === 'ready') assert.ok(report.includes(`src="media/${path.basename(s.src)}"`), `${s.name} not shown`); else assert.ok(report.includes(`data-slot="${s.name}"`), `${s.name} has no placeholder`);
  }
  if (media.video.status === 'ready') assert.ok(report.includes('src="media/turntable_1080p.mp4"')); else assert.ok(report.includes('data-slot="turntable"'));
  for (const m of report.matchAll(/(?:src|href)="([^"#]+)"/g)) {
    if (/^(https?:)?\/\//.test(m[1])) continue;
    assert.ok(exists(`houses/${HID}/${m[1]}`), `report links to ${m[1]} which is not in the site`);
  }
});

test('the body slot says what it is: pending, or a real body with its hash', () => {
  assert.ok(['pending', 'ready'].includes(media.body.status));
  if (media.body.status === 'ready') {
    assert.equal(entry.body, media.body.src);
    assert.match(media.body.sha256, /^[0-9a-f]{64}$/);
    assert.ok(exists(entry.body));
    const g = json(entry.body);
    assert.equal(g.buffers.length, 1);
    assert.ok(g.buffers[0].uri.startsWith('data:application/gzip;base64,'), 'body packed without gzip');
    assert.ok(g.buffers[0].byteLength > 1000);
    // the body's own text (node names, labels, sources) follows the same public-repo rules
    const text = JSON.stringify({ ...g, buffers: [] });
    assert.ok(!/de\s?young|carson/i.test(text), 'the body names an owner');
    for (const a of text.match(/\b\d{2,5} (?:[NSEW]\.? )?[A-Z0-9][A-Za-z0-9.]*(?: [A-Z][A-Za-z0-9.]*)? (?:St|Street|Ave|Avenue|Rd|Road|Dr|Drive|Ln|Lane|Blvd|Way|Ct|Court|Hwy)\b/g) || []) assert.ok(/^(2238 42nd St|1601 S Discovery Ave)$/.test(a), `the body shows the address "${a}"`);
  } else {
    assert.equal(entry.body, undefined);
    assert.match(report, /has not been added to this project yet/);
  }
});

test('rules that stand: no owner name, no secrets in the house files; the street address appears only in the label and job name of the card', () => {
  const files = [`houses/${HID}/report.html`, `houses/${HID}/media.json`, `houses/${HID}/detail.json`, `houses/${HID}/roof.json`, 'houses/index.json', `lab/data/sun-${HID}.json`];
  for (const f of files) {
    const t = read(f);
    assert.ok(!/de\s?young|carson/i.test(t), `${f} shows an owner name`);
    assert.ok(!/(api[_-]?key|secret|token|password)\s*["':=]\s*["'][A-Za-z0-9_\-]{12,}/i.test(t), `${f} looks like it holds a secret`);
  }
  for (const [k, v] of Object.entries(entry)) if (!['label', 'jobName'].includes(k)) assert.ok(!/2238/.test(JSON.stringify(v)), `${k} shows the street address`);
});

test('the house is not called an office anywhere in the site; the old words live only in js/legacy-names.js', () => {
  const hits = [];
  const walk = (d) => { for (const e of fs.readdirSync(d, { withFileTypes: true })) { const p = path.join(d, e.name); if (e.isDirectory()) { walk(p); continue; } if (/\.(jpe?g|png|webp|mp4|woff2?)$/i.test(e.name)) continue; const rel = path.relative(SITE, p); fs.readFileSync(p, 'utf8').split('\n').forEach((l, i) => { if (/office/i.test(l)) hits.push(`${rel}:${i + 1}`); }); } };
  walk(SITE);
  assert.deepEqual(hits.filter((h) => !h.startsWith('js/legacy-names.js:')), [], 'the word office in the site');
  assert.equal(hits.length, 3, `the alias map holds the old words on 3 lines: ${hits}`);
  assert.ok(!exists('houses/missoula-office') && !exists('houses/missoula-office.gltf.json') && !exists('lab/data/sun-missoula-office.json'), 'old paths are still in the site');
});

test('old names keep working through the alias map', async () => {
  const A = await import(path.join(SITE, 'js', 'legacy-names.js'));
  assert.equal(A.resolveHouseId('missoula-office'), HID);
  assert.equal(A.resolveHouseId(HID), HID);
  assert.equal(A.resolveHouseId('1601-s-discovery-ave'), '1601-s-discovery-ave');
  assert.equal(A.resolveCentre('office'), 'home');
  assert.equal(A.resolveCentre('missoula'), 'missoula');
  assert.equal(A.resolveView('office'), 'priced');
  assert.equal(A.resolveFileName('missoula-office.gltf.json'), `${HID}.gltf.json`);
  assert.equal(A.resolveFileName(null), null);
  const Q = await import(path.join(SITE, 'js', 'quote.js'));
  assert.equal(Q.csvFileName('Job', '2026-12-10', 'office'), Q.csvFileName('Job', '2026-12-10', 'priced'));
  assert.equal(Q.csvFileName('Job', '2026-12-10', 'crew'), 'materials-crew-job-2026-12-10.csv');
  const sup = JSON.parse(read('catalog/suppliers/missoula.json'));
  assert.equal(sup.defaultCentre, 'home');
  assert.ok(sup.centres.some((c) => c.id === 'home' && c.kind === 'home' && c.name === 'Home') && !sup.centres.some((c) => /office/i.test(JSON.stringify(c))));
  assert.ok(sup.suppliers.every((s) => s.d.home && !s.d.office));
});

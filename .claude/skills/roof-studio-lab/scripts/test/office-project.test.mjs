// The Missoula office project (node --test office-project.test.mjs): the card, the report, the render and body slots and the
// public-repo rules, read straight from the site folder. SITE_DIR overrides the folder. Run scripts/office_project.py to rebuild.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const SITE = process.env.SITE_DIR || path.resolve(here, '../../../../../handoffs/studio-lab/site');
const OFFICE_EXAMPLE = path.resolve(here, '../../../rooftec-roof-measure/references/office-example/roof.json');
const HID = 'missoula-office';
const read = (p) => fs.readFileSync(path.join(SITE, p), 'utf8');
const json = (p) => JSON.parse(read(p));
const exists = (p) => fs.existsSync(path.join(SITE, p));
const entry = json('houses/index.json').houses.find((h) => h.id === HID);
const roof = json(`houses/${HID}/roof.json`);
const media = json(`houses/${HID}/media.json`);
const report = read(`houses/${HID}/report.html`);

test('the office is a project in houses/index.json with every file it names', () => {
  assert.ok(entry, 'no missoula-office entry');
  for (const k of ['glb', 'detail', 'measure', 'thumb', 'report', 'media']) assert.ok(entry[k] && exists(entry[k]), `${k}: ${entry[k]} missing`);
  if (entry.body) assert.ok(exists(entry.body), `body ${entry.body} missing`);
  assert.equal(entry.tier, 'desk-estimate');
  assert.equal(entry.lon < -113 && entry.lon > -115 && entry.lat > 46 && entry.lat < 47.5, true);
  assert.deepEqual(json('houses/index.json').houses.map((h) => h.id).filter((x) => x === HID), [HID], 'listed twice');
});

test('the site roof.json is the final office roof (the skill example)', () => {
  assert.deepEqual(roof, JSON.parse(fs.readFileSync(OFFICE_EXAMPLE, 'utf8')));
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
  assert.ok(rows['Roof area'].includes(s.squares.toFixed(2)), rows['Roof area']);
  assert.ok(Math.abs(Number(/([\d,]+) sq ft/.exec(rows['Roof area'])[1].replace(/,/g, '')) - s.slopedAreaFt2) <= 1, rows['Roof area']);
  assert.ok(/3\.8\/12/.test(rows.Pitch) && /3\.9\/12/.test(rows.Pitch) && /Inferred/.test(rows.Pitch) && /Draft/.test(rows.Pitch) && /not gauged/.test(rows.Pitch), rows.Pitch);
  assert.ok(rows['Ridge cap / valley'].includes(String(Math.round(ft(tot.ridge.lengthM) + ft(tot.hip.lengthM)))) && /2 valleys/.test(rows['Ridge cap / valley']), rows['Ridge cap / valley']);
  assert.ok(rows['Eaves / rakes'].startsWith(`${Math.round(ft(tot.eave.lengthM))} ft / ${Math.round(ft(tot.rake.lengthM))} ft`), rows['Eaves / rakes']);
  assert.ok(/^0 ft/.test(rows['Wall flashing']), rows['Wall flashing']);
  assert.ok(/no priced list until field-confirmed/.test(rows.Tier));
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
  assert.match(report, /Desk estimate from a 2019 survey: area within about 5 to 10%, pitch within about one step in twelve/);
  assert.match(report, /27\.4 sq/);
  assert.match(report, /id="s-renders"/);
  assert.match(report, /id="s-body"/);
  assert.ok(!/\$\s?\d/.test(report), 'a price in the report');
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

test('public-repo rules: only 2238 42nd St (and the Sioux Falls test house) as a house address, no owner name, no secrets', () => {
  const files = [`houses/${HID}/report.html`, `houses/${HID}/media.json`, `houses/${HID}/detail.json`, `houses/${HID}/roof.json`, 'houses/index.json', `lab/data/sun-${HID}.json`];
  const addr = /\b\d{2,5} (?:[NSEW]\.? )?[A-Z0-9][A-Za-z0-9.]*(?: [A-Z][A-Za-z0-9.]*)? (?:St|Street|Ave|Avenue|Rd|Road|Dr|Drive|Ln|Lane|Blvd|Way|Ct|Court|Hwy)\b/g;
  const allowed = (a) => /^2238 42nd St$/.test(a) || /^1601 S Discovery Ave$/.test(a);
  for (const f of files) {
    const t = read(f);
    for (const a of t.match(addr) || []) assert.ok(allowed(a), `${f} shows the address "${a}"`);
    assert.ok(!/de\s?young|carson/i.test(t), `${f} shows an owner name`);
    assert.ok(!/(api[_-]?key|secret|token|password)\s*["':=]\s*["'][A-Za-z0-9_\-]{12,}/i.test(t), `${f} looks like it holds a secret`);
  }
  // the project card shows the address only in the label and job name, the rule the Sioux Falls card already follows
  for (const [k, v] of Object.entries(entry)) if (!['label', 'jobName'].includes(k)) assert.ok(!/2238/.test(JSON.stringify(v)), `${k} shows the street address`);
});

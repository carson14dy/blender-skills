// Size guard: the published site must stay well under the 16 MB artifact limit.
//   node --test size.test.mjs        SITE_DIR=... overrides the folder; SITE_MAX_MB (default 15) the limit.
// When it fails, shrink with scripts/shrink_site.py first (gzip for house and tile buffers), then see its notes.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const SITE = process.env.SITE_DIR || path.resolve(here, '../../../../../handoffs/studio-lab/site');
const MAX = Number(process.env.SITE_MAX_MB || 15) * 1e6;   // decimal MB, the stricter reading of "16 MB"
const FILE_MAX = 16e6;

function walk(d, out = []) {
  for (const e of fs.readdirSync(d, { withFileTypes: true })) {
    const p = path.join(d, e.name);
    if (e.isDirectory()) walk(p, out); else out.push({ file: path.relative(SITE, p), bytes: fs.statSync(p).size });
  }
  return out;
}

test('site folder exists', () => assert.ok(fs.existsSync(SITE), `no site at ${SITE}`));

test(`site stays under ${MAX / 1e6} MB, no file over 16 MB`, () => {
  const files = walk(SITE).sort((a, b) => b.bytes - a.bytes);
  const total = files.reduce((s, f) => s + f.bytes, 0);
  const top = files.slice(0, 10).map((f) => `  ${(f.bytes / 1e6).toFixed(2).padStart(6)} MB  ${f.file}`).join('\n');
  console.log(`site ${(total / 1e6).toFixed(2)} MB in ${files.length} files (limit ${MAX / 1e6} MB). 10 largest:\n${top}`);
  assert.ok(files[0].bytes <= FILE_MAX, `${files[0].file} is over 16 MB`);
  assert.ok(total <= MAX, `site is ${(total / 1e6).toFixed(2)} MB, over ${MAX / 1e6} MB. Run: python3 .claude/skills/roof-studio-lab/scripts/shrink_site.py handoffs/studio-lab/site\n${top}`);
});

test('big packed files are gzipped (rerun shrink_site.py after adding a house or tiles)', () => {
  const loose = walk(SITE).filter((f) => f.bytes > 200000 && /(\.gltf\.json|\.glb\.json)$/.test(f.file)).filter((f) => {
    const head = fs.readFileSync(path.join(SITE, f.file), 'utf8');
    return !(/data:application\/gzip;base64/.test(head) || /"gzip":true/.test(head));
  });
  assert.deepEqual(loose.map((f) => f.file), [], 'ungzipped model files over 200 KB');
});

// Render media budget (GPU/Blender stills for a house): 1600 px wide WebP (or JPEG) at about quality 80,
// 150 to 300 KB each, 2 to 3 per house. A 4K q88 JPEG is 1 to 3 MB and does not fit.
//   per image  <= 300 KB and <= 1600 px on the long side (no PNG over 100 KB)
//   per house folder (houses/<id>/ images and renders) <= 1.5 MB
const IMG_MAX = 300e3, IMG_PX = 1600, HOUSE_MAX = 1.5e6;
function dims(file) {
  const b = fs.readFileSync(file);
  if (b.toString('latin1', 0, 4) === 'RIFF' && b.toString('latin1', 8, 12) === 'WEBP') {
    const k = b.toString('latin1', 12, 16);
    if (k === 'VP8X') return [1 + b.readUIntLE(24, 3), 1 + b.readUIntLE(27, 3)];
    if (k === 'VP8 ') return [b.readUInt16LE(26) & 0x3fff, b.readUInt16LE(28) & 0x3fff];
    if (k === 'VP8L') { const v = b.readUInt32LE(21); return [(v & 0x3fff) + 1, ((v >> 14) & 0x3fff) + 1]; }
  }
  if (b[0] === 0x89 && b.toString('latin1', 1, 4) === 'PNG') return [b.readUInt32BE(16), b.readUInt32BE(20)];
  if (b[0] === 0xff && b[1] === 0xd8) {
    for (let i = 2; i + 9 < b.length;) {
      if (b[i] !== 0xff) { i++; continue; }
      const m = b[i + 1];
      if (m >= 0xc0 && m <= 0xcf && m !== 0xc4 && m !== 0xc8 && m !== 0xcc) return [b.readUInt16BE(i + 7), b.readUInt16BE(i + 5)];
      i += 2 + b.readUInt16BE(i + 2);
    }
  }
  return null;
}
test('render and photo media stay inside the budget (1600 px stills, 300 KB each, 1.5 MB per house)', () => {
  const imgs = walk(SITE).filter((f) => /\.(jpe?g|png|webp)$/i.test(f.file));
  const bad = [];
  for (const f of imgs) {
    const d = dims(path.join(SITE, f.file));
    if (f.bytes > IMG_MAX) bad.push(`${f.file}: ${(f.bytes / 1e3).toFixed(0)} KB > 300 KB`);
    else if (/\.png$/i.test(f.file) && f.bytes > 100e3) bad.push(`${f.file}: PNG over 100 KB, use WebP`);
    if (d && Math.max(...d) > IMG_PX) bad.push(`${f.file}: ${d.join('x')} px > ${IMG_PX} px`);
  }
  const perHouse = {};
  for (const f of imgs) { const m = /^houses\/([^/]+)\//.exec(f.file); if (m) perHouse[m[1]] = (perHouse[m[1]] || 0) + f.bytes; }
  for (const [h, n] of Object.entries(perHouse)) if (n > HOUSE_MAX) bad.push(`houses/${h}: ${(n / 1e6).toFixed(2)} MB of images > 1.5 MB`);
  console.log('image budget: ' + (Object.entries(perHouse).map(([h, n]) => `${h} ${(n / 1e3).toFixed(0)} KB`).join(', ') || 'no house images'));
  assert.deepEqual(bad, []);
});

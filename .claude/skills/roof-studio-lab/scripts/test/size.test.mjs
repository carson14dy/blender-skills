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

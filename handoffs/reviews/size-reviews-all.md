# Size and number review of all lanes (read-only trial merge)

Reviewer: site-size lane. Date 2026-12-09. Trial merge of `claude/site-size` + `claude/jobtools-ui` + `claude/missoula-measure`
in a scratch worktree (clean merges, no conflicts). `claude/jobtools-data` and `claude/gpu-render` were not on the remote yet, so
they are not in this review: rerun it when they are pushed.

## Size (published site, decimal MB; limit 16 MB, guard 15 MB)

| Branch | Site additions | Notes |
| --- | --- | --- |
| claude/site-size | 15.64 -> 10.65 MB (-4.99 MB) | gzip house + lab tiles, lossless |
| claude/jobtools-ui | +38.5 KB (+37.6 KiB) | 4 new js files, css, safety.json, index.json |
| claude/missoula-measure | +32.7 KB | measure.js +245 lines, measure.css, office fixture |
| claude/jobtools-data | not pushed | expect code-sheet.json, storm-history.json: add `shrink_site.py` and the size test before merging |
| claude/gpu-render | not pushed | see render budget below |
| **Trial merge of all** | **10.72 MB** in 114 files | 4.3 MB under the 15 MB guard, 5.3 MB under the hard limit |

`size.test.mjs` passes on the trial merge. `shrink_site.py --check` finds nothing left to shrink there (the office model is under 32 KB
and stays plain).

## Numbers (`scripts/test/numbers.js`, headless Chromium)

| Value | Before (original site) | After shrink | Trial merge | missoula-measure alone |
| --- | --- | --- | --- | --- |
| Sioux Falls squares | 23.88 | 23.88 (identical JSON) | 23.88 | 23.88 |
| Office desk squares | 29.147 | 29.147 | 29.108 | 29.108 |
| Office field example (4/12, tapes +3 %) | 31.076 | 31.076 | **30.985** | **30.985** |

- The shrink does not move any number: before and after JSON are byte-identical (squares, eaves, rakes, ridge, valley, pitch chip,
  all three cases), and every mesh position is bit-identical to the original.
- **Decision for the coordinator:** `claude/missoula-measure` itself (not the merge, not the shrink) changes the office:
  desk 29.147 -> 29.108 (still 29.1), field example 31.076 -> 30.985 (rounds to **31.0, not 31.1**); eaves 37.2 -> 38.3 m, ridge
  27.4 -> 28.0 m, valley 8.16 -> 8.33 m, field-example pitch chip 4.1/12 -> 5.2/12 (desk chip unchanged, 3.8/12). This looks intended
  (outline regularisation and low-slope/steep rules), but the expected "31.1" in the task is no longer true. `numbers.js` keeps 31.1 +- 0.05
  and fails on that branch; change the target to 31.0 if the owner accepts it.

## Harness on the trial merge (tabs, lab, measure, suppliers)

- No `UNSERVED` request. Sioux Falls 23.9 sq in the tabs part.
- `[error] ... 404` x2 per page: `js/jobtools.js` fetches `catalog/jobtools/code-sheet.json` and `storm-history.json`, which only the
  unpushed jobtools-data branch provides. Expected to clear when it merges; until then the clean-harness rule (errors []) fails. Either merge
  data first or have the loader skip the missing optional files without a request error.
- `measure` part fails 4 checks on `claude/missoula-measure` alone (same on the trial): the desk list text assertion, the "tape 50 % off is refused" message
  (now empty), "area grew" (the first apply with tapes x1.5 gives 65.5 sq, then 31.0) and "back to the desk estimate". The harness
  expectations predate that branch's field-confirm changes; the lane should update `run_all.js` `measure()`.

## Visible quality (before/after screenshots, 88 shots, `handoffs/studio-lab/shots-size/`)

77 of 88 shots are pixel-identical or within 1 level. The rest differ by camera-animation timing (explode, field view) and a fading
toast, not by textures or geometry; the map, tile, splat and studio views are identical. Map tiles are untouched, so they stay sharp.

## Render media budget (GPU render lane)

4K q88 JPEG stills are 1 to 3 MB each and would eat the budget (3 stills x 2 houses = 6 to 18 MB). Proposed and enforced in
`size.test.mjs`:

- 1600 px on the long side, WebP (or JPEG) at about quality 80: 150 to 300 KB each.
- At most 300 KB per image, PNG only under 100 KB; 2 to 3 stills per house.
- At most 1.5 MB of images per `houses/<id>/` folder (Sioux Falls is 0.95 MB today).
- The test reads image headers, so a 4K file fails even if it is small. Keep originals out of `site/`.

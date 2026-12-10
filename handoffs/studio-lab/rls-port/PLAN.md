# Roof Layer Studio: additive publish plan (house project)

Inputs: what is published in Roof Layer Studio now (the port of commit 14dbdf0, house under its old id) and the output of `.claude/skills/roof-studio-lab/scripts/port_to_rls.py` run on the ORIGINAL RLS files (version 1795666041-bf19) with the lab site of the commit that holds this file. Files under the old house id are listed as superseded, never removed. See `.claude/skills/roof-studio-lab/references/port-rls.md`.

Publish into https://claude.ai/artifact/VYuREoj6UhHXQ5G5Mst7Du with `files` for the paths below only. Files not listed stay as they are. Hashes are sha256 of the OUTPUT file.

Projects in houses/index.json after: 1601-s-discovery-ave, (RLS project, id not printed: it is a house address), missoula-house (RLS's 3 entries unchanged, 0 added).

## Add (14 files, new paths)
- `houses/missoula-house.gltf.json`  5490 bytes  18633ac8a2ed5332
- `houses/missoula-house/aerial.jpg`  23764 bytes  045d2057e0d6b6ce
- `houses/missoula-house/body.gltf.json`  195759 bytes  93b1571871121948
- `houses/missoula-house/detail.json`  864 bytes  2d26c85be871528b
- `houses/missoula-house/media.json`  3036 bytes  c2c02c58c3f792f0
- `houses/missoula-house/media/aerial_34.jpg`  108829 bytes  0083fb1654debece
- `houses/missoula-house/media/eave.jpg`  46823 bytes  0cef54404f4e4133
- `houses/missoula-house/media/hero_street.jpg`  74696 bytes  f7caea5f720acbb9
- `houses/missoula-house/media/top_down.jpg`  112556 bytes  31c9fc28a2a90867
- `houses/missoula-house/media/turntable_1080p.mp4`  2556321 bytes  1c529461f8d57384
- `houses/missoula-house/media/valley.jpg`  30946 bytes  3381ec141673102b
- `houses/missoula-house/report.html`  22232 bytes  47fb6b57cd8e1726
- `houses/missoula-house/roof.json`  46855 bytes  b015aafecb56430b
- `js/legacy-names.js`  1005 bytes  7f7e8ea0ed6f3aa0

## Replace (5 files, same path, new content)
- `houses/index.json`  was 4588 bytes f143365cc5d40b26, now 4539 bytes b6cf92b44f1403de
- `js/app.js`  was 73699 bytes 45b735126e5a8c74, now 73834 bytes b962d993230dc9b1
- `js/measure.js`  was 55322 bytes 6fe43277290288c8, now 55449 bytes 3c7e11e0bdcccbbc
- `js/quote.js`  was 30107 bytes 294d56f489e1f7b3, now 30212 bytes e95e7d5ba0bc7343
- `js/supplier-ui.js`  was 102031 bytes 9e49067b00b653b3, now 102101 bytes b1bf9356eceaf9ac

## Superseded by the rename (13 files under the old house id; still published, nothing in the studio links to them)
Not removed by this plan. Delete them (path set to null when publishing) to free 3.2 MB, or keep them so an old direct link to the old report page still opens.
- `houses/missoula-office.gltf.json`
- `houses/missoula-office/aerial.jpg`
- `houses/missoula-office/body.gltf.json`
- `houses/missoula-office/detail.json`
- `houses/missoula-office/media.json`
- `houses/missoula-office/media/aerial_34.jpg`
- `houses/missoula-office/media/eave.jpg`
- `houses/missoula-office/media/hero_street.jpg`
- `houses/missoula-office/media/top_down.jpg`
- `houses/missoula-office/media/turntable_1080p.mp4`
- `houses/missoula-office/media/valley.jpg`
- `houses/missoula-office/report.html`
- `houses/missoula-office/roof.json`

## Unchanged (45 files): do not publish

Add + replace = 19 files, 3.50 MB. Nothing is removed.

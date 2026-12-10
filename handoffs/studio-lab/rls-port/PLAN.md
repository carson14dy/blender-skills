# Roof Layer Studio: additive publish plan (office project)

Inputs: the published files of Roof Layer Studio version 1795666041-bf19 (47 files) and the lab site of this branch at the commit that holds this file (FINAL: v4.2 renders rj-89af1d, v4.2 house body 2d7d15bb). Output made by `.claude/skills/roof-studio-lab/scripts/port_to_rls.py`; see `.claude/skills/roof-studio-lab/references/port-rls.md`. Regenerate this plan after any change to the office project.

Publish into https://claude.ai/artifact/VYuREoj6UhHXQ5G5Mst7Du with `files` for the paths below only. Files not listed stay as they are. Hashes are sha256 of the OUTPUT file.

Projects in houses/index.json after: 1601-s-discovery-ave, (RLS project, id not printed: it is a house address), missoula-office (RLS's 2 entries unchanged, 1 added).

## Add (16 files, new paths)
- `catalog/suppliers/missoula-products.json`  381210 bytes  a39d8fa82f4046b1
- `css/measure.css`  7049 bytes  9c7323d14f84f84e
- `houses/missoula-office.gltf.json`  5490 bytes  18633ac8a2ed5332
- `houses/missoula-office/aerial.jpg`  23764 bytes  045d2057e0d6b6ce
- `houses/missoula-office/body.gltf.json`  195759 bytes  93b1571871121948
- `houses/missoula-office/detail.json`  864 bytes  2d26c85be871528b
- `houses/missoula-office/media.json`  3043 bytes  97fae4cdaa19a25b
- `houses/missoula-office/media/aerial_34.jpg`  108829 bytes  0083fb1654debece
- `houses/missoula-office/media/eave.jpg`  46823 bytes  0cef54404f4e4133
- `houses/missoula-office/media/hero_street.jpg`  74696 bytes  f7caea5f720acbb9
- `houses/missoula-office/media/top_down.jpg`  112556 bytes  31c9fc28a2a90867
- `houses/missoula-office/media/turntable_1080p.mp4`  2556321 bytes  1c529461f8d57384
- `houses/missoula-office/media/valley.jpg`  30946 bytes  3381ec141673102b
- `houses/missoula-office/report.html`  22231 bytes  fcbb28b531e95c66
- `houses/missoula-office/roof.json`  46869 bytes  4cabbd05cc5f35ac
- `js/measure.js`  55322 bytes  6fe43277290288c8

## Replace (9 files, same path, new content)
- `css/suppliers.css`  was 32394 bytes b5082bfb2a2509ff, now 32824 bytes 91c17437a97ed4ec
- `houses/index.json`  was 2679 bytes 676394602976fa02, now 4588 bytes f143365cc5d40b26
- `index.html`  was 41287 bytes baed3fcce79ef56f, now 41030 bytes 8d060d4a654e151e
- `js/app.js`  was 70257 bytes 8db654dc81aeaf1c, now 73699 bytes 45b735126e5a8c74
- `js/materials-taxonomy.js`  was 20187 bytes 316de367078b8a3d, now 20794 bytes db3604ce34574e5d
- `js/project-file.js`  was 12610 bytes 90858a22cbdb4195, now 12944 bytes dd73071e56320cbc
- `js/quote.js`  was 26670 bytes a9ec33c2e9ca1bcc, now 30107 bytes 294d56f489e1f7b3
- `js/supplier-products.js`  was 13845 bytes f7cefeed94175c24, now 18838 bytes c5307adc76cc2620
- `js/supplier-ui.js`  was 92854 bytes 4822fd0516ff348d, now 102031 bytes 9e49067b00b653b3

## Unchanged (38 files): do not publish

Add + replace = 25 files, 4.01 MB. Nothing is removed.

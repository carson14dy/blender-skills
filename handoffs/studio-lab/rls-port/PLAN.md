# Roof Layer Studio: additive publish plan (office project)

Inputs: the published files of Roof Layer Studio version 1795666041-bf19 (47 files) and the lab site of this branch at the commit that holds this file (house body a044aaba included, renders still placeholders). Output made by `.claude/skills/roof-studio-lab/scripts/port_to_rls.py`; see `.claude/skills/roof-studio-lab/references/port-rls.md`. The hashes change when the real renders are added to the office project: rebuild and regenerate this plan then.

Publish into https://claude.ai/artifact/VYuREoj6UhHXQ5G5Mst7Du with `files` for the paths below only. Files not listed stay as they are. Hashes are sha256 of the OUTPUT file.

Projects in houses/index.json after: 1601-s-discovery-ave, (RLS project, id not printed: it is a house address), missoula-office (RLS's 2 entries unchanged, 1 added).

## Add (10 files, new paths)
- `catalog/suppliers/missoula-products.json`  381210 bytes  a39d8fa82f4046b1
- `css/measure.css`  7049 bytes  9c7323d14f84f84e
- `houses/missoula-office.gltf.json`  5490 bytes  18633ac8a2ed5332
- `houses/missoula-office/aerial.jpg`  23764 bytes  045d2057e0d6b6ce
- `houses/missoula-office/body.gltf.json`  206460 bytes  353de7b1d881ab7d
- `houses/missoula-office/detail.json`  864 bytes  2d26c85be871528b
- `houses/missoula-office/media.json`  2618 bytes  41fa6549f5388285
- `houses/missoula-office/report.html`  21981 bytes  491aa4d1206b32cf
- `houses/missoula-office/roof.json`  46869 bytes  4cabbd05cc5f35ac
- `js/measure.js`  55322 bytes  6fe43277290288c8

## Replace (9 files, same path, new content)
- `css/suppliers.css`  was 32394 bytes b5082bfb2a2509ff, now 32824 bytes 91c17437a97ed4ec
- `houses/index.json`  was 2679 bytes 676394602976fa02, now 4616 bytes 616eea1be9573710
- `index.html`  was 41287 bytes baed3fcce79ef56f, now 41030 bytes 8d060d4a654e151e
- `js/app.js`  was 70257 bytes 8db654dc81aeaf1c, now 73699 bytes 45b735126e5a8c74
- `js/materials-taxonomy.js`  was 20187 bytes 316de367078b8a3d, now 20794 bytes db3604ce34574e5d
- `js/project-file.js`  was 12610 bytes 90858a22cbdb4195, now 12944 bytes dd73071e56320cbc
- `js/quote.js`  was 26670 bytes a9ec33c2e9ca1bcc, now 30107 bytes 294d56f489e1f7b3
- `js/supplier-products.js`  was 13845 bytes f7cefeed94175c24, now 18838 bytes c5307adc76cc2620
- `js/supplier-ui.js`  was 92854 bytes 4822fd0516ff348d, now 102031 bytes 9e49067b00b653b3

## Unchanged (38 files): do not publish

Add + replace = 19 files, 1.09 MB. Nothing is removed.

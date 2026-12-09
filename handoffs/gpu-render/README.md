# GPU render and check lane (Worker E)

Accurate, checked 3D renders of the measured models: deterministic Cycles renders of the model only (no splat, no Topaz, no
denoiser on the check passes, nothing generative), and local checks that compare them with the real aerials and with the
three.js studio. Real photos never go to a box or to Higgsfield.

| Path | What |
|---|---|
| `GPU_JOB.md` | the job for the coordinator: launcher, poll, slots, stop rules, expected minutes |
| `bundles/rj-*.zip`, `bundles/render_chain.sh` | the neutral bundle (checked by a scan: no address, place name, coordinates, records) and the runner; raw GitHub URLs are in GPU_JOB.md |
| `CHECK_REPORT.md` | (after the box ran) every check with pass/fail and numbers |
| `scratch/` | untracked: the neutral-id to house mapping |
| `../../.claude/skills/roof-studio-lab/scripts/gpu/` | the code, below |

Code (`.claude/skills/roof-studio-lab/scripts/gpu/`), in the order it runs:

1. `make_field_variant.mjs` the Missoula field-example variant (4/12 on every face, both tapes +3 %) built with the studio's own `js/measure.js`.
2. `build_models.py` house glTFs -> frozen `.blend` + gate G6 (Blender-Suite `measure_mesh.py`, unmodified, area and per-face pitch within 0.5 %) -> `g6.json`, `facets.json`.
3. `studio_cams.js`, `make_check_spec.py` the studio's default camera read from the live page; the camera table (`check_spec.json`).
4. `build_bundles.py` the neutral bundle. `render_chain.sh` runs on the box: J1 beauty (wraps `gpu_job.sh` / `render_demo.py`), J2 `check_passes.py`, J3 virtual homes.
5. Local compare scripts (`cmp_common.py` helpers): `outline_check.py`, `pitch_check.py`, `parity_check.py` (+ `studio_flat.js`), `street_overlay.py`, `vh_check.py`.

Frames: model-local metres, x east, y north, z up, origin = the model's own origin (the studio's glTF is Y-up with north = -Z; the
Blender importer converts). The transform to map coordinates never leaves the container; the Missoula aerial's own pixel grid
(0.10214 m/px, 345 px) is reproduced by the `top_aerial` camera, Sioux Falls uses NAIP 2025 (0.30 m/px) on `top_naip`, plus a 0.15 m/px render.

Conventions worth knowing: ID colours are exact 8-bit sRGB values (palette in `check_spec.json`, `rg_common.facet_colour`); no pixel
is blended (checked: the unique-colour count of every ID image equals the number of classes present). `elev_N` is the view FROM the north.

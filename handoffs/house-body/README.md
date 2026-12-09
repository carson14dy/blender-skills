# House body (everything under and around the roof)

`build_body.py` builds the walls, foundation line, openings, soffit and gutters, deck, steps, A/C box and garage door for the office as a
separate Blender collection **HouseBody** and exports it as `out/body.glb`. It never touches the roof: the roof planes are only read.

```
pip install bpy==5.3.0 shapely numpy pillow          # Python 3.13
python3 prep_inputs.py --lane PATH/.claude/skills/rooftec-roof-measure     # once per roof refit -> inputs/roof_in.json, inputs/site.json
python3 make_standin.py                                                    # stand-in roof/outline until the refit lands (see below)
python3 build_body.py --out out --preview --check                          # build, 4 elevation previews, 9 checks written to body.json
python3 -m unittest test_body                                              # offline tests
```

**When the refit and the consensus outline land** (one command, nothing else changes):
`python3 prep_inputs.py --lane ... --roof NEW/roof.json && python3 build_body.py --roof-in inputs/roof_in.json --outline OUTLINE.json --out out --check`
(`OUTLINE.json` is `{"polygon": [[x, y], ...]}` in the roof.json local frame; without `--outline` the union of the roof planes is used.
Chimney bodies are built only if the roof lane gives positions: `--chimneys items.json` with `{id, x, y, w, d, yaw_deg, top_above_roof_m}`.)

## Outputs (`out/`)
| file | what |
|---|---|
| `body.glb` | HouseBody only, in the frame of `roof.glb` (Y up, same recentre, `glb_recentre_xy` in body.json), one node per element and material, `hb_label` / `hb_source` in the node extras |
| `body.blend` | the same collection with its procedural materials (lap siding, wood, concrete), local frame x east, y north, z up, 0 = lidar ground, uncompressed, no paths |
| `body.json` | every element with label, source, dimensions with a +-, notes; walls, openings, deck, ground, constants, the 9 check results |
| `preview_elevations.jpg` | N/E/S/W elevations, Cycles CPU 32 samples (full-size PNGs are not committed) |

## How it is built (all Draft/Inferred/Illustrative; nothing is Measured, so nothing here may price; every number has a +-)
* **Outline -> walls.** The roof outline (drip edge) is turned onto the roof axes (moves it by 0.02 m here; reported), each edge is classified eave or
  rake from the roof height along it, and the wall line is the outline inset by the overhang (12 in, the lane's typed default, not measured).
* **Wall top = roof underside** (roof surface minus 0.20 m of rafter and sheathing), sampled every 0.1 m (finer at steps between roof planes).
  Eave runs get a horizontal soffit, fascia and gutter; rake runs a barge board and a sloped soffit. Inferred, +-0.31 m on heights
  (2 x sqrt(roof 0.12^2 + bare earth 0.10^2)).
* **Wall bottom = bare earth.** The 2019 3-ft bare-earth model *interpolates across buildings*, so at the north wall it reads 0.47 m too high
  (it would put the basement slider below grade). Cells under and within 0.9 m of the footprint and deck are re-estimated from the cells outside
  (inverse distance); the walls stand on that. The raw numbers are kept per wall in body.json. Concrete foundation shows below a stepped line
  (grade + 0.4 m, steps of 0.15 m, capped at the rim joist); siding above.
* **First floor** 0.505 m = median of the 6 lidar deck-floor cells + 0.05 m threshold (Inferred, +-0.10).
* **Deck** (Inferred): depth 10 ft (lidar rail line at 2.9 m, one 0.9 m cell of slack), length = county 320 ft2 / depth = 32 ft, anchored on
  the lidar east end (the far end is under tree canopy), floor 0.4545 m, rail 1.0 m (owner), joists, ledger, beam, posts, footings, balusters.
  **Deck stairs: unknown, not modelled** (no lidar or owner evidence).
* **Openings** (Illustrative: typical 1960s-70s ranch; positions along the wall are not measured): front wall west to east = 4 horizontal sliders
  (4 x 3 ft) and 2 light doors (door 1 left of centre with a small window, door 2 near the garage); wide white barn-style garage door with an
  X brace (14 x 7 ft); back wall = upper slider onto the deck and a basement slider below it, nearly centred, with windows either side;
  two west-end windows; garage back door on the east wall 1.7 m south of the house/garage line. Two small frame porches at the front doors
  (county 25 and 48 ft2), concrete steps along the east wall from the garage door down the lidar ground to basement level, A/C box on the east
  side. Not modelled: chimneys (no positions yet), pipe boots, the basketball hoop, vehicles, trailers, toys, yard items.
* **Materials** look right at the owner's Cycles settings (128 samples, denoise, noise threshold 0.1, GPU): no transmission, volumes or emission
  (glass is dark and reflective), small bump only, so they converge quickly.

## Stand-in until the refit (Draft)
The desk roof has the deck inside the outline and a garage 9 m wide whose east edge sticks out 3 m past the house (owner: the east wall runs
straight). `make_standin.py` re-cuts the desk planes by documented rules (north slope cut at the symmetric eave; garage east edge = the house's
east line; garage moved 2.5 m along the main axis so its ridge is centred, now 6.4 m wide) and writes `roof_in_standin.json` +
`outline_standin.json`. **Check C3 fails on the east side by 0.03 m over the +-** because that move goes against the lidar roof cells (owner fact
overrides lidar); it should pass on the refit.

## Checks (`check_body.py`, results in body.json `checks`)
C1 walls meet the soffit within 2 cm (worst 14 mm, 3,206 samples every 2 cm, roof triangles as the independent reference) - C2 nothing pokes through
the roof (3,064 vertices, max -8 mm) - C3 wall height per side vs lidar eave minus ground within +-0.31 m (N, S, W pass; E 0.34, see above; the raw
bare earth would fail N by 0.47) - C4 deck 319 ft2 vs 320 +-15%, 22 of 23 lidar deck cells inside the plan - C5 wall plan vs county (report only):
house part 1,294 ft2 vs county first floor 1,288 (+0.5%), garage part 635 vs 528 (+20%) - C6 no address / place / coordinate / path text in
body.glb, body.json, body.blend - C7 labels, sources and +- on every element - C8 plausible scale - C9 openings fit their walls.

## Putting it in the neutral bundle (GPU lane)
`append_body.py --model model.blend --body out/body.blend --out model.blend2 --shift-xy DX DY --terrain TERRAIN_OBJECT` appends the collection,
shifts it by the model's `roof_json_to_model_shift_xy`, deletes the terrain faces inside `body.json ground_patch_polygon_xy` (the re-estimated
bare earth, object `ground_patch`, fills the hole), overwrites the source-file paths that appended data keeps, reopens the result and scans it for
the bundle builder's tokens (exit 3 on a hit). Or import `body.glb` next to `roof.glb` (same frame, no shift) and give the materials by element
kind from body.json `materials`; the glb carries flat colours only (no lap lines).

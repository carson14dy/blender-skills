# House body for the office render (rebuilt on rj-8c232c's roof.json)

**Approval.** The coordinator approved option (b): the body lane's own scripts, unmodified, rebuilt on the measure lane's final roof.json. The body lane can review it here; the studio-project session can wire in `body.glb`.

## Provenance

| What | Value |
|---|---|
| Scripts | `claude/house-body` @ `1ed1daa` (`handoffs/house-body/`), unmodified |
| Command | `python3 prep_inputs.py --lane <rooftec-roof-measure @ cc78a3d> --roof <roof.json>` then `python3 build_body.py --out out --check` |
| Input roof.json | `claude/missoula-measure` @ `cc78a3d`, `handoffs/studio-lab/site/houses/missoula-office/roof.json`, sha256 `4cabbd05cc5f35acb9f171ec1d348a3250fd757335e6d7e24359bd9cee450ab5` (the roof of bundle rj-8c232c) |
| Outline and chimneys | the lane's defaults: `inputs/outline_consensus.json`, `inputs/chimneys.json` |
| `body.glb` | sha256 `a044aabac666ed134fb800f084fa846dbfb0ccac308c337c31d36c7082840059` |
| `body.blend` | sha256 `384e1be047c6720a8b532474fe58bdc2d7ebb6d44bec1354578fac09895c1da6` |
| `body.json` | sha256 `731c407aa4ff59c3d1166eb261ac062da03ac990daf1de90ff32389624580031` |

**The lane's own 9 checks (in `body.json`):** all PASS (C5 is INFO).
- C1 worst wall-to-soffit gap 13.8 mm.
- C2 nothing through the roof: worst -9.6 mm.
- C3 wall heights vs lidar per side (N 5.16/5.21, E 4.91/4.99, S 3.21/3.25, W 3.16/3.33).
- C6 no address or path text.

## Fit on the bundle roof
`body_fit_check.py`, recorded in the zip's `g6.json` (`body.fit`) and in `chain.json`.

| Check | Result |
|---|---|
| Trim, barge, gutters, downspouts above the shingles | **0 vertices** (plane + 6 mm, any roof within 0.5 m below). Chimney stacks are excluded by design. |
| Walls under the overhang | every wall is 0.24-0.31 m inside the drip edge |
| Wall tops | 0.20 m under the roof (the design value) |

**Single source for walls and trim.** HouseBody is the only source. The bundle's `Walls` and `Details` collections are hidden from render (`body_apply.py`). The beauty renders also rebuild the ridge caps from the measured ridges, because rj-8c232c's caps were left on the old garage ridge.

**The gutter at the house/garage inner corner.** It sits 2-15 cm outside the drip edge. It is on the measure lane's flagged `raised-eave-edge` (the 6 ft level free edge where the garage meets the house's east gable line). It is not a poke. Whether that edge carries a gutter is a site question.

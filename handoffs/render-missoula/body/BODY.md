# House body for the office render, v4.2 (on rj-8c232c's roof.json)

**Who should read this.** The body lane can review it here; the studio-project session can wire in `body.glb`.

**What changed since v4.1.** The water table (the line where the foundation concrete meets the siding) is level, with at most 2 real foundation steps per wall. v4.1 (`a044aaba`) climbed sloped walls in 0.15 m steps, which read as a sawtooth: defect C of the rented run rj-ab9b88.

## Provenance

| What | Value |
|---|---|
| Scripts | `claude/house-body` @ `1ed1daa` (`handoffs/house-body/`). No file is edited. |
| Wrapper | `.claude/skills/roof-studio-lab/scripts/gpu/body_build_v42.py` imports the lane's modules unchanged and replaces one function, `body_plan.stem_line`, with `stem_line_levels` |
| `stem_line_levels` | Same inputs and bounds (grade + 0.40 m where the rim joist / wall-top caps allow, never buried < 0.12 m). Piecewise level with at most 3 runs per wall. A run is used only if it saves ≥ 0.6 m² of exposed concrete; runs within 10 cm are merged. |
| Command | `python3 prep_inputs.py --lane <rooftec-roof-measure @ cc78a3d> --roof <roof.json>` then `python3 body_build_v42.py <house-body dir> --max-levels 3 -- --out out --check` |
| Input roof.json | `claude/missoula-measure` @ `cc78a3d`, `handoffs/studio-lab/site/houses/missoula-office/roof.json`, sha256 `4cabbd05cc5f35acb9f171ec1d348a3250fd757335e6d7e24359bd9cee450ab5` |
| `body.glb` | sha256 `2d7d15bb64b5ca1157a5d6b2f4459b123dc4c7e7c5a70955df91de75e3c99b32` |
| `body.blend` | sha256 `044fe7fb5bff6bdc53cf5a6dc8242feba8438920807b843ccc87f89517d8b451` |
| `body.json` | sha256 `9fd0c75d15f417c6ea8f162e7c077d1579a273cbc4fa8ad26da5884cf29107a7` |
| Steps per wall | `stem_levels.json` (below) |

| Wall | Steps | Levels (z, m) |
|---|---|---|
| W | 2 | 0.24 / -0.25 / -0.91 |
| E | 2 | -0.43 / -0.79 / -1.20 |
| N | 2 | -1.62 / -1.75 / -1.62 |
| N garage | 1 | |
| S, W garage, S garage, E garage | 0 | |

**The lane's own 9 checks (in `body.json`):** all PASS (C5 is INFO). C2 nothing through the roof: worst -9.6 mm.

## Applied in the bundle (not in these files)
- `trim_fix.py` removes the gutter on the garage plane's raised eave (the roof-to-wall edge at the house's east gable): it was the floating white stub, defect B. The fascia and soffit on that edge stay: they close the edge.
- `body_fit_check.py`: 0 trim, barge, gutter or downspout vertices above the shingles; walls 0.24-0.31 m under the overhang; wall tops 0.20 m under the roof.
- `trim_gate.py`: PASS.
- Walls and trim come only from this body. The bundle's Walls and Details are hidden.

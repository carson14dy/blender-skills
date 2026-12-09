# Precision lane: all roof lines within 6 in

Goal (owner): every roof line and plan dimension of the Missoula office within +-6 in (0.152 m) at 95%, from remote data (lidar + imagery).
This folder holds the method's runs and the answer-key gate. Status is in the last section; the goal is not met.

## Method (roofmeasure/precision/)

| File | What |
|---|---|
| `edgefit.py` | one straight line per roof edge over all its gradient pixels: global energy search over offset and tilt, first-departure rule (the roof edge is the first strong edge met coming out of the roof, so a stronger wall-base or shadow edge outside it does not win), sub-pixel peaks, Tukey IRLS, sigma with the along-edge correlation factor; hinge fit for gable rakes |
| `wings.py` | a roof as a union of wings (rectangle + ridge axis + eave height + one pitch, gable or hip): exact planes, facets, ridge/hip/valley/eave/rake/wall lines with ids, plan dimensions |
| `fit.py` | joint least squares on DSM cells (cells within 1 cell of a line or edge left out) and aerial edge lines; unknowns: roof axis, per-wing rectangle/eave/pitch, lean L, camera-height term, registration offset R, wall inset; delta-method sigma per line; coarse registration from facet shading + eave contrast |
| `pipeline.py` | `measure(...)`: registration candidates, 4 passes with shrinking bands, covariance |
| `synth.py`, `gate.py` | seeded synthetic houses with exact geometry, synthetic DSM (13/m2, 0.035 m, mean/max/TIN) and leaning 5 cm aerial; the answer-key gate and its summary |
| `office.py` | the real office: inputs, hand topology from the owner facts, `office_lines()` for the measure lane |

Image-plane lean: a point at height z appears z (L + kappa (xy - centre)) away from where the DSM puts it. L is estimated by the fit (the rakes of a gable climb, so they kink in the image); step 1 measured L = (0.35 east, 0.10 south) per metre from the east gable kink.

## How to reproduce

```
python3 handoffs/precision-6in/step1_office_edges.py            # step 1: edge fits on the office aerial crop
python3 handoffs/precision-6in/study_gate.py --houses 24 --out gate.json --stat mean   # numpy houses (about 10 min on 4 cores)
python3 -m unittest tests.test_precision                         # from .claude/skills/rooftec-roof-measure
```
The GPU/Blender version of the houses is `j4_synthetic_sensor.py` + `j4_score.py` (see `J4_SPEC.md`).

## Honest limits

- The synthetic sensors are test inputs. A pass on them says nothing about a real roof until a tape agrees.
- The topology (which wings exist, gable or hip) is given to the fit.
- The printed +- is a model sigma; on the first gate it covered only 72% of the real errors (see status).
- Aerial edge = roof edge or gutter lip: not distinguishable here; see the gutter note in the status.

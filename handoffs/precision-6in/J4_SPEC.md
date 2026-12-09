# J4 synthetic sensor: spec for the GPU lane (branch claude/gpu-render, rented RTX PRO 6000 run)

Purpose: the answer-key gate for the 6 in goal. 24 or more seeded houses with exact geometry, a synthetic 3-ft DSM and a leaning 5 cm
aerial that Blender (Cycles) shades, so the test does not share the algorithm's own renderer. Everything made here is a TEST INPUT;
none of it is a measurement of a real roof and nothing in it may carry a Measured label.

## What to run

```
pip install "bpy==5.3.0" numpy shapely scipy pillow            # Python 3.13, CPU wheels are enough for the scoring
git checkout claude/precision-6in -- handoffs/precision-6in .claude/skills/rooftec-roof-measure/scripts/roofmeasure/precision
python3 handoffs/precision-6in/j4_synthetic_sensor.py --out j4_out --first 0 --count 24 --samples 128 --device GPU
python3 handoffs/precision-6in/j4_score.py --dir j4_out --out j4_out/gate.json            # offline, no Blender, about 1.5 min per house per core
```
Use `--count 48` if time allows (more houses = tighter coverage numbers). `--stat max` writes the DSM with the max-per-cell statistic
instead of the mean (the county product's statistic is not documented; run both, 24 houses each).

## Inputs, outputs, cost

- Inputs: only the seed number. No real photos, no coordinates, no addresses, no network.
- Per house `h<seed>/`: `ortho.png` (8-bit grey, 5.107 cm/px, 666 x 666), `dsm.npz` (X, Y, Z, cell = 0.9144), `truth.json` (the answer key:
  wings, every line with 3D ends and length, plan dimensions), `meta.json` (lean L, registration offset R, camera height, sun, image origin).
- Render: Cycles, 2048 x 2048 perspective frame per house, 128 samples, no denoiser. About 15 s per house on the RTX PRO 6000
  (about 40 s on 4 CPU cores at 8 samples). 24 houses: 6 to 10 minutes of GPU time. Disk: about 1 MB per house.
- Nothing from `j4_out/` goes into git except `gate.json` and the printed summary table.

## Sensor model (so the test is fair)

DSM: 8 points/m2 random positions over 34 x 34 m, 0.10 m vertical noise per point, binned to 0.9144 m cells on a random grid offset,
mean (default) or max per cell; cell centres reported; z above the ground (ground = 0).
Ortho: pinhole camera 700 to 1200 m up, nadir point chosen so a point at height z appears z (L + (xy - c)/H) away (|L| = tan 7 to 20
degrees); the image is orthorectified to the bare-ground plane, so roofs and walls lean as in a county orthophoto. Sun az 207, el 50 plus
sky light. Roofs have shingle courses and a random albedo; walls are inset 0.35 m under the roof edge; lawn is noise. A random offset R
(+-0.5 m) between aerial and DSM frames. Blur 1.4 px and noise 2.5 grey levels after rendering.

Houses (`synth.random_house`): main block gable or hip, 11 to 20 m by 7.5 to 11.5 m, eave 2.5 to 3.5 m, pitch 14 to 30 degrees, plus 0 to 2
wings (a lower gable "office garage" wing that ties in with valleys, a T wing, a flush L wing). Random roof axis. No trees, chimneys,
dormers or walls that step (so wall flashing is 0, as on the office).

## What is scored (same function the numpy test uses)

`roofmeasure.precision.gate.summarize`: per line type (ridge, hip, valley, eave, rake) the number of lines, the share within 6 in
(0.1524 m), the bias, the 95th percentile of |error|, the median printed sigma, the share of errors inside the printed 95% half-width
(1.96 sigma), and `kFor95` (what the sigma would need to be multiplied by for 95% coverage). Also plan dimensions (wing length, span,
outline width/depth/perimeter) and the honesty of the printed "meets 6 in" claim. `roofmeasure.study.score` (Stage 1 rule) is run on the
area, pitch and line totals of each house and stored in gate.json under `studyScore`.

Starting model for the fit = the truth perturbed by what a footprint and a rough DSM read give: rectangle edges +-0.30 m, eave height +-0.15 m,
slope +-0.03 in tan, roof axis +-2 degrees. The topology (which wings exist, their type) is given; automatic topology is not tested here.

## Pass / fail (stated before the run)

The goal is met on this gate only if, on at least 24 houses, (a) at least 95% of all lines are within 6 in of the truth and (b) at least 95% of
the lines whose printed 95% half-width is 6 in or less really are within 6 in. Otherwise the report says which line types fall short and by how much.

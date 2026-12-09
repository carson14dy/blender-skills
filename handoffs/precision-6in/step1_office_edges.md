# Step 1: office roof edges on the 2023 5 cm aerial

Image-plane lengths. One straight line per edge, least squares over all gradient pixels; corners are line intersections; Monte Carlo (4,000 draws) over the line covariances plus an assumed 1.0 px (5.1 cm) edge-definition error per edge (`sigma_sys`, not validated against a tape; 4 px on the west rake, which is only partly visible).

| Edge | points used | scatter rms (px) | along-edge correlation factor | scatter sigma (cm) |
|---|---|---|---|---|
| main north eave | 276 of 276 | 0.22 | 1.7 | 0.1 |
| main east rake (2 pieces) | 150 of 150 | 2.43 | 20.0 | 4.7 |
| garage north end edge | 69 of 69 | 0.20 | 2.0 | 0.2 |
| garage east eave | 125 of 125 | 0.23 | 1.7 | 0.1 |
| garage south gable (2 pieces) | 81 of 131 | 0.71 | 3.9 | 0.8 |
| garage west eave | 103 of 103 | 0.23 | 4.4 | 0.3 |
| main south eave | 186 of 186 | 0.30 | 15.5 | 0.5 |
| main west rake (2 pieces) | 182 of 182 | 3.09 | 12.1 | 4.2 |

## Corner spread (1 sigma, metres, image x east / y south)

| Corner (lines meeting) | x px | y px | sigma x (cm) | sigma y (cm) |
|---|---|---|---|---|
| W2^N | 76.1 | 67.5 | 8.9 | 5.3 |
| N^E1 | 377.9 | 138.7 | 5.1 | 5.3 |
| E1^E2 | 367.2 | 239.6 | 5.1 | 5.1 |
| E2^GN | 345.7 | 301.7 | 5.2 | 5.2 |
| GN^GE | 425.4 | 329.1 | 5.0 | 5.3 |
| GE^GS1 | 388.6 | 479.8 | 5.3 | 6.0 |
| GS1^GS2 | 334.8 | 471.3 | 50.6 | 10.3 |
| GS2^GW | 208.6 | 448.1 | 5.4 | 7.1 |
| GW^S | 239.2 | 316.5 | 5.2 | 5.2 |
| S^W1 | 29.2 | 266.2 | 8.6 | 5.6 |
| W1^W2 | 46.2 | 160.4 | 8.4 | 22.3 |

## Eave and edge lengths, image plane

| Line | length (ft) | 95% half-width (ft) | within 6 in at 95% |
|---|---|---|---|
| main north eave (NW to NE) | 51.94 | 0.68 | NO |
| garage north end edge | 14.12 | 0.47 | yes |
| garage east eave | 25.98 | 0.51 | NO |
| garage south end, eave corner to eave corner | 30.63 | 0.48 | yes |
| garage west eave | 22.64 | 0.57 | NO |
| main south eave (garage corner to SW) | 36.17 | 0.66 | NO |

## Lean of the ortho (from the gable kinks)

- E: kink 13.0 deg at 4.7 m from the start, gain 80.7, L.n = -0.362 +- 0.006
- GS: kink 1.5 deg at 1.9 m from the start, gain 1.1, L.n = -0.043 +- 0.036
- W: kink 8.7 deg at 4.8 m from the start, gain 1.7, L.n = -0.240 +- 0.052 (shown, not used in the lean)

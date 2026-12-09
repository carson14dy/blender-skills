# Office roof lines, precision lane (first consistent fit)

Fit: 2019 3-ft DSM + 2023-04-15 5 cm aerial, hand topology (main gable + garage gable), non-roof cells rejected, reduced chi2 0.56, lean L = (0.33 east, -0.25 north) per metre, kappa 0.0010.
Label: Inferred. NOT checked against a tape. The +- is 1.96 sigma x 4.9 (provisional calibration from the first synthetic gate, where the raw sigma covered only 72% of real errors). Nothing here is Measured and no price attaches.

| Line | value (ft) | +- 95% (ft) | meets 6 in | source |
|---|---|---|---|---|
| eave:W0.A#0 | 37.19 | 3.68 | no | joint DSM+aerial fit |
| eave:W0.B#0 | 52.82 | 1.91 | no | joint DSM+aerial fit |
| eave:W1.A#0 | 21.02 | 6.59 | no | joint DSM+aerial fit |
| eave:W1.B#0 | 27.19 | 2.32 | no | joint DSM+aerial fit |
| rake:W0.A#0 | 18.14 | 6.52 | no | joint DSM+aerial fit |
| rake:W0.A#1 | 11.64 | 0.79 | no | joint DSM+aerial fit |
| rake:W0.B#0 | 18.14 | 6.52 | no | joint DSM+aerial fit |
| rake:W0.B#1 | 18.14 | 6.52 | no | joint DSM+aerial fit |
| rake:W1.A#0 | 16.13 | 2.44 | no | joint DSM+aerial fit |
| rake:W1.B#0 | 16.13 | 2.44 | no | joint DSM+aerial fit |
| rake:W1.B#1 | 15.80 | 1.55 | no | joint DSM+aerial fit |
| ridge:W0.A|W0.B#0 | 52.82 | 1.91 | no | joint DSM+aerial fit |
| ridge:W1.A|W1.B#0 | 27.19 | 2.32 | no | joint DSM+aerial fit |
| valley:W0.A|W1.A#0 | 8.91 | 9.10 | no | joint DSM+aerial fit |
| wall:W0.A|W1.A#0 | 0.15 | 8.32 | no | joint DSM+aerial fit |
| wall:W0.A|W1.A#1 | 9.07 | 2.05 | no | joint DSM+aerial fit |
| wall:W0.A|W1.B#0 | 0.32 | 1.36 | no | joint DSM+aerial fit |
| W0.length | 52.82 | 1.91 | no | joint DSM+aerial fit |
| W0.runAlongRidge | 52.82 | 1.91 | no | joint DSM+aerial fit |
| W0.span | 34.47 | 12.36 | no | joint DSM+aerial fit |
| W1.length | 27.19 | 2.32 | no | joint DSM+aerial fit |
| W1.runAlongRidge | 27.19 | 2.32 | no | joint DSM+aerial fit |
| W1.span | 30.62 | 3.92 | no | joint DSM+aerial fit |
| outline.area | 779.24 | 178.15 | no | joint DSM+aerial fit |
| outline.depth_v | 55.49 | 6.69 | no | joint DSM+aerial fit |
| outline.perimeter | 246.59 | 14.60 | no | joint DSM+aerial fit |
| outline.width_u | 67.81 | 2.28 | no | joint DSM+aerial fit |

Known problems: the model gives one 8.9 ft valley and a wall line where the owner facts and the advisor expect two valleys (about 20.6 + 4.5 ft) and no wall; the garage north end (GN, 2 m inside the main footprint) is a rectangle end in this topology. Lengths use the spherical aerial scale 0.05107 m/px (ellipsoid and grid factors not yet applied). Gutter lip vs drip edge not yet separated.

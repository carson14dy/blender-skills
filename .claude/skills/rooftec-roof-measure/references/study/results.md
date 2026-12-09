# Studio jobs study (2 roofs)

Truth for Sioux Falls: sioux-falls-1601-s-discovery-ave (Measured).

## Sioux Falls, 1601 S Discovery Ave

| Run | Label | Area sq ft | vs model | Printed range | Model inside | Pitch /12 | Ridge | Hip | Valley | Eave | Rake | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Model | Measured | 2388 +-38 | | | | 5.95 | 66.1 | 0.0 | 28.4 | 100.0 | 150.5 | |
| (a) skill, city solid + lidar | Inferred | 2347.9 | -1.7% | 2252.0 to 2444.0 | yes | 6.0 | 45.1 | 3.9 | 0.0 | 97.0 | 162.2 | Stage 1: FAIL |
| (b) desk method, 3-ft DSM from the lidar (highest point per cell), city footprint | Inferred | 2328.4 | -2.5% | 2055 to 2602 | 16 of 16 | 5.89 | 47.8 | 21.9 | 23.5 | 101.5 | 148.3 | desk label: PASS |
| (b-mean) as b, cell value = mean of its points | Inferred | 2335.4 | -2.2% | 2080 to 2591 | 16 of 16 | 5.93 | 45.3 | 21.1 | 21.1 | 103.0 | 135.9 | desk label: PASS |
| (b-raw) as b, outline not squared | Inferred | 2329.7 | -2.4% | 2064 to 2595 | 16 of 16 | 5.91 | 45.7 | 20.6 | 21.6 | 101.8 | 145.1 | desk label: PASS |
| (c) as b on a random half of the points (about 2.5 per m2), 3 draws | Inferred | 2324.7 | -2.7% | 2047 to 2603 | 46 of 48 | 5.82 | 43.4 | 11.8 | 20.7 | 95.8 | 153.1 | desk label: PASS |

Desk rows are the median of 16 grid placements (draws for (c)); the spread is in study.json.

## Rooftec office, 2238 42nd St, Missoula (awaiting field confirm)

| Desk run | Label | Area sq ft | Squares | Printed range | Pitch /12 | Ridge | Valley | Eave | Rake |
|---|---|---|---|---|---|---|---|---|---|
| state footprint, outline as drawn | Inferred | 2914.7 | 29.15 | 2657.0 to 3172.0 (+-8.8%) | 3.83 | 90.0 | 26.8 | 122.2 | 131.8 |
| state footprint, outline squared (shipped) | Inferred | 2910.8 | 29.11 | 2651.0 to 3170.0 (+-8.9%) | 3.82 | 92.0 | 27.3 | 125.6 | 130.3 |
| outline traced on the 2026 aerial | Inferred | 2634.1 | 26.34 | 2367.0 to 2901.0 (+-10.1%) | 3.81 | 86.4 | 18.6 | 142.7 | 116.7 |

Outline: footprint plan area 2718.0 sq ft, traced 2511.0 sq ft (-7.6%). In the footprint only: 403.0 sq ft, of whose raster cells 17 are low (under 2.2 m), 17 roof height, 10 tree height. In the trace only: 196.0 sq ft.

- **consistent**: the footprint includes the attached garage. the wing's 30 raster cells are at roof height (eave 3.5 m, ridge 4.3 m) and join the house block at the same eave height as the house (3.3 m): one roof, one footprint. What the wing is used for (a garage) cannot be seen from above.
- **consistent**: the garage roof is slightly lower than the house roof. highest 15% of cells: house 4.59 m, wing 4.25 m, so the wing ridge is 0.33 m (1.1 ft) lower; lowest 15%: house 3.25 m, wing 3.45 m (eaves level). One raster cell is 0.91 m, so a ridge reads about 0.1 to 0.2 m low on both.
- **consistent**: the garage gable faces the street, so the garage ridge runs across the house ridge (perpendicular to the street). fitted faces: house ridge runs 103.5 deg true, wing ridge 14.1 deg true, 89.4 deg apart (90 = across). The wing has two faces (east and west) and no south face, so its south end is a gable end. The street's own direction is not in the data (the street is outside the raster), so 'faces the street' can't be checked beyond the aerial showing the driveway leaving the wing's south end.
- **consistent**: the garage ties in with valleys (no wall). the desk fit has 27.3 ft of valley and 0.0 ft of wall flashing; across the 6 neighbouring cell pairs where the house block meets the wing, the height step is 0.12 m on average and 0.23 m at most (a wall between a lower garage roof and the house would show 0.5 m or more). The aerial shows a straight crease running up from the south-west corner of the house block where the wing joins.

Field: The office stays awaiting field confirm: gauge on face 0, gauge on face 1, gauge on face 2, gauge on face 3, tape T1, tape T2 still to enter. Unknown is not zero, so nothing is scored.

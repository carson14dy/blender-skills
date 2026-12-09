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
| set-back trace v3 (current default) | Inferred | 2698.4 | 26.98 | 2425.0 to 2972.0 (+-10.1%) | 3.81 | 86.4 | 18.7 | 142.5 | 123.1 |
| 2023 leaf-off trace (alt-sources lane) | Inferred | 2658.7 | 26.59 | 2401.0 to 2916.0 (+-9.7%) | 3.82 | 86.9 | 20.5 | 144.7 | 109.4 |
| measure lane's fused outline (not independent of the two traces it fuses) | Inferred | 2668.5 | 26.69 | 2410.0 to 2927.0 (+-9.7%) | 3.82 | 86.9 | 20.3 | 145.6 | 108.9 |
| roof-history lane's 2023 retrace (no lean correction) | Inferred | 2762.2 | 27.62 | 2504.0 to 3020.0 (+-9.3%) | 3.83 | 92.0 | 25.3 | 146.5 | 107.2 |
| trace v1 (garage east eave from a weak 2026 fit) | Inferred | 2634.1 | 26.34 | 2367.0 to 2901.0 (+-10.1%) | 3.81 | 86.4 | 18.6 | 142.7 | 116.7 |
| REJECTED: trace v2, straight east wall | Inferred | 3023.9 | 30.24 | 2756.0 to 3292.0 (+-8.9%) | 3.83 | 96.3 | 20.7 | 162.7 | 98.0 |

Outline: footprint plan area 2718.0 sq ft, traced 2573.0 sq ft (-5.3%). In the footprint only: 397.0 sq ft, of whose raster cells 17 are low (under 2.2 m), 17 roof height, 10 tree height. In the trace only: 252.0 sq ft.

- **consistent**: the footprint includes the attached garage. the wing's 30 raster cells are at roof height (eave 3.5 m, ridge 4.3 m) and join the house block at the same eave height as the house (3.3 m): one roof, one footprint. What the wing is used for (a garage) cannot be seen from above.
- **consistent**: the garage roof is slightly lower than the house roof. highest 15% of cells: house 4.59 m, wing 4.25 m, so the wing ridge is 0.33 m (1.1 ft) lower; lowest 15%: house 3.25 m, wing 3.45 m (eaves level). One raster cell is 0.91 m. The 2019 report calls the state surface a highest-hit model, but whether a cell holds the highest point or a surface read at its centre is not stated; either way a ridge can read up to about 0.2 m off on both roofs, so only the difference is meaningful. The measure lane's plane fits give about 0.2 m, which also agrees with the owner's 0.7 ft.
- **consistent**: the garage gable faces the street, so the garage ridge runs across the house ridge (perpendicular to the street). fitted faces: house ridge runs 103.5 deg true, wing ridge 14.1 deg true, 89.4 deg apart (90 = across). The wing has two faces (east and west) and no south face, so its south end is a gable end. The street's own direction is not in the data (the street is outside the raster), so 'faces the street' can't be checked beyond the aerial showing the driveway leaving the wing's south end.
- **consistent**: the garage ties in with valleys (no wall). the desk fit has 27.3 ft of valley and 0.0 ft of wall flashing; across the 6 neighbouring cell pairs where the house block meets the wing, the height step is 0.12 m on average and 0.23 m at most (a wall between a lower garage roof and the house would show 0.5 m or more). The aerial shows a straight crease running up from the south-west corner of the house block where the wing joins.
- **consistent**: the north wall is one flat two-story wall (a walkout). the ground north of the house is 2.4 m below the ground south of it (median of 87 and 47 raster cells), about one story. The north eave is one straight line in the aerial (the edge fit follows it along its whole length, no jog).
- **consistent**: a large uncovered deck on the back (north). between the roof's north edge and the footprint's north edge there are 3 raster cells at 0.2 to 0.7 m (a level floor, about the height of the house floor) and 16 at 1.2 to 1.9 m (a rail about 1 m above it): the 0.4 to 1.6 m strip is the deck and its rail, not a low roof. It is 2.1 m wide in the raster and the footprint takes it as building.
- **consistent**: the east side is straight from the deck to the garage, and the garage sticks out east past it (steps behind it). the house block's east rake is one straight edge from the north corner to the garage (about 8.7 m in the 2023 trace, no jog), and the garage's east eave lies 4.3 m east of it (3.4 m in the 2026 image alone, where a tree hides the garage's east eave; 4.65 ± 0.3 m in the City 2023 leaf-off aerial; 4.2 and 4.3 m in the Microsoft and OSM polygons). The raster cannot see this nook: its cells east of the house block are tree height (5 to 14 m). A flush east wall (the first trace of this study, now rejected) is contradicted by every aerial source except FEMA/ORNL.
- **can't tell**: concrete steps and the air conditioner are on the east side and are not roof. the raster cells east of the garage and house block are tree height (over 5 m) or ground; there is no low cell group (0.3 to 1.5 m) inside the footprint's east part to match steps or a condenser, so either they are outside it or the 3-ft cell hides them. The owner says the steps go around and behind the garage into the nook east of the house block, where the raster shows only tree height.

Field: The office stays awaiting field confirm: gauge on face 0, gauge on face 1, gauge on face 2, gauge on face 3, tape T1, tape T2 still to enter. Unknown is not zero, so nothing is scored.

# Office field sheet: 4 gauges, 2 tapes, 1 count

Roof of the Rooftec office, 2238 42nd St, Missoula. Take these on site, write them in the studio's field-confirm form (List tab) **and** in `references/study/office-field-input.json`. Time: about 45 minutes with a second person. Everything stays an Inferred desk estimate until these numbers are in.

**Safety first.** Work from the ground or from a footed ladder at the eave, three points of contact. Do not walk the roof. Skip the day if there is frost, ice, snow or wind. Two people for the tape.

## 1. Gauge four faces (inches of rise per 12 in. of run)

Reach the first shingle courses from the ladder, lay the pitch gauge on the shingles, read it. Take two readings 10 ft apart and write the average. (Face numbers are the form's; the desk estimate is in brackets.)

| Face | Where | Desk reading |
|---|---|---|
| 0, N face | the long back slope of the house block, the north side | 3.82 |
| 1, S face | the long front slope of the house block, the street side | 3.82 |
| 2, W face | the garage wing, west slope | 3.82 |
| 3, E face | the garage wing, east slope (a tree hangs over it; if you cannot reach it, leave it empty and say why) | 3.54 |

## 2. Tape two edges (T1 and T2, the lines the form draws on the plan)

Tape at the shingle edge (the drip edge or the gutter lip), from the ladder at the eave. If you can only reach the ground, tape the wall below and add the overhang at both ends; write the overhang you used.

- **T1, edge 4, the north eave.** Start at the north-east corner of the house block's roof and pull west. Desk length 32.4 ft.
- **T2, edge 6, the garage wing's east eave.** Start at the south-east corner of the garage roof and pull north. Desk length 27.3 ft.

The two desk edges are pieces of the state footprint outline, and the footprint is jagged. Where the real eave runs on past the piece, or ends sooner, tape it to the real corner and **also write the whole run**: "T1 full run" (corner to corner) and "T2 full run". The study uses the whole runs to check the outline it traced on the 2026 aerial (about 53 ft for the north eave, and about 21 ft for the garage's east eave). The north eave is the sharpest test: two aerial traces (2023 and 2026) put it near 53 ft, ending about 4.6 m short of the garage's east eave, which the owner has confirmed (the garage sticks out, with steps behind it). About 65 ft would mean the rake runs on to the garage's line, which is rejected.

Optional, and the best single check of what the study found: **T3, the depth of the house block** at its west end, north wall to south wall, plus the overhang on each side. The desk outline says about 39 ft eave to eave; the aerial trace says about 36 ft (the deck is not roof; the footprint includes it).

Optional: **T4, the garage's set-back**: how far the garage's east eave sticks out east past the house block's east rake, at the shingle edge, measured square to the rake. The 2023 leaf-off aerial says 4.65 ± 0.3 m (15 ft); the 2026 aerial alone says 3.4 m. Put it in `eastWallFt` in the input file (the key keeps its old name).

## 3. Count the vents and pipes

Tick what you can see from the ground. The 3-ft survey cannot see any of them, so these counts are the only source.

| Item | Owner's note | Your count |
|---|---|---|
| Chimneys (give each size, ft) | 2: 2 x 2 and 2 x 3 | |
| Metal flue | 1 | |
| Plumbing vents | 3 | |
| Box vents, ridge vents, exhaust fans, skylights, dish mounts | not listed | |

## 4. Then run one command

Put the numbers in `references/study/office-field-input.json` (gauges by face number, `lengthFt` for T1 and T2, `fullRunFt` for the whole runs, the counts, today's date), and run:

```bash
python3 scripts/roof.py study --office-field references/study/office-field-input.json
```

It reruns the whole study. The field-confirmed roof (your gauges and tapes, through `mt_field.recompute`) becomes the office's truth row, and both desk estimates (the state footprint and the aerial trace) are scored against it: area, pitch and each line, with the desk label's limits. A blank value is not scored and never counts as 0.

What the numbers will be called: your gauge and tape readings are **Measured**; the rescaled area and lengths are **Inferred** from them; the desk estimate stays **Inferred**. Even then the office is one roof, so the most the study may say is "compared on 2 roofs".

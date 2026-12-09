# Each source against the desk estimate (Rooftec office, 2238 42nd St, Missoula)

Desk estimate (measure lane, `references/office-example/roof.json`, 2026-12-09): 29.1 ± 2.6 squares, pitch 3.8 ± 0.2 per 12, ridge 90 ft,
valley 27, eave 125.6, rake 130.3, outline plan area 2,776 ft², roof top 4.63 m above ground. "±" is the desk's own half-width (about 2σ);
"inside" means the source lies within it, "CONFLICT" means more than 3σ apart using both sigmas (the pipeline rule). All sources are in
`obs.csv`; the table below is made by `scripts/build_obs.py`.

## Table

| Source | Quantity | Source value ± σ | Desk value ± ½-width (σ) | Difference | z | Verdict |
|---|---|---|---|---|---|---|
| 2023 aerial trace | outlinePlanArea | 2533.0 ± 98.79 ft2 | 2775.93 ± 247.06 (σ 123.53) ft2 | -242.9 | -1.5 | inside the desk ± |
| 2023 aerial trace (perimeter vs eave + rake) | eaveRake | 241.9 ± 2.69 ft | 255.94 ± 5.15 (σ 2.58) ft | -14.0 | -3.8 | CONFLICT (> 3σ) |
| OSM way via Overture | outlinePlanArea | 2795.8 ± 279.58 ft2 | 2775.93 ± 247.06 (σ 123.53) ft2 | +19.9 | +0.1 | inside the desk ± |
| Microsoft ML footprint | outlinePlanArea | 2554.7 ± 255.47 ft2 | 2775.93 ± 247.06 (σ 123.53) ft2 | -221.2 | -0.8 | inside the desk ± |
| Microsoft ML height (also in Overture) | ridgeHeight | 4.78 ± 1.5 m | 4.63 ± 0.2 (σ 0.1) m | +0.1 | +0.1 | inside the desk ± |
| FEMA USA Structures (ORNL) | outlinePlanArea | 2591.4 ± 259.14 ft2 | 2775.93 ± 247.06 (σ 123.53) ft2 | -184.5 | -0.6 | inside the desk ± |
| MT cadastral: first floor + garage + 1 ft overhang | outlinePlanArea | 2057.9 ± 382.81 ft2 | 2775.93 ± 247.06 (σ 123.53) ft2 | -718.0 | -1.8 | outside the desk ±, within 3σ |

Reading it:

* **One CONFLICT, and it is real.** The traced outline's perimeter (241.9 ± 2.7 ft) is 14 ft short of the desk's eave + rake
  (255.9 ± 2.6 ft), 3.8σ. Every edge in the trace is an eave or a rake, so the two are the same thing.
* **The area is inside the desk ± by a hair** (2,533 against 2,776 − 247 = 2,529): the traced outline is 8.8 % smaller. In squares: 2,533 ft² plan
  × the lane's slope factor 1.049 = 2,656 ft² = **26.6 squares ± 1.0**, against 29.1 ± 2.6. The overlap of the two ranges is 26.6 to 28.4.
* The three open outlines (OSM 2,796, Microsoft 2,555, FEMA/ORNL 2,591) average 2,647 ft²: they sit between the trace and the desk, all inside the desk ±,
  none a conflict. They are 10 %-σ sources, so they cannot settle a 9 % question; they do not contradict the trace.
* The county record is the loosest: first floor + garage + a 1 ft overhang is 2,058 ± 383 ft², 718 ft² under the desk (−1.8σ, outside the desk ±, no CONFLICT).
  Its 1,288 ft² main floor is 15–20 % below the roof's main block, so the record is probably stale after the 2021 remodel.

## Why the desk outline is too big (from the 2023 aerial)

Traced corners (`office/inputs/trace_2023.json`, clockwise from the NW corner of the main block, 5.1 cm per pixel, corner ±0.2 m) against the lane's
plane outline, both in the lane's local frame (`office/comparison.json`, `traceVsLane`):

| Piece | Area | Where | What it is |
|---|---|---|---|
| In the desk outline, not in the trace | **230 ft²** | north side, x +2.7 m, y +6.7 m | the **roofless deck** (county: deck 320 ft²). The plane polygon runs down to 2.28 m on the north edge and 3.16 m on the south edge: the extra 0.9 m is deck height, not a roof edge. Squares: 230 ft² × 1.05 ≈ 2.4 squares |
| In the desk outline, not in the trace | 226 ft² | south-west of the garage, x +1.2, y −10.0 | the garage wing is drawn about 2 m west of the real garage roof (its west eave at x ≈ 0.1–1.1 m in the trace, −2 m in the desk) |
| In the trace, not in the desk outline | 201 ft² | east of the garage, x +8.8, y −7.6 | the same displacement seen from the east side: the garage roof really reaches x = 10.9 m |
| In the desk outline, not in the trace | 44 ft² | west end, x −8.6 | the NW/SW corner of the main block, 0.5 m |

The garage displacement is the same size as the 7.27° the lane turned the footprint (`outline.regularisation`): a rotation about the outline's
centre moves the far (south) end by 12 m × sin 7° ≈ 1.5 m. The main block is within about 0.5 m of the trace.
`office/trace_for_lane.json` is the trace in the lane's `--trace` format (coords local); it leaves out the deck and puts the garage where the
aerial shows it. The lane's own pitch fit (3.82 per 12 on 77 cells, rms 0.04 m) is not touched by this: those cells are inside the roof.

What the trace gives for lengths (all ± 0.9 ft, the corner reading): main north eave 52.8 ft, main south eave 34.5, main west rake 33.8, main east
rake 28.4, garage west eave 20.7, garage east eave 26.2, garage south end 30.1 (two rakes in plan), garage north-east edge 15.3. Eaves + rakes 241.9 ft.
Ridge and valley lengths are not read: they cannot be seen in shingles at this scale.

## Sun and shadows

| Aerial | Date | Sun azimuth | Elevation | Time (local) |
|---|---|---|---|---|
| City 2023 | 2023-04-15 (item) | 213° ± 5° (from the chimney shadow 208° and a vent shadow 218°) | 48.8° ± 1.3° | about 15:02 MDT |
| City 2026 | not stated; shadows give 24 Feb – 26 Mar 2026 | 142° | 33° ± 7° (from the same chimney, calibrated by 2023) | 10:36 – 11:50 |

* Chimney (brick, 2 × 3 ft footprint, on the north-facing main plane): shadow 1.51 m long ⇒ **1.27 m (4.2 ft) above the roof, ± 0.35 m**.
  Pipe vent on the garage east plane: shadow 1.16 m ⇒ 1.22 m (4.0 ft) ± 0.35 m. The σ includes the tip reading (5 px), the azimuth spread,
  the elevation and the roof gradient; the lean of the top is not in it (shadow base and tip are both on the roof).
* The chimney shows **one brick stack with two white caps** (flue tops). That fits the county's 1 stack with 2 openings; the owner counted 2 chimneys
  and 1 flue, so confirm which is which on site.
* Small roof penetrations seen in the 2023 aerial besides the chimney, in the lane's local frame: (−3.4, −0.7) a pipe with a shadow, (−1.5, −1.3) a
  small one, (6.5, −2.0), and (5.5, −8.5) on the garage with a long shadow. That is 3 to 4 against the owner's 3 pipe boots: consistent.
* **Not usable as numbers:** ridge and eave heights from ground shadows. A fit of the height scale k of the lane's roof against the shadow-edge
  contrast on the 2023 aerial was noisy with no clear peak (0.7 to 1.3), and the image's roof lean (the chimney's side face shows about 0.6 m at 1.2 m
  height) is as large as the shadow offset of a 3 m eave. So no independent ridge or eave height, and **no independent pitch**, came from imagery.
* One supporting hint, not an observation: the shadow on the north lawn extends 2.6 m beyond the visible north eave, which with the sun at 49° means an
  eave about 3.2 m high, equal to the south eave in the DSM (3.16 m) and not the 2.28 m the desk polygon has on the north edge. That agrees with the deck
  explanation: 2.28 m is the deck, the real north eave is near 3.2 m.

## Dates, permits and the survey

* Re-roof: a City Residential Construction permit applied 2021-12-17 with inspections complete 2022-03-10, text with re-roof and shingle words, supports
  the owner's 2022 re-roof (the county remodel year is 2021). A re-roof leaves the shape alone, so the 2019 DSM planes stay valid; the 2020 aerial's
  roof is the old one, the 2023 and 2026 aerials show the new one.
* An Electrical permit with roof and solar words was applied 2026-08-13 (status Issued). The owner says **there are no solar panels on the office roof yet**, so
  this is not panels on the roof today (a planned or later install, or a permit that is not a roof array). It does not affect the 2023 or 2026 aerials; ask before
  the work order whether panels are coming.
* The 2019 lidar flight predates the 2021 remodel. No permit text gives an addition; the 2023 aerial shows the same outline as the 2026 one, and the
  deck and garage are in the 2019 footprint. No sign of a shape change since 2019 was found.

## Finer than 3 ft? (follow-up on source 1)

No. The 2019 DSM mosaic in the state folder (`DSM.tif` inside `DSM.zip`, 8.2 GB) has a `.tfw` of **0.9144 m (3 ft)**, the same cell as the ImageServer; the catalog's
`LowPS` for the office's source raster (`46114g1_DSM`) is also 0.9144. `Intensity.tif` is **1.0 m**, coarser than the DSM (ImageServer `LidarIntensity`, `LowPS` 1). The only
0.43 m raster in the service list is the Relative Elevation Model, and at the office its source raster (`ClarkFork_00798973_REM_2019`) is 0.9144 m too (river-relative heights, not
buildings). Neither zip entry can be read as a window anyway: they are single deflate streams (DSM compressed 7.4 GB, Intensity 2.0 GB), so reaching the office's rows
means downloading from the start. A 1 m intensity cell cannot place an eave to ±6 in; not used. Nothing finer than 3 ft, and no 2019 points, exist publicly for Missoula.

## Footprint sources: deck, steps, straight edges (`office/footprint_features.json`)

Reference: the 2023 leaf-off trace (roof edge only, no deck, no steps). "Deck zone" = the 231 ft² strip between the trace's north eave and the desk outline's north edge.
The open datasets sit about 1 m off the lane's frame (datum), so numbers are also given after the best translation (IoU-maximising).

| Source | Plan area | Deck included? (overlap with the 231 ft² zone) | Steps / east extra | North edge | East edge | IoU with trace after shift |
|---|---|---|---|---|---|---|
| 2023 aerial trace | 2,533 ± 99 ft² | no (by construction) | no | straight, 2 corners | main block straight, 4.65 m jog to the garage | 1.0 |
| Desk outline (2019 state footprint, regularised) | 2,776 ± 124 | **yes, all 231** | 23 ft² | 4 corners, 2.5 m off a line | 1.8 m off a line (garage displaced) | – |
| State 2019 footprint, raw (13 corners) | 2,718 | **yes, 184 of 231** | 8 ft² | 6 corners, 1.5 m off a line | 3 corners, 1.6 m | – |
| OSM way (Overture) | 2,796 ± 280 | no (21 ft² after shift) | 61 ft² east after shift | straight | jog of 4.3 m kept | 0.89 |
| Microsoft ML | 2,555 ± 255 | **no** (13 ft² after shift) | 11 ft² | straight | straight, jog of 4.2 m kept | **0.95** |
| FEMA / ORNL USA Structures | 2,591 ± 259 | **partly: 130 of 231 after shift** | 63 ft² | straight | **straight and flush from the deck to the garage** (no jog) | 0.80 |

So the state footprint's 2,718 vs the traced 2,533 is the deck: 184 ft² of the 2019 footprint lie on it. The Microsoft polygon agrees with the leaf-off trace to IoU 0.95
(areas 2,555 and 2,533, 0.9 % apart; it needs a (1.4 m E, 0.7 m N) shift into the lane's frame). The steps are too small and low to see in any outline: no source
puts a visible extra piece on the east side beyond 63 ft². Only FEMA/ORNL has the straight flush east edge the owner describes.

## East eave of the main block: flush with the garage's east eave or set back?

**Set back, by 4.65 ± 0.3 m (15.3 ± 1 ft)** on the 2023 leaf-off aerial: the main block's east rake (NE to E3 in the trace) runs 4.65 m west of the line of the garage's east
eave, joined by a 4.65 m edge perpendicular to both (corners E3 and GNE). East of the main block the picture shows dark shadow on low ground and a brown stepped area (the
concrete steps), with no roof texture, and the garage roof begins south of it. The Microsoft and OSM polygons (independent of the trace) both have the same jog (4.2 m and
4.3 m). The owner's "straight east wall" is probably the foundation or the retaining wall of the steps at basement level, which can be flush while the roof edge is not; FEMA/ORNL's
flush polygon is the same wall line. A tree hides this corner on the 2026 image only; the leaf-off 2023 image shows it. Confirm with one tape from the main block's east wall to the
garage's east wall.

## What to do with this

1. **Measure lane:** replace the state outline with `office/trace_for_lane.json` (or re-register the garage wing and cut the deck strip), then re-run. Expect about
   26.6 squares plan-corrected and eave + rake near 242 ft. Keep the 2019 pitch fits.
2. Import `office/obs.csv` into the fusion: the `roof_outline.*`, `building.height` and `footprint.area` rows are model targets; `ctx.*` rows are context
   (edge lengths, assessor parts, permit years, penetration heights) with no model target. The three footprints and the Microsoft height share an ML origin:
   treat them as one source, not four.
3. **Owner capture kit (`office-capture-kit.md`)** is the way to the pitch and an exact length: one tape edge on the north eave (52.8 ft expected from the trace) tests the
   trace to about 0.3 m and rescales every other edge, and a gauge on two faces ties the 3.8 per 12.

# Reconciliation of the office roof traces (Draft → Inferred)

Rooftec office, 2238 42nd St, Missoula. Everything below is **Inferred** from public imagery and the 2019 lidar; nothing is **Measured**
(that needs a tape on the roof) and nothing is priced. ± is one standard deviation unless it says otherwise. All positions are lean-corrected
roof-edge positions (not where the edge appears in the picture), in the local frame (x true east, y true north, metres, from the state
address point; the aerials are placed with the measure lane's Web Mercator datum shift). The committed GeoJSON files are **EPSG:6514**
(NAD83(2011) / Montana, metres); local metres are also stored on every vertex.

Rerun everything offline from the committed traces: `python3 scripts/reconcile.py office/reconcile_config.json --out-dir office`
(then `answers.py`, `compare.py`, `export_edge_fits.py`; `python3 -m pytest -q tests`).

## 1. Result

**Consensus plan outline (roof edge incl. eaves and rakes): 2,605 ± 35 ft² (242.0 ± 3.2 m²), perimeter 245.6 ± 1.7 ft** (`consensus.geojson`).

| Vertex | x east (m) | y north (m) | ± shape (m) E / N | ± with common lean (m) E / N | epochs with both lines reliable (max deviation) |
|---|---|---|---|---|---|
| NW | −7.20 | 8.12 | 0.11 / 0.10 | 0.44 / 0.42 | 2020, 2026 (0.08 m) |
| NE | 8.22 | 4.50 | 0.10 / 0.11 | 0.47 / 0.42 | 2023 only |
| E3 (main east wall meets garage north edge) | 6.53 | −4.03 | 0.11 / 0.14 | 0.47 / 0.44 | 2023 only |
| GNE (garage NE corner) | 10.64 | −5.40 | 0.11 / 0.14 | 0.34 / 0.43 | 2023 only |
| GSE (garage SE corner) | 8.77 | −13.36 | 0.11 / 0.14 | 0.34 / 0.39 | none reliable: G_south is low contrast (rms 1.8 to 3.1 px) |
| GSW (garage SW corner) | −0.36 | −11.17 | 0.11 / 0.14 | 0.34 / 0.39 | none reliable (same edge) |
| J7 (garage west eave meets main south eave) | 1.14 | −4.90 | 0.11 / 0.10 | 0.34 / 0.33 | 2020, 2023, 2026 (0.09 m) |
| SW | −9.78 | −2.34 | 0.10 / 0.10 | 0.43 / 0.33 | 2020, 2023, 2026 (0.05 m) |

The ± "with common lean" is dominated (0.3 to 0.5 m) by one number nobody can measure from these images: the **common lean** of the City
orthos (a_ref below). It moves the whole roof up to 0.4 m and changes lengths and area only through height differences between edges, so
lengths and area have much smaller ± than the vertices (next table). The shape ± is the first ± column (0.10 to 0.14 m per axis, from `sdEastWithoutCommonLean_m` and
`sdNorthWithoutCommonLean_m`).

| Edge (vertex to vertex) | length (ft) | ± ft | length (m) |
|---|---|---|---|
| NW–NE (north eave) | 51.9 | 0.5 | 15.82 |
| NE–E3 (main east edge) | 28.5 | 0.6 | 8.69 |
| E3–GNE (garage north edge) | 14.2 | 0.7 | 4.33 |
| GNE–GSE (garage east eave) | 26.8 | 0.7 | 8.17 |
| GSE–GSW (garage south gable edge) | 30.8 | 0.5 | 9.39 |
| GSW–J7 (garage west eave) | 21.1 | 0.6 | 6.44 |
| J7–SW (main south eave) | 36.8 | 0.6 | 11.22 |
| SW–NW (main west edge) | 35.4 | 0.6 | 10.79 |

Where the ± of the area comes from: fit ±10 ft², edge definition (0.10 m per line, gutter vs fascia vs drip edge, the same reading in every
epoch so it does not average down) ±30 ft², common lean ±18 ft², combined ±35 ft². If the common lean were 0.2 m per m larger or smaller the
area would move by −47 / +45 ft² (about ±1.8%).

Per epoch (single-epoch, no cross-check, **Draft**): City 2020 2,602 ± 39 ft² (NW corner under shrubs, east side under tree shadow:
partial), City 2023 2,628 ± 37 ft² (complete, the only leaf-off and shadow-free east side), City 2026 2,667 ± 39 ft² (NE corner, east wall,
garage east eave under a bare tree crown and its shadow: partial). They agree with the consensus within 0.7σ; the spread between epochs is
what the lean correction removes.

## 2. How the epochs were put on one frame

1. Every edge is a whole-edge sub-pixel straight-line fit (`edgefit.py`: perpendicular profiles every 1.5 px, robust line, standard error
   of offset and angle). The same lines are fitted on every epoch (`office/lines/spec_*.json`, rough ends read by eye, then fitted).
2. Lean. An edge at height h above ground is displaced in an epoch's image by **b + h·a** (b = registration of that epoch's mosaic, a = lean
   vector, metres of shift per metre of height). Heights come from the 2019 DSM planes (`dsm_heights.py`, Inferred, ± 0.4 m). For six lines
   good in all three City epochs (north eave, south eave, garage west eave, west and east lower rakes, main ridge) plus the direction change
   of every sloped line (a line whose height changes by s per metre along it is rotated by s·n·Δa), `lean.py` solves b and a per epoch
   relative to 2023. Residuals are 1 to 8 cm and 0.3 to 1.2° (`reconcile.json`, `relative`).

   | Epoch vs 2023 | Δa east, north (m per m) | b east, north (m) | χ²/dof |
   |---|---|---|---|
   | City 2020 | −0.22 ± 0.04, −0.14 ± 0.05 | 0.14, 0.62 | 2.5 |
   | City 2026 | 0.01 ± 0.03, 0.06 ± 0.04 | −0.03, 0.04 | 1.4 |
   | Wayback 2011-07-10 (check) | −0.37 ± 0.19, −0.02 ± 0.07 | 1.0, −0.2 | 2.4 |
   | Wayback 2018-08-13 (check) | −0.48 ± 0.19, −0.21 ± 0.06 | −1.9, −1.7 | 0.3 |

   Independent test of the model: the lines that were **not** in the regression (west upper rake, east upper rake, garage south and north
   edges) agree between the City epochs after correction to 0.03 to 0.17 m, where uncorrected they disagree by up to 1 m.
3. The common lean (the part no relative comparison can give) is fixed by the minimum-norm rule: the three City leans are taken as zero-mean
   (the flights' nadir points scatter around the house). Result **a_ref = (0.072, 0.028) ± 0.087** for 2023, so a_2020 = (−0.15, −0.11),
   a_2026 = (0.08, 0.09). The prior σ of a single flight's lean is 0.15, from the measured spread of the three epochs. A lidar cross-check:
   the fitted main ridge sits 0.33 m north of the DSM ridge, which together with the registration of the lidar frame (§4) is consistent with
   this gauge but does not tighten it. This is the weakest assumption in the reconciliation and it is why the vertex ± is 0.3 to 0.5 m
   while lengths and area are good to 1 to 2%.
4. Each line of each epoch is moved to the lean-free frame (position by b + h·a, direction by s·n·a) and the epochs are combined per line
   by inverse-variance weights; the combined σ is at least the between-epoch scatter divided by √n. Vertices are line intersections; the
   Monte Carlo (3,000 draws) carries fit, edge definition, common lean and heights.
5. Check epochs (Wayback 2011 and 2018: satellite imagery, large lean, blurry) are not in the consensus; their lines are compared with it.

## 3. The four disputed points

**(a) Is the main block's east eave flush with the garage's east eave? No: the garage's east eave sticks out EAST of the main block's
east wall by 4.4 ± 0.2 m (14.3 ± 0.7 ft) measured to the upper east rake line, 4.2 ± 0.2 m (13.6 ± 0.7 ft) to the lower one.** It is the
leaf-off 2023 image that shows it (bare branches only: the NE corner and the east wall are visible, the wall's shadow falls on bare
ground); the garage north edge from the wall to the garage NE corner is 4.3 m (14.2 ft). Corroboration: the Wayback 2011-07-10 and 2018-08-13
epochs, fitted independently after their own lean, put the east-side lines (both east rakes, garage north and east edges) within 0.37 m and
0.15 m of the 2023 consensus (none past 3σ); the lidar footprint polygon
has the same jog (3.2 m, a regularised polygon). The 2026 and 2020 images cannot test it (east side under a tree crown and tree shadow:
lines rms 2 to 3 px, flagged unreliable). Trace v2's assumption (east end flush) is contradicted by 20σ and its 2,883 ft² is **CONFLICT** with
2,605 ± 35 ft² (+278 ft², 7.9σ); trace v1 (2,511 ± 150) and the leaf-off clicked 2023 trace (2,533 ± 4%) agree within 0.7σ.
**Owner-fact flag.** The owner says the east wall runs straight with no jogs "from the deck part to the garage". Read as "the main block's
east wall is straight from the deck end down to where the garage joins" it agrees with the images (the main east edge is one run from the NE
corner to the garage joint, 8.7 m, with the garage then projecting 4.3 m east of it). Read as "one straight east wall including the garage's
east wall" it is a **CONFLICT** with the aerials (4.3 m, about 20σ): a roof edge cannot sit 4.3 m outside a wall that is in line with
the main wall. One tape on site settles it (main east wall to garage east wall, both at the eave). Owner facts override lidar, but this one
is not about lidar and a sentence that can be read two ways cannot override a picture. **Open detail:** after lean correction the upper and
lower halves of the main east edge differ in direction by 10.6° (the west rakes do not bend), the two lines are 0.24 m apart at the ridge
end, so the plan effect is under 0.4 m. Either the lower half is the garage roof's edge along the wall (a headwall) and not the main
rake, or the wall is slightly skewed. It moves area by under 1% and is not resolved from imagery.**(b) Does the north eave run straight across? Yes.** One straight line fits 176 profiles over 13.7 m with rms 0.19 px (1.0 cm), worst
residual 0.71 px (3.6 cm), the four quarters' mean residuals within 0.09 px (0.5 cm). It is parallel to the main ridge and the south eave to
0.05° (−13.22°, −13.17°, −13.19°) and holds in all three City epochs (2020 and 2026 offsets agree to 0.03 m after correction). The deck is
a separate structure north of this line (it is in the lidar footprint, not in the roof).

**(c) Where exactly is the garage?** Relative to the main block, in the lean-free frame: the garage west eave line is **11.12 ± 0.19 m
(36.5 ± 0.6 ft) east of the main block's west rake line**, the garage south gable edge is **6.47 ± 0.17 m (21.2 ± 0.6 ft) south of the main
south eave**, and the garage is **9.37 ± 0.16 m (30.7 ± 0.5 ft) wide** between its two eaves (same height, so lean-free). On the lidar:
the raw 3-ft cells give the garage west eave and the main block's edges the same outward offset from the consensus lines to within ±0.4 m
once the ~0.4 m dilation of a "highest return per cell" surface is removed (garage west +0.6, main west +0.8, main south +0.2, garage south
+0.4), so **the lidar and the aerials agree on where the garage sits relative to the house**. The "garage about 2 m west" comes from the
state footprint polygon, which is turned about 6° and regularised: its four garage corners sit 0.2 to 1.0 m west of the consensus corners
(mean 0.6 m), not 2 m. The lidar frame as a whole is shifted about (−0.67, −0.16) m ± 0.4 from the consensus frame; that is registration, not
a garage position.

**(d) Where do the ridges and valleys sit in plan?** Main ridge: fitted straight on the images (dark line in 2023 and 2026, bright in 2020),
angle −13.17° from east, offset σ 0.02 m; the gable apexes are (−8.68, 2.88) west and (7.52, −0.93) east, **ridge length 16.64 m (54.6 ft)**
apex to apex. Garage ridge (lidar planes, moved into the consensus frame by the lidar-frame shift, ± 0.5 m): from the south gable (4.09, −12.24)
to the main ridge line (7.39, −0.65), **12.04 m (39.5 ft)**, direction 74° from east. Valley between the main south slope and the garage
west plane (lidar planes, ± 0.5 m): from the garage west eave (1.33, −4.11) up to the main ridge line (8.29, −0.86), **7.68 m (25.2 ft)**; its
top lands 0.8 m past the ridge apex, so it meets the east gable end at the ridge. Ridge total 94 ft against the measure lane's 92 ft;
valley 25.2 ft against its 27.3 ft (both within 8%). The garage ridge shows in the 2020 and 2026 pictures as a lit/unlit boundary but is not
fitted to a line there. A field tape on the ridge and valley is still the only Measured value.

## 4. Other outlines and the lidar

See `compare.json`. Positions are in the local frame without the aerial datum shift for the external polygons (they are vector data in
NAD83(2011)); shape comparisons slide each polygon to its best overlap.

| Outline | area (ft²) | overlap with consensus | best slide of that outline (m E, N) | overlap after slide | centroid offset (m E, N) |
|---|---|---|---|---|---|
| Consensus (this lane) | 2,605 ± 35 | | | | |
| OSM way via Overture | 2,801 (includes the deck) | 0.85 | (0.6, −0.2) | 0.90 | (−0.94, 0.24) |
| Microsoft ML footprint | 2,559 | 0.69 | (2.2, −0.2) | 0.96 | (−2.22, 0.15) |
| FEMA / ORNL USA Structures | 2,595 | 0.58 | (2.6, −1.3) | 0.80 | (−4.89, 1.57) |
| State lidar footprint 2019 | 2,721 (includes deck and rail) | not scored | | | garage corners 0.2 to 1.0 m west of the consensus corners, mean 0.6 m |

Lidar roof mask (3-ft cells that fit a roof plane within 0.35 m), polygon parts slid ±3 m: whole roof (−0.87, −0.60) m, garage (−1.74, −1.20),
main block (+0.87, −0.60). **Not used.** The mismatch score barely improves (whole 122 → 115, garage 75 → 62, main 92 → 80 cells²) and the
garage fit is biased: the garage east plane has only 18 DSM cells and the neighbour's tree sits beside it, so a whole-polygon fit slides over the
west plane. It is what produces the "garage 2 m west" reading. The per-edge test (`dsm_edges.py`: only the edges the lidar can see, each against
the consensus line, minus the 0.4 m a highest-return-per-cell surface adds) is the one used in §3c: garage west +0.6, main west +0.8,
main south +0.2, garage south +0.4 m, so the garage position relative to the house agrees within ±0.4 m; the garage east eave and the
north eave cannot be tested (tree crown, deck).

CONFLICT (position, not shape): Microsoft ML and FEMA/ORNL outlines have the same shape as the consensus (overlap 0.96 and 0.80 after
sliding) but sit 2.2 m and 2.9 m from it: they were digitised in other frames, so their positions are not used. Areas of all four outlines
are within 2σ of the consensus once their own tolerance (±10%) is allowed. The OSM and state-footprint areas include the deck.

## 5. Flags

* **CONFLICT, owner fact vs imagery** (§3a), under one reading of "straight east wall": 4.3 m, about 20σ. Resolve with one tape.
* **CONFLICT, trace v2** (2,883 ft²) vs consensus 2,605 ± 35: +7.9σ.
* No epoch-to-epoch CONFLICT past 3σ on any line or vertex after lean correction. Check epochs: none past 3σ either.
* Weak points: (1) the common lean gauge (§2.3); (2) the garage south gable edge (rms 1.8 to 3.1 px, low contrast against the concrete) so
  GSE and GSW rest on one low-contrast edge; (3) the east side is only clean on 2023 (every other epoch has a tree on it); (4) edge
  definition (gutter / fascia / drip) is a 0.10 m systematic: the measure lane's "outline = drip edge" definition matches this reading.
* Nothing Measured. Next step to Measured: tape the ridge, one eave, the north eave and the garage-east offset; a pitch gauge is still needed.

## 6. Files

`consensus.geojson` (EPSG:6514: outline, vertices with ±, edges with ±, consensus lines), `edge_fits.json` (every epoch's and the consensus
line per edge for the precision lane), `traces/*.geojson`, `reconcile.json`, `answers.json`, `compare.json`, `scripts/` (tested), credits in
`timeline.md`.

## 7. Follow-ups (coordinator's questions, after the first report)

**Blind or not.** The three City epochs were traced from rough edges read by eye and then fitted as whole-edge lines. I had read Worker H's
first clicked 2023 polygon (area 2,533 ft², NW/NE/SW corner pixels) before tracing, but not its east set-back number (4.65 ± 0.3 m, 0fcb5c1)
or its later vertex files; the set-back was measured here on every epoch before comparing. Comparison afterwards: H's lane-format 2023
vertices and my uncorrected single-epoch 2023 vertices differ by 0.05 to 0.5 m (mean 0.2 m; largest SW −0.48 m, J7 +0.33 m, E3 +0.34 m);
H's set-back (main NE corner to the garage east eave line) 4.65 m equals my own 4.66 m on the same corner, and my consensus value is
4.4 ± 0.2 m (upper east edge) and 4.2 ± 0.2 m (lower), i.e. the same within 1σ. The owner has since confirmed the garage sticks out east, so
only the size is open: **4.2 to 4.7 m (14 to 15 ft), ± 0.2 to 0.3 m**; it is measured with confidence on 2023 only (every other epoch has a
tree on the east side), and Wayback 2011 and 2018 do not contradict it (§3a).

**Is my line the gutter lip, the drip edge or the shingle edge?** From the mean intensity profile across each edge on 2023 and 2026
(`edge_reading.py`, `edge_reading_2023.json`, `edge_reading_2026.json`; a plan view cannot tell a gutter from a fascia or a drip edge, so
this is a reading of the picture, to be checked on site):

| Edge | 2023 | 2026 | Reading |
|---|---|---|---|
| North eave | lit band 18 cm wide on the roof side, outer half-maximum 3 cm inside the line | 15 cm, 3 cm | line = **outer lip** of a gutter (or fascia top) |
| Main south eave | 20 cm, 0 cm | 15 cm, 3 cm | **outer lip** |
| Garage east eave | 15 cm, 3 cm | in tree shadow | **outer lip** |
| Garage west eave | lit band 28 cm wide **outside** the line (outer edge 26 cm beyond it) | in shadow | line = the **roof/gutter boundary**; the outer lip is 26 cm further out (some of it may be wall face seen through lean) |
| Garage south gable edge | no band (contrast 2) | none | plain roof edge, low contrast |
| Both west rakes, both east rakes, garage north edge | no lit band | none (east lower rake in 2026: 28 cm band) | plain roof edge: rake board, drip edge or shingle edge, not separable |

So the outline mixes definitions: lips on three eaves, the roof/gutter boundary on the fourth, plain roof edges on the rakes. The 0.10 m
edge-definition ± covers a 0.11 m lip-to-drip-edge step but not the 0.26 m on the garage west eave. If the coordinator's 4 to 5 in
(0.11 ± 0.03 m) between a gutter lip and the drip edge holds, converting the three lip edges (north 15.8 m, south 11.2 m, garage east 8.2 m,
35.2 m together) to drip edge moves the plan area by −3.9 m² = **−42 ± 15 ft²** (−1.6%), about 0.4 square, and the perimeter by −1 to −2 ft;
the consensus area 2,605 ± 35 ft² becomes about 2,563 ft² on a drip-edge definition. `edge_fits.json` carries `edgeReading2023` and
`inwardToDripEdgeM` per line (0.11 ± 0.03 assumed for lip lines, 0 otherwise). The street photos show gutters on the south front, which agrees
with the south band here; this lane sees a lit band on the north and garage east eaves too (a gutter or a lit fascia top), so those
are not independent of the owner's description.

**Garage ridge position.** The garage ridge shows as a lit/unlit boundary on 2026 (fit rms 0.36 px, direction −13.7°, parallel to the
garage eaves). Lean-corrected with that epoch's b and a, it meets the garage south gable edge at (4.29, −12.28) m, **0.51 ± 0.05 of the
gable span from the west corner** (span 9.39 m). The lidar planes give 0.49. The street-photo lane's 0.395 ± 0.05 is 1.6σ from this
(not a CONFLICT); the desk model's 0.605 is 1.5σ the other way, and the desk figure was made on the state footprint polygon, which is turned
and shifted at the garage. So the aerials and the lidar put the ridge near the middle of the gable, the photo a little west of it. The
garage's two eave corners being level (street photo, owner) is consistent with the lean-free eave heights here (3.68 m west eave, 3.74 m east
eave above ground from the lidar planes, within 0.4 m).

**Is the north slope one plane? Yes, on every epoch.** The 2019 lidar fits one plane to 74 cells with rms 0.053 m (pitch 17.4°, azimuth
13°); on the images no break, valley, dormer or jog shows on the north slope on 2020, 2023, 2026 (or the 2011 and 2018 Wayback tiles); the
ridge is one straight line (fit rms 0.2 to 0.5 px on three epochs) and the north eave is straight. The only things on that slope are the
chimney structure and, in 2020 only, the white box. The listing mesh's "vent cluster east of centre on the north slope" has no counterpart
on any aerial: the pipe boots are on the south slope (two) and the garage east plane (one), which a view from the back would not show.

**Chimneys and vents** (`penetrations.json`, lean-free plan positions of the tops in the local frame, ± 0.15 m reading, the common lean adds
about ± 0.5 m; the precision lane should cut at least a 0.6 m radius disc round each out of its plane fits):

| Object | x east, y north (m) | epochs | between-epoch sd |
|---|---|---|---|
| East brick chimney structure, centre (two caps, 0.8 x 1.4 m footprint) | (1.71, 3.54) | 2020, 2023, 2026 | 0.27 m |
| cap 1 / cap 2 of that structure | (1.74, 3.49) / (1.58, 2.93) | 2023 (cap 1 also 2026) | |
| white box with round metal cap | (−2.30, 4.41) | 2020 only | |
| pipe boot A, main south slope | (−3.68, −0.65) | 2023, 2026 | 0.15 m |
| pipe boot B, main south slope | (−1.87, −1.53) | 2023, 2026 | 0.07 m |
| pipe boot C, garage east plane | (5.33, −8.88) | 2023, 2026 | 0.15 m |

The east structure sits 2.8 m below the ridge on the north slope, 2.3 m east of the ridge's mid point; the box (2020) 1.7 m west of it. The
agreement of every object between epochs to 0.07 to 0.27 m (uncorrected: up to 1.1 m for the chimney) is an independent check of the lean
correction at roof height.

## 8. Garage ridge line and the chimney / flue mapping (second follow-up)

**Garage ridge** (`garage_ridge.json`, Inferred): fitted on the City 2026 lit/unlit boundary (rms 0.48 px, 62 of 69 profiles), moved to the
lean-free frame with the 2026 registration and lean, direction corrected for the ridge's fall to the south. South end at the garage south
gable edge **(4.31, −12.29) m local = EPSG:6514 (254407.58, 296621.85) ± (0.45 E, 0.12 N)**; north end where the line crosses the main ridge line
**(7.08, −0.58) m = (254411.03, 296633.37) ± (0.46, 0.11)**; direction 13.3° east of south, length 12.03 m (39.5 ft, the north end is where the line meets
the main ridge line, so this is an upper bound: the garage ridge really joins the main south slope below the main ridge); across-line ± 0.46 m,
almost all the common lean at a 5.1 m height; the gable fraction from the west corner is 0.51 ± 0.05. The lidar planes (moved by the
lidar-frame shift) give (4.10, −12.24) and (7.39, −0.65): within 0.2 and 0.3 m, so the two sources agree.

**Chimney, flue and boots against the owner's count** (`penetrations.json`, `mappingToOwnerFacts`; owner facts override, so this is a mapping,
not a count): chimney 1 = the north cap of the east brick structure (1.74, 3.49), chimney 2 = its south cap (1.58, 2.93), confidence 0.55
each, ± 0.15 m reading and ± 0.55 m common lean; the two caps are the same size (0.41 x 0.51 m lit tops), so which is the 2 x 2 ft and which
the 2 x 3 ft is **not** determinable from the air. Alternative (0.40): one stack with two flue caps, which is what the county record says
(1 stack, 2 openings). Flue = the tall pipe A on the main south slope (−3.68, −0.65), about 1.1 m above the roof by its shadow, confidence
0.60. Pipe boots: B (−1.87, −1.53) 0.70, C on the garage east plane (5.33, −8.88) 0.80, D a dark 2-px spot (−2.98, −1.05) 0.35. The 2020-only white
box (−2.30, 4.41) is a roof-mounted unit removed in the re-roof (0.70), absent on every image after it including NAIP 2025-09-20 (0.3 m) and
Wayback 2024-09, 2025-05 and 2025-10, so it is not one of the owner's present chimneys. **The one on-site check:** look at the top of the east
brick structure: one crown with two flue liners (one stack) or two crowns with a joint (two chimneys), and measure each cap's two sides.

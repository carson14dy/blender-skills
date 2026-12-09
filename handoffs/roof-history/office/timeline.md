# Roof history timeline, Rooftec office (2238 42nd St, Missoula)

Draft / Inferred. Nothing here is Measured and nothing is priced. Every number carries its ±; "unknown" is never zero.
Imagery is read from public services and is **not** committed (it carries its owners' terms); this file holds measurements, a 150 px
thumbnail sheet (`overlays/epochs-contact-sheet.jpg`) and credits.

**Credits.** Aerial: City of Missoula 2020, 2023 and 2026 (tile services on tiles.arcgis.com, item descriptions for dates). World Imagery
Wayback: Esri, with Microsoft (2011) and Maxar / Vantor (2018 to 2025) sources; capture dates from the Wayback release metadata layer
(`SRC_DATE2`) at the office point. NAIP: USDA FSA, read through Microsoft Planetary Computer. Lidar: Montana State Library / DNRC 2019
(3-ft surface, tile acquisition 2019-05-23). Permits: Missoula city and county public records as summarised in the alt-sources lane
(`handoffs/alt-sources/office/inputs/permits.json`). Not a survey.

## 1. What changed, in one paragraph

The roof **plan shape has not changed** since at least July 2011: the L-shape (main gable block plus the lower attached garage gable
with its east eave sticking out) is the same on every epoch that can be traced, within the ± of each fit (2011 and 2018 satellite
epochs: every line within 0.55 m of the consensus after lean correction and none beyond 3σ, the eave and ridge lines within 0.15 m; the
three City epochs within 0.1 m).
So the 2019 lidar surface is valid for the **shape** of every roof part. What did change: (1) the **covering**: light grey / white
before the 2022 re-roof, dark grey after (the 9 clear pre-roof epochs read luminance 182 to 223 and the haze-affected 2018 tile 162; the 7
usable post-roof epochs 126 to 156, bracketed between 2021-08-29 and 2023-04-15 and consistent with the permit applied 2021-12-17, final
2022-03-10); (2) the **deck** north of the house: planks visible 2018-08-13, not visible 2011-07-10, consistent with the deck permit
applied 2015-07-31 (expired 2018-10-10); the 2019 lidar footprint (2,721 ft²) therefore includes the deck and rail; (3) the **chimneys and vents**: the east brick chimney structure (two lit caps, 0.8 x 1.4 m, 2.5 x 4.5 ft, which fits a 2 x 2 ft and a 2 x 3 ft
chimney end to end) is on the 2020, 2023 and 2026 images at the same place (lean-free plan position (1.7, 3.5) m, spread between epochs
0.27 m); a **white box with a round metal cap** about 0.7 x 0.9 m stood on the north slope west of it at (−2.3, 4.4) m on the 2020 image and is
**gone on 2023 and 2026** (removed in the re-roof, not a shape change). The three pipe boots (two on the main south slope at (−3.7, −0.7)
and (−1.9, −1.5) m, one on the garage east plane at (5.3, −8.9) m) are on both 2023 and 2026 and agree between epochs to 0.07 to 0.15 m
after lean correction. The owner's two chimneys and the street photo's brick chimney plus box chimney with a metal top match the **2020**
roof (box present) and the 2023/2026 roof only if the two caps of the east structure are the two chimneys; the box is not on either later
image, so a 3D listing mesh that shows it was built from pre-re-roof imagery. Unresolved from the air; one look on site settles it
(`penetrations.json`); (4) a solar permit applied 2026-08-13 (issued 2026-08-17) is **after every
image** here; the owner says there are no panels; nothing in the imagery shows any.

## 2. Epochs (oldest to newest)

Resolution = the source's own pixel size (ground metres), not the tile level. Roof colour = median sRGB of the main-block roof (20th to
80th luminance percentile, shadows and chimney excluded); luminance 0 to 255. "Check" = fitted with `fit_epoch.py` on the same lines as the
City epochs and compared with the consensus after its own registration and lean (`reconcile.json`, `checkEpochs`); "sheet" = looked at on
the contact sheet only.

| # | Epoch | Date and how certain | Resolution | Leaf state | Sun azimuth / elevation | Roof colour (RGB, luminance) | Shape check |
|---|---|---|---|---|---|---|---|
| 1 | Wayback (Microsoft) | **2011-07-10**, from release metadata (day certain, time of day unknown) | 0.30 m | leaf-on (July) | not measured (no resolvable shadow edge on a 0.3 m tile) | light blue-grey (187, 195, 195), 193 | **check: all 11 lines within 0.4 m of the consensus (largest: G_east −0.37 ± 0.41 m, G_north −0.31 ± 0.13 m, z −2.3), none beyond 3σ**. No deck planks north of the roof. Two chimneys visible. |
| 2 | NAIP | 2011-09-10, item date | 1.0 m | leaf-on | not measured | light (213, 222, 218), 219 | sheet: L-shape, too coarse to trace |
| 3 | NAIP | 2013-07-09, item date | 1.0 m | leaf-on | not measured | light (218, 224, 226), 223 | sheet: same L-shape |
| 4 | NAIP | 2016-08-16, item date | 1.0 m | leaf-on | not measured | light (201, 202, 197), 201 | sheet: same L-shape |
| 5 | NAIP | 2017-10-15, item date | 0.6 m | autumn, partly bare | not measured | light (194, 195, 199), 195 | sheet: same L-shape |
| 6 | Wayback (Maxar Vivid) | **2018-08-13**, release metadata | 0.31 m | leaf-on (August) | not measured | light (visually); the sampled tile reads (161, 164, 151), 162 because of haze and a 2 to 3 m registration shift | **check: all 10 lines within 0.55 m (largest: W_up −0.54 ± 0.45 m, W_lo +0.35 ± 0.22 m), none beyond 3σ**. **Deck planks visible** (consistent with the 2015 permit). |
| — | **Lidar** | 2019-05-23 (tile), flown April to June 2019 | 0.91 m cells | n/a | n/a | n/a | the DSM planes used for heights; pre-reroof |
| 7 | NAIP | 2019-09-15, item date | 0.6 m | leaf-on | not measured | light (220, 214, 208), 215 | sheet: same L-shape |
| 8 | **City 2020** | item says "March 2020, 3-inch"; **doubtful**: sun geometry fits 14 Mar to 17 Apr (10:15 to 10:45 MDT) or 23 Aug to 26 Sep; lawns green, pool filled, maples in young leaf, so most likely **April 2020** | 5.1 cm tile level (source 3-inch = 7.6 cm) | spring leaf-out (not bare, not full leaf) | **121° ± 7° / 32° ± 7°** from the east chimney shadow (2.4 m long, 1.27 ± 0.35 m chimney) | light grey (190, 191, 195), 191 | **traced**: relative lean (−0.22, −0.14) ± 0.05 vs 2023; plan area 2,602 ± 39 ft² (NW corner under shrubs, east side under tree shadow: partial) |
| 9 | Wayback (Maxar Vivid) | **2021-06-18**, release metadata | 0.50 m | leaf-on (June) | not measured | light (182, 183, 177), 182 | sheet: same L-shape; blurred, fits not good enough for ± under 0.5 m |
| 10 | NAIP | **2021-08-29**, item date (last image before the re-roof) | 0.6 m | leaf-on, dry lawn | not measured | light (181, 186, 191), 185 | sheet: same L-shape |
| — | **Permit: re-roof** | applied **2021-12-17**, inspections complete **2022-03-10** (record words: re-roof, roof, shingle); county: remodel year 2021, asphalt shingle, gable | | | | | |
| 11 | **City 2023** | **2023-04-15**, item snippet; time of day not stated, the chimney shadow azimuth gives about 14:45 MDT | 5.1 cm (native) | **leaf-off** | **208° ± 12° / 49° ± 7°** (date known: 14:45 MDT gives 207° / 50°) | dark grey (136, 126, 122), 128 | **traced (reference epoch)**: 2,628 ± 37 ft² single epoch |
| 12 | Wayback (Maxar Vivid) | **2023-06-22**, release metadata | 0.46 m | leaf-on | not measured | dark (152, 144, 134), 145 | sheet: same L-shape; fits poor (chi² 43) |
| 13 | NAIP | **2023-10-19**, item date | 0.6 m | autumn, mostly bare | not measured | dark (152, 160, 146), 156 | sheet: same L-shape |
| 14 | Wayback (Maxar Vivid) | **2024-09-19**, release metadata | 0.31 m | leaf-on | not measured | dark (150, 149, 137), 148 | sheet: same L-shape |
| 15 | Wayback (Maxar Vivid Advanced) | **2025-05-27**, release metadata | 0.34 m | leaf-on (just out) | not measured | dark (133, 130, 124), 130 | sheet: same L-shape |
| 16 | NAIP | **2025-09-20**, item date | 0.3 m | leaf-on | not measured | dark grey (visually); sampled value (191, 192, 173) is off the roof (2 to 3 m registration shift), do not use | sheet: same L-shape |
| 17 | Wayback (Vantor) | **2025-10-06**, release metadata | 0.31 m | early autumn colour | not measured | dark (126, 128, 117), 126 | sheet: same L-shape |
| 18 | **City 2026** | **undated** on the item and the service (item created 2026-08-11); sun geometry fits 26 Feb to 28 Mar (10:45 to 11:30) or 17 Sep to 15 Oct; bare trees, dormant lawn, so **late Feb to March 2026** (the coordinator's "mid-March" is inside the window) | 10.2 cm native (level 20), shown at level 21 | **leaf-off** | **142° ± 6° / 33° ± 5°** (east chimney shadow 2.8 m) | dark grey-brown (162, 152, 139), 154 (sun lower, roof brighter) | **traced**: relative lean (0.01, 0.06) ± 0.04 vs 2023; plan area 2,667 ± 39 ft² (NE corner, east wall, garage east eave under a bare tree crown and its shadow: partial) |
| — | Permit: solar (electrical) | applied 2026-08-13, issued 2026-08-17 | | | | | after every image; the owner says no panels |

Other permits: electrical applied 2022-05-03, final 2022-06-13; fence 2025-07-16; sewer service excavation 2021-11-18 closed 2024-03-14;
deck / residential construction 2015-07-31, **expired** 2018-10-10 (the deck is on the 2018 image, so it was built; "expired" is the
record's status, not proof it was inspected).

## 3. Method notes and limits

* **Dates.** Wayback publishes the same imagery under many release numbers; the 199 releases collapse to 12 distinct tiles over the office
  and 7 distinct capture dates. The capture date in the metadata layer is the only date used. Time of day is not published.
* **Sun.** Measured only where a shadow of known height is resolvable (the 2 x 3 ft east chimney, 1.27 ± 0.35 m, calibrated by the
  alt-sources lane on the 2023 image where the date is known): azimuth from the shadow direction, elevation from its length on the north
  plane (17.7° pitch, azimuth 13.5°, `sunpos.sun_from_shadow`, Monte Carlo). The other epochs are 0.3 to 1.0 m per pixel: the same shadow is
  1 to 4 pixels long, so no number is given rather than a wrong one.
* **Colour.** A step, not a trend: light before the re-roof, dark after. Absolute colour depends on sun elevation and sensor; luminance 182
  to 223 before and 126 to 156 after (the 2018 Wayback tile, 162, is hazy and the 2025 NAIP tile is mis-sampled by registration; both are left
  out of those ranges). Brand and shingle type cannot be read from imagery.
* **Leaf state** is read by eye on the sheet and the full tiles; the excess-green index over the tree zones is in
  `timeline_measurements.json` but is unreliable for evergreens and shadow, so it is a cross-check only.
* **Lean.** Each epoch sees an edge at height h displaced by `b + h a` (registration b, lean a). Relative leans from the City epochs:
  2020 vs 2023 (−0.22, −0.14) ± (0.04, 0.05) m per m of height; 2026 vs 2023 (0.01, 0.06) ± (0.03, 0.04). Satellite epochs: 2011 (−0.37, −0.02)
  ± (0.19, 0.07), 2018 (−0.48, −0.21) ± (0.19, 0.06). At a 4.6 m eave the 2020 image is shifted about 1 m east-west against 2023, which is
  why un-corrected epoch-to-epoch comparisons of the same edge disagree by up to 1 m while the corrected ones agree to a few cm.
* **A shape change would have invalidated the lidar for that part.** None is found, so no part of the 2019 DSM is excluded. The deck and
  its rail are in the lidar footprint and are not roof.

## 4. Files

`timeline_measurements.json` (colour and leaf numbers per epoch), `overlays/epochs-contact-sheet.jpg` (150 px crops, 75 KB),
`reconcile.json` (`checkEpochs`, `relative`), `traces/` (one GeoJSON per traced epoch), `scripts/timeline_measure.py`, `scripts/wayback.py`,
`scripts/sunpos.py` (tested).

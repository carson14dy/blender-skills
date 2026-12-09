# photo-measure: measurements from photos for Rooftec roof jobs

Reusable CPU tool (numpy + Pillow, Python 3.9+) that turns a ground photo into roof observations, each with a
Monte-Carlo 1-sigma, and sets them against the desk estimate of the roof-measure skill. The method is the
Blender-Suite `property-model-pipeline` one (`references/photo-measurement.md`, `propmodel/photo.py`): EXIF intrinsics,
homography plane rectification, camera resection with a 5 px rule. What this folder adds: correlated reference sizes,
rectification from vanishing lines (no door size needed for a pitch), a camera pose from the rectified wall, the overlay
and the comparison with the desk. Rules from that repo kept: public sources only, no bot-wall workarounds, **photos
are never committed** (`photos/` and every image extension are git-ignored; a test fails if one is tracked), real photos
never go to the GPU box or to Higgsfield, no people, faces, plates or names saved.

```
python3 pm_photo.py info IMAGE                 focal length in px, date, size (GPS is not printed)
python3 pm_photo.py grid IMAGE --crop x0,y0,x1,y1 --scale 2   a labelled pixel grid to read picks off (written to photos/)
python3 pm_photo.py marks PICKS IMAGE          the picks drawn on the photo, to check them (photos/)
python3 pm_photo.py measure PICKS.json         values + sigma, compared with the desk, -> office/results/
python3 pm_photo.py match PAIRS.json --image IMAGE   camera resection + model-edge overlay (photos/)
python3 pm_photo.py report                     office/photo-obs.csv + office/PHOTO_REPORT.md from all results
python3 pm_photo.py desk | points | check      desk comparables | named model points | manifest and privacy checks
python3 -m unittest discover -s tests          all offline, synthetic scenes with known answers
```

## What is measured, and how

| Quantity | Route | What the sigma contains |
|---|---|---|
| Gable pitch | `vanishing` plane (two level + two plumb lines on the gable wall, focal length): angle-true, **no object size**. Or `reference` plane with a garage door (aspect 16 x 7 or 9 x 7 ft) or `calibrated` (door shape from the focal length) | pick noise, focal length (default 10 %), the barge board standing proud of the wall (a model term) |
| Eave height at the front | `height` on the front wall plane, wall foot to the soffit line, +0.5 ft (+-0.2) to the drip edge | pick noise, door size (36 +- 1.5 by 80 +- 0.75 in), focal length |
| Wall length, garage width, eave length | `horizontal` on the plane; features standing proud (fascia) are scaled back by (Z-d)/Z | as above, plus d and the camera distance Z |
| Overhang depth | `overhang`: ray to the fascia edge against the level plane at wall-top height, from the wall's camera pose | a level street view cannot pin it: the sigma comes out larger than the overhang and the row is marked not usable (tested) |
| Apex position, ridge heights on a gable plane | `apex_fraction`, `height` | pick noise (ratio only: no size needed) |
| Counts and clues (penetrations, roof material, second layer, gutters, trees) | read from the photo by eye, written to the report with the photo they came from | not numbers; never fused |

Known-object table: `photomeasure/refs.py` (entry door 36 x 80 in, garage doors 16 x 7 / 9 x 7 / 8 x 7 ft, owner-stated chimney
caps, lap siding exposure 5 +- 1 in). Every result row carries the assumed size and its sigma.

Observation file `office/photo-obs.csv`: `target,value,sigma,source,kind,date,note` as Blender-Suite's `obs import`
reads it (`G.pitch` `3.74/12` `0.31/12` ...; lengths `10.20ft`). Only rows with a usable sigma are written (a length with a
sigma over half its value, or a pitch worse than +-1 in 12, is reported but not an observation). Targets outside the
Blender-Suite wing fields (apex fraction, ridge height, front eave length) stay in `office/results/*.json` and the report.

Comparison with the desk: `inside` = within the desk's own +-1 sigma; `outside` = beyond it; **CONFLICT** = difference over
3 sigma of the two sigmas combined. Desk values and sigmas come from `roof.json` (`pm_photo.py desk`); pitch sigmas keep the
0.30 in 12 floor of `mt_field.py`.

## How to measure the coordinator's screenshot

The owner's Street View screenshot (Aug 2025): front elevation from the street, the eave side of the house, the garage
gable at the right behind a van, the entry door visible. It is the only real photo; the tool never fetches Street View.

1. Put the image in `handoffs/photo-measure/photos/owner-streetview-2025-08.png` (git-ignored). Run
   `python3 pm_photo.py info photos/owner-streetview-2025-08.png` for its size. Cut it up to read pixels:
   `python3 pm_photo.py grid photos/owner-streetview-2025-08.png --crop 1200,500,2400,1100 --scale 2` and open
   `photos/grid.png` (labels are original pixels). Do the same around the door and around the gable.
2. `cp office/picks/streetview_front_elevation.TEMPLATE.json office/picks/streetview_front_elevation.json`, set
   `image.width`/`height`, leave `hfov_deg` 90 unless the zoom is known, and fill the nulls (u right, v down, original pixels):

   | Plane | Picks |
   |---|---|
   | `front_wall` | **horizontals**, two long level lines of the eave-side wall (the soffit line where siding meets the overhang, and the line where siding meets grade or foundation; a window head or a siding course also works), two points far apart on each. **verticals**, two plumb lines (the left corner trim, the door jamb, a downspout). **scale.px**, the four corners of the door leaf: bottom-left, bottom-right, top-right, top-left |
   | `garage_gable` | **horizontals**, two level lines on the gable wall (soffit/eave line at the gable corner, a siding course, the top of the garage door). **verticals**, two plumb lines (the visible corner trim, a door jamb). If a garage door is visible and clear of the van, use `mode: "reference"` with `object: garage_door_double` and its four corners instead |
   | measurements | **gable pitch**: two points on the visible rake (barge board), as far apart as the van allows; only the line's direction counts, they need not be the eave corner or the apex. **eave height**: foot of the wall, then the point straight above it where siding meets soffit. **wall length**: left wall corner to the right end of the visible wall, at one height. **front eave length**: both ends of the lower fascia edge. Delete any measurement you cannot pick; a laps scale check and the apex fraction are optional |

3. `python3 pm_photo.py marks office/picks/streetview_front_elevation.json photos/owner-streetview-2025-08.png`, open
   `photos/marks.png`, move any pick that is off its feature.
4. `python3 pm_photo.py measure office/picks/streetview_front_elevation.json` prints every value, its sigma, the desk
   value, z and `inside` / `outside` / `CONFLICT`. Then `python3 pm_photo.py report` rewrites `office/photo-obs.csv` and
   `office/PHOTO_REPORT.md`. Put `"measured": true` on the photo in `office/photos_manifest.json` and commit those
   files, never the image.
5. With six or more clear photo points that are also model points (`python3 pm_photo.py points` lists them: `eave5.a`,
   `rake11.b`, `ridge0.a`, ...) write `office/picks/match.json` (`{"photo_id": ..., "image": {"width": W, "height": H, "hfov_deg": 90}, "pairs": [{"px": [u, v], "model": "eave5.a"}, ...]}`)
   and run `python3 pm_photo.py match office/picks/match.json --image photos/owner-streetview-2025-08.png --refine-focal`.
   RMS over 5 px means a wrong pick or a wrong model. The overlay `photos/<id>_overlay.png` shows model edges on the photo.

What to expect (virtual photo of this layout, 2560 px wide, 90 deg field, door 50 px wide, tests in
`tests/test_measure.py`): pitch of a street-facing gable +-0.13 to 0.26 in 12 for 1.5 to 3 px of pick noise; wall length
+-0.5 to 0.9 ft on 31 ft; eave height +-0.3 to 0.4 ft. A gable seen end-on, a pick noise over 4 px or a door under 40 px
wide gives sigmas that say so. A 4-point door homography alone on a 31 ft wall is several times worse (the tests show it):
use the door only for scale.

## A walk-around of many photos (about 40, CPU only)

`python3 pm_photo.py ingest photos/walk --origin "owner phone walk-around" --licence "owner-supplied, own building" --source "owner phone"`
registers every image (size, EXIF date, sha256; GPS is not copied; `people_visible` stays null until someone looks, and
`pm_photo.py check` refuses a photo with people that is not blurred). One picks file per photo in `office/picks/`, then
`pm_photo.py measure-all` and `pm_photo.py report`; `office/photo-obs.csv` then holds one row per reading. Rows from photos
that share a reference object share its size error (the same door in 10 photos is not 10 independent doors): fuse them
with that in mind, or give the door's own measured size (`ref.width` / `ref.height` as `[metres, sigma]`) from one tape reading.

## Limits

* Rectification holds only for points on the reference plane. The fascia and barge board stand off it (corrected for
  lengths, a model term for pitch); the roof surface, the main ridge behind the front plane and anything far off the wall are
  not measurable from one level street photo.
* Focal length from a screenshot is a guess (field of view not stored): 10 % sigma by default, and only the vanishing,
  calibrated and overhang routes use it.
* Occlusion (van, trees) is handled by picking only what is visible; nothing is inferred behind it.

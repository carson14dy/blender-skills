# Screens lane reviews the data lane (claude/jobtools-data)

Reviewer: screens lane (claude/jobtools-ui). Read-only on the data branch; its three JSON files were copied in byte for byte
(`cmp` identical) and the page was re-tested with them. Checked on 2026-12-09 with public pages and the NOAA bulk files only.

## 1. Do the files match the formats the screens were built against?

No, and that is fine: they differ in names, not in meaning, and nothing needed a data-side change. The screens lane now reads both shapes
through one adapter (`js/jobtools-adapt.js`), with tests for each.

| File | Differences from the formats first agreed | How the screens read it |
|---|---|---|
| `safety.json` | A different shape from the sketch: `fallProtection.rules[]` and `setups[]` with `rise` tests (`lt`, `lte`, `gte`, `gt`), `crewDays.bands[]` with `riseMax`, `tearOffWeights.items[]` with `range`, `dumpsters.sizes[]` with `tonsTypical` and several `limits`, `ventilation.ratio {standard, reduced}`, `shingleWeather`, `pitchFactor` table. No ridge-vent or intake-vent unit data. | Mapped to the internal shape. The vent units (18 sq in per ft ridge, 9 per ft soffit) stay built in and labelled. Weights now carry their ranges, so the tear-off range reflects the sources disagreeing. The dumpster is planned on the lower `tonsTypical` figure (as the data lane's review asked) and a second line gives the size if the hauler includes the upper figure. The compounding extra-layer multiplier (1.5 per extra layer) is used as the file words it. |
| `code-sheet.json` | Statuses are `to-confirm` and `owner-entry` (hyphenated); a fact with nothing to say has the literal value `"to-confirm"`; `credits` are objects; `match.outsideCity`; a `labels` map giving each label a meaning. | Statuses become the three chips (confirmed, to confirm, you enter). The placeholder value is read as unknown. `outsideCity` areas apply only to a place with no city (or one marked outside). The file's own label meanings show on hover. |
| `storm-history.json` | `hail.maxIn`, events `{d, sizeIn, place}` and `{d, kt, type, place}`, `fromZones`, `notes[]`, `zoneSource`, `years` 2011 to 2025, 10 counties, no per-county label (one file-level `valueLabel`). | Names normalised. `fromZones` shows under each count ("185 of 185 placed through a forecast zone, so this runs high"), `notes[]` sit in an "About these counts" fold-out, zone places read "(forecast zone)", and the strip draws 15 years. |
| `weather-rules.json` | Not part of the screens lane's cards (plan tool 7). | Not read. |

Suggestion: put the final shapes in `handoffs/jobtools-mt/README.md` so the next reader does not need the chat history.

## 2. Spot-check of facts against their cited sources

Pages fetched with a plain request (no workaround for a refusal). 12 facts checked; "read" means the page text said it.

| # | Fact (area) | Result |
|---|---|---|
| 1 | State notice: "The 2024 codes are taking effect on the following September 26, 2026" (all MT areas) | Matches the Building Codes Program page. |
| 2 | Contractor licence is a licence now, registrations converted (all MT) | Matches the CCL page: "Construction Contractors that had an active Montana registration as of December 31, 2025, have been converted to the new license" (HB 239). This settles the plan's open question. |
| 3 | Minimum roof snow load 30 psf (all MT) | The snow-load page says it in capitals: "THE MINIMUM DESIGN ROOF SNOW LOAD AFTER ALLOWED REDUCTIONS SHALL BE 30 PSF", and "Snow loads shall be determined by the building official". The file marks it `to-confirm` / Draft; a read page supports `confirmed` / Measured. |
| 4 | Missoula County Building Division covers addresses outside the city limits | Matches: "responsible for ensuring the safety of structures within Missoula County but outside of Missoula city limits". |
| 5 | County phone 406-258-3701, option 1 | Matches. |
| 6 | County re-roof: "Schedule remote roof inspection" exists, rule not stated | Accurate description. |
| 7 | Helena ice and water barrier required: yes | The page says "Ice and Water Barrier Under-layment Required: Yes". The file has `to-confirm` / Draft because a helper read it; I read it too, so it could be `confirmed`. |
| 8 | Helena snow 30 psf, wind 106 mph | Matches the page ("f 3s 106 mph", "30 lbs psf minimum"). |
| 9 | Helena building division 406-447-8438 | Matches. |
| 10 | Helena IRC edition | The page says the city enforces the 2024 codes "beginning October 26, 2026"; the state says September 26, 2026. The file's note already says the page is inconsistent. Good. |
| 11 | Sioux Falls: re-roof permit `to-confirm` | Right to leave it open: the building-permits page says a permit is required for building work and "call 605-367-8670 if you are not sure"; it does not mention roofs. |
| 12 | IRC R905 items (double underlayment 2:12 to under 4:12, drip edge under the underlayment at eaves and over it at rakes, at most two layers) | Consistent with my reading of the 2021 IRC, but the ICC site refused our fetch, so not independently verified. |

Not checkable from here: ARM 24.301.154 on Justia (403), the City of Missoula pages (connection failed), Bozeman (403), Kalispell (empty shell page).
I did not try to get around any of these.

Useful extra from the Missoula County page, not in the file: "Structures built within Missoula County must be able to withstand wind gusts of up to 105 mph for a three-second duration", and "Snowload requirements differ throughout the county" (look up by latitude and longitude on the county GIS map). A `confirmed` county design-gust fact (105 mph, 3-second) would give the owner a check on the number they paste from the ASCE tool.

## 3. Spot-check of storm events against NOAA

Source files downloaded from the NCEI bulk folder named in the file (`StormEvents_details-ftp_v1.0_dYYYY_c…csv.gz`, the same `c` dates the file lists).

- 34 listed events (hail and thunderstorm wind, 2013, 2022, 2024, 2025, Missoula and Minnehaha) were looked up by date, place and size or speed: 34 of 34 match exactly.
- Hail: per-year counts equal the county rows in the NOAA files for all 15 years in both counties (Missoula 36, Minnehaha 153), and the largest hail matches (Missoula 2.5 in, Frenchtown, 2022-07-08; Minnehaha 3.5 in, Renner, 2021-08-05).
- Wind: the county-row events (Missoula 34, Minnehaha 150) equal `count - fromZones` in the file for both counties, so the zone mapping adds exactly what it says.

## 4. Implausible or misleading values

1. **Missoula County `wind.maxKt` 109 kt (125 mph).** It is a real NOAA record but not a valley wind: it is the zone event "BITTERROOT / SAPPHIRE MOUNTAINS" of 2021-01-13 (109 kt measured gust, from a mountain station). The strongest event reported at a named place in the county is 80 kt (92 mph), Missoula, 2012-04-26. The file's notes warn about this, and the screen shows the zone caveat, but a roofer will read "strongest 125 mph". Suggest adding `maxKtPlace` (largest among non-zone events) and showing both.
2. **Winter counts are zone counts only** (185 of 185 for Missoula): the notes say so, and the screen repeats it. Treat them as "winter storm days touching the county", not events at the house.
3. The `ventilation` text says a vapour retarder "of 1 perm or less" allows 1/300. From memory the 2021 IRC wording is a Class I or II vapor retarder in climate zones 6 to 8 (Missoula is zone 6); the file's own note says the text was written from memory because the ICC site refused the fetch. I could not verify it either, so it stays Draft.
4. Hail 3.5 in at Renner SD and 2.5 in at Frenchtown MT are plausible and match the source. No snow-load value looks wrong: the only one is the state minimum of 30 psf, which the page confirms.
5. `fetched_at` is the build day for facts that a helper read; two facts that I read myself (3 and 7 above) could be upgraded.

## 5. What the screens changed after the data lane's cross-review

The cross-review (handoffs/reviews/data-reviews-ui.md on the data branch) listed the same key mismatches found here; all are handled by `js/jobtools-adapt.js`.
Its three further points are also in: the weight range per square widens the tear-off range and the rain factor adds a wet weight; a balanced
attic (1/300) holds the top share to 40 to 50% (the 40%-intake choice is disabled, a stored one is held to 50/50, and a note names the vapor-retarder route
as to confirm); and a non-blocking note appears when more layers are entered than the code sheet's `max_layers` fact. Dumpsters are planned on
the lower included weight. The Owens Corning 40 F cold-weather line is shown in the crew card. All four real JSON files (including `weather-rules.json`,
which the screens do not read) are in `catalog/jobtools/`, byte for byte the data lane's.

## 6. Page results with the real files

`node run_all.js jobtools` (91+ checks: every card for both houses, no NaN / undefined / [object Object], every owner-entry fact has an input box, every fact
with a value shows it, entries saved and reopened, presentation mode with no `$`, no request outside the site, layout and screenshots at desktop and phone
width in light and dark) passes with `failed: []` and `errors: []` on the real files. The final numbers are in the screens lane's step 5 report.

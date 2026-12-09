# Data lane reviews the screens lane (branch `claude/jobtools-ui`, head `ca35dd1`, step 4)

Reviewer: Worker A (data). Read-only: nothing on their branch was edited. Date of review: 2026-12-09.

Method: I extracted their `site/js` and `houses/index.json` with `git archive` into scratch, then ran their own `jobtools-math.js` under node 22 against my real files in `catalog/jobtools/` (`safety.json`, `code-sheet.json`, `storm-history.json`). Probe scripts were run from the scratchpad, not committed. Line numbers are in their files at `ca35dd1`.

## Verdict

The screens were built against stand-in fixtures in an older shape, and **with my real files most of the data silently falls back or breaks**. Their arithmetic is right: with a key adapter every calculation I checked matches a hand calculation (see "Maths checked"). The fixes are key renames, not logic. Their tests pass only because the fixtures share their shape.

Hard breaks on real data (a number or fact shows wrong, NaN, or is lost):

1. Ventilation ratio becomes NaN (`jobtools-math.js:110`, `:254`).
2. Owner-entry facts (ground snow load, design wind speed) lose their input boxes (`jobtools-math.js:293`, `:320`; `jobtools-code.js:34`, `:36`).
3. Storm "Largest hail" always reads "unknown" and recent events have no dates (`jobtools-code.js:110`, `jobtools-math.js:362-364`).
4. Credits print as "[object Object]" (`jobtools.js:124-125` with `jobtools-ui.js:15`).
5. Safety setups, citations, crew rates, tear-off weights and dumpsters are all ignored; the built-in Illustrative defaults are shown instead (`jobtools-math.js:106-113`).

## 1. Key mismatches, exactly

Format: file:line, expected (their key), found (my key), what the screen does today.

### safety.json

| # | File:line | Expected key (theirs) | Found key (mine) | Effect with my real file |
|---|---|---|---|---|
| S1 | jobtools-math.js:106 (SAFETY_DEFAULTS.fallProtection), used jobtools-crew.js:59 | `fallProtection.triggerFt` | `fallProtection.thresholdFt` | Falls back to default 6, correct by luck |
| S2 | jobtools-math.js:106, used jobtools-crew.js:53, :55, math :163-167 | `fallProtection.steepOver` | `fallProtection.slope.steepOverRiseIn12` (also `slope.lowSlopeMaxRiseIn12`) | Default 4, correct by luck |
| S3 | jobtools-math.js:106, used jobtools-crew.js:60-62 | `fallProtection.citations[{id,text,url}]` | `fallProtection.rules[{id,cite,title,text,url,source,status,valueLabel,fetched_at,note}]` | "Rules cited (0)", the card hides. My four quoted OSHA rules never show. `id` there is `b13`/`steep`/`low`/`k`; the printable id is `"29 CFR " + cite` |
| S4 | jobtools-math.js:106, :138-141, :163-170 | `fallProtection.bands[{maxPitch,class,setup,valueLabel}]`, ascending, last `maxPitch: null` | `fallProtection.setups[{id,label,rise:{lt\|gte\|lte\|gt},setup,valueLabel,note}]` | One default band, text "No setup text in the data file". My setup text never shows |
| S5 | jobtools-math.js:107, used jobtools-crew.js:29, :65-66 | top-level `crew` | top-level `crewDays` | Defaults (15 / 12 squares per day, one band) used |
| S6 | jobtools-math.js:107, used crew.js:66, :76, :84 | `crew.referenceCrew` | `crewDays.crewSize` | Default 4, same by luck |
| S7 | jobtools-math.js:107, :181; crew.js:34 | `crew.bands[{maxPitch,tearOffSqPerDay,installSqPerDay}]` | `crewDays.bands[{id,label,riseMin?,riseMax?,tearOff,install}]` | My 30/25, 22/18, 15/12 are not used |
| S8 | jobtools-math.js:107, :198; crew.js:66, :74 | `crew.extraLayerFactor` = added fraction (0.5 means +50%, formula `1 + extra*factor`) | `crewDays.extraLayer.tearOffFactor` = multiplier 1.5 | If the screens read my 1.5 as theirs, one extra layer gives x2.5 and the text says "adds 150%". Map as `tearOffFactor - 1` |
| S9 | jobtools-math.js:108, used jobtools-calc.js:86, :90 | `tearOff.weightsLbPerSq{threeTab,architectural,shake,underlayment}` (numbers) | `tearOffWeights.items[{id,label,value,unit,valueLabel,source,note,range:[lo,hi]}]`, ids `asphalt-3tab`, `asphalt-architectural`, `wood-shake`, `underlayment` | Defaults 240/320/400/20 lb per square used |
| S10 | jobtools-math.js:108, jobtools-calc.js:101 | `tearOff.sources[0].name`, `tearOff.valueLabel` | per-item `source{name,url}` and `valueLabel` | Source line blank; label "Illustrative" instead of my "Inferred" |
| S11 | jobtools-math.js:109, jobtools-calc.js:91, :97; math :282 | `dumpsters[{yd,maxTons,valueLabel}]` (an array) | `dumpsters.sizes[{yards,tonsTypical:[lo,hi],valueLabel,limits[]}]` (an object) | The merge keeps the default array; every job gets "20 yd, 4 tons" |
| S12 | jobtools-math.js:110, :252-254, jobtools-calc.js:64 | `ventilation.ratio` (number 150) and `ventilation.balancedRatio` (300) | `ventilation.ratio{standard:150,reduced:300}` (an object); no `balancedRatio` | `ratio` becomes an object, so `a / r * 144` is **NaN** (verified: `ventilation(1500 sq ft)` returns NaN) |
| S13 | jobtools-math.js:110-112, jobtools-calc.js:64, :68, :76-77 | `ventilation.units.ridge/intake{label,nfaPerFt,lengthFt}` | not in my file | Their Illustrative defaults used (18 and 9 sq in per ft). Fine, but unsourced by me. The `valueLabel` chips say Illustrative, which is honest |
| S14 | jobtools-math.js:110, jobtools-calc.js:80 | `ventilation.citation{id,url,text}` | `ventilation.cite`, `.rule`, `.reducedRule`, `.source{name,url}`, `.status` | No citation line; my 1/300 exceptions never show |
| S15 | jobtools-math.js:113 | `sealing{minF,source,valueLabel}` | `shingleWeather{coldWeatherBelowF,quotes[],summary,...}` | `sealing` is not used by any card, so the Owens Corning quotes are not on screen at all |
| S16 | jobtools.js:124-125 | `credits` = array of strings | `credits` = array of `{name,url,use}` (all four files) | `el('p', {}, obj)` goes through `String(c)` (jobtools-ui.js:15) and prints `[object Object]` |
| S17 | not read anywhere | `pitchFactor.table`, `ventilation.formula`, `dumpsters[].limits`, `tearOffWeights.wetFactor`, `max_layers` | my data | Not used. Optional (see 3) |

### code-sheet.json

| # | File:line | Expected | Found | Effect |
|---|---|---|---|---|
| C1 | jobtools-math.js:293, :320; jobtools-code.js:5-6, :34, :36 | `status` values `'confirmed'`, `'to confirm'` (space), `'you enter'` | `'confirmed'`, `'to-confirm'` (hyphen), `'owner-entry'` | `'to-confirm'` falls into the "anything else is to confirm" branch and happens to look right. **`'owner-entry'` is also treated as "to confirm"**: no number box, no "unknown: not entered", just "unknown". Ground snow load and design wind speed cannot be entered |
| C2 | jobtools-math.js:301-316 | `match` keys state, countyFips, county, city all must equal the house | same keys plus `outsideCity: true` on `missoula-county` | The extra key is ignored, so the Missoula office house (inside the city) is shown **two areas**: City of Missoula and "Missoula County (outside city limits)". The county card then says its office handles buildings "outside city limits" under a city address |
| C3 | jobtools-code.js:7, math:83 | house has `city, county, state, countyFips` | `houses/index.json` has them for both houses (verified) | OK. Both houses match: Sioux Falls to `sioux-falls`; the office to `missoula-city` and `missoula-county` |
| C4 | jobtools-code.js:30-44 | fact `key,label,value,unit,note,source{name,url},fetched_at,valueLabel` | same | OK. Display text: `30 psf`, `2 layers`, strings unchanged |
| C5 | jobtools.js:125 | `credits` strings | objects | see S16 |

### storm-history.json

| # | File:line | Expected | Found | Effect |
|---|---|---|---|---|
| T1 | jobtools-code.js:110 | `hail.maxSizeIn` | `hail.maxIn` | "Largest hail" always "unknown" (verified: `maxSizeIn` is undefined for Missoula, `maxIn` is 2.5) |
| T2 | jobtools-math.js:362-364 (sort :365), jobtools-code.js:118 | event `date` | event `d` | Dates blank and the sort `String(b.date)` compares "undefined", so events are not newest-first |
| T3 | jobtools-math.js:362 | hail event `{date,sizeIn,place}` | `{d,sizeIn,place}` | size and place OK |
| T4 | jobtools-math.js:363 | wind `{date,kt,place}` (also reads `mph`) | `{d,kt,type:"TSTM"|"HIGH",place}` | kt and place OK; `type` ignored |
| T5 | jobtools-math.js:364 | winter `{date,place}` | `{d,type,place}` | text is the fixed "winter storm"; `type` (Winter Storm / Heavy Snow) is not shown |
| T6 | jobtools-code.js:107-112 | `wind.maxKt`, `*.count`, `winter.count` | same | OK |
| T7 | jobtools-math.js:345-357, jobtools-code.js:113 | `byYear{"yyyy":{hail,wind,winter}}`, `years[y0,y1]` | same | OK (verified `2011: hail 3, wind 5, winter 20` for Missoula) |
| T8 | jobtools-code.js:102, :120 | `valueLabel`, `source{name,url,fetched_at}` | same | OK |
| T9 | not read | `hail/wind/winter.fromZones`, top-level `notes[]` | my data | Not shown, but it matters: winter counts include zone events counted once per storm, day and type in every county the zone touches, so they run high. The card says "County counts, not this roof" but not that. Show `notes[]` or at least the zone caveat |
| T10 | jobtools-math.js:363 | kt to mph x 1.15078 | gusts in knots | OK. Note a zone-based max gust can be a mountain-top gauge (my `notes`); not shown |

## 2. Does each fact shown match my source (value, unit, status, label)?

With my real files, for the facts that do reach the screen:

- **Code sheet facts** show the right value and unit, my `source` link and `fetched_at`, and my `valueLabel` (`factValue` takes `f.valueLabel` when it is one of the four labels). Checked in node: `irc_edition` text, `permit_office` text and label `Draft` come through unchanged.
- **Status chips:** `confirmed` correct. `to-confirm` shown as "to confirm" correct by accident (C1). `owner-entry` wrong (C1): shown as "to confirm" with value unknown instead of "you enter" with an input.
- **Which areas show:** wrong for a city address (C2).
- **Fall protection:** the screen cites nothing and shows the default setup text instead of mine (S3, S4). The class line "Steep (over 4/12) / Low slope (4/12 or less)" matches OSHA and my `rules` (4 in 12 is low-slope).
- **Labels:** the tear-off, dumpster and ventilation lines carry "Illustrative" (their defaults) instead of my "Inferred"/"Draft" because the defaults win (S9-S14).

Their fixtures also cite `1926.501(b)(10)` and `(b)(11)` for the roof classes. Both are real OSHA paragraphs (low-slope and steep roofing work) but the owner's brief and my data use `(b)(13)` residential, which governs a house re-roof. Once my `rules` are mapped, the card will cite (b)(13), 500(b) steep/low and 502(k).

## 3. The maths, checked with a key adapter

I wrote a throwaway adapter in the scratchpad (not committed) that maps my keys to theirs and ran their functions. Results match hand calculation:

- **Crew-days:** 24 sq at 6/12, one layer: tear 24/30 = 0.80, install 24/25 = 0.96, total 1.76 crew-days; range 1.60 to 2.64 (the high end moves part of the roof into the 7 to 9 band). One extra layer: 0.80 x 1.5 = 1.20, provided `extraLayerFactor = tearOffFactor - 1 = 0.5` (S8).
- **Ventilation:** 1,500 sq ft attic: 1500/150 x 144 = 1,440 sq in (ratio 1/150); 720 sq in at 1/300. Their formula is correct once `ratio` is a number (S12).
- **Tear-off weight:** 24 sq architectural, one layer: 24 x (300 + 10) / 2000 = 3.72 tons. With my dumpster limits and `maxTons = tonsTypical[0]` (10 yd 1, 20 yd 2, 30 yd 2, 40 yd 4 tons) it picks one 40-yard can; with the upper figure it picks one 30-yard. Recommend the lower figure for the plan and "up to" the upper figure, and keep my note that many haulers refuse shingles in 30 and 40 yard cans.
- **Fall protection bands:** use `maxPitch` = 3.9999 for `rise lt 4` and 7 for `lte 7`, null for the last. Their band test is `pitch <= maxPitch`; with `maxPitch: 4` exactly 4/12 would take the low setup, but my table puts 4/12 in the middle band (OSHA still calls 4/12 low-slope, which their `faceClass` does correctly). Crew bands: `maxPitch` 6, 9, null from `riseMax`; their "up to / over" names are fine, or use my `label`.

Rules their screens should honour from my files, not yet in the code:

1. **Weight uncertainty.** My weights carry `range:[lo,hi]` (architectural 230 to 430, 3-tab 150 to 250, shake 150 to 550 lb per square) because the public sources disagree widely. The tear-off card shows only the roof-area ± (`jobtools-math.js:268-277`); the weight spread is far larger. The owner rule says to show ± where a number has uncertainty. Suggest also showing the range from `range` (tons low to high) and sizing the dumpster to the high end.
2. **Balanced attic.** With "Balanced attic (1/300)" ticked the IRC exception needs 40 to 50 percent of the required area at the upper vents (my `reducedRule`, to-confirm). Their selector offers 60 percent exhaust (`jobtools-calc.js:21-22`) which breaks that exception. A non-blocking hint is enough. The other 1/300 route (vapour retarder, 1 perm or less) is not mentioned.
3. **Layers.** The layers boxes allow 1 to 4 (`jobtools-crew.js:12`, `jobtools-calc.js:29`). My `max_layers` fact (2, R908.3.1.1, to-confirm) is a good place for a non-blocking note when the box exceeds 2.
4. **Unused content worth showing:** the Owens Corning cold-weather lines (`shingleWeather.quotes`, 40 F) and the `ventilation.rule`/`reducedRule` text. I did not find a weather card on the branch (my `weather-rules.json` is not loaded, which is fine for now).

## 4. Suggested fix, in the order I would do it

Keep my formats as the contract (the coordinator accepted them) and write one `normalizeSafety` adapter plus four small edits:

1. `normalizeSafety` (jobtools-math.js:126): accept my shape and map as in the S-table; keep the defaults only where my file lacks a key. Make `ventilation.ratio`/`balancedRatio` numbers (S12), `dumpsters` an array `{yd: yards, maxTons: tonsTypical[0], upTons: tonsTypical[1]}` (S11), and `credits` strings from `name` + `use` (S16, also for code and storm).
2. `FACT_STATUSES` (jobtools-math.js:293): use `'confirmed' | 'to-confirm' | 'owner-entry'` internally and show "to confirm" / "you enter" as chip text only (C1).
3. `matchAreas`: skip an area with `match.outsideCity` when another matched area has a `city` (C2).
4. Storm: read `hail.maxIn`, event `d` (T1, T2, T5); show `notes[]` (T9).
5. Replace their stand-in fixtures with copies of my real files so the node tests exercise the real shape.

If it is easier on their side, tell me and I will add alias keys to my JSON (for example `fallProtection.bands`, `crew`, `dumpsters[]` with `yd`/`maxTons`, `maxSizeIn`, `date`) instead; that adds a few KB to the files, well inside the budget (85 KB used of 150 KB).

## 5. What is fine

- Loader URLs: `catalog/jobtools/safety.json`, `code-sheet.json`, `storm-history.json` exist at those paths; every file load is tolerant of a miss (`jobtools.js:20`).
- County lookup by FIPS then name and state (`stormCounty`) works on my data.
- `stormSeries`/strip: reads `byYear`, `years` as I wrote them; a year with no entry is shown as missing, not 0.
- Unknown is never zero in `withPm`, `fmt`, `factValue`.
- Fall-protection class logic matches OSHA (steep over 4 in 12).
- The page fetches same-origin shipped files like the existing supplier catalog; I did not run the page in the artifact viewer.

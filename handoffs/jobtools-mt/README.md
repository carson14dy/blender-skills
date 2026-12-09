# Job tools data (Phase 4, data lane)

Python builders and JSON for four job tools of the private contractor app (plan section 5, tools 6, 7, 8, 10).
The screens read the JSON in `handoffs/studio-lab/site/catalog/jobtools/`; nothing here edits JavaScript, HTML or CSS.
The site makes no runtime network calls, so everything live (the forecast) is written by a scheduled task, never fetched by the page.

| File (site/catalog/jobtools/) | Tool | Size | Builder |
|---|---|---|---|
| `code-sheet.json` | 6. Code sheet by area | 34 KB | `scripts/build_code_sheet.py` |
| `storm-history.json` | 10. Storm, hail and wind history | 31 KB | `scripts/build_storm_history.py` |
| `safety.json` | 8. Fall protection, crew-days, weights, dumpsters, ventilation, pitch factor, shingle cold weather | 16 KB | `scripts/build_safety.py` |
| `weather-rules.json` | 7. Weather window rules | 5 KB | `scripts/build_weather_rules.py` |

Total 85 KB (budget 150 KB). `scripts/nws_forecast.py` makes the forecast file (about 13 KB for 7 days) outside the site.

## Rules kept

- Public data only, no secrets, no emails, no person names, no customer addresses. No street addresses at all in these files.
- No calls, emails or forms. Bot walls were not worked around: hosts that refuse scripts are named below and their facts are `to-confirm`.
- Every value has one label: `Draft`, `Inferred`, `Measured` or `Illustrative`. Unknown is `null` with a note saying why, never 0.
  Where sources disagree the value carries `range: [lo, hi]`.
- Every fact or value carries `source {name, url}` and `fetched_at`; every file has `credits`.
- Warnings never block: nothing here stops a job, it only labels hours or facts.

Label meanings used here: **Measured** = read directly from the official page or the maker's document; **Draft** = official source named but not read word for word by us (or stated indirectly);
**Inferred** = third-party pages or sources that disagree; **Illustrative** = an example default the owner replaces.

## Refresh commands

Run from `handoffs/jobtools-mt/`. All builders run offline from `cache/` (git-ignored) except where marked.

```
python3 -I scripts/build_storm_history.py --fetch   # network: NCEI csv.gz for 2011-2025 plus the NWS zone-county file into cache/
python3 -I scripts/build_safety.py --fetch          # network: eCFR xml and Owens Corning PDFs into cache/ (used by the quote tests)
python3 -I scripts/build_all.py                     # rebuild all four JSON files and check the 150 KB budget (no network)
python3 -I -m unittest discover -s tests            # 39 tests, all offline, from small fixtures
python3 -I scripts/nws_forecast.py LAT LON --out forecast.json    # network: NWS points + hourly, scored against weather-rules.json
python3 -I scripts/nws_forecast.py --points P.json --hourly H.json  # same, from saved answers (offline)
```

The storm years are 2011 to 2025, the last 15 full years as of the 2026-12 build. Edit `Y0, Y1` in `build_storm_history.py` to move the window.
Set `JT_TODAY=YYYY-MM-DD` to stamp `fetched_at` on a rebuild.

## Sources

- Code sheet: Montana DLI Building Codes Program and Construction Contractor License pages; Missoula County Building Division; City of Missoula, Helena, Kalispell, Bozeman and Sioux Falls permit pages; ARM 24.301.154; ASCE 7 Hazard Tool; ICC IRC 2021.
- Storm history: NOAA NCEI Storm Events Database bulk CSV (public domain), NWS zone-county correlation file.
- Safety: eCFR 29 CFR 1926.500, .501, .502 (text as of the 2024-12-31 version request); Owens Corning cold-weather bulletin TB-10022497 and the Oakridge installation instructions; IKO, dumpsters.com, Budget Dumpster and GAF pages for weights and dumpster limits; ICC IRC R806.2.
- Weather: Owens Corning bulletin (40 F line); National Weather Service API (`api.weather.gov`, public domain, generic User-Agent, no key).

## What is confirmed and what is to-confirm

Code sheet, `status` per fact (every area also has two `owner-entry` facts):

- **confirmed (read by us):** Missoula County Building Division handles permits outside city limits; Missoula County's stated design wind gust of 105 mph (3-second, fact `county_design_gust`, county area only); the state minimum roof snow load of 30 psf (state Snow Load Information page, all Montana areas); the state banner "The 2024 codes are taking effect on the following September 26, 2026"; the state page is the Construction Contractor **License** (CCL) Program.
- **to-confirm:** every other fact, including IRC edition per area, ice barrier, re-roof permit and the city permit offices.
  - State IRC edition: ARM 24.301.154 incorporated the 2021 IRC; the state page now says 2024 codes take effect 26 Sep 2026. Ask which edition a permit is reviewed under.
  - Missoula city: pages returned 503 when read, so office, permit rule and ice barrier are not confirmed.
  - Helena and Sioux Falls pages were read only by a fetch helper (and Helena's by the screens lane); our own scripted fetch of Helena gets 403, so Helena's ice-barrier "yes" stays to-confirm. Helena's own dates for the IRC edition are inconsistent.
  - Bozeman (403), Lewis and Clark County (403), ICC (403), Sioux Falls (403 to scripts) and Flathead County (503) were not read by us. Their facts come from search-result snippets.
  - Underlayment, drip edge and max layers (IRC R905, R908) and attic ventilation (R806.2) are model-code text from memory, because the ICC site refused our fetch.
  - Gallatin County's building office outside Bozeman and Lewis and Clark County's office outside Helena were not found.
- **owner-entry:** ground snow load and design wind speed for every area (`value: null`; paste them once from the ASCE 7 Hazard Tool).

Safety: the three OSHA rules (`b13`, `steep`/`low`, `k`) and the Owens Corning cold-weather lines are Measured and quoted word for word (the tests re-check them against the cache when it exists).
Pitch to setup table and crew-day rates are Illustrative. Tear-off weights and dumpster limits are Inferred ranges from public pages that disagree; weigh a real load and replace them.

Weather rules: only the 40 F shingle line is from a maker. All other thresholds are Illustrative.

## Formats

See `scripts/` docstrings and the tests. Short form:

- `code-sheet.json`: `{version, generated_at, areas:[{id, name, state, match:{city?, county, countyFips, state, outsideCity?}, facts:[{key, label, value, unit, status, valueLabel, source:{name,url}, fetched_at, note}]}], credits, labels}`
- `storm-history.json`: `{version, source, zoneSource, valueLabel, years:[y0,y1], files, counties:[{fips, name, state, hail:{count, fromZones, maxIn, recent:[{d,sizeIn,place}]}, wind:{count, fromZones, maxKt, maxKtEvent:{d,place,zone}, maxKtPlace, maxKtPlaceEvent:{d,place}, recent:[{d,kt,type,place}]}, winter:{count, fromZones, recent:[{d,type,place}]}, byYear:{year:{hail,wind,winter}}}], notes, credits}`
- `safety.json`: `{version, generated_at, fallProtection, crewDays, tearOffWeights, dumpsters, ventilation, pitchFactor, shingleWeather, credits}`
- `weather-rules.json`: `{version, generated_at, rules:[{id, label, op, threshold, unit, effect, valueLabel, status, source, fetched_at, note}], scoring, credits}`
- `nws_forecast.py` output: `{version, fetched_at, generated_at, source, grid, location, valueLabel, note, days:[{date, workable, marginal, noGo, bestRunHours, bestRunStart, verdict}], hours:[{t, score, why, tempF, windMph, pop, text}], credits}`

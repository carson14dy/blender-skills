# Job tools tab

The **Job tools** tab holds five cards that read the open house, and customer presentation mode. Plan: "Private contractor app plan.md",
section 5, tools 6, 8, 9, 10, 11 and 14.

## Files (site: `handoffs/studio-lab/site/`)

| File | What it holds |
|---|---|
| `js/jobtools-adapt.js` | Reads the data lane's real file shapes (and the first stand-in shapes) into one internal shape: statuses, credits, setups with rise tests, crew bands, weights with ranges, dumpsters, storm field names. Pure, tested. |
| `js/jobtools-math.js` | All arithmetic, no DOM and no three.js: the house object, labels, fall class, crew-days, pitch factor, ventilation, tear-off weight, dumpsters, code-area matching, storm series, daylight, the presentation hash. Tested by `scripts/test/jobtools.test.mjs`. |
| `js/jobtools.js` | The tab: loads the data files, builds the house object from the studio's parts, draws the cards, saves and loads the owner's entries. |
| `js/jobtools-crew.js`, `-calc.js`, `-code.js`, `-daylight.js` | One file per card (code.js holds the code sheet and the storm history). |
| `js/jobtools-present.js` | Presentation mode. |
| `js/jobtools-ui.js` | Small DOM helpers (`el`, chips, number formatting). |
| `css/jobtools.css` | Styles, including `body.presenting`. |
| `catalog/jobtools/safety.json`, `code-sheet.json`, `storm-history.json` | The data lane's real files (`weather-rules.json` is theirs for a later tool; the screens do not read it). Every file and every key is optional. A file with `"fixture": true` makes the card say it is a stand-in. The first stand-in shapes live in `scripts/test/fixtures/jobtools/` and stay under test. |

Hooks in shared files, kept small: `index.html` (css link, the `jobs` tab button and pane), `js/app.js` (import, `createJobTools` + `init`, one
line in `updateChips`, `jobtools` in `projectState` and `applyProjectState`), `js/project-file.js` (`jobtools` key in `buildProject`).

## Rules the cards follow

- Every value carries one of four labels: **Measured, Inferred, Draft, Illustrative**. A number built from several inputs carries the weakest.
  A house is Measured (Sioux Falls test house, field-confirmed), Inferred (desk estimate) or Illustrative (a sample house).
  The owner's own crew rates become Measured; calculator inputs typed in are Draft; the data files' defaults say what they are.
- Only Measured quantities get prices. The job tools show no prices at all.
- Every number derived from the roof shows a ±: desk estimate about 9% area and 1/12 pitch (the file's own range when it has one);
  field-confirmed uses its own range (3% and 1/4 in 12 until `measure.js` supplies one); the Sioux Falls house uses its model-fit sigma.
- Unknown is `null` and shows as "unknown"; it is never 0.
- Warnings (a ± that crosses 4/12, a short ridge) never block and never need acknowledging.
- Sources and data credits are on screen, in each card and at the foot of the tab.

## Saved in the project file (`project.jobtools`)

`{ version: 1, crew: { size, layers, rates: { "<band>": { tear, install } } }, calc: { rise, atticFt2, balanced, intakeShare, shingle, layers },
areas: { "<areaId>": { "<factKey>": number } } }`. Ground snow load and wind speed (code-sheet facts with status `you enter`) go in `areas`.

## Presentation mode

`#present=1` (with `&view=before` for the existing roof) in the URL hash; Esc or the Exit button leaves. Everything it hides is hidden by
CSS (`body.presenting`), so it can be switched off again without reloading. It shows "Estimate only" and the house's data credits.

## Tests

`node --test scripts/test/jobtools.test.mjs` for the maths; `node run_all.js jobtools` for the page (all cards for both houses, entries
saved and reopened, presentation mode with no `$`, no request outside the site, missing data files, layout and screenshots at desktop and
phone width in light and dark).

# Roof history lane (Rooftec office, 2238 42nd St, Missoula)

Independent retrace of the office roof on every reachable aerial epoch, a timeline of roof changes, and a reconciliation into a
consensus outline. Branch `claude/roof-history`. Public data only; imagery is never committed (traces, numbers and small crops are).

| Path | What |
|---|---|
| `scripts/edgefit.py` | whole-edge sub-pixel straight-line fits (profile edge or thin-line centre, robust, standard errors) |
| `scripts/fit_epoch.py` | runs a spec of rough edges on one epoch image, writes fitted lines and vertices |
| `scripts/geo.py` | mosaic px <-> local metres <-> EPSG:6514 (numpy only, the measure lane's datum-shift convention) |
| `scripts/dsm_planes.py`, `dsm_heights.py` | roof planes and edge heights above ground from the 2019 state 3-ft DSM/DTM (copies in `office/inputs/`) |
| `scripts/outline.py`, `build_trace.py` | lines -> vertices, lengths, area, Monte Carlo uncertainty (fit, edge definition, lean) -> GeoJSON |
| `office/traces/*.geojson` | one trace per epoch, **EPSG:6514** (NAD83(2011) / Montana, metres) |
| `office/lines/` | rough-edge specs, fitted lines, outline configs |
| `scripts/lean.py`, `reconcile.py`, `answers.py`, `compare.py`, `dsm_edges.py`, `export_edge_fits.py` | relative registration + lean per epoch, consensus, the four disputed points, comparison with other outlines and the lidar, per-edge export |
| `scripts/wayback.py`, `auto_spec.py`, `timeline_measure.py`, `sunpos.py` | Wayback tiles, rough-edge specs for another image, roof colour / leaf / contact sheet, sun position and shadow-to-sun |
| `scripts/edge_reading.py` | gutter lip vs roof edge reading of each fitted line (`office/edge_reading_*.json`) |
| `office/penetrations.json` | chimney and vent plan positions per epoch |
| `office/timeline.md`, `reconcile.md`, `consensus.geojson`, `edge_fits.json` | the deliverables |
| `tests/` | offline tests (`python3 -m pytest -q tests`) |

Fetching imagery for a rerun: `handoffs/alt-sources/scripts/fetch_aerials.py` (other branch) or `scripts/fetch_tiles.py` here; tiles go to the git-ignored `cache/`.

Labels: every quantity here is **Draft** (one epoch, not cross-checked) or **Inferred** (reconciled across epochs). Nothing is **Measured**
(that needs a tape on the roof) and nothing is priced. Credits: City of Missoula aerials 2020, 2023, 2026; Montana State Library lidar 2019.

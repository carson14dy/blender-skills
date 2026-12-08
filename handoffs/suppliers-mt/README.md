# Missoula supplier data (step 1 of the supplier directory)

- `suppliers.json` is the result: 84 suppliers within 100 straight-line miles of downtown Missoula, 27 centre points,
  distances (straight, road, drive time) from every centre, city limits, tiers, trust grades, delivery placeholders.
- `suppliers-step1.json` is the first 20-branch list. `data/verified_*.json` are the per-branch checks for the other
  64 (evidence URLs, confidence, roofing stock). `data/overrides.json` holds hand fixes and published delivery notes.
- `logos/` originals, `logos-web/` served copies (png, jpg, svg only, rasters at most 96 px high, about 280 KB),
  `logo-sheet.png` a contact sheet of every logo.
- `cache/` every web answer (Census geocoder, TIGERweb BAS 2026 places, OSRM, one Valhalla spot check).

Rebuild: `python3 -I scripts/build_suppliers.py && python3 -I scripts/check_suppliers.py` (no network needed while the
cache is complete). Logos: `scripts/make_logos.py`, `scripts/render_logos.js`.

Rules kept: public pages only, no calls or emails, no bot walls bypassed. `lowes.com`, `acehardware.com` and
`homedepot.com` branch pages refuse scripts, so those branches rest on locator mirrors and search snippets and are graded
"medium". Logos are trademarks kept only to identify each supplier.

# Sun and solar feature

Data is built ahead of time by Python (the artifact's content security policy stops the page from calling
any other website); the page computes everything else in the browser. UI home: the **Sun** section of the
Project tab (the studio's own sun controls already live there and the sun lights the main 3D view).

## Step 1 - exact location: `scripts/sun/locate.py`

```bash
python3 .claude/skills/roof-studio-lab/scripts/sun/locate.py --house-id 1601-s-discovery-ave --keep-address \
  --address "1601 S Discovery Ave, Sioux Falls, SD 57106" --site handoffs/studio-lab/site \
  --check-site-json handoffs/studio-lab/site/lab/data/site.json
```

Writes `lab/data/sun-<house-id>.json`: lat, lon, ground elevation (NAVD88 m), IANA time zone, UTC offsets in
January and July, the sources with licences, and a cross-check against `site.json`.

- Geocoder: US Census (public domain). It interpolates along the street's address range, so the point is
  10-50 m off the building and no accuracy figure is published; the demo house is 28 m from the surveyed
  origin, which moves the sun by under 0.001 degrees. Use `--lat/--lon` when a better point is known.
- Elevation: USGS EPQS (public domain), 1 m 3DEP DEM. At a street-side geocode point it can differ by
  about 0.5 m from the building origin; irrelevant for sun angles.
- Time zone: `timezonefinder` (MIT, offline) when installed, else a fixed table for SD, ND and MT
  (Missoula is America/Denver). Pass `--tz` for anywhere else.
- Privacy: the address is written to the JSON only with `--keep-address` (demo house only). The Census
  service does receive the address, so run it for a customer only with their consent, and never commit
  that customer's output.
- Polite: 3 requests per house, 1 s apart, cached in `$LAB_CACHE/sun`. No keys.

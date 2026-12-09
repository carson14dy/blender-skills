# Open the supplier map in GeoLibre

GeoLibre (https://geolibre.app, MIT, github.com/opengeos/GeoLibre) brings its own live satellite basemaps and tools; the lab itself
cannot fetch outside tiles. Files here, built by `scripts/export_geolibre.py`:

- `missoula-suppliers.geolibre.json`: a GeoLibre project (schema `.geolibre.json`, version 0.2.0 of `@geolibre/core` 3.13.0):
  radius rings (30, 50, 100 mi from the office and from Missoula city centre), total and semi suppliers, the not-verified stores
  (hidden at first), and the office and city centre. **Not tested inside the GeoLibre app** (it cannot be opened from the build
  environment). If the app refuses it, use the GeoJSON files below.
- `suppliers.geojson`, `unverified.geojson`, `radius-rings.geojson`, `centres.geojson`: plain GeoJSON with every attribute
  (class, basis, confidence, owner override, missing items, distances, delivery model). Any GIS opens them.

How: open https://web.geolibre.app (or the desktop or iOS app), choose File > Open project and pick the `.geolibre.json`, or
drag a `.geojson` onto the map. Then pick a satellite basemap in GeoLibre.

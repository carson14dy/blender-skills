#!/usr/bin/env python3
"""Export the supplier map for GeoLibre (https://geolibre.app, MIT, opengeos/GeoLibre): GeoJSON layers plus a project file.

Run: python3 -I scripts/export_geolibre.py [SITE_DIR]
Writes handoffs/suppliers-mt/geolibre/{suppliers.geojson, unverified.geojson, radius-rings.geojson, centres.geojson,
missoula-suppliers.geolibre.json, README.md}; with SITE_DIR also copies the project file to SITE_DIR/geolibre/.

The project file follows the .geolibre.json schema of @geolibre/core 3.13.0 (version "0.2.0"; layers of type geojson with
inline FeatureCollections; the default style keys merge in, so a layer needs only the keys it changes). It could not be
opened in the GeoLibre app from the build environment, so it is untested there: if the app rejects it, open the .geojson
files instead (File > Add layer, or drag them onto the map)."""
import json, math, os, shutil, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
OUT = os.path.join(ROOT, 'geolibre')
os.makedirs(OUT, exist_ok=True)
sup = json.load(open(os.path.join(ROOT, 'suppliers.json')))
unv = json.load(open(os.path.join(ROOT, 'unverified.json')))
cent = {c['id']: c for c in sup['centres']}
cent['office'] = dict(cent['office'], name='Home')   # the data lane's "office" centre is the house: the exports call it Home


def point(s, extra):
    d = s['distance']
    props = {'name': s['name'], 'brand': s['brand'], 'type': s['type'], 'address': f"{s['address']}, {s['city']}, {s['state']}",
             'city': s['city'], 'place': s['place'] or '', 'in_city_limits': s['inCityLimits'], 'phone': s['phone'] or '',
             'website': s['website'] or '', 'open_confidence': s['openConfidence'],
             'home_road_mi': d['office']['roadMi'], 'home_drive_min': d['office']['driveMin'], 'home_straight_mi': d['office']['straightMi'],   # data lane key 'office', exported as 'home'
             'centre_road_mi': d['missoula']['roadMi'], 'delivery_model': s['delivery']['model'], 'checked': s['checkedOn']}
    props.update(extra)
    return {'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': [s['lon'], s['lat']]}, 'properties': props}


def fc(features):
    return {'type': 'FeatureCollection', 'features': features}


sup_f = [point(s, {'class': s['class'], 'class_basis': s['basis'], 'class_confidence': s['classConfidence'],
                   'owner_override': s['ownerOverride'], 'missing_for_total': ', '.join(s['missingForTotal']),
                   'class_note': s['classNote'] or ''}) for s in sup['suppliers']]
unv_f = [point(s, {'class': 'unverified', 'reason': 'no roofing item confirmed from public pages'}) for s in unv['suppliers']]


def ring(lat, lon, mi, n=120):
    pts = []
    for i in range(n + 1):
        a = 2 * math.pi * i / n
        pts.append([round(lon + mi * math.sin(a) / (69.17 * math.cos(math.radians(lat))), 5), round(lat + mi * math.cos(a) / 69.0, 5)])
    return pts


rings = []
for cid in ('office', 'missoula'):
    c = cent[cid]
    for mi in (30, 50, 100):
        rings.append({'type': 'Feature', 'geometry': {'type': 'Polygon', 'coordinates': [ring(c['lat'], c['lon'], mi)]},
                      'properties': {'centre': c['name'], 'radius_mi': mi, 'note': 'straight-line radius'}})
cen_f = [{'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': [cent[c]['lon'], cent[c]['lat']]}, 'properties': {'name': cent[c]['name'], 'note': cent[c]['note']}} for c in ('office', 'missoula')]

files = {'suppliers.geojson': fc(sup_f), 'unverified.geojson': fc(unv_f), 'radius-rings.geojson': fc(rings), 'centres.geojson': fc(cen_f)}
for name, data in files.items():
    json.dump(data, open(os.path.join(OUT, name), 'w'), separators=(',', ':'))

LABELS = {'enabled': False, 'field': 'name', 'expression': '', 'placement': 'point', 'lineGap': False, 'lineGapPadding': 3, 'lineSpacing': 250, 'onePerPolygon': True,
          'size': 12, 'color': '#111827', 'haloColor': '#ffffff', 'haloWidth': 1.5, 'minZoom': 9, 'maxZoom': 24, 'allowOverlap': False, 'anchor': 'top',
          'offsetX': 0, 'offsetY': 0.8, 'rotation': 0, 'maxWidth': 10, 'transform': 'none'}


def layer(lid, name, fcoll, style, labels=False):
    st = dict(style)
    st['labels'] = dict(LABELS, enabled=labels)
    return {'id': lid, 'name': name, 'type': 'geojson', 'source': {'type': 'geojson'}, 'visible': True, 'opacity': 1, 'style': st,
            'metadata': {'origin': 'handoffs/suppliers-mt', 'generated': sup['generated']}, 'geojson': fcoll}


def only(cls):
    return fc([f for f in sup_f if f['properties']['class'] == cls])


layers = [
    layer('radius-rings', 'Radius rings 30/50/100 mi', files['radius-rings.geojson'], {'fillColor': '#4c9cff', 'fillOpacity': 0.04, 'strokeColor': '#4c9cff', 'strokeWidth': 2, 'strokeOpacity': 0.9}),
    layer('suppliers-semi', 'Semi suppliers (some roofing items)', only('semi'), {'fillColor': '#9aa3af', 'strokeColor': '#ffffff', 'strokeWidth': 1.5, 'circleRadius': 6, 'fillOpacity': 1}, labels=True),
    layer('suppliers-total', 'Total suppliers (whole re-roof)', only('total'), {'fillColor': '#1d6ad8', 'strokeColor': '#ffffff', 'strokeWidth': 2, 'circleRadius': 8, 'fillOpacity': 1}, labels=True),
    layer('suppliers-unverified', 'Not verified', files['unverified.geojson'], {'fillColor': '#f0a23a', 'strokeColor': '#ffffff', 'strokeWidth': 1, 'circleRadius': 4, 'fillOpacity': 0.8}),
    layer('centres', 'Home and city centre', files['centres.geojson'], {'fillColor': '#f0a23a', 'strokeColor': '#111827', 'strokeWidth': 2, 'circleRadius': 7, 'fillOpacity': 1}, labels=True),
]
layers[3]['visible'] = False
project = {
    'version': '0.2.0', 'name': 'Missoula roofing suppliers', 'mapView': {'center': [cent['office']['lon'], cent['office']['lat']], 'zoom': 8.2, 'bearing': 0, 'pitch': 0},
    'basemapStyleUrl': 'https://tiles.openfreemap.org/styles/liberty', 'basemapVisible': True, 'basemapOpacity': 1, 'blankBackgroundColor': None,
    'layers': layers, 'layerGroups': [], 'styles': {},
    'preferences': {'map': {'restrictBounds': False, 'bounds': [-180, -85, 180, 85], 'minZoom': 0, 'maxZoom': 24, 'maxPitch': 85, 'renderWorldCopies': True,
                            'projection': 'mercator', 'ellipsoidId': 'earth', 'scaleUnit': 'imperial', 'showPointerElevation': False, 'terrainEnabled': False,
                            'coordinateFormat': 'dd', 'zoomToNewLayers': False, 'offscreenFeatureArrows': False, 'mapboxStyleUrl': 'mapbox://styles/mapbox/standard',
                            'arcgisBasemap': 'arcgis/streets', 'cesiumBasemap': 'bing-aerial'},
                    'environmentVariables': [], 'geocoding': {'providerId': 'nominatim', 'apiKeys': {}}},
    'legend': {'title': 'Legend', 'groupByLayer': True, 'order': [], 'overrides': {}}, 'comments': [],
    'metadata': {'source': 'handoffs/suppliers-mt (Roof Studio Lab)', 'generated': sup['generated'],
                 'note': 'Supplier facts come from public pages only. Switch the basemap to a satellite one inside GeoLibre.'}}
json.dump(project, open(os.path.join(OUT, 'missoula-suppliers.geolibre.json'), 'w'), separators=(',', ':'))
open(os.path.join(OUT, 'README.md'), 'w').write("""# Open the supplier map in GeoLibre

GeoLibre (https://geolibre.app, MIT, github.com/opengeos/GeoLibre) brings its own live satellite basemaps and tools; the lab itself
cannot fetch outside tiles. Files here, built by `scripts/export_geolibre.py`:

- `missoula-suppliers.geolibre.json`: a GeoLibre project (schema `.geolibre.json`, version 0.2.0 of `@geolibre/core` 3.13.0):
  radius rings (30, 50, 100 mi from home and from Missoula city centre), total and semi suppliers, the not-verified stores
  (hidden at first), and home and the city centre. **Not tested inside the GeoLibre app** (it cannot be opened from the build
  environment). If the app refuses it, use the GeoJSON files below.
- `suppliers.geojson`, `unverified.geojson`, `radius-rings.geojson`, `centres.geojson`: plain GeoJSON with every attribute
  (class, basis, confidence, owner override, missing items, distances, delivery model). Any GIS opens them.

How: open https://web.geolibre.app (or the desktop or iOS app), choose File > Open project and pick the `.geolibre.json`, or
drag a `.geojson` onto the map. Then pick a satellite basemap in GeoLibre.
""")
print({k: len(v['features']) for k, v in files.items()}, 'project', os.path.getsize(os.path.join(OUT, 'missoula-suppliers.geolibre.json')) // 1024, 'KB')
if len(sys.argv) > 1:
    d = os.path.join(sys.argv[1], 'geolibre')
    os.makedirs(d, exist_ok=True)
    shutil.copy(os.path.join(OUT, 'missoula-suppliers.geolibre.json'), d)

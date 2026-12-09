#!/usr/bin/env python3
"""Build the offline map data for the supplier directory (everything ships in the site; the artifact cannot fetch tiles).

Run: python3 -I scripts/build_map.py SITE_DIR [CACHE_DIR]
Writes SITE_DIR/map/:  sat-z5-9.json, sat-z10.json, sat-z11-12.json  (base64 JPEG tiles keyed "z/x/y")
                       vectors.json (state, county and highway lines)  places.json (town labels)  MANIFEST.json
Sources (all public domain, credit shown on the map):
  Imagery   USGS The National Map, USGSImageryOnly  https://basemap.nationalmap.gov/arcgis/rest/services/USGSImageryOnly
  Lines     US Census TIGERweb: States, Counties, Interstates and US Highways; Incorporated Places and CDPs
Politeness: sequential requests with a short pause; every answer is cached under CACHE_DIR."""
import base64, hashlib, io, json, math, os, sys, time, urllib.parse, urllib.request
from PIL import Image

SITE = sys.argv[1]
CACHE = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'cache', 'map')
OUT = os.path.join(SITE, 'map')
os.makedirs(OUT, exist_ok=True)
os.makedirs(CACHE, exist_ok=True)
UA = 'roof-supplier-directory/1.0 (private contractor tool; polite, cached)'
# 100 miles around the Missoula office, a little padded
CENTRE = (46.829114, -114.033440)
BBOX = (45.34, -116.16, 48.31, -111.90)  # south, west, north, east
CITIES = {'Missoula': (46.872, -113.994), 'Kalispell': (48.1995, -114.3168), 'Helena': (46.5927, -112.0361)}
JPEG_Q = 58


def get(url, binary=False):
    key = os.path.join(CACHE, 'h' + hashlib.md5(url.encode()).hexdigest()[:16] + ('.bin' if binary else '.json'))
    if os.path.exists(key):
        return open(key, 'rb').read() if binary else json.load(open(key))
    time.sleep(0.25)
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
    open(key, 'wb').write(raw)
    return raw if binary else json.loads(raw)


def tile_xy(lat, lon, z):
    n = 2 ** z
    x = int((lon + 180) / 360 * n)
    y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    return x, y


def tiles_for(bbox, z):
    s, w, n, e = bbox
    x0, y1 = tile_xy(s, w, z)
    x1, y0 = tile_xy(n, e, z)
    return [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]


def jpeg(raw):
    im = Image.open(io.BytesIO(raw)).convert('RGB')
    b = io.BytesIO()
    im.save(b, 'JPEG', quality=JPEG_Q, optimize=True, progressive=True)
    return b.getvalue()


def sat_tile(z, x, y):
    url = f'https://basemap.nationalmap.gov/arcgis/rest/services/USGSImageryOnly/MapServer/tile/{z}/{y}/{x}'
    return jpeg(get(url, binary=True))


def city_box(lat, lon, half_deg_lon):
    half_lat = half_deg_lon * 0.69
    return (lat - half_lat, lon - half_deg_lon, lat + half_lat, lon + half_deg_lon)


def build_tiles():
    plan = {z: tiles_for(BBOX, z) for z in range(5, 11)}
    plan[11] = sorted({t for c in CITIES.values() for t in tiles_for(city_box(*c, 0.27), 11)})
    plan[12] = sorted({t for t in tiles_for(city_box(*CITIES['Missoula'], 0.16), 12)})
    packs = {'sat-z5-9.json': {}, 'sat-z10.json': {}, 'sat-z11-12.json': {}}
    sizes = {}
    for z, lst in plan.items():
        name = 'sat-z5-9.json' if z <= 9 else 'sat-z10.json' if z == 10 else 'sat-z11-12.json'
        total = 0
        for x, y in lst:
            data = sat_tile(z, x, y)
            total += len(data)
            packs[name][f'{z}/{x}/{y}'] = base64.b64encode(data).decode()
        sizes[z] = (len(lst), total)
        print('z', z, len(lst), 'tiles', total // 1024, 'KB')
    for name, tiles in packs.items():
        with open(os.path.join(OUT, name), 'w') as f:
            json.dump({'v': 1, 'format': 'jpeg', 'tileSize': 256, 'tiles': tiles}, f, separators=(',', ':'))
        print(name, os.path.getsize(os.path.join(OUT, name)) // 1024, 'KB')
    return {z: {'tiles': n, 'jpegKB': kb // 1024} for z, (n, kb) in sizes.items()}


def tw(service, layer, where, fields, geometry=True, offset=0.004):
    s, w, n, e = BBOX
    q = {'where': where, 'geometry': f'{w},{s},{e},{n}', 'geometryType': 'esriGeometryEnvelope', 'inSR': 4326,
         'spatialRel': 'esriSpatialRelIntersects', 'outFields': fields, 'returnGeometry': 'true' if geometry else 'false',
         'f': 'geojson' if geometry else 'json'}
    if geometry:
        q.update({'outSR': 4326, 'maxAllowableOffset': offset, 'geometryPrecision': 3})
    url = f'https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/{service}/MapServer/{layer}/query?' + urllib.parse.urlencode(q)
    return get(url)


def build_vectors():
    states = tw('State_County', 0, "STATE IN ('30','16','53','56')", 'NAME,STATE', offset=0.01)
    counties = tw('State_County', 1, "STATE IN ('30','16','53')", 'BASENAME,STATE', offset=0.004)
    roads = tw('Transportation', 3, "RTTYP IN ('I','U')", 'NAME,RTTYP', offset=0.005)
    keep = []
    for f in roads['features']:
        nm = (f['properties']['NAME'] or '')
        if any(t in nm for t in ('Bus', 'Old ', 'Alt', 'Spur', 'Conn')):
            continue
        ref = nm.replace('US Hwy', 'US').replace('I- ', 'I-').split(' ')[:2]
        keep.append({'type': 'Feature', 'geometry': f['geometry'], 'properties': {'ref': ' '.join(ref).strip(), 't': f['properties']['RTTYP']}})
    vec = {'states': {'type': 'FeatureCollection', 'features': [{'type': 'Feature', 'geometry': f['geometry'], 'properties': {'name': f['properties']['NAME']}} for f in states['features']]},
           'counties': {'type': 'FeatureCollection', 'features': [{'type': 'Feature', 'geometry': f['geometry'], 'properties': {'name': f['properties']['BASENAME']}} for f in counties['features']]},
           'roads': {'type': 'FeatureCollection', 'features': keep}}
    with open(os.path.join(OUT, 'vectors.json'), 'w') as f:
        json.dump(vec, f, separators=(',', ':'))
    print('vectors', os.path.getsize(os.path.join(OUT, 'vectors.json')) // 1024, 'KB', len(keep), 'road pieces')


def build_places():
    sup = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'suppliers.json')))
    cdps = sorted({s['cdp'] for s in sup['suppliers'] if s.get('cdp')})
    out = {}
    inc = tw('Places_CouSub_ConCity_SubMCD', 4, "STATE IN ('30','16','53')", 'BASENAME,STATE,INTPTLAT,INTPTLON,AREALAND', geometry=False)
    for f in inc['features']:
        a = f['attributes']
        out[a['BASENAME']] = {'n': a['BASENAME'], 'lat': float(a['INTPTLAT']), 'lon': float(a['INTPTLON']), 'a': a['AREALAND'] or 0, 'k': 'city'}
    cd = tw('Places_CouSub_ConCity_SubMCD', 5, "STATE IN ('30','16','53')", 'BASENAME,STATE,INTPTLAT,INTPTLON,AREALAND', geometry=False)
    for f in cd['features']:
        a = f['attributes']
        if a['BASENAME'] in cdps and a['BASENAME'] not in out:
            out[a['BASENAME']] = {'n': a['BASENAME'], 'lat': float(a['INTPTLAT']), 'lon': float(a['INTPTLON']), 'a': a['AREALAND'] or 0, 'k': 'cdp'}
    # consolidated city-counties: use downtown, not the county centroid
    fix = {'Butte-Silver Bow (balance)': ('Butte', 46.0038, -112.5348), 'Anaconda-Deer Lodge County': ('Anaconda', 46.1285, -112.9420)}
    for k, (nm, la, lo) in fix.items():
        if k in out:
            out[nm] = dict(out.pop(k), n=nm, lat=la, lon=lo)
    s, w, n, e = BBOX
    places = [p for p in out.values() if s <= p['lat'] <= n and w <= p['lon'] <= e]
    big = sorted(places, key=lambda p: -p['a'])
    for i, p in enumerate(big):
        p['r'] = 1 if i < 12 else 2 if i < 40 else 3  # label rank: shown from this zoom tier up
        p['a'] = round(p['a'] / 2.59e6, 1)  # square miles
    with open(os.path.join(OUT, 'places.json'), 'w') as f:
        json.dump(sorted(places, key=lambda p: p['r']), f, separators=(',', ':'))
    print('places', len(places))


if __name__ == '__main__':
    sizes = build_tiles()
    build_vectors()
    build_places()
    total = sum(os.path.getsize(os.path.join(OUT, f)) for f in os.listdir(OUT))
    json.dump({'built': '2026-12-08', 'bbox': BBOX, 'jpegQuality': JPEG_Q, 'zoom': sizes, 'totalBytes': total,
               'imagery': 'USGS The National Map, USGSImageryOnly (public domain)',
               'lines': 'US Census TIGERweb: states, counties, interstates and US highways, places (public domain)'},
              open(os.path.join(OUT, 'MANIFEST.json'), 'w'), indent=1)
    print('map data', total // 1024, 'KB')

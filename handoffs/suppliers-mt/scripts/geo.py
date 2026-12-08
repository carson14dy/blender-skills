#!/usr/bin/env python3
"""Geocode, city-limit lookup and road distance helpers for the supplier directory.

Stdlib only. Every network answer is cached as JSON under ../cache so a re-run makes no requests.
Politeness: 1 request per second to each public service (Census geocoder, TIGERweb, Nominatim, OSRM).
Run with: python3 -I build_suppliers.py   (this module is imported, not run).
"""
import json, math, os, time, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, '..', 'cache')
UA = 'roof-supplier-directory/1.0 (private contractor tool; polite, cached)'
_last = {}


def _get(url, host_key, delay=1.0, timeout=60):
    wait = _last.get(host_key, 0) + delay - time.time()
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode('utf-8'))
    finally:
        _last[host_key] = time.time()


def _cache(name):
    path = os.path.join(CACHE, name)
    data = {}
    if os.path.exists(path):
        with open(path) as f:
            data = json.load(f)
    return path, data


def _save(path, data):
    with open(path, 'w') as f:
        json.dump(data, f, indent=1, sort_keys=True)


def haversine_mi(lat1, lon1, lat2, lon2):
    r = 3958.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def geocode(address, city, state, zipc):
    """Census geocoder (address-range interpolation), then Nominatim. Returns dict or None."""
    key = f'{address}, {city}, {state} {zipc}'.strip()
    path, c = _cache('geocode.json')
    if key in c:
        return c[key]
    res = None
    q = urllib.parse.urlencode({'address': key, 'benchmark': 'Public_AR_Current', 'format': 'json'})
    try:
        d = _get('https://geocoding.geo.census.gov/geocoder/locations/onelineaddress?' + q, 'census')
        m = d['result']['addressMatches']
        if m:
            res = {'lat': round(m[0]['coordinates']['y'], 6), 'lon': round(m[0]['coordinates']['x'], 6),
                   'source': 'US Census geocoder (address-range interpolation)', 'matched': m[0]['matchedAddress']}
    except Exception as e:  # network or parse problems fall through to Nominatim
        print('census geocode failed', key, e)
    if not res:
        q = urllib.parse.urlencode({'street': address, 'city': city, 'state': state, 'postalcode': zipc,
                                    'country': 'us', 'format': 'jsonv2', 'limit': 1})
        try:
            d = _get('https://nominatim.openstreetmap.org/search?' + q, 'nominatim', delay=1.2)
            if d:
                res = {'lat': round(float(d[0]['lat']), 6), 'lon': round(float(d[0]['lon']), 6),
                       'source': 'OpenStreetMap Nominatim', 'matched': d[0].get('display_name')}
        except Exception as e:
            print('nominatim failed', key, e)
    if not res:  # free-text Nominatim, e.g. when the street is not in structured form
        try:
            d = _get('https://nominatim.openstreetmap.org/search?' + urllib.parse.urlencode(
                {'q': key, 'countrycodes': 'us', 'format': 'jsonv2', 'limit': 1}), 'nominatim', delay=1.2)
            if d:
                res = {'lat': round(float(d[0]['lat']), 6), 'lon': round(float(d[0]['lon']), 6),
                       'source': 'OpenStreetMap Nominatim (free text)', 'matched': d[0].get('display_name')}
        except Exception as e:
            print('nominatim q failed', key, e)
    if res:  # never cache a miss: a later run should retry
        c[key] = res
        _save(path, c)
    return res


TIGER = 'https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/Places_CouSub_ConCity_SubMCD/MapServer/'


def _tiger_point(layer, lat, lon):
    q = urllib.parse.urlencode({
        'geometry': f'{lon},{lat}', 'geometryType': 'esriGeometryPoint', 'inSR': 4326,
        'spatialRel': 'esriSpatialRelIntersects', 'returnGeometry': 'false', 'f': 'json',
        'outFields': 'NAME,BASENAME,LSADC,PLACE,STATE,INTPTLAT,INTPTLON,FUNCSTAT'})
    d = _get(TIGER + f'{layer}/query?' + q, 'tiger')
    return [f['attributes'] for f in d.get('features', [])]


def place_of(lat, lon):
    """Incorporated place (BAS 2026, layer 4) and Census designated place (layer 5) containing the point."""
    key = f'{lat:.5f},{lon:.5f}'
    path, c = _cache('places.json')
    if key in c:
        return c[key]
    inc = _tiger_point(4, lat, lon)
    cdp = _tiger_point(5, lat, lon)
    out = {
        'incorporated': ({'name': inc[0]['BASENAME'], 'geoid': inc[0]['STATE'] + inc[0]['PLACE'],
                          'lat': float(inc[0]['INTPTLAT']), 'lon': float(inc[0]['INTPTLON'])} if inc else None),
        'cdp': ({'name': cdp[0]['BASENAME'], 'geoid': cdp[0]['STATE'] + cdp[0]['PLACE'],
                 'lat': float(cdp[0]['INTPTLAT']), 'lon': float(cdp[0]['INTPTLON'])} if cdp else None),
    }
    c[key] = out
    _save(path, c)
    return out


def osrm_table(src, dsts, tag):
    """Road distance (miles) and time (minutes) from one source to many destinations by OSRM /table.
    src=(lat,lon); dsts=[(lat,lon)...]. Cached per (tag). Returns list of (mi, min) or None entries."""
    path, c = _cache('osrm.json')
    key = tag + '|' + f'{src[0]:.5f},{src[1]:.5f}' + '|' + str(len(dsts)) + '|' + \
        str(round(sum(d[0] * 7 + d[1] for d in dsts), 4))
    if key in c:
        return c[key]
    out = []
    for i in range(0, len(dsts), 60):
        chunk = dsts[i:i + 60]
        coords = ';'.join([f'{src[1]:.6f},{src[0]:.6f}'] + [f'{d[1]:.6f},{d[0]:.6f}' for d in chunk])
        url = ('https://router.project-osrm.org/table/v1/driving/' + coords +
               '?sources=0&annotations=distance,duration')
        d = _get(url, 'osrm', delay=1.5, timeout=90)
        if d.get('code') != 'Ok':
            out.extend([None] * len(chunk))
            continue
        for dist, dur in zip(d['distances'][0][1:], d['durations'][0][1:]):
            out.append(None if dist is None or dur is None else
                       (round(dist / 1609.344, 1), round(dur / 60.0, 0)))
    c[key] = out
    _save(path, c)
    return out

#!/bin/sh
# The sun feature's tests that need no browser: sun maths vs NOAA/USNO/SPA, horizon geometry, time zones.
# (The browser test, test_sun_ui.js, needs the harness server: see references/sun.md.)
cd "$(dirname "$0")" || exit 1
set -e
node test_solar.mjs
node test_irradiance.mjs
python3 test_horizon.py | grep -v '^\[horizon\]'
python3 test_timezone.py
python3 test_weather.py | tail -3
node test_pv.mjs
python3 test_pvwatts.py | tail -3
python3 gridconv.py EPSG:32100 46.87 -113.99   # Montana State Plane at Missoula: about -3.28
python3 gridconv.py UTM:14 43.531314 -96.822897  # Sioux Falls: 1.4999, the value in site.json

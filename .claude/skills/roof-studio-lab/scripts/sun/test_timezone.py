#!/usr/bin/env python3
"""Regression test for locate.timezone_for: cities that a longitude rule gets wrong or right.
Public city-centre coordinates only. Live NWS lookups (cached), or timezonefinder if installed."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import locate

CASES = [  # name, lat, lon, expected IANA zone
    ("Sioux Falls SD", 43.5446, -96.7311, "America/Chicago"),
    ("Pierre SD", 44.3683, -100.3510, "America/Chicago"),
    ("Rapid City SD", 44.0805, -103.2310, "America/Denver"),
    ("Minot ND", 48.2330, -101.2963, "America/Chicago"),
    ("Bismarck ND", 46.8083, -100.7837, "America/Chicago"),
    ("Williston ND", 48.1470, -103.6180, "America/Chicago"),
    ("Missoula MT", 46.8721, -113.9940, "America/Denver"),
    ("Coeur d'Alene ID", 47.6777, -116.7805, "America/Los_Angeles"),
    ("Boise ID", 43.6150, -116.2023, "America/Boise"),
]
bad = 0
for name, lat, lon, want in CASES:
    got, how = locate.timezone_for(lat, lon)
    ok = got == want
    bad += not ok
    print("%-18s %-22s %s" % (name, got, "ok" if ok else "FAIL (want %s)" % want))
print(how)
sys.exit(1 if bad else 0)

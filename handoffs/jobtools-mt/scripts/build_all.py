#!/usr/bin/env python3
"""Rebuild every job-tools JSON from the cache (offline) and report sizes against the 150 KB budget.
Run: python3 -I scripts/build_all.py [SITE_DIR]"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_code_sheet, build_safety, build_storm_history, build_weather_rules  # noqa: E402

site = sys.argv[1] if len(sys.argv) > 1 else None
total = 0
for name, mod in (('code-sheet', build_code_sheet), ('storm-history', build_storm_history),
                  ('safety', build_safety), ('weather-rules', build_weather_rules)):
    res = mod.build(site)
    size = res[1]
    total += size
    print(f'{name}.json {size / 1024:.1f} KB')
print(f'total {total / 1024:.1f} KB (budget 150 KB)')
sys.exit(0 if total <= 150 * 1024 else 1)

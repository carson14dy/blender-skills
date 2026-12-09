#!/usr/bin/env python3
"""Sun azimuth, time of day and the height of roof penetrations from their shadows in one dated aerial.

    python3 shadow_height.py --inputs office/inputs/shadow_2023.json

1. Each feature gives a shadow direction in the image (north-up, Web Mercator is conformal, so image up = true north).
   The shadow points away from the sun: sun azimuth = shadow azimuth + 180. The spread between features is the azimuth sigma.
2. With the capture DATE known, the azimuth fixes the time of day (sun.time_from_azimuth) and so the sun elevation, with no
   height assumption. Without a date only the time-of-day window for a date range follows.
3. Height above the roof plane: h = L (tan el + g.u), g the plane's up-slope gradient, u the shadow direction (sun.py).
   Monte Carlo sigma over L (tip +-5 px), azimuth, elevation (from the azimuth sigma) and the plane gradient.
Ground shadows of the ridge and eaves are NOT used: roof lean in these frames is about 1 m (a chimney's side face shows 0.6 m of
lean at 1.2 m height), the same size as the shadow offset, and the registration of the 2019 roof against the image is no better.
"""
import argparse
import datetime as dt
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geo  # noqa: E402
import sun  # noqa: E402


def feature_shadow(f, m):
    (bx, by), (tx, ty) = f["basePx"], f["tipPx"]
    dx, dy = (tx - bx) * m, -(ty - by) * m          # east, north metres
    L = math.hypot(dx, dy)
    az_shadow = math.degrees(math.atan2(dx, dy)) % 360
    return L, az_shadow


def gradient(plane):
    """Up-slope gradient vector (rise per plan metre; x east, y north) of a plane given its pitch and DOWN-slope azimuth."""
    t = math.tan(math.radians(plane["pitchDeg"]))
    up = math.radians((plane["azimuthDeg"] + 180) % 360)
    return t * math.sin(up), t * math.cos(up)


def analyse(inp):
    m = inp["mPerPx"]
    d = dt.date.fromisoformat(inp["date"])
    rows = [(f, *feature_shadow(f, m)) for f in inp["features"]]
    az_sun = [(az + 180) % 360 for _, _, az in rows]
    az = sum(az_sun) / len(az_sun)
    s_az = max(3.0, (max(az_sun) - min(az_sun)) / 2) if len(az_sun) > 1 else 5.0
    times = sun.time_from_azimuth(geo.OFFICE_LAT, geo.OFFICE_LON, d, az, inp["tzOffsetHours"])
    # the afternoon solution (azimuth > 180)
    t_local, el = times[0]
    # elevation sigma from the azimuth sigma (the sun moves ~0.25 deg of azimuth per minute at this latitude and date)
    el_hi = sun.time_from_azimuth(geo.OFFICE_LAT, geo.OFFICE_LON, d, az + s_az, inp["tzOffsetHours"])[0][1]
    el_lo = sun.time_from_azimuth(geo.OFFICE_LAT, geo.OFFICE_LON, d, az - s_az, inp["tzOffsetHours"])[0][1]
    s_el = max(0.5, abs(el_hi - el_lo) / 2)
    out = {"date": inp["date"], "sunAzimuthDeg": round(az, 1), "sunAzimuthSigmaDeg": round(s_az, 1), "localTime": t_local,
           "tzOffsetHours": inp["tzOffsetHours"], "sunElevationDeg": round(el, 1), "sunElevationSigmaDeg": round(s_el, 1), "features": []}
    for f, L, az_sh in rows:
        gx, gy = gradient(f["plane"])
        h, sh = sun.sigma_height(L, inp.get("tipSigmaPx", 5) * m, az, s_az, el, s_el, gx, gy, 0.05)
        out["features"].append({"name": f["name"], "shadowLengthM": round(L, 2), "shadowAzimuthDeg": round(az_sh, 1),
                                "heightAboveRoofM": round(h, 2), "sigmaM": round(sh, 2), "heightAboveRoofFt": round(h * 3.28084, 1)})
    return out


def analyse_undated(inp):
    """Undated aerial: azimuth from one shadow, elevation from the shadow length and a height calibrated on a dated image,
    then the window of dates (sun.date_window) where the sun is at that azimuth and elevation."""
    m = inp["mPerPx"]
    c = inp["chimney"]
    L, az_sh = feature_shadow(c, m)
    az = (az_sh + 180) % 360
    gx, gy = gradient(c["plane"])
    ux, uy = -math.sin(math.radians(az)), -math.cos(math.radians(az))
    h, sh = inp["heightM"], inp["heightSigmaM"]
    sl = inp.get("tipSigmaPx", 5) * m

    def el_of(hv, lv):
        return math.degrees(math.atan(max(hv / lv - (gx * ux + gy * uy), 0.01)))
    el, el_lo, el_hi = el_of(h, L), el_of(h - sh, L + sl), el_of(h + sh, L - sl)
    s_el = (el_hi - el_lo) / 2
    first, last = (dt.date.fromisoformat(x) for x in inp["dateRange"])
    win = sun.date_window(geo.OFFICE_LAT, geo.OFFICE_LON, inp["yearOfCapture"], az, el, s_el, first, last)
    days = sorted({w[0] for w in win})
    return {"sunAzimuthDeg": round(az, 1), "sunElevationDeg": round(el, 1), "sunElevationSigmaDeg": round(s_el, 1),
            "shadowLengthM": round(L, 2), "firstDate": days[0] if days else None, "lastDate": days[-1] if days else None,
            "localTimeFirst": next((w[1] for w in win if w[0] == days[0]), None) if days else None,
            "localTimeLast": next((w[1] for w in win if w[0] == days[-1]), None) if days else None, "nDays": len(days)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--inputs", required=True)
    ap.add_argument("--undated", action="store_true", help="the inputs are an undated aerial (shadow_2026.json)")
    a = ap.parse_args(argv)
    inp = json.load(open(a.inputs))
    print(json.dumps(analyse_undated(inp) if a.undated else analyse(inp), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

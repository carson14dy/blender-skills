"""Sun position (NOAA general solar position formulas, azimuth/elevation good to ~0.05 deg) and shadow -> sun azimuth/elevation.

Pure python. `sun_position(lat, lon, aware_utc_datetime)` -> (azimuth deg clockwise from north, geometric elevation deg).
`sun_from_shadow(...)` turns one measured shadow (object base and shadow tip in ground metres, object height, roof plane
gradient) into a sun azimuth and elevation with a Monte Carlo sigma. `when(...)` lists the local times on a date range at
which the sun is at that azimuth and elevation.
"""
import datetime as dt
import math

import numpy as np


def _jd(t):
    t = t.astimezone(dt.timezone.utc)
    y, m = t.year, t.month
    d = t.day + (t.hour + (t.minute + (t.second + t.microsecond / 1e6) / 60.0) / 60.0) / 24.0
    if m <= 2:
        y -= 1
        m += 12
    a = y // 100
    b = 2 - a + a // 4
    return int(365.25 * (y + 4716)) + int(30.6001 * (m + 1)) + d + b - 1524.5


def sun_position(lat, lon, when_utc):
    T = (_jd(when_utc) - 2451545.0) / 36525.0
    L0 = (280.46646 + T * (36000.76983 + T * 0.0003032)) % 360
    M = 357.52911 + T * (35999.05029 - 0.0001537 * T)
    e = 0.016708634 - T * (0.000042037 + 0.0000001267 * T)
    Mr = math.radians(M)
    C = (math.sin(Mr) * (1.914602 - T * (0.004817 + 0.000014 * T)) + math.sin(2 * Mr) * (0.019993 - 0.000101 * T) + math.sin(3 * Mr) * 0.000289)
    omega = 125.04 - 1934.136 * T
    app_long = L0 + C - 0.00569 - 0.00478 * math.sin(math.radians(omega))
    eps0 = 23 + (26 + (21.448 - T * (46.815 + T * (0.00059 - T * 0.001813))) / 60) / 60
    eps = eps0 + 0.00256 * math.cos(math.radians(omega))
    decl = math.degrees(math.asin(math.sin(math.radians(eps)) * math.sin(math.radians(app_long))))
    y = math.tan(math.radians(eps / 2)) ** 2
    eqt = 4 * math.degrees(y * math.sin(2 * math.radians(L0)) - 2 * e * math.sin(Mr) + 4 * e * y * math.sin(Mr) * math.cos(2 * math.radians(L0))
                           - 0.5 * y * y * math.sin(4 * math.radians(L0)) - 1.25 * e * e * math.sin(2 * Mr))
    t = when_utc.astimezone(dt.timezone.utc)
    tst = (t.hour * 60 + t.minute + t.second / 60.0 + eqt + 4 * lon) % 1440
    ha = tst / 4 - 180
    lat_r, dec_r, ha_r = math.radians(lat), math.radians(decl), math.radians(ha)
    cosz = math.sin(lat_r) * math.sin(dec_r) + math.cos(lat_r) * math.cos(dec_r) * math.cos(ha_r)
    el = 90 - math.degrees(math.acos(max(-1.0, min(1.0, cosz))))
    az = math.degrees(math.atan2(math.sin(ha_r), math.cos(ha_r) * math.sin(lat_r) - math.tan(dec_r) * math.cos(lat_r))) + 180
    return az % 360, el


def sun_from_shadow(base_xy, tip_xy, height_m, sigma_h=0.35, sigma_tip_m=0.25, grad=(0.0, 0.0), n=4000, seed=3):
    """base_xy, tip_xy: local metres (x east, y north) of the object's foot and its shadow tip on the same roof plane.
    grad: uphill gradient (rise per metre of plan run, vector) of that plane. A vertical object of height h casts a shadow of
    plan length L in direction away from the sun: h = L (tan el + g.u), u = (-sin az, -cos az). Returns az, el with 1-sigma."""
    rng = np.random.default_rng(seed)
    d = np.array(tip_xy, float) - np.array(base_xy, float)
    L = float(np.hypot(*d))
    shadow_az = math.degrees(math.atan2(d[0], d[1])) % 360
    azs, els = [], []
    for _ in range(n):
        dd = d + rng.normal(0, sigma_tip_m, 2)
        Ls = float(np.hypot(*dd))
        saz = math.degrees(math.atan2(dd[0], dd[1])) % 360
        az = (saz + 180) % 360
        u = np.array([-math.sin(math.radians(az)), -math.cos(math.radians(az))])
        h = height_m + rng.normal(0, sigma_h)
        t = h / Ls - float(np.dot(grad, u))
        if t <= 0:
            continue
        azs.append(az)
        els.append(math.degrees(math.atan(t)))
    azs = np.array(azs)
    az0 = (shadow_az + 180) % 360
    dev = (azs - az0 + 180) % 360 - 180
    return {"azimuthDeg": az0, "azimuthSd": float(np.std(dev)), "elevationDeg": float(np.median(els)), "elevationSd": float(np.std(els)), "shadowLengthM": L}


def when(lat, lon, az, el, start, end, tz_hours, az_tol=4.0, el_tol=4.0, step_min=10):
    """List (local datetime string, az, el) between two dates (datetime.date) where the sun is within tolerance of az/el."""
    out = []
    d = start
    tz = dt.timezone(dt.timedelta(hours=tz_hours))
    while d <= end:
        base = dt.datetime(d.year, d.month, d.day, tzinfo=tz)
        for m in range(0, 24 * 60, step_min):
            t = base + dt.timedelta(minutes=m)
            a, e = sun_position(lat, lon, t)
            if e > 0 and abs((a - az + 180) % 360 - 180) <= az_tol and abs(e - el) <= el_tol:
                out.append((t.strftime("%Y-%m-%d %H:%M"), round(a, 1), round(e, 1)))
        d += dt.timedelta(days=1)
    return out

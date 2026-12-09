"""Sun position and the shadow-to-height arithmetic (pure python, no network).

Solar position: the NOAA general solar position calculations (Meeus-style series; azimuth/elevation good to about
0.05 degrees for 2000-2100 before refraction). `elevation` here is geometric (no refraction): the refraction at 40
degrees is 0.02 degrees, far under the shadow-edge error.

Shadow to height. A vertical object of height h stands on a roof plane whose up-slope gradient is the vector g
(rise per metre of plan run, pointing uphill). Its shadow tip lands on the same plane at plan distance L from the
object's base, in the direction away from the sun, u = (-sin az, -cos az) (x east, y north). Following the ray down:
    h = L * (tan(el) + g . u)
`g . u` is positive when the roof rises along the shadow, which shortens the shadow. On flat ground g = 0 and
h = L tan(el). `sigma_height` propagates the length, azimuth and elevation errors with a small Monte Carlo (seeded).
"""
import datetime as dt
import math
import random


def _julian_day(t):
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
    """(azimuth deg clockwise from true north, elevation deg) of the sun for an aware UTC datetime."""
    jd = _julian_day(when_utc)
    T = (jd - 2451545.0) / 36525.0
    L0 = (280.46646 + T * (36000.76983 + T * 0.0003032)) % 360
    M = 357.52911 + T * (35999.05029 - 0.0001537 * T)
    e = 0.016708634 - T * (0.000042037 + 0.0000001267 * T)
    Mr = math.radians(M)
    C = (math.sin(Mr) * (1.914602 - T * (0.004817 + 0.000014 * T)) + math.sin(2 * Mr) * (0.019993 - 0.000101 * T)
         + math.sin(3 * Mr) * 0.000289)
    true_long = L0 + C
    omega = 125.04 - 1934.136 * T
    app_long = true_long - 0.00569 - 0.00478 * math.sin(math.radians(omega))
    eps0 = 23 + (26 + (21.448 - T * (46.815 + T * (0.00059 - T * 0.001813))) / 60) / 60
    eps = eps0 + 0.00256 * math.cos(math.radians(omega))
    decl = math.degrees(math.asin(math.sin(math.radians(eps)) * math.sin(math.radians(app_long))))
    y = math.tan(math.radians(eps / 2)) ** 2
    eqt = 4 * math.degrees(y * math.sin(2 * math.radians(L0)) - 2 * e * math.sin(Mr)
                           + 4 * e * y * math.sin(Mr) * math.cos(2 * math.radians(L0))
                           - 0.5 * y * y * math.sin(4 * math.radians(L0)) - 1.25 * e * e * math.sin(2 * Mr))
    t = when_utc.astimezone(dt.timezone.utc)
    minutes = t.hour * 60 + t.minute + t.second / 60.0
    tst = (minutes + eqt + 4 * lon) % 1440           # true solar time, minutes (lon east positive)
    ha = tst / 4 - 180
    lat_r, dec_r, ha_r = math.radians(lat), math.radians(decl), math.radians(ha)
    cosz = math.sin(lat_r) * math.sin(dec_r) + math.cos(lat_r) * math.cos(dec_r) * math.cos(ha_r)
    zen = math.degrees(math.acos(max(-1.0, min(1.0, cosz))))
    el = 90 - zen
    az = math.degrees(math.atan2(math.sin(ha_r), math.cos(ha_r) * math.sin(lat_r) - math.tan(dec_r) * math.cos(lat_r))) + 180
    return az % 360, el


def time_from_azimuth(lat, lon, day, az_deg, tz_offset_h, step_min=1):
    """Local clock time(s) on `day` (a date) when the sun is at `az_deg`: list of (local time str, elevation)."""
    out = []
    prev = None
    base = dt.datetime(day.year, day.month, day.day, tzinfo=dt.timezone(dt.timedelta(hours=tz_offset_h)))
    for m in range(0, 24 * 60, step_min):
        t = base + dt.timedelta(minutes=m)
        az, el = sun_position(lat, lon, t)
        if el > 0 and prev is not None:
            d0 = (prev[0] - az_deg + 180) % 360 - 180
            d1 = (az - az_deg + 180) % 360 - 180
            if d0 <= 0 < d1 or (d0 < 0 and d1 == 0):
                out.append((t.strftime("%H:%M"), round(el, 2)))
        prev = (az, el)
    return out


def sigma_height(L, sL, az, s_az, el, s_el, gx=0.0, gy=0.0, s_g=0.0, n=4000, seed=7):
    """Height h = L (tan el + g.u) with L in metres; returns (h, sigma) from a seeded Monte Carlo.
    gx, gy: roof gradient (rise per plan metre, x east, y north) at the object, s_g: its 1-sigma."""
    rnd = random.Random(seed)
    hs = []
    for _ in range(n):
        l = rnd.gauss(L, sL)
        a = math.radians(rnd.gauss(az, s_az))
        e = math.radians(rnd.gauss(el, s_el))
        ux, uy = -math.sin(a), -math.cos(a)
        g1, g2 = rnd.gauss(gx, s_g), rnd.gauss(gy, s_g)
        hs.append(l * (math.tan(e) + g1 * ux + g2 * uy))
    mean = sum(hs) / n
    sd = (sum((v - mean) ** 2 for v in hs) / (n - 1)) ** 0.5
    return mean, sd


def height_from_shadow(L, az, el, gx=0.0, gy=0.0):
    ux, uy = -math.sin(math.radians(az)), -math.cos(math.radians(az))
    return L * (math.tan(math.radians(el)) + gx * ux + gy * uy)


def us_tz_offset(day):
    """Mountain time offset in hours on a date (DST from the second Sunday of March to the first Sunday of November)."""
    def nth_sunday(year, month, n):
        d = dt.date(year, month, 1)
        d += dt.timedelta(days=(6 - d.weekday()) % 7)
        return d + dt.timedelta(weeks=n - 1)
    start, end = nth_sunday(day.year, 3, 2), nth_sunday(day.year, 11, 1)
    return -6 if start <= day < end else -7


def date_window(lat, lon, year, az, el, s_el, first=dt.date.min, last=dt.date.max):
    """Dates of `year` on which the sun reaches azimuth `az` at an elevation within el +- s_el (morning or afternoon solution).
    Returns [(date iso, local time, elevation)] for the dates inside the window."""
    out = []
    d = max(dt.date(year, 1, 1), first)
    stop = min(dt.date(year, 12, 31), last)
    while d <= stop:
        for t_local, e in time_from_azimuth(lat, lon, d, az, us_tz_offset(d), step_min=2):
            if abs(e - el) <= s_el:
                out.append((d.isoformat(), t_local, e))
        d += dt.timedelta(days=1)
    return out

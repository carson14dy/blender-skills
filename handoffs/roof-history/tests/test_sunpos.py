import datetime as dt, os, sys, math
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import sunpos


def test_solar_noon_elevation_missoula_equinox():
    lat, lon = 46.83, -114.03
    best = max(((sunpos.sun_position(lat, lon, dt.datetime(2023, 3, 20, h, m, tzinfo=dt.timezone.utc))[1], h, m) for h in range(17, 21) for m in range(0, 60, 5)))
    assert abs(best[0] - (90 - 46.83)) < 1.0          # equinox noon elevation = 90 - latitude
    az = sunpos.sun_position(lat, lon, dt.datetime(2023, 3, 20, best[1], best[2], tzinfo=dt.timezone.utc))[0]
    assert abs(az - 180) < 3


def test_sun_from_shadow_flat():
    # 2 m object, shadow 2 m long pointing north -> sun to the south at 45 deg
    r = sunpos.sun_from_shadow((0, 0), (0, 2.0), 2.0, sigma_h=0.01, sigma_tip_m=0.01)
    assert abs(r["azimuthDeg"] - 180) < 1 and abs(r["elevationDeg"] - 45) < 1

#!/usr/bin/env python3
"""Write the 2023-aerial roof trace with every coordinate system a consumer may want.

    python3 emit_trace_vertices.py --trace office/inputs/trace_2023.json --reg office/inputs/reg_2026.json --out office/trace_2023_vertices.json

Vertices (clockwise from the NW corner of the main block): z21 mosaic pixels, EPSG:3857 (Web Mercator metres, exactly what the
tile service uses), EPSG:4326 (lon, lat), and the measure lane's local frame (x true east, y true north, metres). The local
frame comes through the 2026 registration (register_local.py), so it carries the +-0.26 m 2023-vs-2026 mosaic offset that is not
applied; the 3857 and 4326 values are read from the 2023 pixels directly and carry no such offset.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geo  # noqa: E402
import outline_trace as OT  # noqa: E402

COL0, ROW0, LEVEL = 384272, 739075, 21      # the 60 m window fetch_aerials.py makes around the office


def build(tr, reg):
    m = tr["mPerPx"]
    ox, oy = geo.tile_origin(COL0, ROW0, LEVEL)
    s = geo.mpp(LEVEL)
    out = []
    for name, (px, py) in zip(tr["names"], tr["pointsPx"]):
        mx_px, my_px = px + tr["pixelShift"][0], py + tr["pixelShift"][1]
        X, Y = ox + mx_px * s, oy - my_px * s
        lon, lat = geo.unmerc(X, Y)
        out.append({"name": name, "cropPx": [px, py], "mosaicPx": [mx_px, my_px], "epsg3857": [round(X, 3), round(Y, 3)],
                    "epsg4326": [round(lon, 8), round(lat, 8)],
                    "localM": [round(reg["x0"] + mx_px * m, 3), round(reg["y0"] - my_px * m, 3)]})
    tm, _ = OT.trace_metrics(tr)
    return {"about": tr["about"], "imagery": {"service": "City of Missoula 2023 aerial, tiles.arcgis.com/tiles/HfwHS0BxZBQ1E5DY/arcgis/rest/services/2023_City_of_Missoula_Aerial_Photo/MapServer",
                                              "item": "2e19d9e80c8d402c8fd95c2fab99dbfa", "captured": tr["date"], "level": LEVEL, "col0": COL0, "row0": ROW0,
                                              "groundMPerPx": tm and tr["mPerPx"], "mercatorMPerPx": s, "spatialReference": "EPSG:3857 (WKID 102100)",
                                              "credit": "Aerial: City of Missoula GIS Services, 2023 City of Missoula Aerial Photo (not a survey product)"},
            "sigma": {"vertexM": round(tr["cornerSigmaPx"] * m, 3), "note": "each corner is read to +-%d px of 5.1 cm (+-%.2f m); edge placement systematic +-%.2f m" % (tr["cornerSigmaPx"], tr["cornerSigmaPx"] * m, tr["edgeSystematicM"])},
            "areaFt2": tm["areaFt2"], "areaSigmaPct": tm["areaSigmaPct"], "perimeterFt": tm["perimeterFt"], "vertices": out}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--trace", required=True)
    ap.add_argument("--reg", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    res = build(json.load(open(a.trace)), json.load(open(a.reg)))
    json.dump(res, open(a.out, "w"), indent=1)
    print("wrote", a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())

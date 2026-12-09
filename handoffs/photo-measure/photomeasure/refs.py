"""Known objects used for scale: nominal size and 1-sigma, in metres. Nothing here is a measurement.

Sizes are US residential nominals. A sigma states how far the real object may be from the nominal one when
nobody has measured it on site (door widths come in 32, 34 and 36 in; garage doors in 8, 9, 15, 16 and 18 ft
wide and 7 or 8 ft high). The Monte-Carlo draws the width and the height of a reference from these sigmas
independently, so a reference that is wrong in aspect moves a pitch and one that is wrong in size moves a length.
"""
IN = 0.0254
FT = 0.3048

# name -> (width_m, sigma_w_m, height_m, sigma_h_m, what the four picks must mark)
REFS = {
    "entry_door": (36 * IN, 1.5 * IN, 80 * IN, 0.75 * IN,
                   "the door slab: bottom-left, bottom-right, top-right, top-left of the leaf (not the trim, not the sidelight)"),
    "entry_door_with_trim": (38.5 * IN, 1.5 * IN, 82 * IN, 1.0 * IN,
                             "the outer edge of the door trim (jamb + casing), bottom to top"),
    "garage_door_double": (16 * FT, 0.5 * FT, 7 * FT, 0.3 * FT,
                           "the door panel: bottom-left, bottom-right, top-right, top-left (not the trim)"),
    "garage_door_single": (9 * FT, 0.3 * FT, 7 * FT, 0.3 * FT,
                           "the door panel: bottom-left, bottom-right, top-right, top-left"),
    "garage_door_single_8": (8 * FT, 0.3 * FT, 7 * FT, 0.3 * FT, "an 8 ft wide single door panel"),
    "chimney_cap_2x2": (2 * FT, 0.25 * FT, 2 * FT, 0.25 * FT, "owner-stated size of the smaller chimney, cap outline"),
    "chimney_cap_2x3": (2 * FT, 0.25 * FT, 3 * FT, 0.25 * FT, "owner-stated size of the larger chimney (2 ft by 3 ft faces)"),
}

# one lap-siding course: a vertical scale only (cannot make a homography on its own)
LAP_EXPOSURE_IN = {"nominal": 5.0, "sigma": 1.0, "note": "4, 4.5, 5, 6 and 7 in are all common: count laps AND measure one, or treat it as a weak check"}

SCALE_CHECK_Z = 2.0   # a scale check more than this many sigma off its nominal is reported as a conflict with the assumed size


def get(name, width=None, height=None):
    """Return (w, sw, h, sh) in metres; ``width`` / ``height`` override as {"nominal": m, "sigma": m} or [m, s]."""
    if name not in REFS:
        raise KeyError("unknown reference object %r; known: %s" % (name, ", ".join(sorted(REFS))))
    w, sw, h, sh, _ = REFS[name]
    if width:
        w, sw = _pair(width)
    if height:
        h, sh = _pair(height)
    return w, sw, h, sh


def _pair(x):
    if isinstance(x, dict):
        return float(x["nominal"]), float(x["sigma"])
    return float(x[0]), float(x[1])

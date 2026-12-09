"""Precision lane (target: every roof line and plan dimension within 6 in at 95%).

edgefit  : one straight line per roof edge, by least squares over every gradient pixel of the aerial, corners as
           line intersections, with the covariance carried through (step 1).
Everything is plain numpy. Units: pixels inside edgefit, metres everywhere else.
"""

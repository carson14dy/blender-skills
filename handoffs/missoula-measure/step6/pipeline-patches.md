# Local changes to the pipeline copy for this run (scratch copy; the branch is untouched)

1. `scripts/demo_run.py` `MESH_AREA` (the G6.mesh measurement): the roof mesh area was a fan of `|cross|/2` triangles from
   vertex 0, which overcounts any concave facet. Replaced by the Newell sum (exact for a planar polygon):

   ```python
   n = v[0].cross(v[0]) * 0.0
   for k in range(len(v)):
       n += v[k].cross(v[(k + 1) % len(v)])
   tot += n.length / 2
   ```
   Here facet F2 has a notch where the garage roof crosses it: fan 278.58 m2 against Newell 273.20 m2, and the report says
   273.20 m2. Without the fix G6.mesh is a hard STOP (not in OVERRIDABLE) on a correct model.
2. `references/regions/missoula-mt.json` copied in from the measure skill (the pipeline copy had no `references/regions/`).
3. venv: `matplotlib` for `roof_diagrams.py`.

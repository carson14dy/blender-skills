# Vendored from Blender-Suite property-model-pipeline

`roofgeom.py`, `fusion.py`, `edges.py`, `units.py` and `__init__.py` are copied unchanged from
`property-model-pipeline/propmodel/` (identical to Blender-Suite main; also on this repository's
`claude/upbeat-franklin-at23bw` branch). Do not edit them here: change them in Blender-Suite and re-copy.

They need numpy and shapely (>= 2.0). `roofmeasure/wings.py` imports them lazily, so the Sioux Falls
city-solid path still runs without shapely and only the wings model needs it.

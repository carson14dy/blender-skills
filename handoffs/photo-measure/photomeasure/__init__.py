"""Photo metrology for Rooftec roof jobs (CPU only, numpy + Pillow).

Method ported from the Blender-Suite property-model-pipeline (propmodel/photo.py: EXIF intrinsics, homography
plane rectification with Monte-Carlo sigma, camera resection) and extended with correlated reference sizes,
a focal-length route that needs no door size for pitch, a camera pose from the rectified wall (overhang depth),
a model-edge overlay, and a comparison with the desk estimate.
"""

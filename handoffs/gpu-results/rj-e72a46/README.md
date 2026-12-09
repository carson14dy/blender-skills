# GPU run rj-e72a46 (2026-12-09, RTX PRO 6000 Blackwell 96 GB, 29.5 min, 48.23 credits)

**Profile:** rtx6000/1. Cycles OptiX only, 3840x2160, adaptive threshold 0.01, 1024 samples, GPU OIDN (accurate),
GPU compositor, AgX Medium High Contrast, 16-bit RGBA PNG.

**gpu_smoke:** 12 of 12 PASS on the box:
- compute_device_type OPTIX
- no CPU device in use
- a 4K frame at 16 samples in 3.2 s, 6.1 GB VRAM

**Results:**
- **J1 Sioux Falls beauty:** 3 stills (hero_street, aerial_34, top_down) and 2 crops (eave, valley).
  - settings_check PASS on every image.
  - 5.72 s per 4K still, 6.8 GB VRAM peak.
  - The 16-bit PNGs (55 MB) are not committed. Here they are JPG; the crops are JPG q92.
- **Turntable:** skipped by policy (tt_skipped.json). 240 frames would take an estimated 25 min and 41 credits, and only 24.6 min was left in the budget.
- **J2 check passes:** m1, m2 and m3 all ok (OptiX).
- **J4:** 24 synthetic houses in j4.zip, for the precision lane.
- **J3:** 12 virtual homes, all ok, answer keys agree. They are in the vh_a..vh_d uploads (not in git).
- **Office:** pending.

**Render faults seen in review, to fix before the next run:**
1. aerial_34: a dashed seam runs down the main roof slope. This is a displacement artifact along an internal mesh edge.
2. crop_valley: one plane's shingle slots float on long diagonal bands. Check that the courses are parallel to each plane's eave.
3. hero_street: a thin black crack in the foreground ground, at the terrain/apron seam.
4. hero_street: the house fills only about a third of the frame width, leaving a large empty foreground.

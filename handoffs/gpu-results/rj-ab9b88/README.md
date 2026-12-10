# GPU run rj-ab9b88: office (2238 42nd St), 2026-12-09

**Box:** RTX PRO 6000 Blackwell 96 GB. 41.2 min rented, 67.24 credits. Chain total 2,380 s.
**Inputs:** bundle rj-ab9b88 (sha256 12f0817d…179bb), runner render_chain_office_v4.sh (979fe0b4…5f480), Blender-Suite ac02c0b.
**Profile:** rtx6000/1. Cycles OptiX only, 3840x2160, adaptive 0.01, 1024 spp, GPU OIDN accurate, AgX Medium High Contrast.

## Results (all PASS)
- **gpu_smoke:** 12 of 12 PASS (OptiX, no CPU device).
- **Stills:** hero_street, aerial_34, top_down. Settings check PASS, 7.78 s per still, 6.5 GB peak.
  - The 16-bit PNGs are not committed; the JPGs are here.
- **Crops:** eave, valley. Settings check PASS, 13.7 s each.
- **J2:** 9 cameras clean on OptiX.
- **Displacement silhouette:** 0 columns over 1 px in all 8 elevations (max 1 px).
- **Turntable:** 240 frames, 3840x2160, settings check PASS on every frame, 8.02 s per frame.
  - The 1080p mp4 is here. The 2160p mp4 (25.6 MB) is in the office_media upload only.

## Coordinator review: NOT ready to publish
The gates check the roof planes and the displacement. They do not check trim or accessory meshes. Three defects show in the beauty renders:

- **A. The garage ridge cap overruns.** The cap box runs past the garage ridge's end and stops in mid-air above the main roof plane, with a vertical end face. See review/defect_A_B_*.jpg.
  - This matches the stale cap noted after rj-8c232c: the caps were about 0.2 m off the new garage ridge.
  - Fix: the cap must end where the garage ridge meets the main roof plane, and sit on the ridge line.
- **B. A rake trim stub floats.** The main house's east-gable rake fascia continues past the garage/main junction as a free-floating white stub. See review/defect_A_B_garage_ridgecap_and_rake_stub.jpg.
- **C. The water table is sawtooth.** On the sloped side walls (east wall; west wall in the turntable), the foundation/water-table trim follows the grade in about 20 small steps. Visible in the turntable at about 4 s. See review/defect_C_sawtooth_water_table.jpg.
  - Fix: keep the water table level, or at most 2–3 real foundation steps, and let the parged foundation follow the grade.

**Proposed gate:** every trim, cap or fascia mesh must lie within 2 cm of its parent roof edge, and must not extend beyond that edge's endpoints by more than the overhang. The water-table bottom edge must have at most 3 steps per wall.

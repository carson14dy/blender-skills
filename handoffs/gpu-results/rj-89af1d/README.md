# GPU run rj-89af1d: office (2238 42nd St), v4.2, 2026-12-10

**Box:** RTX PRO 6000 Blackwell. 29.1 min rented, 47.58 credits. Chain total 1,656 s.
**Inputs:** bundle rj-89af1d (sha256 b7b9153d…c55533), runner 6ebfc22b…b554a1 (blender-skills 639dbde), Blender-Suite ac02c0b.
**Profile:** rtx6000/1.

## Results (all PASS)
- **gpu_smoke:** 12 of 12 PASS.
- **trim_gate:** PASS. 30 elements, 0 fails; water table at most 2 steps per wall.
- **Stills:** hero_street, aerial_34, top_down. Settings check PASS, 5.88 s per still.
- **Crops:** eave, valley. Settings check PASS.
- **J2:** clean on OptiX.
- **Displacement silhouette:** 0 columns over 1 px (max 1 px).
- **Turntable:** 240 frames, 3840x2160. Settings check PASS on every frame, 5.68 s per frame.
  - The 1080p mp4 is here. The 2160p mp4 is in the office_media upload only.

## Coordinator review: APPROVED for the studio
Defects A/B/C from rj-ab9b88 are gone:
- The garage ridge cap ends at the main roof plane.
- No gutter stub on the raised eave.
- The walls have 2 clean foundation steps instead of a sawtooth.

The aerial, hero, top-down and the 4-angle turntable sample show no new artefacts.

# CPU photogrammetry plan for the office capture

**Rule (owner's Blender-Suite rule):** the owner's real photos never go to the GPU box or to Higgsfield. Everything below runs on a CPU machine the
owner controls. Nothing here was run on real photos (none exist yet); timings are estimates and are marked so.

## Choice: COLMAP (CPU) for poses, OpenMVS (CPU) only if a dense mesh is wanted

| Option | CPU-only? | Verdict |
|---|---|---|
| COLMAP feature extraction, matching, mapper (sparse) | yes (`--SiftExtraction.use_gpu 0 --SiftMatching.use_gpu 0`) | **use**: poses + a sparse point cloud + a metric scale from the tape. Enough for wall lengths, eave heights, corner positions |
| COLMAP `patch_match_stereo` (dense) | **no, CUDA** | do not use |
| OpenMVS `DensifyPointCloud` / `ReconstructMesh` | yes | optional, for roof planes: takes COLMAP's sparse model (`InterfaceCOLMAP`) |
| OpenMVG + OpenMVS | yes | fallback if COLMAP's CPU build is a problem |
| Meshroom / AliceVision depth maps | needs CUDA | no |
| `pycolmap` (pip wheels, CPU) | yes | the scripted route: `pip install pycolmap` runs extraction, matching and mapping from Python |

## Container

Debian/Ubuntu ship a CPU COLMAP (`apt-get install colmap`); a minimal Dockerfile:

```dockerfile
FROM ubuntu:24.04
RUN apt-get update && apt-get install -y colmap python3-pip imagemagick && rm -rf /var/lib/apt/lists/*
# optional dense: build OpenMVS from source (CPU)
WORKDIR /work
```
Run with the photos mounted read-only and no network: `docker run --rm --network none -v $PWD/photos:/work/photos:ro -v $PWD/out:/work/out ...`.
(`--network none` makes the "photos never leave" rule a property of the run, not a promise.)

## Steps

1. **Prepare:** copy originals to `photos/`, keep EXIF; make a working copy at 2,400 px on the long side (`mogrify -resize 2400x2400`) to keep CPU time down.
   Blur or drop any frame with a person or plate before anything else.
2. **Sparse model:**
   ```bash
   colmap feature_extractor --database_path out/db.db --image_path work --ImageReader.single_camera 1 \
          --ImageReader.camera_model OPENCV --SiftExtraction.use_gpu 0 --SiftExtraction.max_image_size 2400
   colmap exhaustive_matcher --database_path out/db.db --SiftMatching.use_gpu 0       # 40 images = 780 pairs
   colmap mapper --database_path out/db.db --image_path work --output_path out/sparse
   ```
   Estimate (untested): 8 cores, 40 images at 2,400 px, 30 to 60 minutes in total. Accept the model only if at least 90 % of the images register
   and the mean reprojection error is under 1 px (`colmap model_analyzer`).
3. **Scale and frame (Sim3):** pick the tape baseline's two ends and the garage door's four corners as 3D points in the sparse model (COLMAP GUI or
   `pycolmap` point picking); `pm.py align --pairs gcp.json` with src = model coordinates, dst = local metres (baseline along an axis; the corners of the
   house from `trace_for_lane.json` as extra pairs). Report the alignment RMS; over 5 cm means a wrong pick.
4. **Measure** (Blender `scripts/blender/measure_mesh.py` or numpy on the sparse points): wall and eave lengths, eave height above the ground, rake
   lengths, chimney height, penetration positions. A roof plane fitted to at least 30 points on one face gives its pitch; from the ground only the faces
   that turn toward the camera have enough points, so expect the north face and the garage east face to be weak and the gauge to win there.
5. **Hold-out check** (the Blender-Suite ground-rig pattern: a ring plus held-out views): leave 6 of the 40 photos out of the mapper, register them afterwards
   (`image_registrator`) and compare their predicted pose to the registered one; a pose error over 0.3 m at the house means the model is not metric enough.
6. **Observations:** `pm.py obs JOB add --target edge.eave --value "52.8ft" --sigma 0.08m --source "photogrammetry 2026-12 (owner photos)" --kind photo`,
   one per length, plus `roof_z` points (σ 0.05 m) for any plane with 30+ points; the gauge and tape readings go in the same way with σ 0.25 per 12 and 1 cm.

## Expected accuracy (stated up front, to check, not promised)

Wall and eave lengths 2 to 5 cm after the tape scaling; heights of the eave above ground 3 to 5 cm; roof pitch 0.5 to 1° on a face seen at a grazing angle
from the ground, so treat the gauge as the truth for pitch; chimney and vent positions 5 to 10 cm.

## What can go wrong

* Too few photos where the roof edge meets the sky (the sparse model has no points there): shoot Ring B with the eave in the upper third of the frame.
* Moving cars or people between frames: do the walk quickly, once.
* A phone that crops or stabilises video-style: shoot stills, not video; if the focal length drifts add `--ImageReader.camera_params` from a quick `photo-info`.
* CPU time: drop to 1,600 px or to a sequential matcher (`colmap sequential_matcher --SequentialMatching.loop_detection 0`) if 60 minutes is too long.

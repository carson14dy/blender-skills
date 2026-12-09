# GPU job v4: render fixes, office, Sioux Falls turntable (one fresh box)

Supersedes the run section of `GPU_JOB.md` (its rules, slots and polling still apply: 98 credits/h, `max_credits_per_hour: 98`, `auto_pause_minutes: 10`,
poll <= 50 s, stop the box first on DONE/FAIL/6 min silence/over time). New files only; the v3 runner and bundle are untouched.

| What | File | sha256 |
|---|---|---|
| runner v4 | `bundles/render_chain_v4.sh` | `efba5bdb9175ec898faaac0b976a0639212210c2018813a898da3c63e9ed762a` |
| main bundle `rj-1a0153` (kit with the fixes, Sioux Falls m1 + check variants) | `bundles/rj-1a0153.zip` | `2398ae1d7f918082963d1fbf2e96ed42a31cbc81615c5a450b6abf2c3069531e` |
| office bundle `rj-5a5768` (measure lane rj-8c232c @ ac5b9d9 + house body 1ed1daa) | `bundles/rj-5a5768.zip` | `ad97da3f40662754e9fe7e7e6e44abed8ab667982ddea6e93761f954dcbd20c1` |

**Office caveat:** the body (1ed1daa) was built on the roof of f5e3b85; the measure lane has since changed the garage pitch (3.9) and the garage planes
(rj-8c232c). Roof G6 passes (254.234 vs 254.23 m2), but the body's garage walls were not rebuilt on that roof: wait for the house-body lane's rebuild
(then `prep_office_bundle.py --body-dir ...` gives a new office id) or render the office without the check of that fit.

## The four fixes (before/after crops in `v4_proofs/`)
1. **aerial_34 seam** (`1_seam_aerial_before_after.jpg`): not the edge guard (ablation without any inset: seam stays). It is the shared diagonal of two sliver
   triangles of one plane: Cycles' adaptive subdivision dices the two sides differently and leaves a dashed dark seam. Coplanar triangle pairs are merged
   into convex quads (`owner_look._quadrangulate`, bmesh join_triangles); outline untouched; relief unchanged.
2. **valley crop** (`2_valley_before_after.jpg`): the pattern was right (rectifying the old crop onto the plane gives horizontal courses, perpendicular tabs); the
   crop looked along the valley at a grazing angle. The camera now looks at the valley from above along the mean normal of its two planes. New UV-space check
   per plane (`uv_frame_check`, printed and in the manifest, enforced by owner_check): courses parallel to the plane's eave (<= 0.1 deg), 1 UV = 1 m in
   both directions, no shear. Measured on all planes: eave angle <= 0.0007 deg, scale error <= 1e-5, shear <= 1e-5.
3. **ground crack** (`3_crack_before_after.jpg`): the lawn tile's open edge hovered a few cm over the grade plane; the occluded underside showed black. The
   tile's outer rim vertices are lowered to just under the grade plane (`render_demo_owner.fix_site_edges`, in the manifest). Office:
   `5_office_terrain_seam_before_after.jpg`, the terrain cut for the body's ground patch now removes only whole faces inside, lowers the patch 1.5 cm and
   closes the step with a skirt (`body_apply.py`).
4. **hero framing** (`4_hero_framing_before_after.jpg`): the clear-radius floor used the 68 m lawn tile. The clear box now ignores ground cover, and the hero
   moves along its own line of sight until the house's real vertices span 65 % of the width (`OWNER_HERO_WIDTH`), manifest `hero_framing`. Blender-Suite
   scripts are unchanged and pinned.

## Start (fresh rental; slots: checks.zip, media.zip, office_checks.zip, office_media.zip)
```bash
mkdir -p /workspace/rl/logs /workspace/rl/in && cd /workspace/rl &&
cat > put.json <<'EOF2'
{"checks.zip": "<url>", "media.zip": "<url>", "office_checks.zip": "<url>", "office_media.zip": "<url>"}
EOF2
if [ -d code/.git ]; then git -C code fetch -q --depth 1 origin main && git -C code reset -q --hard FETCH_HEAD;
else git clone -q --depth 1 https://github.com/carson14dy/Blender-Suite code; fi && git -C code log --oneline -1 &&
curl -fsSL -o render_chain_v4.sh 'https://raw.githubusercontent.com/carson14dy/blender-skills/claude/gpu-render/handoffs/gpu-render/bundles/render_chain_v4.sh' && echo 'efba5bdb9175ec898faaac0b976a0639212210c2018813a898da3c63e9ed762a  render_chain_v4.sh' | sha256sum -c
ONLY_MODELS=m1 SKIP_J3=1 SKIP_J4=1 TT_FORCE=1 PUT_JSON=/workspace/rl/put.json \
BUNDLE_URL='https://raw.githubusercontent.com/carson14dy/blender-skills/claude/gpu-render/handoffs/gpu-render/bundles/rj-1a0153.zip' BUNDLE_SHA256=2398ae1d7f918082963d1fbf2e96ed42a31cbc81615c5a450b6abf2c3069531e \
OFFICE_BUNDLE_URL='https://raw.githubusercontent.com/carson14dy/blender-skills/claude/gpu-render/handoffs/gpu-render/bundles/rj-5a5768.zip' OFFICE_BUNDLE_SHA256=ad97da3f40662754e9fe7e7e6e44abed8ab667982ddea6e93761f954dcbd20c1 \
  nohup bash render_chain_v4.sh rj-1a0153 > logs/rj-1a0153.log 2>&1 < /dev/null &
sleep 8; tail -5 /workspace/rl/logs/rj-1a0153.status
```
Poll: `logs/rj-1a0153.status`, markers in `out/rj-1a0153/`. Order: gpu_smoke -> env -> m1 stills -> m1 turntable (TT_FORCE: no budget check, still under
TOTAL_CAP_S 4500 s with the office and results time reserved) -> crops -> J2 m1 + displacement check -> office (3 stills, J2, no turntable unless it fits) -> results.
Stills 5.7 s each, 240-frame turntable about 25 min / 41 credits.

Estimate: smoke 3-5 min, env 1-1.5, m1 stills+crops 1, turntable ~25, J2 m1 ~3, office ~5, results ~3-5: about 42-48 min, about 70-80 credits (hard cap 75 min).

#!/usr/bin/env bash
# run_crop.sh NAME CAM x0,y0,x1,y1 [ENV...]  : CPU 8-sample render of one camera region with the repo kit on the m1 model -> v4/NAME/stills/CAM.png
S=/tmp/claude-0/s/302727939390/scratchpad; M=$S/v4/b/rj-e72a46/models/m1; G=${KIT:-/home/user/blender-skills/.claude/skills/roof-studio-lab/scripts/gpu}
NAME=$1; CAM=$2; BORDER=$3; shift 3
rm -rf $S/v4/$NAME
env "$@" OWNER_DEBUG_CAM=$CAM OWNER_BORDER=$BORDER RTX6000_ALLOW_CPU=1 RENDER_DEMO_ORIG=/home/user/blender-suite/property-model-pipeline/scripts/blender/render_demo.py \
  $S/venv/bin/python $G/render_demo_owner.py ${MODEL:-$M/model_site.blend} $S/v4/$NAME --job ${JOB:-$M/render_job.json} --device cpu --only stills --samples ${SAMPLES:-8} > $S/v4/$NAME.log 2>&1
ls $S/v4/$NAME/stills 2>/dev/null; grep -a "ABL\|Error\|Traceback" $S/v4/$NAME.log | head -5

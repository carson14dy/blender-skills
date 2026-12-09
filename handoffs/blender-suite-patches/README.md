# Blender-Suite patches

`0001-Make-the-RTX-PRO-6000-render-profile-the-default-for.patch` makes the rtx6000/1 render profile the default for
every beauty render in Blender-Suite (base: Blender-Suite main ac02c0b). It is kept here because this session could not
push to Blender-Suite.

What it changes:
- render_rtx6000.py and its tests go into property-model-pipeline/scripts/blender/.
- render_demo.py: stills and turntable use the beauty tier; train views use the dataset tier.
- virtual-homes: its renders use the dataset tier.
- SKILL.md, CLAUDE.md and the runbook are updated.

Tests: run_tests.py T1-T8 ALL PASS; pytest 482 passed, 4 skipped (property-model-pipeline and virtual-homes).

Apply it:

    git -C Blender-Suite checkout -b claude/rtx6000-profile main
    git -C Blender-Suite am /path/to/0001-Make-the-RTX-PRO-6000-render-profile-the-default-for.patch

Merging it into Blender-Suite main changes render_demo.py. The GPU chain pins Blender-Suite at ac02c0b, so update the
pins in the chain at the same time.

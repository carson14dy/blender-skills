import bpy,sys,os
os.environ["RTX6000_ALLOW_CPU"]="1"
sys.path.insert(0,'/home/user/blender-skills/.claude/skills/roof-studio-lab/scripts/gpu')
import owner_look as OL
from mathutils import Vector
bpy.ops.wm.open_mainfile(filepath=sys.argv[-1])
sc=bpy.context.scene
info=OL.apply_roof_displacement(bpy,sc,'/home/user/blender-skills/.claude/skills/roof-studio-lab/scripts/gpu',dicing_px=1.0)
ob=bpy.data.objects["Roof (displaced)"]; me=ob.data
bb=[ob.matrix_world@Vector(c) for c in ob.bound_box]
print("MESH polys",len(me.polygons),"verts",len(me.vertices),"bbox",[round(min(p[i] for p in bb),2) for i in range(3)],[round(max(p[i] for p in bb),2) for i in range(3)])
import collections
print("nverts hist",collections.Counter(len(p.vertices) for p in me.polygons))

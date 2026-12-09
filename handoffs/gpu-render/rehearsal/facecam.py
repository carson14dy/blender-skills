"""facecam.py : camera along the normal of a roof facet, looking at a point on it (CPU 8-sample rehearsal; env-driven).
FC_BLEND, FC_FACETS, FC_OUT, FC_FACET (id), FC_DIST (m, default 2.5), FC_DU, FC_DV (offset from the centre along u / up-slope, m), FC_SAMPLES"""
import bpy,sys,os,math,json
os.environ.setdefault("RTX6000_ALLOW_CPU","1")
sys.path.insert(0,os.environ.get("FC_GPU","/home/user/blender-skills/.claude/skills/roof-studio-lab/scripts/gpu"))
from mathutils import Vector
import owner_look as OL
E=os.environ
bpy.ops.wm.open_mainfile(filepath=E["FC_BLEND"])
sc=bpy.context.scene; sc.render.engine="CYCLES"; sc.cycles.device="CPU"
OL.apply_owner_settings(bpy,sc)
sc.cycles.device="CPU"; sc.cycles.samples=int(E.get("FC_SAMPLES","8")); sc.cycles.use_denoising=False; sc.cycles.adaptive_threshold=0.0
sc.render.resolution_x,sc.render.resolution_y=1600,900
if E.get("FC_FLAT"):   # no displacement: baseline
    pass
info=OL.apply_roof_displacement(bpy,sc,os.environ.get("FC_GPU","/home/user/blender-skills/.claude/skills/roof-studio-lab/scripts/gpu"),dicing_px=1.0)
w=bpy.data.worlds.new("w"); sc.world=w; w.use_nodes=True
w.node_tree.nodes["Background"].inputs[0].default_value=(0.62,0.72,0.86,1); w.node_tree.nodes["Background"].inputs[1].default_value=0.65
sd=bpy.data.lights.new("sun","SUN"); sd.energy=3.5; sd.angle=math.radians(1.5)
so=bpy.data.objects.new("sun",sd); sc.collection.objects.link(so); so.rotation_euler=(math.radians(45),0,math.radians(215))
fac=json.load(open(E["FC_FACETS"]))
f=[x for x in fac["facets"] if x["id"]==int(E["FC_FACET"])][0]
n=Vector(f["normal"]); r=math.radians(f["azimuth"]); down=Vector((math.sin(r),math.cos(r),0))
s=(down-n*down.dot(n)).normalized(); a=s.cross(n).normalized()
t=Vector(f["centre"])+a*float(E.get("FC_DU","0"))+(-s)*float(E.get("FC_DV","0"))
cam=bpy.data.objects.new("c",bpy.data.cameras.new("c")); sc.collection.objects.link(cam)
cam.data.lens=50; cam.data.sensor_width=36
cam.location=t+n*float(E.get("FC_DIST","2.5"))
# image up = up-slope (-s), image right = a
rot=(a,(-s),n)  # columns x,y,z of camera frame: x=right, y=up, z=back (toward viewer, along n)
from mathutils import Matrix
rt=(-s).cross(n).normalized()
M=Matrix(((rt.x,(-s).x,n.x),(rt.y,(-s).y,n.y),(rt.z,(-s).z,n.z)))
cam.rotation_euler=M.to_euler()
sc.camera=cam
sc.render.filepath=E["FC_OUT"]; sc.render.use_file_extension=False
bpy.ops.render.render(write_still=True)
print("facecam: wrote",E["FC_OUT"],"facet",f["id"],"u axis",tuple(round(x,3) for x in a),"up",tuple(round(x,3) for x in -s))

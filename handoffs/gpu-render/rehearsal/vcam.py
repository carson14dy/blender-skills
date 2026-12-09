"""vcam.py : render the detail-crop camera of a model (CPU, 8 samples, 1600x900). env: FC_BLEND, FC_GPU (kit dir), FC_OUT, FC_CAM_LOC "x,y,z", FC_CAM_TGT "x,y,z", FC_LENS (35), FC_SAMPLES"""
import bpy,sys,os,math,json
os.environ.setdefault("RTX6000_ALLOW_CPU","1")
E=os.environ
sys.path.insert(0,E["FC_GPU"])
from mathutils import Vector
import owner_look as OL
bpy.ops.wm.open_mainfile(filepath=E["FC_BLEND"])
sc=bpy.context.scene; sc.render.engine="CYCLES"
OL.apply_owner_settings(bpy,sc)
sc.cycles.device="CPU"; sc.cycles.samples=int(E.get("FC_SAMPLES","8")); sc.cycles.use_denoising=False; sc.cycles.adaptive_threshold=0.0
sc.render.resolution_x,sc.render.resolution_y=int(E.get("FC_W","1600")),int(E.get("FC_H","900"))
info=OL.apply_roof_displacement(bpy,sc,E["FC_GPU"],dicing_px=1.0)
w=bpy.data.worlds.new("w"); sc.world=w; w.use_nodes=True
w.node_tree.nodes["Background"].inputs[0].default_value=(0.62,0.72,0.86,1); w.node_tree.nodes["Background"].inputs[1].default_value=0.65
sd=bpy.data.lights.new("sun","SUN"); sd.energy=3.5; sd.angle=math.radians(1.5)
so=bpy.data.objects.new("sun",sd); sc.collection.objects.link(so); so.rotation_euler=(math.radians(45),0,math.radians(215))
loc=Vector([float(x) for x in E["FC_CAM_LOC"].split(",")]); tgt=Vector([float(x) for x in E["FC_CAM_TGT"].split(",")])
cam=bpy.data.objects.new("c",bpy.data.cameras.new("c")); sc.collection.objects.link(cam)
cam.data.lens=float(E.get("FC_LENS","35")); cam.location=loc
cam.rotation_euler=(tgt-loc).to_track_quat("-Z","Y").to_euler(); sc.camera=cam
sc.render.filepath=E["FC_OUT"]; sc.render.use_file_extension=False
bpy.ops.render.render(write_still=True); print("vcam: wrote",E["FC_OUT"])

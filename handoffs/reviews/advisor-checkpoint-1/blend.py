import bpy, sys, math
from mathutils import Vector
bpy.ops.wm.open_mainfile(filepath='SCRATCH/bundle/rj-3d1c6f/model_site.blend')
print('blender file version',bpy.data.version,'scene unit',bpy.context.scene.unit_settings.system,bpy.context.scene.unit_settings.scale_length)
objs=[o for o in bpy.data.objects]
print(len(objs),'objects')
for o in sorted(objs,key=lambda o:o.name):
    if o.type!='MESH':
        print('  %-40s %s'%(o.name,o.type)); continue
    me=o.data; mw=o.matrix_world
    vs=[mw@v.co for v in me.vertices]
    if not vs: continue
    mn=[min(v[i] for v in vs) for i in range(3)]; mx=[max(v[i] for v in vs) for i in range(3)]
    area=0
    for p in me.polygons:
        pv=[vs[i] for i in p.vertices]
        n=Vector((0,0,0))
        for i in range(len(pv)):
            a=pv[i]; b=pv[(i+1)%len(pv)]; n+=a.cross(b)
        area+=n.length/2
    print('  %-40s v%5d f%5d bbox (%.2f,%.2f,%.2f)-(%.2f,%.2f,%.2f) area %.2f m2 mats %s'%(o.name,len(vs),len(me.polygons),*mn,*mx,area,[m.name for m in me.materials if m][:3]))

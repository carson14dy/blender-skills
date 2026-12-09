import bpy, math, numpy as np, glob
from mathutils import Vector
fp=glob.glob('SCRATCH/c2/b/*/model_site.blend')[0]
bpy.ops.wm.open_mainfile(filepath=fp)
FT=0.3048; tot=0; plan=0
print(len(bpy.data.objects),'objects')
for o in sorted(bpy.data.objects,key=lambda o:o.name):
    if o.type=='MESH' and len(o.data.polygons)<=3 and (o.name.startswith('F') or 'roof' in o.name.lower() or 'face' in o.name.lower()):
        mw=o.matrix_world
        for poly in o.data.polygons:
            P=np.array([mw@o.data.vertices[i].co for i in poly.vertices]); c=P.mean(0); _,s,vt=np.linalg.svd(P-c); n=vt[2]; n=n if n[2]>0 else -n
            nn=np.zeros(3)
            for i in range(len(P)): nn+=np.cross(P[i],P[(i+1)%len(P)])
            a=np.linalg.norm(nn)/2
            if abs(n[2])<0.5: continue
            tot+=a; plan+=abs(nn[2])/2
            print('%-22s pitch %.2f/12 az %.1f area %.1f ft2 planarity %.4f m verts %s'%(o.name,12*math.hypot(n[0],n[1])/n[2],math.degrees(math.atan2(n[0],n[1]))%360,a/FT**2,np.abs((P-c)@n).max(),[tuple(round(float(x),2) for x in p) for p in P]))
print('roof total %.1f ft2 = %.2f sq, plan %.1f ft2'%(tot/FT**2,tot/FT**2/100,plan/FT**2))
for o in bpy.data.objects:
    if o.type=='CURVE':
        mw=o.matrix_world; segs=[]
        for sp in o.data.splines:
            pts=[mw@Vector(p.co[:3]) for p in sp.points] or [mw@p.co for p in sp.bezier_points]
            segs.append(round(sum((b-a).length for a,b in zip(pts[:-1],pts[1:]))/FT,1))
        print('%-24s pieces %s sum %.1f'%(o.name,segs,sum(segs)))
names=sorted(o.name for o in bpy.data.objects)
print([n for n in names if not n.startswith(('corner','fascia','soffit','gutter','foundation'))])
for o in bpy.data.objects:
    if o.type=='MESH' and any(k in o.name.lower() for k in ('wall','chimney','flue','boot','vent','deck','step')):
        V=np.array([o.matrix_world@v.co for v in o.data.vertices]); print('  %-28s bbox (%.2f,%.2f,%.2f)-(%.2f,%.2f,%.2f)'%(o.name,*V.min(0),*V.max(0)))
import subprocess

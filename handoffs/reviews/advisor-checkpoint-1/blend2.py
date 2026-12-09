import bpy, math, numpy as np
from mathutils import Vector
bpy.ops.wm.open_mainfile(filepath='SCRATCH/bundle/rj-3d1c6f/model_site.blend')
FT=0.3048
tot=0
for nm in ('F1 3.8-12','F2 3.8-12','F3 3.9-12','F4 3.0-12'):
    o=bpy.data.objects[nm]; mw=o.matrix_world; P=np.array([mw@o.data.vertices[i].co for i in o.data.polygons[0].vertices])
    c=P.mean(0); _,s,vt=np.linalg.svd(P-c); n=vt[2]; n=n if n[2]>0 else -n
    pitch=12*math.hypot(n[0],n[1])/n[2]; az=math.degrees(math.atan2(n[0],n[1]))%360
    nn=np.zeros(3)
    for i in range(len(P)): nn+=np.cross(P[i],P[(i+1)%len(P)])
    area=np.linalg.norm(nn)/2; plan=abs(nn[2])/2; tot+=area
    print('%s: pitch %.2f/12 az %.1f area %.1f ft2 plan %.1f ft2 max out-of-plane %.4f m'%(nm,pitch,az,area/FT**2,plan/FT**2,np.abs((P-c)@n).max()))
    print('    ',[tuple(round(float(x),2) for x in p) for p in P])
print('total sloped %.1f ft2 = %.2f sq'%(tot/FT**2,tot/FT**2/100))
for o in bpy.data.objects:
    if o.type=='CURVE':
        mw=o.matrix_world; L=0; segs=[]
        for sp in o.data.splines:
            pts=[mw@Vector(p.co[:3]) for p in (sp.points if sp.points else [])] or [mw@p.co for p in sp.bezier_points]
            for a,b in zip(pts[:-1],pts[1:]): L+=(b-a).length
            if pts: segs.append((tuple(round(x,2) for x in pts[0]),tuple(round(x,2) for x in pts[-1]),round(sum((b-a).length for a,b in zip(pts[:-1],pts[1:]))/FT,1)))
        print('%-22s measured %.1f ft, %d pieces'%(o.name,L/FT,len(segs)))
        for s_ in segs: print('      ',s_)
names=[o.name.lower() for o in bpy.data.objects]
for key in ('chimney','flue','vent','pipe','boot','solar','panel','deck','step','door','window','label','text'):
    print(key,[n for n in names if key in n][:6])
print('custom props', {o.name:dict(o.items()) for o in bpy.data.objects if len(o.keys())>0 and o.type!='MESH'} )
print('scene props',dict(bpy.context.scene.items()) if len(bpy.context.scene.keys()) else None)
import re
txt=[t.name for t in bpy.data.texts]; print('texts',txt)
# terrain heights north vs south of the house
t=bpy.data.objects['Terrain (LiDAR ground)']; V=np.array([t.matrix_world@v.co for v in t.data.vertices])
def band(x0,x1,y0,y1):
    m=(V[:,0]>x0)&(V[:,0]<x1)&(V[:,1]>y0)&(V[:,1]<y1); return np.median(V[m,2]),m.sum()
print('terrain median z: north strip',band(-5,6,9,13),'south strip',band(-8,0,-9,-6),'east of main block (steps)',band(8.5,11,-3,2))

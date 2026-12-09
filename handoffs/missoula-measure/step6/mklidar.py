import json, sys, numpy as np
D="/tmp/claude-0/s/185302153436/scratchpad/"; J=D+"jobs2/office/"
sys.path.insert(0,"/home/user/blender-skills/.claude/skills/rooftec-roof-measure/scripts")
from roofmeasure import mt_desk
P=np.load(D+"step6/cells.npy")
pl=mt_desk.ransac_planes(P)
lab=np.full(len(P),-1.0); planes=[]
order=sorted(range(len(pl)),key=lambda i:-len(pl[i]["idx"]))
for k,i in enumerate(order):
    lab[pl[i]["idx"]]=k
    a,b,c=pl[i]["abc"]; n=len(pl[i]["idx"])
    import math
    pitch=math.hypot(a,b)*12
    planes.append({"label":k,"n":n,"pitch_rise_per_12":round(pitch,2),"azimuth":round((math.degrees(math.atan2(-a,-b)))%360,1),
                   "area_cells_m2":round(n*0.9144**2,1),"centroid":[round(float(P[pl[i]["idx"],0].mean()),2),round(float(P[pl[i]["idx"],1].mean()),2),round(float(P[pl[i]["idx"],2].mean()),2)],"z_max":round(float(P[pl[i]["idx"],2].max()),2),"rms_m":round(float(pl[i]["rms"]),3)})
# keep the tree plane (> 5 m) labelled -1 so it counts as unassigned noise, as a plane table would show it
for k,p in enumerate(planes):
    pass
lab[P[:,2]>=5.0]=-1   # canopy (above any possible ridge): unassigned returns, not roof
planes=[p for p in planes if p['z_max']<5.0]
np.save(J+"data/lidar_roof.npy", np.column_stack([P,lab]))
R=np.load(D+"step6/rasters.npz"); g0=971.499
X,Y,dsm,dtm=(R[k].ravel() for k in ("X","Y","dsm","dtm"))
okc=np.isfinite(dsm)&np.isfinite(dtm)
gp=np.column_stack([X[okc],Y[okc],dtm[okc]-g0,np.full(okc.sum(),2.0),np.ones(okc.sum()),np.ones(okc.sum())])
hi=okc&((dsm-dtm)>0.5)
op=np.column_stack([X[hi],Y[hi],dsm[hi]-g0,np.full(hi.sum(),1.0),np.ones(hi.sum()),np.ones(hi.sum())])
np.save(J+"data/lidar_points.npy", np.vstack([gp,op]))
outline=json.load(open(D+"step6/outline.json"))["outline"]
json.dump({"dataset":"Montana State Library 2019 3-ft surface raster (cell centres; no point cloud exists for Missoula)","year":2019,
 "flight_date":"2019-05-23","leaf_on":True,"density_pts_m2":round(1/0.9144**2,2),"roof_outline":[[x,y] for x,y in outline],
 "ground_plane":[0,0,0],"planes":planes,"source_kind":"raster-cells"}, open(J+"data/lidar.json","w"), indent=1)
print(planes)

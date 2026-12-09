import json, sys, math, numpy as np
D="/tmp/claude-0/s/185302153436/scratchpad/"; J=D+"jobs4/office/"
sys.path.insert(0,"/home/user/blender-skills/.claude/skills/rooftec-roof-measure/scripts")
from roofmeasure import mt_desk
P=np.load(D+"step8/cells.npy"); doc=json.load(open(D+"step8/roof_cons.json"))
pl=mt_desk.ransac_planes(P); top=max(max(c[2] for c in p["polygon"]) for p in doc["planes"])
lab=np.full(len(P),-1.0); planes=[]
for k,i in enumerate(sorted(range(len(pl)),key=lambda i:-len(pl[i]["idx"]))):
    idx=pl[i]["idx"]
    if P[idx,2].max()>=top+0.4: continue
    lab[idx]=len(planes); a,b,c=pl[i]["abc"]
    planes.append({"label":len(planes),"n":len(idx),"pitch_rise_per_12":round(math.hypot(a,b)*12,2),"azimuth":round(math.degrees(math.atan2(-a,-b))%360,1),
      "area_cells_m2":round(len(idx)*0.9144**2,1),"centroid":[round(float(P[idx,k_].mean()),2) for k_ in range(3)],"z_max":round(float(P[idx,2].max()),2),"rms_m":round(float(pl[i]["rms"]),3)})
np.save(J+"data/lidar_roof.npy",np.column_stack([P,lab]))
R=np.load(D+"step6/rasters.npz"); g0=971.499
X,Y,dsm,dtm=(R[k].ravel() for k in ("X","Y","dsm","dtm")); ok=np.isfinite(dsm)&np.isfinite(dtm)
gp=np.column_stack([X[ok],Y[ok],dtm[ok]-g0,np.full(ok.sum(),2.0),np.ones(ok.sum()),np.ones(ok.sum())])
hi=ok&((dsm-dtm)>0.5); op=np.column_stack([X[hi],Y[hi],dsm[hi]-g0,np.full(hi.sum(),1.0),np.ones(hi.sum()),np.ones(hi.sum())])
np.save(J+"data/lidar_points.npy",np.vstack([gp,op]))
fused=json.load(open("/home/user/blender-skills/.claude/skills/rooftec-roof-measure/references/office-example/trace-consensus.json"))
json.dump({"dataset":"Montana State Library 2019 3-ft surface raster (cell centres; no point cloud exists for Missoula)","year":2019,"flight_date":"2019-05-23","leaf_on":True,
 "density_pts_m2":round(1/0.9144**2,2),"roof_outline":fused["outline"],"ground_plane":[0,0,0],"planes":planes,"source_kind":"raster-cells"},open(J+"data/lidar.json","w"),indent=1)
print(len(planes),"planes")

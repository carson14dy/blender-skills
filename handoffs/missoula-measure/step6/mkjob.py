import json, math, numpy as np
D="/tmp/claude-0/s/185302153436/scratchpad/"
J=D+"jobs/office/"
P=np.load(D+"step6/cells.npy")
# neutral outlier cut: cells more than 1.0 m above the 98th percentile of the roof cells are chimneys / tree tops
import sys
sys.path.insert(0,"/home/user/blender-skills/.claude/skills/rooftec-roof-measure/scripts")
from roofmeasure import mt_desk
pl=mt_desk.ransac_planes(P)   # accepted planes only (>= 8 cells within 0.12 m): the analogue of the pipeline's lidar plane table
keep=np.zeros(len(P),bool)
for p in pl: keep[p["idx"]]=True
keep &= P[:,2] < 5.0   # canopy: nothing on a one-storey gable is above ~4.6 m (ridge from the spec), so a plane above 5 m is a tree
Pk=P[keep]
print("cells",len(P),"in accepted planes",len(Pk),"planes",len(pl))
def to_xy(az,u,v):
    a=math.radians(az); e=np.array([math.sin(a),math.cos(a)]); n=np.array([-math.cos(a),math.sin(a)])
    return u*e+v*n
ovh=0.45; rake=0.30
# main wing, az 103.4: drip u -9.05..7.13, v -3.72..8.13 (desk planes), plates from the desk eave heights
Maz=103.4
Mu0,Mu1=-9.05+rake,7.13-rake; Mv0,Mv1=-3.72+ovh,8.13-ovh
Mc=to_xy(Maz,(Mu0+Mu1)/2,(Mv0+Mv1)/2)
t=3.82/12
# garage wing, az 14.0 (ridge parallel to the cross axis, gable end toward the street at the south)
Gaz=14.0
Gu0,Gu1=-11.66+rake,1.2; Gv0,Gv1=-10.23+ovh,-0.8-ovh
Gc=to_xy(Gaz,(Gu0+Gu1)/2,(Gv0+Gv1)/2)
spec={"wings":[
 {"id":"M","type":"gable","label":"main house","cx":round(float(Mc[0]),2),"cy":round(float(Mc[1]),2),"azimuth":Maz,
  "length":round(Mu1-Mu0,2),"width":round(Mv1-Mv0,2),"eave_height":round(2.28+ovh*t,2),"eave_height_b":round(3.15+ovh*t,2),
  "pitch":round(t,3),"eave_overhang":ovh,"rake_overhang":rake},
 {"id":"G","type":"gable","label":"attached garage, cross gable facing the street","cx":round(float(Gc[0]),2),"cy":round(float(Gc[1]),2),"azimuth":Gaz,
  "length":round(Gu1-Gu0,2),"width":round(Gv1-Gv0,2),"eave_height":round(2.58+ovh*t,2),"eave_height_b":round(3.30+ovh*3.54/12,2),
  "pitch":round(t,3),"pitch_b":round(3.54/12,3),"eave_overhang":ovh,"rake_overhang":rake}],
 "free":["M.cx","M.cy","M.azimuth","M.length","M.width","M.eave_height","M.eave_height_b","M.pitch",
         "G.cx","G.cy","G.azimuth","G.length","G.width","G.eave_height","G.eave_height_b","G.pitch","G.pitch_b"],
 "ties":[["M.eave_overhang","G.eave_overhang"]],
 "priors":{"M.eave_overhang":{"value":0.45,"sigma":0.15}}}
json.dump(spec,open(J+"spec.json","w"),indent=1)
obs=[{"target":"roof_z","points":[[round(float(x),3),round(float(y),3),round(float(z),3)] for x,y,z in Pk],
      "sigma":0.12,"source":"MT 3-ft DSM 2019 (cell centres, above local ground)","kind":"lidar","date":"2019-05"}]
ol=json.load(open(D+"step6/outline.json"))["outline"]
obs.append({"target":"outline","which":"roof_outline","polygon":[[round(x,3),round(y,3)] for x,y in ol[:-1]],
            "sigma":0.30,"source":"MT state lidar footprint, squared (drip edge)","kind":"footprint"})
json.dump(obs,open(J+"observations.json","w"),indent=1)
json.dump({"datum_m":0.0},open(J+"datum.json","w"))
site=json.load(open(J+"site.json")); site["datum_m"]=0.0; site["ground"]=[0,0,0.0]
json.dump(site,open(J+"site.json","w"),indent=1)
print(json.dumps(spec["wings"],indent=0))

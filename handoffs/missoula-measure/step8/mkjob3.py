import json, math, sys, shutil, os, numpy as np
D="/tmp/claude-0/s/185302153436/scratchpad/"; SK="/home/user/blender-skills/.claude/skills/rooftec-roof-measure"
sys.path.insert(0, SK+"/scripts")
from roofmeasure import mt_desk
doc=json.load(open(D+"step8/roof_cons.json")); P=np.load(D+"step8/cells.npy"); tr=json.load(open(SK+"/references/office-example/trace-consensus.json"))
J=D+"jobs4/office/"; os.makedirs(J+"data",exist_ok=True)
ovh=0.45; rake=0.30
pl={p["id"]:p for p in doc["planes"]}
def eq(p):
    q=np.array(p["polygon"]); A=np.column_stack([q[:,0],q[:,1],np.ones(len(q))]); return np.linalg.lstsq(A,q[:,2],rcond=None)[0]
EQ={i:eq(p) for i,p in pl.items()}
az=lambda i: pl[i]["azimuthDeg"]
north=[i for i in pl if abs(((az(i)-13.4)+180)%360-180)<25][0]; south=[i for i in pl if abs(((az(i)-193.4)+180)%360-180)<25][0]
rest=[i for i in pl if i not in (north,south)]; east=[i for i in rest if 40<az(i)<140][0]; west=[i for i in rest if i!=east][0]
def frame(a):
    r=math.radians(a); return np.array([math.sin(r),math.cos(r)]), np.array([-math.cos(r),math.sin(r)])
def xy(a,u,v):
    e,n=frame(a); return u*e+v*n
def z_on(i,a,u,v):
    x,y=xy(a,u,v); c=EQ[i]; return float(c[0]*x+c[1]*y+c[2])
def pitch(i): return float(math.hypot(EQ[i][0],EQ[i][1]))
maz=(az(north)+az(south)-180)/2+90; gaz=((az(east)+az(west)-180)/2+90)%180
verts=dict(zip(tr["vertexNames"],np.array(tr["outline"])))
def ext(ids,a):
    e,n=frame(a); q=np.array([[c[0],c[1]] for i in ids for c in pl[i]["polygon"]]); return q@e,q@n
um,vm=ext([north,south],maz)
M_u0,M_u1=um.min()+rake,um.max()-rake; M_vn=vm.max()-ovh; M_vs=vm.min()+ovh
um_mid=(M_u0+M_u1)/2
def wing(wid,label,a,ppos,pneg,u0,u1,vpos,vneg,**kw):
    c=xy(a,(u0+u1)/2,(vpos+vneg)/2); um_=(u0+u1)/2
    return {"id":wid,"type":"gable","label":label,"cx":round(float(c[0]),3),"cy":round(float(c[1]),3),"azimuth":round(a,3),"length":round(u1-u0,3),"width":round(vpos-vneg,3),
            "eave_height":round(z_on(ppos,a,um_,vpos),3),"eave_height_b":round(z_on(pneg,a,um_,vneg),3),"pitch":round(pitch(ppos),4),"pitch_b":round(pitch(pneg),4),**kw}
M=wing("M","main house",maz,north,south,M_u0,M_u1,M_vn,M_vs,eave_overhang=ovh,rake_overhang=rake)
M["eave_height"]=round(M["eave_height"]+0.0,3)
gu,gv=ext([east,west],gaz)
e_g,n_g=frame(gaz)
# the garage's north wall line (E3-GNE) in the garage frame; the east protrusion ends there
u_line=float(np.mean([verts["E3"]@e_g, verts["GNE"]@e_g]))
G1_u0=gu.min()+rake; G1_u1=u_line-rake
G_vw=gv.max()-ovh; G_ve=gv.min()+ovh
G1=wing("G","attached garage, cross gable facing the street",gaz,west,east,G1_u0,G1_u1,G_vw,G_ve,eave_overhang=ovh,rake_overhang=rake)
# G2: the same planes carried north under the house roof, up to the house's east wall: a roof-only patch (no walls), eave heights read off the same planes
v_wall=float(np.mean([verts["NE"]@n_g, verts["E3"]@n_g]))
ridge_u=max((np.array(pl[i]["polygon"])[:,:2]@e_g).max() for i in (east,west))
G2_u0=G1_u1-0.5; G2_u1=ridge_u+0.2
G2=wing("P","garage roof run on under the house roof",gaz,west,east,G2_u0,G2_u1,G_vw+ovh,v_wall,eave_overhang=0.0,rake_overhang=0.0,roof_only=True)
u_ref=(G1_u0+G1_u1)/2        # both wings read their plate heights at ONE u, so P is exactly the same planes as G and the two merge into one facet
G2["eave_height"]=round(z_on(west,gaz,u_ref,G_vw+ovh),3); G2["eave_height_b"]=round(z_on(east,gaz,u_ref,v_wall),3)
spec={"wings":[M,G1,G2],"free":["M.cx","M.cy","M.azimuth","M.length","M.width","M.eave_height","M.eave_height_b","M.pitch"],
      "ties":[["M.eave_overhang","G.eave_overhang"]],"priors":{"M.eave_overhang":{"value":0.45,"sigma":0.15}},
      "note":"the garage wing G and its roof-only patch P are held from the desk fit's planes (their eave heights are read off the same planes so P and G are one facet); only the house block is free"}
json.dump(spec,open(J+"spec.json","w"),indent=1)
top=max(max(c[2] for c in p["polygon"]) for p in doc["planes"])
pln=mt_desk.ransac_planes(P); keep=np.zeros(len(P),bool)
for p in pln: keep[p["idx"]]=True
keep&=P[:,2]<top+0.4; Pk=P[keep]
obs=[{"target":"roof_z","points":[[round(float(x),3),round(float(y),3),round(float(z),3)] for x,y,z in Pk],"sigma":0.12,"source":"MT 3-ft DSM 2019 (cell centres, above local ground)","kind":"lidar","date":"2019-05"},
     {"target":"outline","which":"roof_outline","polygon":tr["outline"],"sigma":0.25,"source":"roof-history consensus of the City 2020/2023/2026 aerials (shape sigma 0.1-0.13 m; 0.25 m kept for the common shift)","kind":"aerial_trace"}]
json.dump(obs,open(J+"observations.json","w"),indent=1)
shutil.copy(D+"jobs/office/site.json",J+"site.json")
print(json.dumps([{k:v for k,v in w.items() if k in("id","cx","cy","azimuth","length","width","eave_height","eave_height_b","pitch","pitch_b")} for w in (M,G1,G2)],indent=0))

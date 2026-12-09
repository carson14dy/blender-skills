import os, sys, shutil, json, numpy as np
SK="/home/user/blender-skills/.claude/skills/rooftec-roof-measure"
sys.path.insert(0, SK+"/scripts")
from roofmeasure import cityapi, mt_desk, mt_pipeline
out="/tmp/claude-0/s/185302153436/scratchpad/step6/run"
shutil.rmtree(out, ignore_errors=True)
shutil.copytree(SK+"/tests/fixtures/mt/cache", out)
calls=[]
from roofmeasure import mt_sources as S
rast={}
_r=S.raster
def r2(http,kind,*a,**k):
    out=_r(http,kind,*a,**k); rast[kind]=out; return out
S.raster=r2
frames=[]
_fg=S.LocalFrame.from_grid
def fg(self,*a,**k):
    if not frames: frames.append(self)
    return _fg(self,*a,**k)
S.LocalFrame.from_grid=fg
orig=mt_desk.estimate
def cap(F,P):
    calls.append((F,np.array(P))); return orig(F,P)
mt_desk.estimate=cap
owner=json.load(open(SK+"/references/office-example/owner-facts.json"))
doc,paths=mt_pipeline.run(cityapi.Http(offline=True), out, address="2238 42nd St, Missoula, MT", owner=owner)
F,P=calls[-1]
np.save("/tmp/claude-0/s/185302153436/scratchpad/step6/cells.npy",P)
json.dump({"outline":[list(c) for c in F.exterior.coords]}, open("/tmp/claude-0/s/185302153436/scratchpad/step6/outline.json","w"))
print(len(calls),"estimate calls; final cells",P.shape, "z range",P[:,2].min(),P[:,2].max(), "area",F.area)
print(doc["origin"]["lat"],doc["origin"]["lon"])

fr=frames[0]
dsm,gx0,gy1=rast['dsm']; dtm,_,_=rast['dtm']
ny,nx=dtm.shape
cgx=gx0+(np.arange(nx)+0.5)*S.NATIVE_PS; cgy=gy1-(np.arange(ny)+0.5)*S.NATIVE_PS
GX,GY=np.meshgrid(cgx,cgy); X,Y=fr.from_grid(GX,GY)
gm=doc['checks'].get('groundM') or None
import json as _j
ground=_j.load(open(paths['roof']))
np.savez('/tmp/claude-0/s/185302153436/scratchpad/step6/rasters.npz',X=X,Y=Y,dsm=dsm,dtm=dtm)
print('rasters',dsm.shape,'ground median from roof.json?',ground.get('building',{}).get('groundElevationM'), ground['origin']['elevationM'])

import sys, json, numpy as np
SK="/home/user/blender-skills/.claude/skills/rooftec-roof-measure"
sys.path.insert(0, SK+"/scripts")
from roofmeasure import mt_sources as S
roof=json.load(open(SK+"/references/office-example/roof.json")); o=roof["origin"]
fr=S.LocalFrame(o["lon"],o["lat"])
g=json.load(open("/tmp/claude-0/s/185302153436/scratchpad/step8/consensus.geojson"))
ring=np.array(g["features"][0]["geometry"]["coordinates"][0][:-1])
names=[f["properties"]["name"] for f in g["features"] if f["properties"].get("kind")=="vertex"]
sd=[(f["properties"]["sdEastWithoutCommonLean_m"]**2+f["properties"]["sdNorthWithoutCommonLean_m"]**2)**0.5/2**0.5 for f in g["features"] if f["properties"].get("kind")=="vertex"]
x,y=fr.from_grid(ring[:,0],ring[:,1])
out={"coords":"local","outline":[[round(float(a),3),round(float(b),3)] for a,b in zip(x,y)],"vertexNames":names,"cornerSigmaM":[round(s,3) for s in sd],
 "ring6514":[[round(float(a),3),round(float(b),3)] for a,b in ring],"epsg":6514,
 "frame":"local GROUND metres in the measure frame (grid metres through the grid scale and elevation factor), from the roof-history lane's EPSG:6514 ring",
 "source":"roof-history lane consensus of the City 2020, 2023-04-15 and 2026 epochs (claude/roof-history d7d6975, handoffs/roof-history/office/consensus.geojson): plan 2,605 +- 35 ft2 in its own frame",
 "sigmaNote":"cornerSigmaM is the shape-relative part (sdEast/sdNorth without the common lean); the common lean (about 0.4 m, one shift for the whole outline) moves the outline, not its size",
 "lipAssumption":{"pct":-1.6,"inwardM":0.11,"plusMinusM":0.03,"text":"If the traced edges are gutter lips and the shingle drip edge sits 0.11 +- 0.03 m inside them (assumed, 4 to 5 in), the plan and sloped area are 1.6% smaller. Not applied: lip or drip is not resolved from above."}}
json.dump(out,open("/home/user/blender-skills/.claude/skills/rooftec-roof-measure/references/office-example/trace-consensus.json","w"),indent=1)
from shapely.geometry import Polygon
print(names,out["cornerSigmaM"],Polygon(out["outline"]).area/0.09290304)

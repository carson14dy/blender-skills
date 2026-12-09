import sys, json, shutil, numpy as np
SK="/home/user/blender-skills/.claude/skills/rooftec-roof-measure"
sys.path.insert(0, SK+"/scripts")
from roofmeasure import cityapi, mt_desk, mt_pipeline
out="/tmp/claude-0/s/185302153436/scratchpad/step8/run"; shutil.rmtree(out,ignore_errors=True); shutil.copytree(SK+"/tests/fixtures/mt/cache",out)
calls=[]; orig=mt_desk.estimate
mt_desk.estimate=lambda F,P,**k:(calls.append((F,np.array(P))) or orig(F,P,**k))
owner=json.load(open(SK+"/references/office-example/owner-facts.json")); tr=json.load(open(SK+"/references/office-example/trace-consensus.json"))
doc,paths=mt_pipeline.run(cityapi.Http(offline=True), out, address="2238 42nd St, Missoula, MT", owner=owner, trace=tr, wings=True)
F,P=calls[-1]; np.save("/tmp/claude-0/s/185302153436/scratchpad/step8/cells.npy",P)
json.dump(doc,open("/tmp/claude-0/s/185302153436/scratchpad/step8/roof_cons.json","w"))
print(doc["summary"]["squares"], P.shape)

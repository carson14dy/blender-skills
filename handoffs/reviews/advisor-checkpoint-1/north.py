import math, numpy as np
exec(open('indep.py').read().split("# --- plane fit")[0].replace("print(","(lambda *a,**k:None)("))
az=math.radians(103.0); U=LX*math.sin(az)+LY*math.cos(az); V=LX*math.sin(az-math.pi/2)+LY*math.cos(az-math.pi/2)
m=(U>-5.3)&(U<6.9)&(V>-4.5)&(V<8.5)
# profile across the main block: median z in 0.9 m bins of v
print('v(m)  medianZ  n   (clear columns u -5.3..6.9)')
for v0 in np.arange(8.0,-5,-0.9144):
    k=m&(V>=v0-0.457)&(V<v0+0.457)&(Z<5.2); 
    if k.sum(): print('%5.1f  %5.2f  %2d   min %.2f max %.2f'%(v0,np.median(Z[k]),k.sum(),Z[k].min(),Z[k].max()))
def fit(mask):
    A=np.c_[V[mask],np.ones(mask.sum())]; co=np.linalg.lstsq(A,Z[mask],rcond=None)[0]; return co
n=fit(m&(V>1.7)&(V<5.8)&(Z<5)&(Z>2.5)); s=fit(m&(V>-3.7)&(V<0.0)&(U<5.4+V)&(Z<5)&(Z>2.5))
vr=(s[1]-n[1])/(n[0]-s[0]); zr=n[0]*vr+n[1]
print('1-D fits: north slope %.3f (%.2f/12), south %.3f (%.2f/12); ridge at v=%.2f z=%.2f'%(n[0],-12*n[0],s[0],12*s[0],vr,zr))
for nm,ve in (('2023 trace north eave',6.28),('2026 v1 trace north eave',None)):
    pass
uvp=lambda p:(p[0]*math.sin(az)+p[1]*math.cos(az), p[0]*math.sin(az-math.pi/2)+p[1]*math.cos(az-math.pi/2))
for nm,P in (('2023 trace',alt),('2026 v1 trace',v1)):
    vN=np.mean([uvp(P[0])[1],uvp(P[1])[1]]); vS=np.mean([uvp(P[7])[1],uvp(P[6])[1]])
    print('%s: north eave v=%.2f -> run %.2f m, eave z %.2f, rise %.2f m | south eave v=%.2f -> run %.2f m, eave z %.2f, rise %.2f m'%(nm,vN,vN-vr,n[0]*vN+n[1],zr-(n[0]*vN+n[1]),vS,vr-vS,s[0]*vS+s[1],zr-(s[0]*vS+s[1])))
# where does the roof really stop on the north? last cell row at roof height vs first deck-height row
print('precision lane image reading: run 5.1 m rise 1.6 m -> pitch %.2f/12'%(12*1.6/5.1))
print('old committed desk plane 0: ridge 4.61 -> north edge 2.28 m: rise 2.33 m (edge at the deck line)')

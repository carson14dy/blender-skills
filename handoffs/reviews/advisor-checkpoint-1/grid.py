import json, math, numpy as np
from PIL import Image
exec(open('indep.py').read().split("# --- plane fit")[0].replace("print(","(lambda *a,**k:None)("))
az=math.radians(103.0); U=LX*math.sin(az)+LY*math.cos(az); V=LX*math.sin(az-math.pi/2)+LY*math.cos(az-math.pi/2)
ins=inpoly(LX,LY,alt)
# print map resampled on u,v lattice of 0.9144
import sys
us=np.arange(-11,13,0.9144); vs=np.arange(9.5,-15,-0.9144)
print('rows v (north+) cols u; value = height dm; * outside alt trace')
print('      '+' '.join('%4.0f'%u for u in us))
for v in vs:
    row=[]
    for u in us:
        d=(U-u)**2+(V-v)**2; i=np.unravel_index(d.argmin(),d.shape)
        zz=Z[i]; row.append(('%3.0f'%(zz*10) if zz<9.9 else ' ^^')+(' ' if ins[i] else '*'))
    print('%5.1f '%v+' '.join(row))

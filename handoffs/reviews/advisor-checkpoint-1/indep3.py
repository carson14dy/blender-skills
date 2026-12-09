import json, math, numpy as np, sys
from PIL import Image
exec(open('indep.py').read().split("# --- plane fit")[0].replace("print(","(lambda *a,**k:None)("))
AZ=103.0
def uv(x,y,az=AZ):
    a_=math.radians(az); return x*math.sin(a_)+y*math.cos(a_), x*math.sin(a_-math.pi/2)+y*math.cos(a_-math.pi/2)
U,V=uv(LX,LY)
def lsq(mask,name,zmax=5.0,trim=0.12):
    mk=mask&np.isfinite(Z)&(Z<zmax)&(Z>2.0)
    x,y,z=LX[mk],LY[mk],Z[mk]
    A=np.c_[x,y,np.ones(len(x))]; keep=np.ones(len(x),bool)
    for _ in range(6):
        co,*_r=np.linalg.lstsq(A[keep],z[keep],rcond=None); r=z-A@co
        k2=np.abs(r)<trim
        if (k2==keep).all(): break
        keep=k2
    rr=r[keep]; dof=keep.sum()-3; s2=rr@rr/dof; cov=s2*np.linalg.inv(A[keep].T@A[keep])
    g=math.hypot(co[0],co[1]); J=np.array([co[0]/g,co[1]/g,0]); gs=math.sqrt(J@cov@J)
    return dict(face=name,co=co,n=int(keep.sum()),nall=int(mk.sum()),rms=float(np.sqrt(rr@rr/len(rr))),pitch12=12*g,se12=12*gs,deg=math.degrees(math.atan(g)),az=math.degrees(math.atan2(-co[0],-co[1]))%360)
def masks(du=0.0,dv=0.0):
    u,v=U-du,V-dv
    return dict(N=(v>1.7)&(v<5.8)&(u>-5.3)&(u<6.9),
                S=(v>-3.7)&(v<0.0)&(u>-5.3)&(u<5.4+v),
                W=(u>2.9)&(u<5.7)&(v>-10.3)&(v<-4.8),
                E=(u>6.9)&(u<11.4)&(v>-10.3)&(v<-2.9))
def fitall(verbose=True,**kw):
    m=masks(**kw); out=[lsq(m[k],k) for k in 'NSWE']
    if verbose:
        for o in out: print('  %s az %.1f pitch %.2f/12 (%.2f deg) formal se %.2f/12  cells %d/%d rms %.3f m'%(o['face'],o['az'],o['pitch12'],o['deg'],o['se12'],o['n'],o['nall'],o['rms']))
    return {o['face']:o for o in out}
print('== own plane fit (geometric masks, plain least squares, 12 cm trim) ==')
PL=fitall()
print('lane refit cited: 3.82 / 3.82 / 3.99 / 3.52 ; lane tool on alt trace: N 3.82 S 3.82 E 4.10(100.1) W 3.52(283.1)   <-- note which face is which')
# sensitivity: trim level, mask shrink
print('-- sensitivity of pitch to choices --')
for trim in (0.08,0.12,0.20,0.40):
    m=masks(); print('  trim %.2f:'%trim,' '.join('%s %.2f(%d)'%(k,lsq(m[k],k,trim=trim)['pitch12'],lsq(m[k],k,trim=trim)['n']) for k in 'NSWE'))
# tie N/S like lane (shared pitch)? report mean
# gable tie check: main ridge & garage ridge geometry
def ridge(Pa,Pb):
    # line where planes equal; return direction azimuth and height at a reference
    a_=Pa['co']-Pb['co']  # a x + b y + c = 0
    d=np.array([a_[1],-a_[0]]); d/=np.hypot(*d); az=math.degrees(math.atan2(d[0],d[1]))%180
    return a_,az
aM,azM=ridge(PL['N'],PL['S']); aG,azG=ridge(PL['E'],PL['W'])
print('main ridge azimuth %.1f true, garage ridge azimuth %.1f true (lane: 103.4, 14)'%(azM,azG))

def model(outline,PL,h=0.02):
    P={k:PL[k]['co'] for k in PL}
    NE,E3,GNE,GSE,GSW,J7=outline[1],outline[2],outline[3],outline[4],outline[5],outline[6]
    def side(p,a_,b_,x,y): return (b_[0]-a_[0])*(y-a_[1])-(b_[1]-a_[1])*(x-a_[0])
    def surf(x,y):
        ev={k:P[k][0]*x+P[k][1]*y+P[k][2] for k in P}
        main=np.minimum(ev['N'],ev['S']); wing=np.minimum(ev['E'],ev['W'])
        # main gable exists west of the NE->E3 rake line; garage gable exists between its eave lines (GSW-J7 and GSE-GNE extended)
        mainok=side(None,NE,E3,x,y)<0     # right of NE->E3 direction (heading south) is west? computed below by sign test
        return ev,main,wing
    # sign conventions by testing a known interior point
    cx,cy=outline.mean(0)
    sM=np.sign(side(None,NE,E3,-2.0,2.0))      # a point in main block
    sWg=np.sign(side(None,GSW,J7,5.0,-8.0)); sEg=np.sign(side(None,GSE,GNE,5.0,-8.0))
    def surf(x,y):
        ev={k:P[k][0]*x+P[k][1]*y+P[k][2] for k in P}
        main=np.where(np.sign(side(None,NE,E3,x,y))==sM,np.minimum(ev['N'],ev['S']),-9.)
        wing=np.where((np.sign(side(None,GSW,J7,x,y))==sWg)&(np.sign(side(None,GSE,GNE,x,y))==sEg)&(ev['S']<=ev['N']),np.minimum(ev['E'],ev['W']),-9.)
        z=np.maximum(main,wing)
        face=np.where(wing>main,np.where(ev['E']<ev['W'],1,3),np.where(ev['N']<ev['S'],0,2))
        return z,face
    xmin,ymin=outline.min(0)-0.2; xmax,ymax=outline.max(0)+0.2
    xs=np.arange(xmin,xmax,h)+h/2; ys=np.arange(ymin,ymax,h)+h/2
    X,Y=np.meshgrid(xs,ys); ins=inpoly(X,Y,outline); z,face=surf(X,Y); face=np.where(ins,face,-1)
    res={}; tot=0; plan=0
    for k,nm_ in enumerate('NESW'):
        g=math.hypot(P[nm_][0],P[nm_][1]); ap=(face==k).sum()*h*h
        res[nm_]=(ap/FT**2, ap*math.sqrt(1+g*g)/FT**2); tot+=res[nm_][1]; plan+=res[nm_][0]
    res['plan']=plan; res['sloped']=tot
    return res,surf,(X,Y,face,z)
nmf=['N','E','S','W']
def lines(outline,surf,G,verbose=True):
    X,Y,face,zg=G; segs={}
    for (A,B,XX,YY) in ((face[:,:-1],face[:,1:],(X[:,:-1]+X[:,1:])/2,Y[:,:-1]),(face[:-1,:],face[1:,:],X[:-1,:],(Y[:-1,:]+Y[1:,:])/2)):
        mk=(A!=B)&(A>=0)&(B>=0)
        for a_,b_,x_,y_ in zip(A[mk],B[mk],XX[mk],YY[mk]): segs.setdefault((min(a_,b_),max(a_,b_)),[]).append((x_,y_))
    tot=dict(ridge=0.,valley=0.,step=0.); det=[]
    for key,pts in segs.items():
        pts=np.array(pts); c0=pts.mean(0); _,_,vt=np.linalg.svd(pts-c0,full_matrices=False); d=vt[0]; t=(pts-c0)@d; off=(pts-c0)@vt[1]
        ts=np.sort(t); gaps=np.where(np.diff(ts)>0.3)[0]
        for pc in np.split(ts,gaps+1):
            if pc[-1]-pc[0]<0.10: continue
            a2=c0+d*pc[0]; b2=c0+d*pc[-1]
            za,_=surf(np.array([a2[0]]),np.array([a2[1]])); zb,_=surf(np.array([b2[0]]),np.array([b2[1]]))
            # height step across the line (wall?) sample both sides at mid
            mid=(a2+b2)/2; nrm=np.array([-d[1],d[0]])
            z1,_=surf(np.array([mid[0]+nrm[0]*0.05]),np.array([mid[1]+nrm[1]*0.05])); z2,_=surf(np.array([mid[0]-nrm[0]*0.05]),np.array([mid[1]-nrm[1]*0.05]))
            step=abs(float(z1[0]-z2[0])); dz=abs(float(zb[0]-za[0])); L=math.hypot(pc[-1]-pc[0],dz)/FT
            kind='step' if step>0.15 else ('ridge' if dz/(pc[-1]-pc[0])<0.05 else 'valley')
            tot[kind]+=L; det.append((nmf[key[0]]+'|'+nmf[key[1]],kind,L,a2,b2,float(za[0]),float(zb[0]),step))
    ev=rk=0.; pdet=[]
    for i in range(len(outline)):
        a2=outline[i]; b2=outline[(i+1)%len(outline)]; Lh=np.hypot(*(b2-a2)); nseg=max(int(Lh/0.01),1); ts=(np.arange(nseg)+0.5)/nseg
        dvec=(b2-a2)/Lh; nrm=np.array([dvec[1],-dvec[0]])
        for sgn in (1,-1):
            qx=a2[0]+(b2[0]-a2[0])*ts+sgn*nrm[0]*0.04; qy=a2[1]+(b2[1]-a2[1])*ts+sgn*nrm[1]*0.04
            if inpoly(qx,qy,outline).mean()>0.5: break
        zz,fk=surf(qx,qy); dl=Lh/nseg; st=0
        for j in range(1,nseg+1):
            if j==nseg or fk[j]!=fk[st]:
                dz=zz[j-1]-zz[st]; hl=(j-st)*dl; L3=math.hypot(hl,dz)/FT; kind='eave' if abs(dz)/max(hl,1e-6)<0.08 else 'rake'
                if kind=='eave': ev+=L3
                else: rk+=L3
                pdet.append((names[i]+'-'+names[(i+1)%8],nmf[fk[st]],kind,L3,zz[st],zz[j-1])); st=j
    if verbose:
        for d_ in det: print('  %-4s %-6s %5.1f ft (%.2f,%.2f)->(%.2f,%.2f) z %.2f->%.2f step %.2f'%(d_[0],d_[1],d_[2],*d_[3],*d_[4],d_[5],d_[6],d_[7]))
        for d_ in pdet: print('  edge %-8s face %s %-4s %5.1f ft  z %.2f -> %.2f m'%d_)
    return tot,ev,rk
def run(outline,PL,label,verbose=True):
    res,surf,G=model(outline,PL)
    if verbose:
        print('\n== roof model: %s =='%label)
        for k in 'NSWE': print('  face %s plan %.1f sloped %.1f ft2'%(k,*res[k]))
    tot,ev,rk=lines(outline,surf,G,verbose)
    print('  [%s] plan %.1f ft2 sloped %.1f ft2 = %.2f sq | ridge %.1f valley %.1f step/wall %.1f eave %.1f rake %.1f (eave+rake %.1f)'%(label,res['plan'],res['sloped'],res['sloped']/100,tot['ridge'],tot['valley'],tot['step'],ev,rk,ev+rk))
    return res,tot,ev,rk,surf,G
out_alt=run(alt,PL,'alt 2023 trace, own planes')
out_v1=run(v1,PL,'acc v1 2026 trace, own planes',verbose=False)
out_mean=run((alt+v1)/2,PL,'mean of the two traces',verbose=False)
# ridge heights
P={k:PL[k]['co'] for k in PL}
def ridgeheight(a,b):
    # solve along the ridge line near house: evaluate at the line point closest to the origin region
    co=P[a]-P[b]; n=np.array([co[0],co[1]]); p0=-co[2]*n/(n@n); d=np.array([-n[1],n[0]])/np.hypot(*n)
    return p0,d
p0,d=ridgeheight('N','S'); zs=[P['N'][0]*(p0[0]+d[0]*t)+P['N'][1]*(p0[1]+d[1]*t)+P['N'][2] for t in (-8,0,8)]
q0,e=ridgeheight('E','W'); zw=[P['E'][0]*(q0[0]+e[0]*t)+P['E'][1]*(q0[1]+e[1]*t)+P['E'][2] for t in (-8,0,8)]
print('\nmain ridge z along its length: %s ; garage ridge z: %s'%(np.round(zs,2),np.round(zw,2)))
print('garage ridge lower than main ridge by %.2f m = %.2f ft (owner: about 0.7 ft)'%(np.mean(zs)-np.mean(zw),(np.mean(zs)-np.mean(zw))/FT))
# where is the garage ridge in the gable span
u_r=uv(*q0)[0]; uW=np.mean([uv(*alt[5])[0],uv(*alt[6])[0]]); uE=np.mean([uv(*alt[3])[0],uv(*alt[4])[0]])
print('garage ridge at u=%.2f; west eave u=%.2f east eave u=%.2f -> ridge at %.2f of the span from the west (photo lane: 0.40)'%(u_r,uW,uE,(u_r-uW)/(uE-uW)))
import pickle; pickle.dump(dict(PL=PL,alt=alt,v1=v1),open(S+'/indep2.pkl','wb'))

# ---- grid-offset / raster placement spread of the pitch: jackknife over cells (drop random 30%) and mask shifts
rng=np.random.default_rng(1)
pit={k:[] for k in 'NSWE'}
for du in (-0.45,0,0.45):
    for dv in (-0.45,0,0.45):
        m=masks(du,dv)
        for k in 'NSWE': pit[k].append(lsq(m[k],k)['pitch12'])
print('\npitch spread over 9 mask shifts of +-0.45 m (half a cell): '+' '.join('%s %.2f..%.2f'%(k,min(v),max(v)) for k,v in pit.items()))
# area sensitivity: pitch +-0.25/12 on all faces
for dp in (-0.3,0.3,0.6):
    PL2={k:dict(PL[k],co=PL[k]['co'].copy()) for k in PL}
    # scale gradients about each ridge: simple - scale slope, keep ridge heights roughly (pivot at plane centroid)
    sf=[]
    for k in PL2:
        g=math.hypot(*PL2[k]['co'][:2]); sc=(g+dp/12)/g
        PL2[k]['co'][:2]*=sc
    r2,_,_=model(alt,PL2)
    print('  pitch %+.1f/12 on every face (pivot not held; area effect only): sloped %.1f ft2 (%+.2f%%)'%(dp,r2['sloped'],100*(r2['sloped']/out_alt[0]['sloped']-1)))

print()
print('== garage west-face pitch vs which cells are used (why 3.52 vs 4.07?) ==')
for (u0,u1,v0,v1_) in ((2.9,5.7,-10.3,-4.8),(2.4,5.7,-10.3,-4.8),(2.9,6.3,-10.3,-4.8),(2.0,6.3,-10.6,-4.4),(2.9,5.7,-10.3,-1.0),(2.0,6.4,-10.8,-0.5)):
    m=(U>u0)&(U<u1)&(V>v0)&(V<v1_)&(U<6.0+V+99*(V<-4.4))
    o=lsq(m,'W'); o2=lsq(m,'W',trim=0.4)
    print('  u %.1f..%.1f v %.1f..%.1f: pitch %.2f/12 (%d cells, rms %.3f); no trim %.2f/12 (%d cells)'%(u0,u1,v0,v1_,o['pitch12'],o['n'],o['rms'],o2['pitch12'],o2['n']))
print('== garage east-face pitch vs cells ==')
for (u0,u1,v0,v1_) in ((6.9,11.4,-10.3,-2.9),(6.9,9.6,-10.3,-2.9),(6.6,11.9,-10.6,-2.6),(6.9,11.4,-10.3,-6.0)):
    m=(U>u0)&(U<u1)&(V>v0)&(V<v1_)
    o=lsq(m,'E'); print('  u %.1f..%.1f v %.1f..%.1f: pitch %.2f/12 (%d of %d cells under 5 m, rms %.3f)'%(u0,u1,v0,v1_,o['pitch12'],o['n'],o['nall'],o['rms']))
# with the lane's cited pitches instead of mine: area on alt outline
def withp(d):
    PL2={k:dict(PL[k],co=PL[k]['co'].copy()) for k in PL}
    for k,p in d.items():
        co=PL2[k]['co']; g=math.hypot(co[0],co[1]); # hold the plane height at the centroid of its own cells -> approximate by its ridge: keep z at ridge mid
        # pivot: keep value at mask centroid
        m=masks()[k]&np.isfinite(Z)&(Z<5)&(Z>2); cx,cy=LX[m].mean(),LY[m].mean(); zc=co[0]*cx+co[1]*cy+co[2]
        co[:2]*= (p/12)/g; co[2]=zc-co[0]*cx-co[1]*cy
    return PL2
print()
run(alt,withp(dict(N=3.82,S=3.82,E=3.99,W=3.52)),'alt trace, LANE pitches 3.82/3.82/3.99(E)/3.52(W)',verbose=False)
run(alt,withp(dict(N=3.82,S=3.82,E=4.57,W=4.57)),'alt trace, photo-lane garage pitch 4.57',verbose=False)

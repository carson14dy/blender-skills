"""Advisor independent recompute. No lane code imported. numpy + PIL only."""
import json, math, sys
import numpy as np
from PIL import Image
S='SCRATCH/work'
FT=0.3048
# --- own LCC (EPSG 6514) ---
a=6378137.0; f=1/298.257222101; e=math.sqrt(f*(2-f))
def m_(p): return math.cos(p)/math.sqrt(1-e*e*math.sin(p)**2)
def t_(p): s=math.sin(p); return math.tan(math.pi/4-p/2)/((1-e*s)/(1+e*s))**(e/2)
p1,p2,p0=map(math.radians,(45,49,44.25)); l0=math.radians(-109.5)
n=(math.log(m_(p1))-math.log(m_(p2)))/(math.log(t_(p1))-math.log(t_(p2)))
F=m_(p1)/(n*t_(p1)**n); rho0=a*F*t_(p0)**n
def lcc(lon,lat):
    rho=a*F*t_(math.radians(lat))**n; th=n*(math.radians(lon)-l0)
    return 600000+rho*math.sin(th), rho0-rho*math.cos(th)
lon0,lat0=-114.0348359,46.8294329
gx0,gy0=lcc(lon0,lat0); conv=math.degrees(n*(math.radians(lon0)-l0))
kgrid=m_(p1)*(t_(math.radians(lat0))/t_(p1))**n/m_(math.radians(lat0))
print('origin grid %.3f %.3f (lane 254403.986 296634.368) conv %.3f  grid scale k=%.6f elev factor %.6f'%(gx0,gy0,conv,kgrid,1-971.5/6371000))
c,s=math.cos(math.radians(conv)),math.sin(math.radians(conv))
def g2l(gx,gy):
    dx,dy=gx-gx0,gy-gy0
    return c*dx+s*dy, -s*dx+c*dy
# --- raster ---
ps=0.9144
dsm=np.array(Image.open(S+'/out/mt-83288/raw/dsm-278200_324379_40x43.tif'),dtype=float)
dtm=np.array(Image.open(S+'/out/mt-83288/raw/dtm-278200_324379_40x43.tif'),dtype=float)
ny,nx=dsm.shape
cols=np.arange(nx); rows=np.arange(ny)
GX=(278200+cols+0.5)*ps; GY=(324379+ny-rows-0.5)*ps
GXX,GYY=np.meshgrid(GX,GY)
LX,LY=g2l(GXX,GYY)
Z=dsm-971.499
print('dsm range',np.nanmin(dsm),np.nanmax(dsm),'dtm at centre',dtm[ny//2,nx//2])
def shoelace(P):
    P=np.asarray(P); x,y=P[:,0],P[:,1]
    return 0.5*abs(np.dot(x,np.roll(y,-1))-np.dot(y,np.roll(x,-1)))
def perim(P):
    P=np.asarray(P); return float(np.sum(np.hypot(*(np.roll(P,-1,0)-P).T)))
def inpoly(x,y,P):
    P=np.asarray(P); ins=np.zeros(np.shape(x),bool)
    for i in range(len(P)):
        x1,y1=P[i]; x2,y2=P[(i+1)%len(P)]
        cnd=((y1>y)!=(y2>y))
        xi=(x2-x1)*(y-y1)/(y2-y1+1e-30)+x1
        ins^=cnd&(x<xi)
    return ins
alt=np.array(json.load(open(S+'/trace_alt.json'))['outline'],float)
v1px=np.array(json.load(open(S+'/trace_acc_v1.json'))['outline'],float)
v1=np.c_[-17.624+v1px[:,0]*0.10214, 15.287-v1px[:,1]*0.10214]
names=['NW','NE','E3','GNE','GSE','GSW','J7','SW']
print('\n== outlines (local m) ==')
print('alt 2023 trace: plan %.1f ft2, perimeter %.1f ft'%(shoelace(alt)/FT**2,perim(alt)/FT))
print('acc v1 2026 trace: plan %.1f ft2, perimeter %.1f ft'%(shoelace(v1)/FT**2,perim(v1)/FT))
d=v1-alt
for nme,a_,b_,dd in zip(names,alt,v1,d): print('  %-4s alt(%.2f,%.2f) v1(%.2f,%.2f) d=(%.2f,%.2f) |d|=%.2f m = %.1f in'%(nme,*a_,*b_,*dd,np.hypot(*dd),np.hypot(*dd)/0.0254))
print('  corner offset rms %.2f m, mean shift (%.2f,%.2f)'%(np.sqrt(np.mean(np.sum(d**2,1))),*d.mean(0)))
fused=(alt+v1)/2
print('mean-of-two outline: plan %.1f ft2, perimeter %.1f ft'%(shoelace(fused)/FT**2,perim(fused)/FT))
def edges(P):
    return [np.hypot(*(P[(i+1)%len(P)]-P[i]))/FT for i in range(len(P))]
print('edge lengths ft (NW-NE,NE-E3,E3-GNE,GNE-GSE,GSE-GSW,GSW-J7,J7-SW,SW-NW)')
for nm,P in (('alt',alt),('v1',v1)): print('  ',nm,[round(x,1) for x in edges(P)])
print('   diff in', [round((x-y)*12,0) for x,y in zip(edges(v1),edges(alt))])

# --- plane fit, own k-planes ---
def fit(outline,label):
    ins=inpoly(LX,LY,outline)&np.isfinite(Z)
    # interior only: require all 4 neighbours inside to cut mixed edge cells
    core=ins.copy()
    core[1:-1,1:-1]&=ins[:-2,1:-1]&ins[2:,1:-1]&ins[1:-1,:-2]&ins[1:-1,2:]
    ok=core&(Z>2.0)&(Z<5.0)
    x,y,z=LX[ok],LY[ok],Z[ok]
    # seeds: aspect from local 3x3 gradient
    gzy,gzx=np.gradient(Z,ps)   # row down = south in grid; grid ~ local within 3.3 deg; only for seeding
    ax=-gzx[ok]; ay=gzy[ok]   # downslope direction (east, north) approx: -dz/dx, -dz/dy with y north = -row
    asp=(np.degrees(np.arctan2(ax,ay))-conv*0)%360
    # initial clusters by aspect quadrant relative to roof axis 13.5
    rel=(asp-13.5)%360
    lab=(((rel+45)%360)//90).astype(int)   # 0=N-ish 1=E 2=S 3=W
    planes=[None]*4
    for it in range(30):
        for k in range(4):
            mk=lab==k
            if mk.sum()<6: continue
            A=np.c_[x[mk],y[mk],np.ones(mk.sum())]
            co,*_=np.linalg.lstsq(A,z[mk],rcond=None)
            r=z[mk]-A@co
            # one robust pass
            keep=np.abs(r)<max(0.10,2.5*np.std(r))
            if keep.sum()>=6:
                co,*_=np.linalg.lstsq(A[keep],z[mk][keep],rcond=None)
            planes[k]=co
        R=np.stack([np.abs(z-(p[0]*x+p[1]*y+p[2])) if p is not None else np.full(len(z),9.) for p in planes],1)
        new=R.argmin(1)
        if (new==lab).all(): break
        lab=new
    out=[]
    for k,nm in enumerate('NESW'):
        p=planes[k]; mk=lab==k
        A=np.c_[x[mk],y[mk],np.ones(mk.sum())]; r=z[mk]-A@p
        good=np.abs(r)<0.12
        co,*_=np.linalg.lstsq(A[good],z[mk][good],rcond=None); rr=z[mk][good]-A[good]@co
        # formal std error of slope
        dof=max(good.sum()-3,1); s2=rr@rr/dof; cov=s2*np.linalg.inv(A[good].T@A[good])
        g=math.hypot(co[0],co[1]); gs=math.sqrt((co[0]**2*cov[0,0]+co[1]**2*cov[1,1]+2*co[0]*co[1]*cov[0,1]))/g
        az=math.degrees(math.atan2(-co[0],-co[1]))%360
        out.append(dict(face=nm,co=co,n=int(good.sum()),nall=int(mk.sum()),rms=float(np.sqrt(rr@rr/len(rr))),pitch12=12*g,se12=12*gs,deg=math.degrees(math.atan(g)),az=az))
    print('\n== own plane fit, outline=%s: %d interior cells'%(label,ok.sum()))
    for o in out: print('  %s az %.1f pitch %.2f/12 (%.2f deg) se %.2f/12  cells %d/%d rms %.3f m'%(o['face'],o['az'],o['pitch12'],o['deg'],o['se12'],o['n'],o['nall'],o['rms']))
    return out
pl_alt=fit(alt,'alt2023')
pl_v1=fit(v1,'accv1')

# --- roof surface on a fine grid: cross gable = max(min(N,S), min(E,W)) inside the outline ---
def roof(outline,pl,label,h=0.02,quiet=False,tie=None):
    P={o['face']:np.array(o['co']) for o in pl}
    if tie: P=tie(P)
    xmin,ymin=outline.min(0)-0.2; xmax,ymax=outline.max(0)+0.2
    xs=np.arange(xmin,xmax,h)+h/2; ys=np.arange(ymin,ymax,h)+h/2
    X,Y=np.meshgrid(xs,ys); ins=inpoly(X,Y,outline)
    ev={k:P[k][0]*X+P[k][1]*Y+P[k][2] for k in P}
    main=np.minimum(ev['N'],ev['S']); wing=np.minimum(ev['E'],ev['W'])
    usew=wing>main
    face=np.where(usew,np.where(ev['E']<ev['W'],1,3),np.where(ev['N']<ev['S'],0,2))  # 0N 1E 2S 3W
    face=np.where(ins,face,-1)
    res={}
    tot=0; plan=0
    for k,nm in enumerate('NESW'):
        g=math.hypot(P[nm][0],P[nm][1]); cs=1/math.sqrt(1+g*g)
        ap=(face==k).sum()*h*h; res[nm]=(ap/FT**2, ap/cs/FT**2); tot+=ap/cs; plan+=ap
    # line lengths by counting face-change cell boundaries (corrected by direction): do analytic instead
    res['plan']=plan/FT**2; res['sloped']=tot/FT**2
    if not quiet:
        print('\n== roof model, outline=%s =='%label)
        for nm in 'NESW': print('  face %s plan %.1f sloped %.1f ft2'%(nm,*res[nm]))
        print('  plan %.1f ft2  sloped %.1f ft2 = %.2f squares  (slope factor %.4f)'%(res['plan'],res['sloped'],res['sloped']/100,res['sloped']/res['plan']))
    return res,P,(X,Y,face)
r_alt,P_alt,G_alt=roof(alt,pl_alt,'alt2023 own planes')
r_v1,P_v1,G_v1=roof(v1,pl_v1,'accv1 own planes')
r_x,_,_=roof(fused,pl_alt,'mean outline, alt planes')

# --- line lengths: trace boundaries between faces on the grid, vectorise as straight segments via endpoints ---
def lines(outline,P,G,label):
    X,Y,face=G; h=X[0,1]-X[0,0]
    def z(k,x,y): p=P['NESW'[k]]; return p[0]*x+p[1]*y+p[2]
    segs={}
    # horizontal & vertical neighbour pairs with different labels
    for (A,B,XX,YY) in ((face[:,:-1],face[:,1:],(X[:,:-1]+X[:,1:])/2,Y[:,:-1]),(face[:-1,:],face[1:,:],X[:-1,:],(Y[:-1,:]+Y[1:,:])/2)):
        mk=(A!=B)
        for a_,b_,x_,y_ in zip(A[mk],B[mk],XX[mk],YY[mk]):
            key=(min(a_,b_),max(a_,b_)); segs.setdefault(key,[]).append((x_,y_))
    out={}
    for key,pts in segs.items():
        pts=np.array(pts)
        if key[0]==-1:
            continue
        # interior line between two faces: straight line (plane intersection) -> length = extent along principal axis; may be 2 pieces
        c0=pts.mean(0); u,s_,vt=np.linalg.svd(pts-c0,full_matrices=False); d=vt[0]; t=(pts-c0)@d
        # split into pieces on gaps
        ts=np.sort(t); gaps=np.where(np.diff(ts)>0.3)[0]
        pieces=np.split(ts,gaps+1); L=[]
        for pc in pieces:
            if pc[-1]-pc[0]<0.15: continue
            a2=c0+d*pc[0]; b2=c0+d*pc[-1]
            # 3d length using plane key[0]
            k=key[0]; dz=z(k,*b2)-z(k,*a2); L.append((math.sqrt((pc[-1]-pc[0])**2+dz**2)/FT,a2,b2,abs(dz)))
        out[key]=L
    return out
nm=['N','E','S','W']
def report(outline,P,G,label):
    L=lines(outline,P,G,label)
    print('\n== interior lines, %s =='%label)
    tot={'ridge':0,'valley':0}
    for key,L_ in L.items():
        for (ln,a2,b2,dz) in L_:
            kind='ridge' if dz<0.25*ln*FT*0.3 or dz<0.12 else 'valley/hip'
            # classify: a ridge is ~level; else valley
            kind='ridge' if dz/(ln*FT)<0.05 else 'valley'
            tot[kind]+=ln
            print('  %s|%s %-6s %.1f ft  (%.2f,%.2f)->(%.2f,%.2f) dz %.2f m'%(nm[key[0]],nm[key[1]],kind,ln,*a2,*b2,dz))
    # perimeter: each outline edge, 3D length using the face under it, classify eave (level) / rake (sloped)
    X,Y,face=G
    ev=0;rk=0;det=[]
    for i in range(len(outline)):
        a2=outline[i]; b2=outline[(i+1)%len(outline)]
        nseg=max(int(np.hypot(*(b2-a2))/0.02),1)
        ts=(np.arange(nseg)+0.5)/nseg
        px=a2[0]+(b2[0]-a2[0])*ts; py=a2[1]+(b2[1]-a2[1])*ts
        # inward normal sample
        dvec=(b2-a2)/np.hypot(*(b2-a2)); nrm=np.array([dvec[1],-dvec[0]])
        for sgn in (1,-1):
            qx=px+sgn*nrm[0]*0.06; qy=py+sgn*nrm[1]*0.06
            if inpoly(qx,qy,outline).mean()>0.5: break
        Pn={k:P[k] for k in P}
        evv={k:Pn[k][0]*qx+Pn[k][1]*qy+Pn[k][2] for k in Pn}
        main=np.minimum(evv['N'],evv['S']); wing=np.minimum(evv['E'],evv['W'])
        zz=np.maximum(main,wing)
        fk=np.where(wing>main,np.where(evv['E']<evv['W'],1,3),np.where(evv['N']<evv['S'],0,2))
        # walk and split by face
        dl=np.hypot(*(b2-a2))/nseg
        start=0
        for j in range(1,nseg+1):
            if j==nseg or fk[j]!=fk[start]:
                dz=zz[j-1]-zz[start]; hl=(j-start)*dl; L3=math.hypot(hl,dz)/FT
                kind='eave' if abs(dz)/max(hl,1e-6)<0.08 else 'rake'
                if kind=='eave': ev+=L3
                else: rk+=L3
                det.append((names[i]+'-'+names[(i+1)%len(names)],nm[fk[start]],kind,L3,zz[start],zz[j-1]))
                start=j
    for d_ in det: print('  edge %-8s face %s %-4s %.1f ft  z %.2f -> %.2f m'%d_)
    print('  TOTAL ridge %.1f valley %.1f eave %.1f rake %.1f ft ; eave+rake %.1f'%(tot['ridge'],tot['valley'],ev,rk,ev+rk))
    return tot,ev,rk
report(alt,P_alt,G_alt,'alt2023 own planes')
report(v1,P_v1,G_v1,'accv1 own planes')
# ridge heights
for lab,P in (('alt',P_alt),('v1',P_v1)):
    # main ridge height: max of min(N,S) along outline interior; wing ridge similarly
    X,Y,face=G_alt if lab=='alt' else G_v1
    ins=face>=0
    main=np.minimum(P['N'][0]*X+P['N'][1]*Y+P['N'][2],P['S'][0]*X+P['S'][1]*Y+P['S'][2])
    wing=np.minimum(P['E'][0]*X+P['E'][1]*Y+P['E'][2],P['W'][0]*X+P['W'][1]*Y+P['W'][2])
    mr=np.nanmedian(main[ins&(face%2==0)][np.argsort(main[ins&(face%2==0)])[-200:]])
    wr=np.nanmedian(wing[ins&(face%2==1)][np.argsort(wing[ins&(face%2==1)])[-200:]])
    print('ridge heights %s: main %.2f m wing %.2f m, wing lower by %.2f m = %.2f ft'%(lab,mr,wr,mr-wr,(mr-wr)/FT))
import pickle; pickle.dump(dict(alt=alt,v1=v1,P_alt=P_alt,P_v1=P_v1,pl_alt=pl_alt),open(S+'/indep.pkl','wb'))

# remove bridge decks that leaked into the LiDAR terrain; widen the Pedestrian Walkway
import json,math,sys,numpy as np
C=json.load(open(sys.argv[1]));T=C['terrain']
Hh=np.array(T['h'],float).reshape(T['ny'],T['nx']);x0,y0,s=T['x0'],T['y0'],T['step']
sc=10.0 if Hh.max()>200 else 1.0  # stored in decimetres?
G=Hh/sc
def samp(x,y):
  j=(x-x0)/s;i=(y-y0)/s;i=min(max(int(round(i)),0),T['ny']-1);j=min(max(int(round(j)),0),T['nx']-1);return G[i,j]
mask=np.zeros_like(G,bool);tot=0
for r in C['roads']:
  if not r[2] or len(r)<5 or not r[4]:continue
  w=C['rw'][r[0]];f=r[1];hs=r[4];rad=max(6,w/2+4)
  for k in range(len(f)//2-1):
    ax,ay,bx,by=f[2*k:2*k+4];L=math.hypot(bx-ax,by-ay)
    if L<0.1:continue
    ux,uy=(bx-ax)/L,(by-ay)/L;nx,ny=-uy,ux
    for t in np.arange(0,L,2.5):
      x,y=ax+ux*t,ay+uy*t;hd=hs[k]+(hs[k+1]-hs[k])*t/L
      side=min(samp(x+nx*(rad+6),y+ny*(rad+6)),samp(x-nx*(rad+6),y-ny*(rad+6)))
      if hd-side<2.5:continue
      for o in np.arange(-rad,rad+.1,2.5):
        px,py=x+nx*o,y+ny*o;i=int(round((py-y0)/s));j=int(round((px-x0)/s))
        if 0<=i<T['ny'] and 0<=j<T['nx'] and G[i,j]>side+1.0 and not mask[i,j]:mask[i,j]=True;tot+=1
print('masked cells',tot)
# harmonic fill
F=G.copy();F[mask]=np.nan
known=~mask
F2=np.where(known,G,np.nanmean(G))
for it in range(400):
  P=np.pad(F2,1,mode='edge');avg=(P[:-2,1:-1]+P[2:,1:-1]+P[1:-1,:-2]+P[1:-1,2:])/4
  F2=np.where(known,G,avg)
G2=np.where(mask,np.minimum(G,F2),G)
print('max drop',float((G-G2).max()))
T['h']=[int(round(v*sc)) if sc==10 else round(float(v),2) for v in G2.ravel()]
# widen pedestrian walkway
n=0
for r in C['roads']:
  if r[2] and r[0]>=13 and len(r)>4:
    f=r[1];L=sum(math.hypot(f[i+2]-f[i],f[i+3]-f[i+1]) for i in range(0,len(f)-2,2))
    if L>120 and 80<f[0]<230 and 190<f[1]<340:
      while len(r)<6:r.append(None)
      r[5]=10.5;r[3]=r[3] or 'Pedestrian Walkway';n+=1
print('widened',n)
json.dump(C,open(sys.argv[2],'w'),separators=(',',':'))

import json,math,sys
C=json.load(open(sys.argv[1]));S=json.load(open('/home/claude/data/osm2/shops.geojson'))
LAT0,LON0=35.9535,-83.92955;KX=math.cos(math.radians(LAT0))*111320;KY=110574
x0,y0,x1,y1=C['bounds']
# road sample grid
from collections import defaultdict
grid=defaultdict(list)
for r in C['roads']:
  f=r[1]
  if r[0] not in (0,1,2,3,4,5):pass
  for i in range(0,len(f)-2,2):
    ax,ay,bx,by=f[i:i+4];n=max(1,int(math.hypot(bx-ax,by-ay)/4))
    for k in range(n+1):
      x,y=ax+(bx-ax)*k/n,ay+(by-ay)*k/n;grid[(int(x//20),int(y//20))].append((x,y,r[0]))
def roadd(x,y):
  b=1e9
  for i in range(-2,3):
    for j in range(-2,3):
      for px,py,c in grid.get((int(x//20)+i,int(y//20)+j),()):b=min(b,math.hypot(px-x,py-y)+(0 if c<=4 else 8))
  return b
print('road classes',sorted(set(r[0] for r in C['roads'])),C['rn'] if 'rn' in C else '')
def area(p):return sum(p[i]*p[i+3]-p[i+2]*p[i+1] for i in range(0,len(p)-2,2))+p[-2]*p[1]-p[0]*p[-1]
out=[];skip={'public_bookcase'}
for ft in S['features']:
  pr=ft['properties'];nm=pr.get('name');kind=pr.get('shop') or pr.get('amenity')
  if not nm or kind in skip:continue
  lo,la=ft['geometry']['coordinates'];x,y=(lo-LON0)*KX,(la-LAT0)*KY
  if not(x0<x<x1 and y0<y<y1):continue
  best=None
  for b in C['buildings']:
    p=b['p'];
    if abs(p[0]-x)>200 or abs(p[1]-y)>200:continue
    ccw=area(p)>0;n=len(p)//2
    for i in range(n):
      ax,ay,bx,by=p[2*i],p[2*i+1],p[(2*i+2)%len(p)],p[(2*i+3)%len(p)];dx,dy=bx-ax,by-ay;L=math.hypot(dx,dy)
      if L<4:continue
      t=max(0,min(1,((x-ax)*dx+(y-ay)*dy)/L/L));qx,qy=ax+dx*t,ay+dy*t;d=math.hypot(qx-x,qy-y)
      if d>28:continue
      nx,ny=(dy/L,-dx/L) if ccw else (-dy/L,dx/L)  # outward
      t=max(1.6/L,min(1-1.6/L,t));qx,qy=ax+dx*t,ay+dy*t
      sc=d+0.6*roadd(qx+nx*3,qy+ny*3)
      if best is None or sc<best[0]:best=(sc,qx+nx*.12,qy+ny*.12,math.atan2(nx,ny),min(b['h'],b.get('lh',b['h'])),min(L-1,9))
  if best:
    _,sx,sy,a,bh,w=best;out.append([round(sx,2),round(sy,2),round(a,3),round(min(3.6,max(2.4,bh-1)),2),round(w,1),nm,kind])
  else:out.append([round(x,2),round(y,2),None,0,0,nm,kind])
# dedupe same name within 15m
fin=[]
for o in out:
  if any(q[5]==o[5] and math.hypot(q[0]-o[0],q[1]-o[1])<15 for q in fin):continue
  fin.append(o)
C['props']['shops']=fin
print(len(fin),'signs,',sum(1 for o in fin if o[2] is None),'freestanding')
json.dump(C,open(sys.argv[2],'w'),separators=(',',':'))

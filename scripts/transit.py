import csv,json,math,collections,sys
G='/home/claude/data/gtfs/';C=json.load(open(sys.argv[1]))
LAT0,LON0=35.9535,-83.92955;KX=math.cos(math.radians(LAT0))*111320;KY=110574
P=lambda la,lo:((lo-LON0)*KX,(la-LAT0)*KY)
x0,y0,x1,y1=C['bounds'];M=-20
inb=lambda x,y:x0-M<x<x1+M and y0-M<y<y1+M
rd=lambda f:list(csv.DictReader(open(G+f,encoding='utf-8-sig')))
routes={r['route_id']:r for r in rd('routes.txt')}
trips=rd('trips.txt')
shp=collections.defaultdict(list)
for r in rd('shapes.txt'):shp[r['shape_id']].append((int(r['shape_pt_sequence']),float(r['shape_pt_lat']),float(r['shape_pt_lon'])))
cnt=collections.Counter((t['route_id'],t['direction_id'],t['shape_id']) for t in trips if t['service_id']=='1' or routes[t['route_id']]['route_short_name'].startswith('51'))
tripsPer=collections.Counter((t['route_id'],t['direction_id']) for t in trips if t['service_id']=='1' or routes[t['route_id']]['route_short_name'].startswith('51'))
best={}
for (r,d,s),n in cnt.items():
  if n>best.get((r,d),(0,))[0]:best[(r,d)]=(n,s)
stops={s['stop_id']:s for s in rd('stops.txt')}
trip2={t['trip_id']:t for t in trips}
serv=collections.defaultdict(set)
for st in rd('stop_times.txt'):
  t=trip2.get(st['trip_id'])
  if t:serv[st['stop_id']].add(routes[t['route_id']]['route_short_name'].strip())
out=[]
for (r,d),(n,s) in sorted(best.items()):
  R=routes[r]
  if 'Archived' in R['route_desc']:continue
  pts=[P(la,lo) for _,la,lo in sorted(shp[s])]
  segs=[];cur=[]
  for x,y in pts:
    if inb(x,y):cur.append((round(x,1),round(y,1)))
    elif len(cur)>1:segs.append(cur);cur=[]
    else:cur=[]
  if len(cur)>1:segs.append(cur)
  for sg in segs:
    L=sum(math.dist(sg[i],sg[i+1]) for i in range(len(sg)-1))
    if L<150:continue
    out.append({'r':R['route_short_name'].strip(),'n':R['route_long_name'],'c':'#'+R['route_color'],'g':R['route_short_name'].startswith('51'),'tr':tripsPer[(r,d)],'f':[v for p in sg for v in p],'L':round(L)})
sl=[]
for sid,s in stops.items():
  x,y=P(float(s['stop_lat']),float(s['stop_lon']))
  if inb(x,y) and serv.get(sid):sl.append([round(x,1),round(y,1),s['stop_name'],sorted(serv[sid],key=lambda q:(len(q),q))])
C['bus']={'lines':out,'stops':sl}
print(len(out),'segments',[ (o['r'],o['L'],o['tr']) for o in out]);print(len(sl),'stops')
json.dump(C,open(sys.argv[2],'w'),separators=(',',':'))
# stop positions along each segment
C=json.load(open(sys.argv[2]))
def proj(f,x,y):
  best=(1e9,0);s=0
  for i in range(0,len(f)-2,2):
    ax,ay,bx,by=f[i],f[i+1],f[i+2],f[i+3];dx,dy=bx-ax,by-ay;l2=dx*dx+dy*dy or 1;t=max(0,min(1,((x-ax)*dx+(y-ay)*dy)/l2));d=math.hypot(ax+dx*t-x,ay+dy*t-y);l=math.sqrt(l2)
    if d<best[0]:best=(d,s+t*l)
    s+=l
  return best
for o in C['bus']['lines']:
  ss=[]
  for k,(x,y,nm,rs) in enumerate(C['bus']['stops']):
    if o['r'] in rs:
      d,s=proj(o['f'],x,y)
      if d<25:ss.append([round(s,1),k])
  o['st']=sorted(ss)
print([(o['r'],len(o['st'])) for o in C['bus']['lines']])
json.dump(C,open(sys.argv[2],'w'),separators=(',',':'))

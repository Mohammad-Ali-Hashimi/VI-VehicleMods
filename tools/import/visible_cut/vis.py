"""Which source triangles can be seen, and how much. Saves vis.npz (weights per triangle, bones resolved)."""
from src import *
import sys
PLATES=os.environ.get('PLATES','extra_1').split(',')   # the car's own number plate and other parts that will not be used
import time
LOOSE=tuple(x for x in os.environ.get('LOOSE','').split(',') if x) or ('\0',)   # bones whose parent says nothing about the part their geometry is on
DOORS=['door_dside_f','door_pside_f','door_dside_r','door_pside_r']
def chain(i):
    r=[]
    while i is not None: r.append(nm[i]); i=par.get(i)
    return r
part={}
for b in set(B.tolist()):
    c=chain(b) if not nm[b].startswith(LOOSE) else []; part[b]=next((x for x in c if x in DOORS+['boot','bonnet']),'body')
PT=np.array([part[b] for b in B.tolist()]); BN=np.array([nm[b] for b in B.tolist()])
sh=np.array(SHD)[PR]; tx=np.array(TEXN)[PR]
glass=np.char.startswith(sh,'7C98D2'); decal=np.char.startswith(sh,'FFE6FB'); hub=np.char.startswith(BN,'hub_'); plate=np.isin(BN,PLATES)|np.isin(sh,PLATES)
base=~(decal|hub|plate)
rng=np.random.default_rng(1)
def shoot(sel,eyes,tgt,spread,n):
    """hits per triangle for random rays from eyes to a box around tgt"""
    ids=np.nonzero(sel)[0]; m=trimesh.Trimesh(P,T[ids],process=False); R=RayMeshIntersector(m); w=np.zeros(len(T))
    for e in eyes:
        o=np.tile(np.asarray(e,float),(n,1)); t=np.asarray(tgt)+(rng.random((n,3))-.5)*np.asarray(spread)*2; d=t-o; d/=np.linalg.norm(d,axis=1)[:,None]
        h=R.intersects_first(o,d); h=h[h>=0]; np.add.at(w,ids[h],1)
    return w
def dome(n,r,zmin,zmax,c=(0,-.1,0)):
    k=np.arange(n);a=k*2.399963;z=zmin+(zmax-zmin)*(k+.5)/n
    return [np.array([c[0]+r*np.cos(t)*np.sqrt(max(0,1-s*s)),c[1]+r*np.sin(t)*np.sqrt(max(0,1-s*s)),c[2]+r*s]) for t,s in zip(a,z)]
t0=time.time(); E=dome(110,6.5,-.08,.95)+dome(50,3.6,-.1,.5); box=(1.1,2.6,.75)
W={}
W['out']=shoot(base&~glass,E,(0,-.15,0),box,500000)
W['glass']=shoot(base,E,(0,-.15,0),box,300000)
nod=~np.isin(PT,DOORS)
W['nodoor']=shoot(base&~glass&nod,dome(60,3.2,-.1,.6),(0,-.2,.05),(.9,1.3,.6),300000)
for d in DOORS+['boot']:
    s=base&~glass&(PT==d)
    if not s.any(): W[d]=np.zeros(len(T)); continue
    c=P[T[s]].reshape(-1,3); lo,hi=c.min(0),c.max(0)
    W[d]=shoot(s,dome(60,3,-.7,.9,(lo+hi)/2),(lo+hi)/2,(hi-lo)/2,60000)
W['noboot']=shoot(base&~glass&(PT!='boot'),[np.array([x,-4.0,z]) for x in(-1.2,-.4,.4,1.2) for z in(1.2,1.8,2.4)],(0,-1.9,0),(.7,.5,.4),300000)
W['cabin']=shoot(base&~glass,[np.array([-.37+dx,y,.42]) for dx in(-.05,.05,.7) for y in(-.25,-.1)]+[np.array([x,-.9,.4]) for x in(-.35,.35)],(0,.1,.1),(1,1.4,.8),400000)
print({k:(int((v>0).sum()),round(time.time()-t0)) for k,v in W.items()},len(T))
np.savez('vis.npz',PT=PT,BN=BN,**W)

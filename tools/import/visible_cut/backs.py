"""Put a second side on what is seen from behind: a floor from below, a sunroof from above. The game draws one side of a triangle only, and
flip.py turns only what nothing sees from the front. Usage: DONOR=<folder> backs.py <groups dir> <hi|mid|l1>, before reord.py.

The copies are plain black and lie half a millimetre further out. What never moves goes into the slot "under", one of the stock car's underbody
that nothing else uses (chassis bone only), the rest where a trim slot has the bone and room left.
What most rays see goes first; prints what found no room."""
import os,sys,subprocess,numpy as np
from collections import Counter
import trimesh; from trimesh.ray.ray_pyembree import RayMeshIntersector
from order import ROOM,vc,bytag
import donor
d,w=sys.argv[1:3]; fs=[f[:-4] for f in sorted(os.listdir(d)) if f.endswith('.npz') and f!='glass.npz' and not f.startswith('lens')]; Z={k:dict(np.load(f'{d}/{k}.npz')) for k in fs if k in ROOM[w]}
T=[];S=[];K=[];B=[]
for k,z in Z.items():
    I=z['idx'].astype(int); t=np.array([str(x) for x in z['tags']])[z['tag'][I[:,0]]]; T.append(z['pos'][I].astype(float)); S+=[k]*len(I); K+=list(range(len(I))); B+=[x.partition('@b.')[2] for x in t]
T=np.concatenate(T); S=np.array(S); K=np.array(K); B=np.array(B); N=np.cross(T[:,1]-T[:,0],T[:,2]-T[:,0]); R=RayMeshIntersector(trimesh.Trimesh(T.reshape(-1,3),np.arange(len(T)*3).reshape(-1,3),process=False))
P=T.reshape(-1,3); lo,hi=P.min(0),P.max(0); rng=np.random.default_rng(0); fr,bk=np.zeros(len(T)),np.zeros(len(T))
for i in range(90):
    v=rng.normal(size=3); v/=np.linalg.norm(v); v[2]=abs(v[2]) if i%3 else -abs(v[2]); o=lo+rng.uniform(size=(150000,3))*(hi-lo)+v*8; h=R.intersects_first(o,np.tile(-v,(len(o),1))); h=h[h>=0]; f=N[h]@v>0; np.add.at(fr,h[f],1); np.add.at(bk,h[~f],1)
def pieces(I,n):
    """The connected piece every triangle belongs to"""
    from scipy.sparse import coo_matrix; from scipy.sparse.csgraph import connected_components
    return connected_components(coo_matrix((np.ones(2*len(I)),(np.r_[I[:,0],I[:,1]],np.r_[I[:,1],I[:,2]])),shape=(n,n)),False)[1][I[:,0]]
turned=0; dirty=set()
for k,z in Z.items():      # a whole piece that shows its back far more than its front is turned round, which costs nothing
    if k.startswith(('lamps','badge','screen','mesh','int')): continue
    q=np.flatnonzero(S==k); I=z['idx'].astype(int); c=pieces(I,len(z['pos'])); f_,b_=np.bincount(c,fr[q]),np.bincount(c,bk[q]); x=(b_>=3)&(b_>4*f_); x=x[c]&~np.isin(B[q],['interior','Interior'])
    if not x.any(): continue
    I[x]=I[x][:,::-1]; z['nrm']=z['nrm'].copy(); z['nrm'][np.unique(I[x])]*=-1; z['idx']=I.astype(z['idx'].dtype); fr[q[x]],bk[q[x]]=bk[q[x]],fr[q[x]]; T[q[x]]=T[q[x]][:,::-1]; turned+=int(x.sum()); dirty.add(k)
need=(bk>=3)&(bk>.1*(fr+bk))&~np.isin(S,['lamps','lamps_t','badge','screen','mesh'])&~np.char.startswith(B,'wheel')
FIX=('bodyshell','chassis','interior','Interior'); have={k:{str(x).partition('@b.')[2] for x in z['tags']} for k,z in Z.items()}; order=[k for k in('trim_b','trim_c','trim_a','trimdoor') if k in Z]; MOST=donor.J['most'][w]
def size(z):
    b=vc(bytag(z['idx'],z['tag']),len(z['pos'])); np.asarray(b,np.uint32).tofile('./_i.bin'); np.asarray(z['pos'],np.float32).tofile('./_p.bin'); return int(subprocess.check_output(['./meshlet_count','./_i.bin','./_p.bin']).split()[2])
def add(z,q,bone):
    """The group with the backs of triangles q (n x 3 x 3)"""
    p,inv=np.unique(q[:,::-1].reshape(-1,3).round(6),axis=0,return_inverse=True); i=inv.reshape(-1,3); i=i[(i[:,0]!=i[:,1])&(i[:,1]!=i[:,2])&(i[:,0]!=i[:,2])]; n=np.zeros((len(p),3)); g=np.cross(p[i[:,1]]-p[i[:,0]],p[i[:,2]]-p[i[:,0]]); [np.add.at(n,i[:,c],g) for c in range(3)]; n/=np.linalg.norm(n,axis=1)[:,None]+1e-12
    tags=[str(x) for x in z['tags']]; tag=f'black@b.{bone}'; tags+=[] if tag in tags else [tag]; o=dict(z); m=len(z['pos'])
    o['pos']=np.concatenate([z['pos'],p+n*5e-4]).astype(z['pos'].dtype); o['nrm']=np.concatenate([z['nrm'],n]).astype(z['nrm'].dtype); o['uv']=np.concatenate([z['uv'],np.zeros((len(p),2))]).astype(z['uv'].dtype); o['tag']=np.concatenate([z['tag'],np.full(len(p),tags.index(tag))]).astype(z['tag'].dtype); o['idx']=np.concatenate([z['idx'],i+m]).astype(z['idx'].dtype); o['tags']=np.array(tags); return o
if 'under' in donor.J['slots'][w]:
    e=Z[next(iter(Z))]; Z['under']={'pos':np.zeros((0,3),e['pos'].dtype),'nrm':np.zeros((0,3),e['nrm'].dtype),'uv':np.zeros((0,2),e['uv'].dtype),'tag':np.zeros(0,np.uint8),'idx':np.zeros((0,3),np.uint32),'tags':np.array(['black@b.chassis'])}; have['under']={'chassis'}; order.insert(0,'under')
def fits(z,k): return len(z['pos'])<=MOST[k][0] and len(z['idx'])<=MOST[k][1] and size(z)<=TOP[k]*.985
left=Counter(); put=Counter(); seen=bk*need; TOP=ROOM[w]
chunks=[]
for bone in set(B[need]):
    q=np.flatnonzero(need&(B==bone)); q=q[np.argsort(-seen[q])]; chunks+=[(seen[x].sum(),str(bone),x) for x in np.array_split(q,max(1,len(q)//60))]
for _,bone,part in sorted(chunks,key=lambda c:-c[0]):
    for k in order+[S[part[0]]]:
        b='chassis' if k=='under' and bone in FIX else bone if bone in have[k] else next((x for x in FIX[:2] if x in have[k]),None) if bone in FIX else None
        if b is None or k.startswith(('int','paint')): continue
        if bone in('interior','Interior'): b=next((x for x in FIX[:2] if x in have[k]),b)
        o=add(Z[k],T[part],b)
        if fits(o,k): Z[k]=o; put[k]+=len(part); break
    else: left[bone]+=len(part)
for k in dirty|set(put): np.savez(f'{d}/{k}.npz',**Z[k])
print(d,'turned',turned,'seen from behind',int(need.sum()),f'({100*seen.sum()/(fr.sum()+bk.sum()):.1f}% of the rays)','second sides',dict(put),'no room',dict(left))

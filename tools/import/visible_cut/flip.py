"""Turn round what is only ever seen from behind. flip.py <group dir>"""
import sys; from car import *; from scipy.sparse import coo_matrix; from scipy.sparse.csgraph import connected_components
d=sys.argv[1]; fs=[f for f in sorted(os.listdir(d)) if f.endswith('.npz') and f!='glass.npz']; Z={f:dict(np.load(f'{d}/{f}')) for f in fs}
P=[];T=[];O=[];B=[];n=0
for f in fs:
    z=Z[f]; P.append(z['pos'].astype(float)); T.append(z['idx'].astype(int)+n); O+= [(f,k) for k in range(len(z['idx']))]; B.append(np.array([str(x).split('@b.')[1] for x in z['tags']])[z['tag'][z['idx'][:,0]]]); n+=len(z['pos'])
P=np.concatenate(P);T=np.concatenate(T);B=np.concatenate(B); N=np.cross(P[T[:,1]]-P[T[:,0]],P[T[:,2]]-P[T[:,0]]); fr=np.zeros(len(T));bk=np.zeros(len(T))
def shoot(keep,o,D):
    ix=np.flatnonzero(keep); R=RayMeshIntersector(trimesh.Trimesh(P,T[ix],process=False)); h=R.intersects_first(o,D); g=h>=0; t=ix[h[g]]; f_=(N[t]*D[g]).sum(1)<0; np.add.at(fr,t[f_],1); np.add.at(bk,t[~f_],1)
rng=np.random.default_rng(0)
def outside(keep,nv=60,m=250000,box=((-.95,.95),(-2.45,2.35),(-.4,1.0)),up=-.15):
    for _ in range(nv):
        v=rng.normal(size=3); v/=np.linalg.norm(v); v[2]=max(v[2],up) if v[2]>-1 else v[2]; v/=np.linalg.norm(v); t=np.stack([rng.uniform(*b,m//5) for b in box],1); shoot(keep,t+v*6,np.tile(-v,(len(t),1)))
A=np.ones(len(T),bool); outside(A)
outside(~np.char.startswith(B,'boot'),30,box=((-.6,.6),(-2.3,-1.4),(-.1,.5)),up=.3)
outside(~np.char.startswith(B,'door'),30,box=((-.9,.9),(-1.2,1.),(-.25,.9)),up=.02)
for e in((-.4,-.2,.68),(.4,-.2,.68),(0,-.9,.7)):
    v=rng.normal(size=(400000,3)); v/=np.linalg.norm(v,axis=1)[:,None]; shoot(A,np.tile(np.array(e,float),(len(v),1)),v)
print(d,'tris',len(T),'front',(fr>0).sum(),'back only',((bk>2)&(fr<.05*bk)).sum())
flip=(bk>2)&(fr<.05*bk)&~np.char.startswith(B,'wheel_') # the right wheels lie the way the left ones do and are turned by the game: seen from behind here
# whole pieces first, then their unseen neighbours stay as they are
i=0
for f in fs:
    z=Z[f]; m=len(z['idx']); x=flip[i:i+m]; i+=m
    if not x.any(): continue
    t=z['idx'].astype(int); used=np.zeros(len(z['pos']),int); used[t[~x].reshape(-1)]|=1; used[t[x].reshape(-1)]|=2
    both=np.flatnonzero(used==3); print('  ',f,'flip',x.sum(),'verts to split',len(both))
    new=np.arange(len(used)); new[both]=len(used)+np.arange(len(both)); 
    for k in('pos','nrm','uv','tag'): z[k]=np.concatenate([z[k],z[k][both]])
    q=new[t[x]][:,::-1]; vs=np.unique(q); z['nrm'][vs]*=-1; t[x]=q; z['idx']=t.astype(np.uint32); np.savez(f'{d}/{f}',**z)

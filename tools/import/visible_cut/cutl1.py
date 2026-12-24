"""The mid model's second level (from about 30 m): every slot of the first level thinned to its own second-level slot.
The game changes level model by model, so each model must hold the same parts in both levels, or parts double up or vanish."""
import sys,json,os,shutil,donor; sys.argv=['x','mid','g_l1']
src=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'cut.py')).read(); a=src.index("def crease("); b=src.index("def far_wheels("); 
import numpy as np, meshoptimizer as mo, ctypes as ct
from meshoptimizer._loader import lib as _l
_z,_u,_f=ct.c_size_t,ct.POINTER(ct.c_uint),ct.POINTER(ct.c_float)
_l.meshopt_simplify.argtypes=[_u,_u,_z,_f,_z,_z,_z,ct.c_float,ct.c_uint,_f]; _l.meshopt_simplify.restype=_z
_l.meshopt_simplifyWithAttributes.argtypes=[_u,_u,_z,_f,_z,_z,_f,_z,_f,_z,ct.POINTER(ct.c_ubyte),_z,ct.c_float,ct.c_uint,_f]; _l.meshopt_simplifyWithAttributes.restype=_z
which='mid'; exec(src[a:b].replace("shade(*r) if which!='low' else r",'r'))
def thin(P,N,t,e):
    """simp, but a part drawn from both sides (a grille's bars) is thinned from one side and turned over again: back to back its edges have four
    triangles each, and the simplifier leaves such edges alone"""
    _,at=np.unique(np.round(P,4),axis=0,return_inverse=True); _,one,k=np.unique(np.sort(at.reshape(-1)[t],axis=1),axis=0,return_index=True,return_counts=True)
    if (k>1).sum()<.5*len(k): return simp(P,N,t,e,weld=True)
    p,n,q=simp(P,N,t[one],e,weld=True); return np.concatenate([p,p]),np.concatenate([n,-n]),np.concatenate([q,q[:,::-1]+len(p)])
CAP={'paint':(2999,2726),'paintdoor':(925,682),'trim_a':(7997,5230),'trim_b':(5845,4220),'trimdoor':(2491,1462),'lamps':(446,290),'lens_r':(223,144),'lens_f':(167,127),'glass':(433,266),'int_a':(1600,1011),'int_b':(1794,1360)}
CAP=donor.pairs(donor.J.get('l1',CAP))
o='g_l1'; os.makedirs(o,exist_ok=True); [os.remove(f'{o}/{f}') for f in os.listdir(o)]
if os.path.exists('g_mid/badge.npz'): shutil.copy('g_mid/badge.npz',o)   # small enough as it is, and it has to keep its UVs
k=float(os.environ.get('K','.97'))
for n,(vc_,tc_) in CAP.items():
    if not os.path.exists(f'g_mid/{n}.npz'): continue      # a slot the cut leaves empty
    z=np.load(f'g_mid/{n}.npz'); P,N,T,tg=z['pos'].astype(float),z['nrm'].astype(float),z['idx'].astype(int),z['tag']; ft=tg[T[:,0]]; lo,hi,best=.0005,.6,None
    kk=json.load(open('l1k.json')).get(n,k) if os.path.exists('l1k.json') else donor.J.get('l1_fill',{}).get(n,k)      # LEDs told apart later need room for their seams
    for it in range(16):
        e=np.sqrt(lo*hi); r=[]
        for t in np.unique(ft):
            p,nr,tt=thin(P,N,T[ft==t],e)
            if len(tt): r.append((p,nr,tt,t))
        nv=sum(len(x[0]) for x in r); nt=sum(len(x[2]) for x in r)
        if nv<=vc_*kk and nt<=tc_*kk: best=(e,nv,nt,r); hi=e
        else: lo=e
    e,nv,nt,r=best; of=np.cumsum([0]+[len(x[0]) for x in r]); lost=set(np.unique(ft))-{x[3] for x in r}
    np.savez(f'{o}/{n}.npz',pos=np.concatenate([x[0] for x in r]).astype(np.float32),nrm=np.concatenate([x[1] for x in r]).astype(np.float32),uv=np.zeros((nv,2),np.float32),idx=np.concatenate([x[2]+q for x,q in zip(r,of)]).astype(np.uint32),tag=np.concatenate([np.full(len(x[0]),x[3]) for x in r]).astype(tg.dtype),tags=z['tags'])
    print(f'{n}: error {e*1000:.1f} mm, {nv}/{vc_} v {nt}/{tc_} t', 'lost',[str(z['tags'][t]) for t in lost])

"""The windscreens' own looks, vertex by vertex. Used by transplant_donor.py.

On a stock car the front and rear glass is one sheet whose texture places run along it: the clear part is one strip of the
glass texture, its black edge another, and other channels hold the car's dirt and damage maps. With one look for the whole
pane, as the side windows have, m340i_intruder got the edge's: solid grey from outside (2026-12-23). So every vertex takes
the values stock has at the same place of its pane, from the clear part only."""
import json,numpy as np
from scipy.interpolate import LinearNDInterpolator,NearestNDInterpolator
from looks import Looks
def panes(L,slot):
    """{bone: (place on the pane, normal, {channel: values})} of the clear, outer sheets"""
    import scipy.sparse as sp,scipy.sparse.csgraph as cg
    m,p=map(int,slot.split('.')); pr=L.g['meshes'][m]['primitives'][p]; A=pr['attributes']; X=L.read(A['POSITION']).astype(float); N=L.read(A['NORMAL']); b=L.j[L.read(A['JOINTS_0'])[:,0].astype(int)]; I=L.read(pr['indices']).reshape(-1,3).astype(int); out={}
    lab=cg.connected_components(sp.coo_matrix((np.ones(2*len(I)),(np.r_[I[:,0],I[:,1]],np.r_[I[:,1],I[:,2]])),shape=(len(X),)*2),False)[1]; ar=np.linalg.norm(np.cross(X[I[:,1]]-X[I[:,0]],X[I[:,2]]-X[I[:,0]]),axis=1)/2
    for w in('windscreen','windscreen_r'):
        t=b[I[:,0]]==w
        if not t.any(): continue
        size=np.bincount(lab[I[t,0]],ar[t],lab.max()+1); up=np.array([N[lab==k,2].mean() for k in range(lab.max()+1)]); big=np.flatnonzero((size>.6*size.max())&(up>0)); q=np.isin(lab,big)&(b==w)
        out[w]=(X[q],{k:L.read(A[k]).astype(float) for k in A if k.startswith(('TEXCOORD','COLOR'))},q)
    if 'windscreen_r' not in out and 'windscreen' in out:      # an open car: its rear window takes the front one's, the other way round
        X,T,q=out['windscreen']; out['windscreen_r']=(X*[1,-1,1],T,q)
    return out
def glaze(stock,slot,folder,stem,to):
    """stock: Looks of the untouched model, slot: its windows; folder/stem.gltf: the new model, whose windows are in slot `to`"""
    S=panes(stock,slot); L=Looks(folder,stem); m,p=map(int,to.split('.')); A=L.g['meshes'][m]['primitives'][p]['attributes']; X=L.read(A['POSITION']).astype(float); b=L.j[L.read(A['JOINTS_0'])[:,0].astype(int)]; raw=bytearray(L.b.tobytes())
    from looks import DT,NC
    for w,(x,T,q0) in S.items():
        q=np.flatnonzero(b==w)
        if not len(q): print('no',w); continue
        # places: x across, y along the pane, both 0 to 1 over it
        f=lambda P,R:np.c_[P[:,0]/np.abs(R[:,0]).max(),(P[:,1]-R[:,1].min())/np.ptp(R[:,1])]
        uv,at=f(x,x),f(X[q],X[q]); at[:,0]=np.clip(at[:,0],-.97,.97); at[:,1]=np.clip(at[:,1],.03,.97)
        for k,v in T.items():
            if k not in A: continue
            got=np.empty((len(q),v.shape[1])); v=v[q0]
            for half in(uv[:,0]<=0,uv[:,0]>0):
                z=(at[:,0]<=0) if half[np.argmin(uv[:,0])] else at[:,0]>0
                if not z.any(): continue
                near=NearestNDInterpolator(uv[half],v[half])(at[z]); lin=LinearNDInterpolator(uv[half],v[half])(at[z]); got[z]=np.where(np.isfinite(lin),lin,near)
            a=L.g['accessors'][A[k]]; dt=DT[a['componentType']]; n=NC[a['type']]; bv=L.g['bufferViews'][a['bufferView']]; o=bv.get('byteOffset',0)+a.get('byteOffset',0); st=bv.get('byteStride') or np.dtype(dt).itemsize*n
            if a.get('normalized'): got=np.round(np.clip(got,0,1)*np.iinfo(dt).max)
            got=got.astype(dt)
            for i,r in zip(q,got): raw[o+i*st:o+i*st+r.nbytes]=r.tobytes()
        print(w,len(q),'vertices from',int(q0.sum()))
    open(f'{folder}/{stem}.bin','wb').write(raw)

"""Make a lamp that is too small to be seen by day larger. Usage: DONOR=<folder> lamp_shape.py <groups dir> ...
After to_donor.py (it works in the donor's frame), before backs.py and reord.py. Once per folder.

The glow points (coronas) of a lamp hardly show in sunlight; what does is the size of the lit surface. The M5's turn signals are thin
lines: 16 cm2 behind, where the V-STR has 197, and in front a ledge that looks up (2026-12-24, "not showing during day").
donor.json "lamp_shape": {"<finish>": {...}} with
"down": N, "inset": m, "beyond": x     the strip N times as high, its upper edge kept, laid `inset` behind its own glass (a rear lamp),
                           but as it was within x of the car's middle (where another lamp lies behind it)
"tilt": N, "most": m       the edge away from the light's end raised by N times its depth, at most `most` and 0.6 of the way to the glass (a front lamp)"""
import json,os,sys,numpy as np,donor,trimesh
from trimesh.ray.ray_pyembree import RayMeshIntersector
def edge(x,v,q,step=.012):
    """v's highest (q=1) or lowest value along x, smoothly"""
    at=np.arange(x.min(),x.max()+step,step); e=np.array([(v[np.abs(x-a)<=step].max() if q else v[np.abs(x-a)<=step].min()) if (np.abs(x-a)<=step).any() else np.nan for a in at]); ok=np.isfinite(e); return np.interp(x,at[ok],e[ok])
for d in sys.argv[1:]:
    if os.path.exists(f'{d}/lamps_shaped'): print(d,'was done before'); continue
    G=[]
    for f in('lens_r','lens_t','lens_f'):
        if os.path.exists(f'{d}/{f}.npz'): g=np.load(f'{d}/{f}.npz'); G.append(g['pos'].astype(float)[g['idx'].astype(int)].reshape(-1,3))
    G=np.concatenate(G); glass=RayMeshIntersector(trimesh.Trimesh(G,np.arange(len(G)).reshape(-1,3),process=False))
    def to_glass(o,v):
        """how far it is from o along v to the glass, inf if none"""
        r=np.full(len(o),np.inf); hit,i,_=glass.intersects_location(o,np.tile(np.asarray(v,float),(len(o),1)),multiple_hits=False); r[i]=np.linalg.norm(hit-o[i],axis=1); return r
    z=dict(np.load(f'{d}/lamps.npz')); p=z['pos'].astype(float); tag=np.array([str(x) for x in z['tags']])[z['tag']]; I=z['idx'].astype(int); area=lambda q:np.linalg.norm(np.cross(p[I[q,1]]-p[I[q,0]],p[I[q,2]]-p[I[q,0]]),axis=1).sum()/2*1e4
    for fin,how in donor.J.get('lamp_shape',{}).items():
        for s in(-1,1):
            q=np.char.startswith(tag,fin)&(np.sign(p[:,0])==s)
            if not q.any(): continue
            was=area(q[I[:,0]]); v=p[q]
            if 'down' in how:
                top=edge(v[:,0],v[:,2],1); far=np.abs(v[:,0])>=how.get('beyond',0); v[far,2]=(top-how['down']*(top-v[:,2]))[far]; o=v.copy(); back=np.sign(v[:,1].mean()); o[:,1]=back*4; g=to_glass(o,[0,-back,0]); ok=np.isfinite(g)&far; y=back*(4-g-how['inset']); v[ok,1]=y[ok]
                lost=far&~ok
                if lost.any() and ok.any(): v[lost,1]=np.interp(v[lost,0],*(a[np.argsort(v[ok,0])] for a in(v[ok,0],v[ok,1])))
            if 'tilt' in how: end=edge(v[:,0],v[:,1],1); v[:,2]+=np.minimum(np.minimum(how['tilt']*(end-v[:,1]),how['most']),.6*to_glass(v,[0,0,1]))
            p[q]=v; t=I[q[I[:,0]]]; n=np.zeros_like(p); c=np.cross(p[t[:,1]]-p[t[:,0]],p[t[:,2]]-p[t[:,0]]); [np.add.at(n,t[:,k],c) for k in range(3)]; z['nrm'][q]=(n[q]/(np.linalg.norm(n[q],axis=1)[:,None]+1e-12)).astype(z['nrm'].dtype)
            print(d,fin,'left' if s<0 else 'right',f'{was:.0f} -> {area(q[I[:,0]]):.0f} cm2, seen from the end {np.abs(c[:,1]).sum()/2*1e4:.0f}')
    z['pos']=p.astype(np.float32); np.savez(f'{d}/lamps.npz',**z); open(f'{d}/lamps_shaped','w').write('done\n')

"""Order every group's triangles for the 32-vertex window; keep the smallest order that fits its slot and passes the cone check."""
import os,sys; from order import *
def sz(i,p):
    np.asarray(i,np.uint32).tofile('./_i.bin'); np.asarray(p,np.float32).tofile('./_p.bin'); return list(map(int,subprocess.check_output(['./meshlet_count','./_i.bin','./_p.bin']).split()))
def fuo(i,z):   # what transplant_groups.first_use_order makes of it
    return bytag(i,z['tag'])
def steady(i,p):
    """Still passes once the archive has rounded the positions (about 0.1 mm)"""
    return all(sz(i,p+np.random.default_rng(q).uniform(-1,1,p.shape)*(1e-5,3e-5,1e-4)[q%3])[3]==0 for q in range(12))
AVOID=donor.J.get('avoid_order',{})      # {'mid trim_a': ['fifo16']}: orders check_build.py found a cone missing in
bad=0
for w in ROOM:
    for k,room in ROOM[w].items():
        if not os.path.exists(f'g_{w}/{k}.npz') and k in('badge','screen'): continue      # a PLAIN=1 cut has none
        p=f'g_{w}/{k}.npz'; z=dict(np.load(p)); n=len(z['pos']); b=bytag(z['idx'],z['tag']); best=plain=None
        for nm,f in (('vc',lambda a:vc(a,n)),('strip',lambda a:strip(a,n)),*((f'fifo{c}',lambda a,c=c:fifo(a,n,c)) for c in(16,20,24,28,30,31)),*((f'vc>f{c}',lambda a,c=c:fifo(vc(a,n),n,c)) for c in(18,22,26)),*((f'rnd{q}',lambda a,q=q:vc(a[np.random.default_rng(q).permutation(len(a))],n)) for q in range(300))):
            if nm in AVOID.get(f'{w} {k}',[]): continue
            i=fuo(f(b),z); s=sz(i,z['pos'])
            if s[2]<=room and s[3]==0:
                plain=plain or (nm,i,s)
                if steady(i,z['pos']): best=(nm,i,s); break
        best=best or plain
        if best is None: bad+=1; print(w,k,'NO ORDER PASSES',s,room); continue
        z['idx']=best[1].astype(np.uint32); np.savez(p,**z); print(w,k,n,len(b),best[0],best[2],room)
sys.exit(bad)

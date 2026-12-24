"""Hand the cut lamps to the donor's own lamp bones, section by section. Usage: DONOR=<folder> donor_lamps.py <groups dir> ...
(the near model's folder first: it decides where the sections lie). Before to_donor.py.

donor.json "lamps" lists rules: {"from": "<finish>@<bone>" as cut.py tags it, {s} for the side, "to": the same for the donor,
"when": [axis, "<" or ">", limit] on a triangle's middle, "sections": N}. A lamp of N sections (an LED each, or a bulb) has
its number in the last texcoord's u, (k+.5)/N, and the game lights and breaks them one by one, each with its own glow.
"bins": fewer groups than sections, for a lamp that has a hundred of them. With "whole": true it is one lamp across the car (a third brake lamp).
"glow": false leaves the glow points of the donor's lamp where they are.
Triangles are dealt out by x so that the sections cover equal areas; the finish gets the number: led07@b.taillight_l.
Writes sections.json: the middle of every section in the cut's frame, for donor_glows.py."""
import sys,json,os,numpy as np,donor
RULES=donor.J['lamps']; edges={}; places={}
for d in sys.argv[1:]:
    if os.path.exists(f'{d}/lamps_t.npz'):      # the distant lamps' own shader knows no sections: they take that slot's one look (transplant_donor.py)
        z=dict(np.load(f'{d}/lamps_t.npz')); z['tags']=np.array(['glow@b.'+str(x).partition('@b.')[2] for x in z['tags']]); np.savez(f'{d}/lamps_t.npz',**z)
    for f in('lamps','lens_r','lens_t','lens_f'):
        if not os.path.exists(f'{d}/{f}.npz'): continue      # lens_t: a second part for the rear lamps' glass, where the donor splits it
        p=f'{d}/{f}.npz'; z=dict(np.load(p)); I=z['idx'].astype(int); P=z['pos'].astype(float); t=z['tags'][z['tag'][I[:,0]]].astype(object); c=P[I].mean(1)
        A=np.linalg.norm(np.cross(P[I[:,1]]-P[I[:,0]],P[I[:,2]]-P[I[:,0]]),axis=1)/2; new=t.copy(); taken=np.zeros(len(t),bool)
        for r in RULES:
            for s,m in((('',np.ones(len(t),bool)),) if r.get('whole') else (('l',c[:,0]<0),('r',c[:,0]>=0))):
                src=r['from'].replace('{s}',s); fin,_,bone=src.partition('@'); q=(t==f'{fin}@b.{bone}')&~taken
                if '{s}' not in r['from'] and '{s}' in r['to']: q&=m
                for ax,op,lim in r.get('when',[]): v=np.abs(c[:,0]) if ax=='|x|' else c[:,'xyz'.index(ax)]; q&=(v<lim) if op=='<' else (v>lim)
                if not q.any(): continue
                taken|=q; to=r['to'].replace('{s}',s); fin,_,bone=to.partition('@'); n=r.get('sections',0)
                if not n: new[q]=f'{fin}@b.{bone}'; places.setdefault(bone,{}).setdefault('.5',[]).append((c[q],A[q])) if d==sys.argv[1] and f=='lamps' else None; continue
                x=c[q,0] if r.get('whole') else np.abs(c[q,0]); N=n; n=r.get('bins',n); key=(bone if r.get('whole') else bone[:-2],n)
                if key not in edges: o=np.argsort(x); a=np.cumsum(A[q][o]); edges[key]=np.interp(np.arange(1,n)/n*a[-1],a,x[o])
                k=np.searchsorted(edges[key],x); ix=np.flatnonzero(q)
                for j in np.unique(k):
                    w=ix[k==j]; new[w]=f'{fin}{j:02d}@b.{bone}'
                    if d==sys.argv[1] and r.get('glow',True): places.setdefault(bone,{}).setdefault(f'{((j+.5)/n*N//1+.5)/N:.4f}',[]).append((c[w],A[w]))
        if d==sys.argv[1] and f=='lamps':      # lamps no rule speaks of keep their bone, in one piece
            for x in set(t[~taken]): q=(t==x)&~taken; places.setdefault(x.split('@b.')[1],{}).setdefault('.5',[]).append((c[q],A[q]))
        tags=sorted(set(new)); num=np.array([tags.index(x) for x in new]); key=np.c_[I.reshape(-1),np.repeat(num,3)]
        u,first,inv=np.unique(key,axis=0,return_index=True,return_inverse=True); v=u[:,0]
        for k in('pos','nrm','uv'): z[k]=z[k][v]
        z['tag']=u[:,1].astype(np.uint8); z['idx']=inv.reshape(-1,3).astype(np.uint32); z['tags']=np.array([str(x) for x in tags]); np.savez(p,**z)
        print(d,f,len(P),'->',len(v),'vertices,',len(I),'triangles,',len(tags),'tags')
def repeaters(d):
    """Turn signals for mirrors whose donor has them there and the new car not: a slim strip laid on the front of the housing"""
    import trimesh; from trimesh.ray.ray_pyembree import RayMeshIntersector
    R=donor.J['mirror_strip']; P=[];T=[];n=0
    for f in('trim_a','trim_b','trim_c','trimdoor','paint','paintdoor'):
        if not os.path.exists(f'{d}/{f}.npz'): continue
        z=np.load(f'{d}/{f}.npz'); keep=np.array(['door_' in str(x) for x in z['tags']])[z['tag'][z['idx'][:,0]]]; P.append(z['pos']); T.append(z['idx'][keep].astype(int)+n); n+=len(z['pos'])
    ray=RayMeshIntersector(trimesh.Trimesh(np.concatenate(P).astype(float),np.concatenate(T),process=False)); z=dict(np.load(f'{d}/lamps.npz')); tags=[str(x) for x in z['tags']]
    for s,sg in(('l',-1),('r',1)):
        x=np.linspace(*R['x'],R['steps']); o=np.array([[sg*a,3.,R['z']+h*R['height']/2] for a in x for h in(-1,1)]); hit,ri,_=ray.intersects_location(o,np.tile([[0,-1.,0]],(len(o),1)),multiple_hits=False)
        y=np.full(len(o),np.nan); y[ri]=hit[:,1]; y=np.where(y>.3,y,np.nan); i=np.arange(len(y)); ok=np.isfinite(y); assert ok.sum()>len(y)/2,(d,s,y); y=np.interp(i,i[ok],y[ok]); e=np.interp(i,i[[0,1,-2,-1]],y[[0,1,-2,-1]]); y=np.maximum(y,e); q=np.c_[o[:,0],y+.0025,o[:,2]]
        t=np.array([[2*i,2*i+2,2*i+1] for i in range(len(x)-1)]+[[2*i+1,2*i+2,2*i+3] for i in range(len(x)-1)]); g=np.cross(q[t[:,1]]-q[t[:,0]],q[t[:,2]]-q[t[:,0]]); t=t if g[:,1].sum()>0 else t[:,::-1]
        m=np.zeros((len(q),3)); g=np.cross(q[t[:,1]]-q[t[:,0]],q[t[:,2]]-q[t[:,0]]); [np.add.at(m,t[:,c],g) for c in range(3)]; m/=np.linalg.norm(m,axis=1)[:,None]
        z['idx']=np.concatenate([z['idx'],t+len(z['pos'])]).astype(np.uint32); z['pos']=np.concatenate([z['pos'],q]).astype(np.float32); z['nrm']=np.concatenate([z['nrm'],m]).astype(np.float32); z['uv']=np.zeros((len(z['pos']),2),np.float32)
        z['tag']=np.r_[z['tag'],np.full(len(q),len(tags),np.uint8)]; tags.append(f'{R.get("finish","lamp")}@b.indicator_{s}m'); places[f'indicator_{s}m']={'.5':[(q,np.ones(len(q)))]}; print('mirror strip',s,q.min(0).round(3),q.max(0).round(3))
    z['tags']=np.array(tags); np.savez(f'{d}/lamps.npz',**z)
if 'mirror_strip' in donor.J:
    for d in sys.argv[1:]: repeaters(d)
json.dump({b:{s:np.average(np.concatenate([x[0] for x in v]),axis=0,weights=np.concatenate([x[1] for x in v])).round(4).tolist() for s,v in q.items()} for b,q in places.items()},open('sections.json','w'),indent=1)

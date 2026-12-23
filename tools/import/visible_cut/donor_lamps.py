"""Hand the cut lamps to the donor's own lamp bones, section by section. Usage: DONOR=<folder> donor_lamps.py <groups dir> ...
(the near model's folder first: it decides where the sections lie). Before to_donor.py.

donor.json "lamps" lists rules: {"from": "<finish>@<bone>" as cut.py tags it, {s} for the side, "to": the same for the donor,
"when": [axis, "<" or ">", limit] on a triangle's middle, "sections": N}. A lamp of N sections (an LED each, or a bulb) has
its number in the last texcoord's u, (k+.5)/N, and the game lights and breaks them one by one, each with its own glow.
Triangles are dealt out by x so that the sections cover equal areas; the finish gets the number: led07@b.taillight_l.
Writes sections.json: the middle of every section in the cut's frame, for donor_glows.py."""
import sys,json,os,numpy as np,donor
RULES=donor.J['lamps']; edges={}; places={}
for d in sys.argv[1:]:
    for f in('lamps','lens_r','lens_f'):
        p=f'{d}/{f}.npz'; z=dict(np.load(p)); I=z['idx'].astype(int); P=z['pos'].astype(float); t=z['tags'][z['tag'][I[:,0]]].astype(object); c=P[I].mean(1)
        A=np.linalg.norm(np.cross(P[I[:,1]]-P[I[:,0]],P[I[:,2]]-P[I[:,0]]),axis=1)/2; new=t.copy(); taken=np.zeros(len(t),bool)
        for r in RULES:
            for s,m in(('l',c[:,0]<0),('r',c[:,0]>=0)):
                src=r['from'].replace('{s}',s); fin,_,bone=src.partition('@'); q=(t==f'{fin}@b.{bone}')&~taken
                if '{s}' not in r['from'] and '{s}' in r['to']: q&=m
                for ax,op,lim in r.get('when',[]): v=np.abs(c[:,0]) if ax=='|x|' else c[:,'xyz'.index(ax)]; q&=(v<lim) if op=='<' else (v>lim)
                if not q.any(): continue
                taken|=q; to=r['to'].replace('{s}',s); fin,_,bone=to.partition('@'); n=r.get('sections',0)
                if not n: new[q]=f'{fin}@b.{bone}'; places.setdefault(bone,{}).setdefault('.5',[]).append((c[q],A[q])) if d==sys.argv[1] and f=='lamps' else None; continue
                x=np.abs(c[q,0]); key=(bone[:-2],n)
                if key not in edges: o=np.argsort(x); a=np.cumsum(A[q][o]); edges[key]=np.interp(np.arange(1,n)/n*a[-1],a,x[o])
                k=np.searchsorted(edges[key],x); ix=np.flatnonzero(q)
                for j in np.unique(k):
                    w=ix[k==j]; new[w]=f'{fin}{j:02d}@b.{bone}'
                    if d==sys.argv[1]: places.setdefault(bone,{}).setdefault(f'{(j+.5)/n:.4f}',[]).append((c[w],A[w]))
        tags=sorted(set(new)); num=np.array([tags.index(x) for x in new]); key=np.c_[I.reshape(-1),np.repeat(num,3)]
        u,first,inv=np.unique(key,axis=0,return_index=True,return_inverse=True); v=u[:,0]
        for k in('pos','nrm','uv'): z[k]=z[k][v]
        z['tag']=u[:,1].astype(np.uint8); z['idx']=inv.reshape(-1,3).astype(np.uint32); z['tags']=np.array([str(x) for x in tags]); np.savez(p,**z)
        print(d,f,len(P),'->',len(v),'vertices,',len(I),'triangles,',len(tags),'tags')
json.dump({b:{s:np.average(np.concatenate([x[0] for x in v]),axis=0,weights=np.concatenate([x[1] for x in v])).round(4).tolist() for s,v in q.items()} for b,q in places.items()},open('sections.json','w'),indent=1)

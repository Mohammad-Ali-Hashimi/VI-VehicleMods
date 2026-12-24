"""Tag the mirrors' glass (flat faces that look back, on the front doors' mirrors) as its own finish. Usage: mirror.py <groups dir> ..."""
import sys,os,numpy as np
for d in sys.argv[1:]:
    for f in('trim_a','trim_b','trim_c','trimdoor'):
        p=f'{d}/{f}.npz'
        if not os.path.exists(p): continue
        z=dict(np.load(p)); I=z['idx'].astype(int); t=z['tag'].copy(); tags=[str(x) for x in z['tags']]; P=z['pos']
        c=P[I].mean(1); n=np.cross(P[I[:,1]]-P[I[:,0]],P[I[:,2]]-P[I[:,0]]); a=np.linalg.norm(n,axis=1)/2; n/=2*a[:,None]+1e-12
        for side,s in(('door_dside_f',-1),('door_pside_f',1)):
            for fin in('gloss','black'):
                old=f'{fin}@b.{side}'; new=f'mirror@b.{side}'
                if old not in tags: continue
                q=(t[I[:,0]]==tags.index(old))&(c[:,0]*s>.85)&(c[:,1]>.1)&(c[:,1]<.75)&(c[:,2]>.5)&(n[:,1]<-.8)
                if not q.any(): continue
                if new not in tags: tags.append(new)
                v=np.unique(I[q]); m=np.zeros(len(P),int); m[v]=np.arange(len(v))+len(P); I[q]=m[I[q]]
                for k in('pos','nrm','uv'): z[k]=np.concatenate([z[k],z[k][v]])
                t=np.r_[t,np.full(len(v),tags.index(new),t.dtype)]; P=z['pos']; print(d,f,old,q.sum(),'triangles',(a[q].sum()*1e4).round(),'cm2')
        u=np.unique(I); m=np.zeros(len(P),int); m[u]=np.arange(len(u))
        for k in('pos','nrm','uv'): z[k]=z[k][u]
        z['tag']=t[u]; z['idx']=m[I].astype(np.uint32); z['tags']=np.array(tags); np.savez(p,**z)

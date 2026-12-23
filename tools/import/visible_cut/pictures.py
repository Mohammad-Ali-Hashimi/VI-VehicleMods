"""Which parts of the source car carry a picture: screens, emblems, meshes, labels. The cut gives every part one plain finish, so these
are what gets lost. Usage: pictures.py [<folder>] (set up like cut.py: src.py finds the car). Prints one line per texture that is not plain; with a
folder, the textures' PNGs go there too, with the list as list.txt."""
import os,shutil,sys
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'src.py')).read())
names=np.array([str(tex_of(g['materials'][p['material']])).lower() for p in g['meshes'][0]['primitives']])[PR]
e=np.cross(P[T[:,1]]-P[T[:,0]],P[T[:,2]]-P[T[:,0]]); size=np.linalg.norm(e,axis=1)/2; rows=[]
for t in np.unique(names):
    a=tex(t); q=names==t
    if a.shape[0]<8 or a[...,:3].std((0,1)).max()<.04 and a[...,3].std()<.04: continue
    p,u=P[T[q]].reshape(-1,3).astype(float),UV[T[q]].reshape(-1,2).astype(float); m=e[q].sum(0); m/=np.linalg.norm(m)+1e-12
    rows.append((size[q].sum(),f"{t:44} {q.sum():6} tris {size[q].sum():7.4f} m2 {a.shape[1]}x{a.shape[0]}  from {p.min(0).round(3).tolist()} to {p.max(0).round(3).tolist()}  uv {u.min(0).round(2).tolist()} to {u.max(0).round(2).tolist()}  faces {m.round(2).tolist()}",t))
text='\n'.join(r[1] for r in sorted(rows,reverse=True)); print(text)
if len(sys.argv)>1:
    os.makedirs(sys.argv[1],exist_ok=True); open(f'{sys.argv[1]}/list.txt','w').write(text+'\n')
    for r in rows: Image.fromarray((tex(r[2])*255).round().astype(np.uint8)).save(f'{sys.argv[1]}/{r[2]}.png')

from car import *
G=Glb('m340i.glb' if os.path.exists('m340i.glb') else 'car.glb');g=G.g
sk=g['skins'][0]['joints'];nm=[n.get('name') for n in g['nodes']]
lower={f.lower():f for f in os.listdir('tex')}; TX={}
def tex(t):
    if t not in TX:
        f=lower.get(t.lower()+'.png'); TX[t]=np.asarray(Image.open('tex/'+f).convert('RGBA'))/255. if f else np.ones((1,1,4))*.5
    return TX[t]
P=[];N=[];T=[];C=[];AL=[];B=[];PR=[];SH=[];UV=[];n0=0
for i,p in enumerate(g['meshes'][0]['primitives']):
    m=g['materials'][p['material']];a=p['attributes'];pos=G.acc(a['POSITION']).astype(float);j=G.acc(a['JOINTS_0']);w=G.acc(a['WEIGHTS_0']);d=j[np.arange(len(j)),w.argmax(1)]
    ix=G.acc(p['indices']).reshape(-1,3).astype(int); uv=G.acc(a['TEXCOORD_0'])
    tx=tex(tex_of(m)); H,W=tx.shape[:2]; c=uv[ix].mean(1); c=c-np.floor(c); col=tx[(c[:,1]*H).astype(int)%H,(c[:,0]*W).astype(int)%W]
    P.append(pos);N.append(G.acc(a['NORMAL']));T.append(ix+n0);C.append(col[:,:3]);AL.append(col[:,3]);B.append(np.array([sk[k] for k in d[ix[:,0]]]));PR.append(np.full(len(ix),i));UV.append(uv);n0+=len(pos)
P=np.concatenate(P);N=np.concatenate(N);T=np.concatenate(T);C=np.concatenate(C);AL=np.concatenate(AL);B=np.concatenate(B);PR=np.concatenate(PR);UV=np.concatenate(UV)
SHD=[g['materials'][p['material']]['name'][7:] for p in g['meshes'][0]['primitives']]
TEXN=[tex_of(g['materials'][p['material']]) for p in g['meshes'][0]['primitives']]
par={}
for i,n in enumerate(g['nodes']):
    for c in n.get('children',[]): par[c]=i

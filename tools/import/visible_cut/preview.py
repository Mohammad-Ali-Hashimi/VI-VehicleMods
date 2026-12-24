"""A quick picture of the groups cut.py wrote, with their badges, screens and grille mesh. Not the game's light, only what sits where.

    MESH=<291.png> python preview.py <groups folder> <folder with atlas.py's pictures> <donor.json> <out.jpg> "<eye>;<at>;<fov>" ...

eye and at are x,y,z in the cut's frame (metres, y forward), e.g. "-.37,-.2,.70;-.37,.6,.55;45" for the driver's view. MESH: the game's
grille texture, number 291 of the pack (`ttpf export <pack> <folder> --index 291`)."""
import numpy as np,sys,glob,trimesh,json,os; from PIL import Image; from trimesh.ray.ray_pyembree import RayMeshIntersector
d,at_,dj,out=sys.argv[1:5]; P=[];T=[];U=[];Nn=[];C=[];K=[];n=0; COL={'paint':(.15,.25,.5),'chrome':(.8,.8,.8),'steel':(.55,.55,.55),'gloss':(.09,.09,.09),'black':(.05,.05,.05),'tyre':(.06,.06,.06),'int':(.16,.15,.15),'mesh':(.25,.25,.25),'mirror':(.6,.6,.7)}
for f in sorted(glob.glob(d+'/*.npz')):
    k=f.split('/')[-1][:-4]
    if k in('glass','lens_r','lens_t','lens_f'): continue
    z=np.load(f); t=z['idx'].astype(int); P.append(z['pos']);Nn.append(z['nrm']);U.append(np.c_[z['uv'][:,0],1-z['uv'][:,1]]);T.append(t+n);n+=len(z['pos']); tg=z['tags'][z['tag'][t[:,0]]]; C+= [COL.get(str(x).split('@')[0],(.5,.1,.1)) for x in tg]; K+=[k]*len(t)
P,Nn,U,T=map(np.concatenate,(P,Nn,U,T)); C=np.array(C); K=np.array(K); R=RayMeshIntersector(trimesh.Trimesh(P,T,process=False))
A=json.load(open(dj)).get('atlas',{}); im_=lambda n:np.asarray(Image.open(f'{at_}/{n}.png').convert('RGB'))/255.; COLR={g:im_(a['color']) for g,a in A.items() if 'color' in a and a.get('paper')!=[128,128,4]}; NRM={g:im_(a['normal']) for g,a in A.items() if 'normal' in a}
H=np.asarray(Image.open(os.environ['MESH']))/255.
def smp(I,uv): h,w=I.shape[:2]; return I[np.clip((uv[:,1]*h).astype(int),0,h-1),np.clip((uv[:,0]*w).astype(int),0,w-1)]
def shot(eye,at,fov,w=960,h=540):
    eye,at=np.array(eye,float),np.array(at,float); f=at-eye; f/=np.linalg.norm(f); r=np.cross(f,[0,0,1]); r/=np.linalg.norm(r); u=np.cross(r,f); x,y=np.meshgrid(np.linspace(-1,1,w),np.linspace(1,-1,h)); s=np.tan(np.radians(fov/2)); D=(f+x[...,None]*s*r+y[...,None]*s*h/w*u).reshape(-1,3); D/=np.linalg.norm(D,axis=1)[:,None]
    O=np.tile(eye,(len(D),1)); im=np.tile([.55,.6,.65],(len(D),1)); todo=np.arange(len(D)); Li=np.array([.3,.5*np.sign(eye[1]+1e-9),.8])*1.01
    for _ in range(6):
        if not len(todo): break
        loc,ray,tri=R.intersects_location(O[todo],D[todo],multiple_hits=False)
        if not len(ray): break
        i=todo[ray]; a,b,c=(P[T[tri,k]] for k in range(3)); w_=trimesh.triangles.points_to_barycentric(np.stack([a,b,c],1),loc); nr=(Nn[T[tri]]*w_[...,None]).sum(1); nr/=np.linalg.norm(nr,axis=1)[:,None]+1e-9; uv=(U[T[tri]]*w_[...,None]).sum(1); fr=uv-np.floor(uv); base=C[tri].copy(); glow=np.zeros(len(tri),bool)
        for g in set(K[tri]):
            q=K[tri]==g
            if g in COLR: base[q]=smp(COLR[g],uv[q])**1.6; glow[q]=np.char.startswith(np.full(q.sum(),g),'screen')
            if g in NRM:
                t3=T[tri[q]]; e1,e2=P[t3[:,1]]-P[t3[:,0]],P[t3[:,2]]-P[t3[:,0]]; d1,d2=U[t3[:,1]]-U[t3[:,0]],U[t3[:,2]]-U[t3[:,0]]; de=d1[:,0]*d2[:,1]-d1[:,1]*d2[:,0]+1e-20
                tu=(e1*d2[:,1:]-e2*d1[:,1:])/de[:,None]; tv=(e2*d1[:,:1]-e1*d2[:,:1])/de[:,None]; tu/=np.linalg.norm(tu,axis=1)[:,None]+1e-12; tv/=np.linalg.norm(tv,axis=1)[:,None]+1e-12; m=smp(NRM[g],uv[q])*2-1; z=np.sqrt(np.clip(1-m[:,0]**2-m[:,1]**2,0,1)); nr[q]=tu*m[:,:1]+tv*m[:,1:2]+nr[q]*z[:,None]
        col=base*np.where(glow,1.,.3+.75*np.clip(np.abs(nr@Li),0,1)**1.5)[:,None]; me=K[tri]=='mesh'; hole=me&(H[(fr[:,1]*511).astype(int),(fr[:,0]*511).astype(int),3]<.5); g=~hole; im[i[g]]=col[g]; O[i[hole]]=loc[hole]+D[i[hole]]*1e-4; todo=i[hole]
    return (np.clip(im,0,1)**(1/1.6)*255).reshape(h,w,3).astype(np.uint8)
v=[shot(*[np.array(list(map(float,s.split(',')))) if ',' in s else float(s) for s in a.split(';')]) for a in sys.argv[5:]]
Image.fromarray(np.vstack(v)).save(out,quality=90)

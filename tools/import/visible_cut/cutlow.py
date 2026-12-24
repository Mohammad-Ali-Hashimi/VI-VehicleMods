"""The far model: one watertight skin over the car, thinned, each triangle coloured by the source under it."""
import sys
s=open(__file__.replace('cutlow.py','cut.py')).read().rsplit("\nB_=json.load",1)[0]; out='g_low'; sys.argv=['x','low',out]
s=s.replace("if far:\n    # big","if False:\n    #"); exec(s)
from scipy import ndimage as nd; from scipy.spatial import cKDTree; from skimage import measure
src_=((W('out')>0)|(W('glass')>0)|glass)&~drop&(cen[:,2]>-.45)&(cen[:,2]<max(1.05,cen[grp=='paint',2].max()+.1))     # an off-roader's roof is higher than 1.05
# dense samples of the seen surface with a label: 0 paint, 1 dark, 2 rear lamp
lbl=np.where(fin=='paint',0,1); lbl[(grp=='lens_r')]=2; lbl[(grp=='lens_f')|(grp=='lamps')&(cen[:,1]>0)]=3
if not donor.J.get('far_front_glass',True): lbl[lbl==3]=1      # a donor whose far model has glass on the rear lamps alone: its headlights are dark body
q=D[T[src_]]; a=area[src_]; k=np.maximum(1,np.ceil(a/2.0e-5)).astype(int); tid=np.repeat(np.arange(len(q)),k); u=rng_=np.random.default_rng(0).random((len(tid),2)); sq=np.sqrt(u[:,:1])
sp_=q[tid,0]*(1-sq)+q[tid,1]*sq*(1-u[:,1:])+q[tid,2]*sq*u[:,1:]; sl=lbl[src_][tid]
nrm_=fn[src_]/(np.linalg.norm(fn[src_],axis=1)[:,None]+1e-12); sn=nrm_[tid]
h=.022; lo=sp_.min(0)-5*h; dim=np.ceil((sp_.max(0)+5*h-lo)/h).astype(int)
ray=RayMeshIntersector(trimesh.Trimesh(D,T[~drop&~np.isin(BN,['misc_o','misc_p'])],process=False))
gx=np.stack(np.meshgrid(*[np.arange(n_) for n_ in dim],indexing='ij'),-1).reshape(-1,3)*h+lo; k_=np.arange(48); z_=1-2*(k_+.5)/48; r_=np.sqrt(1-z_*z_); dirs=np.c_[r_*np.cos(k_*2.399963),r_*np.sin(k_*2.399963),z_]
op=np.zeros(len(gx),np.float32)
for d_ in dirs: op+=~ray.intersects_any(gx,np.tile(d_,(len(gx),1)))
op=(op/48).reshape(dim); solid=op<.16; solid=nd.binary_closing(solid,iterations=1); l2,n2=nd.label(solid); solid=l2==(1+np.argmax(np.bincount(l2.ravel())[1:])); solid=nd.binary_fill_holes(solid)
f=nd.gaussian_filter(solid.astype(np.float32),.7); v,t,_,_=measure.marching_cubes(f,.5); v=v*h+lo
kd=cKDTree(sp_); d,i=kd.query(v); near=d<.045; v[near]=sp_[i[near]]*.85+v[near]*.15
vl=np.eye(4)[sl[i]]; vl[~near&(v[:,2]<-.1)]=[0,1,0,0]
print('skin',len(v),len(t))
t=t[:,::-1] if (np.cross(v[t[:,1]]-v[t[:,0]],v[t[:,2]]-v[t[:,0]])*(v[t].mean(1)-v.mean(0))).sum()<0 else t
capV,capT=donor.J.get('far',{}).get('body',(3170,2152))
bodyT=capT-sum(len(x[2]) for x in far_wheels()); bodyV=capV-sum(len(x[0]) for x in far_wheels())
under_=v[:,2]<-.2
ix=t.reshape(-1).astype(np.uint32); pp=v.astype(np.float32)
att=np.hstack([vl[:,:1],vl[:,2:3]]).astype(np.float32); att=np.ascontiguousarray(att)
def arches():
    # dark walls behind the wheels, so the open arches do not show through the car
    r=[]
    for n_,(cx,cy,cz,rad) in WB.items():
        o=np.sign(cx); p=np.array([[o*.64,cy-.43,-.30],[o*.64,cy+.43,-.30],[o*.64,cy+.43,.36],[o*.64,cy-.43,.36]]); t=np.array([[0,1,2],[0,2,3]]); r.append((p,np.tile([[o,0,0]],(4,1)).astype(float),t if o>0 else t[:,::-1],'gloss@b.chassis'))
    return r
def run(target,wt=.03):
    dd=np.zeros_like(ix); c=mo.simplify_with_attributes(dd,ix,pp,att,np.array([wt,wt*.6],np.float32),target_index_count=int(target*3),target_error=1.0,options=mo.SIMPLIFY_ERROR_ABSOLUTE|mo.SIMPLIFY_PRUNE); return dd[:c].reshape(-1,3).astype(int)
def colour(tt):
    q=pp[tt].astype(float); w=np.random.default_rng(1).dirichlet([1,1,1],24); pts=np.einsum('kj,njc->nkc',w,q); d,i=kd.query(pts.reshape(-1,3)); L=sl[i].reshape(len(tt),-1); L=np.where(d.reshape(L.shape)>.06,1,L)
    return np.array([np.bincount(x,minlength=4).argmax() for x in L])
bodyT-=sum(len(x[2]) for x in arches()); bodyV-=sum(len(x[0]) for x in arches()); tg_=bodyT
while True:
    tt=run(tg_); c=colour(tt); parts=[]
    for k_,name in ((0,'paint'),(1,'gloss'),(2,'red'),(3,'light')):
        m=c==k_
        if not m.any(): continue
        uu,inv=np.unique(tt[m].reshape(-1),return_inverse=True); p2,n2_,t2=crease(pp[uu].astype(float),inv.reshape(-1,3),50); parts.append((p2,n2_,t2,{'paint':'paint','gloss':'gloss','red':'gloss','light':'steel'}[name]+'@b.chassis'))
    nv=sum(len(x[0]) for x in parts); nt=sum(len(x[2]) for x in parts); print(tg_,nv,nt)
    if nv<=bodyV and nt<=bodyT: break
    tg_*=.95
save('body',parts+far_wheels()+arches())
def lamps_():
    r=[]
    m=trimesh.Trimesh(D,T[np.isin(grp,['lens_r','lamps'])&(cen[:,1]<0)&(cen[:,2]>.3)],process=False); R=RayMeshIntersector(m)     # some cars' lamps glow without a glass in front
    ve=m.vertices[np.unique(m.faces)]; z0,z1=np.percentile(ve[:,2],[8,92]); xs=np.arange(.30,.95,.01)
    hit=np.array([[len(R.intersects_location([[-x,-4.,z]],[[0,1.,0]],multiple_hits=False)[0])>0 for z in(z0,(z0+z1)/2,z1)] for x in xs]).sum(1)>1; x0,x1=xs[hit][[0,-1]]
    for sg in(-1,1):
        P_=[];ok=[]
        for x in np.linspace(x0,x1,5):
            for z in(z0,z1):
                o=np.array([[sg*x,-4.,z]]); l,ri,_=R.intersects_location(o,[[0,1.,0]],multiple_hits=False); y=l[0][1] if len(l) else np.nan; P_.append([sg*x,y-.03,z])
        P_=np.array(P_); y=P_[:,1]; bad=np.isnan(y); P_[bad,1]=np.interp(np.abs(P_[bad,0]),np.abs(P_[~bad,0]),y[~bad]) if bad.any() else 0
        tt=[]; 
        for k_ in range(4): a_=2*k_; tt+=[[a_,a_+2,a_+1],[a_+1,a_+2,a_+3]]
        tt=np.array(tt); g_=np.cross(P_[tt[:,1]]-P_[tt[:,0]],P_[tt[:,2]]-P_[tt[:,0]]); b_=g_[:,1]>0; tt[b_]=tt[b_][:,::-1]
        r.append((P_,np.tile([[0,-1.,0]],(10,1)),tt,'lens@b.taillight_%s_glass'%('l' if sg<0 else 'r')))
    return r
save('lens',lamps_())
ps=pool('glass',*donor.J.get('far',{}).get('glass',(122,63))); save('glass',[(p+n_*.022,n_,t,g_ if 'wind' in g_ else 'glass@b.chassis') for p,n_,t,g_ in ps])  # the skin is on the chassis, so are the door windows

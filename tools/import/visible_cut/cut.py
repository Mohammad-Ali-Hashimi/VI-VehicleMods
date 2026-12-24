"""Cut the source car into slot groups for one donor model (hi, mid or low): only triangles that can be seen,
simplified to one error per group so detail goes where the shape needs it. Usage: cut.py <hi|mid|low> <out dir>"""
import sys,json,donor,rims,multiprocessing
from src import *
import meshoptimizer as mo, ctypes as ct
from meshoptimizer._loader import lib as _l
_z,_u,_f=ct.c_size_t,ct.POINTER(ct.c_uint),ct.POINTER(ct.c_float)
_l.meshopt_simplify.argtypes=[_u,_u,_z,_f,_z,_z,_z,ct.c_float,ct.c_uint,_f]; _l.meshopt_simplify.restype=_z
_l.meshopt_simplifyWithAttributes.argtypes=[_u,_u,_z,_f,_z,_z,_f,_z,_f,_z,ct.POINTER(ct.c_ubyte),_z,ct.c_float,ct.c_uint,_f]; _l.meshopt_simplifyWithAttributes.restype=_z
which,out=sys.argv[1:3]; os.makedirs(out,exist_ok=True)
for f in os.listdir(out): os.remove(f'{out}/{f}')
V=dict(np.load('vis.npz')); PT=V['PT'].astype(str); BN=V['BN'].astype(str)
W=lambda k:V[k]
sh=np.array(SHD)[PR]; tx=np.array(TEXN)[PR].astype(str); prim=PR
# ---- frame
A=G.acc(g['skins'][0]['inverseBindMatrices']).reshape(-1,4,4).transpose(0,2,1); JP={nm[k]:np.linalg.inv(m)[:3,3] for k,m in zip(sk,A)}
fr=(JP['wheel_lf']+JP['wheel_rf'])/2; re_=(JP['wheel_lr']+JP['wheel_rr'])/2; S=donor.J.get('wheelbase',2.946)/(fr[1]-re_[1]); sc=(fr+re_)/2; dc=np.array([0,-.003,-.0525])
sc[0]=0 if abs(sc[0])<.02 else sc[0]; Q=lambda p:(p-sc)*S+dc
SX=np.array([donor.J.get('sx',1.),1,1]); Q0=Q; Q=lambda p:Q0(p)*SX; N=N/SX; N/=np.linalg.norm(N,axis=1)[:,None]+1e-12   # a car too wide for the donor is made narrower
D=Q(P)
# ---- cuts: a car whose bumper and wings are one sheet of paint with the body is split where cars/cuts.json lays a plane (in this frame; x counts
# from the middle), or the sheet tears along its triangles when a part comes off. The glass of a lamp is parted the same way, colour by colour
def slice_at(plane,q):
    """splits the triangles q that the plane [nx,ny,nz,d] goes through; every list with one entry a triangle follows"""
    global P,N,UV,D,T,C,AL,B,PR,PT,BN,sh,tx,prim,V
    h=np.c_[np.abs(D[:,0]),D[:,1:]]@np.array(plane[:3])-plane[3]; h[np.abs(h)<2e-4]=0; s=np.sign(h)[T]; ix=np.flatnonzero(q&(s.min(1)<0)&(s.max(1)>0))
    if not len(ix): return 0
    n0=len(P); new={}; at=[]; tri=[]; par=[]
    def mid(a,b):
        k=(min(a,b),max(a,b))
        if k not in new: new[k]=n0+len(at); w=h[k[0]]/(h[k[0]]-h[k[1]]); at.append((k[0],k[1],w))
        return new[k]
    for i in ix:
        t=list(T[i]); u=[int(np.sign(h[v])) for v in t]
        for side_ in(1,-1):
            poly=[]
            for a,b,ua,ub in zip(t,t[1:]+t[:1],u,u[1:]+u[:1]):
                if ua*side_>=0: poly.append(a)
                if ua*ub<0: poly.append(mid(a,b))
            tri+=[(poly[0],poly[j],poly[j+1]) for j in range(1,len(poly)-1)]; par+=[i]*(len(poly)-2)
    a,b,w=(np.array(x) for x in zip(*at)); w=w[:,None]; lin=lambda X:np.concatenate([X,(X[a]*(1-w)+X[b]*w).astype(X.dtype)]); P,N,UV,D=map(lin,(P,N,UV,D)); N=N/(np.linalg.norm(N,axis=1)[:,None]+1e-12)
    keep_=np.ones(len(T),bool); keep_[ix]=False; idx=np.r_[np.flatnonzero(keep_),par].astype(int); T=np.concatenate([T[keep_],np.array(tri,int)])
    n_=len(PT); V={k:v[idx] if len(v)==n_ else v for k,v in V.items()}; C,AL,B,PR,PT,BN,sh,tx,prim=(x[idx] for x in(C,AL,B,PR,PT,BN,sh,tx,prim)); return len(ix)
for c_ in json.load(open(donor.car('cuts.json'))).get(os.environ.get('CAR','m340i'),[]):
    q=np.isin(sh,['F9FB7331','E029BF8E'])|(tx=='ms_paint') if c_['of']=='paint' else np.isin(sh,['7C98D207','D963B58B'])
    lo,hi=D[T].min(1),D[T].max(1); far_=np.abs(D[T][:,:,0]).max(1); near_=np.abs(D[T][:,:,0]).min(1); lo[:,0],hi[:,0]=near_,far_
    for k,(a_,b_) in c_['where'].items(): j='xyz'.index(k); q&=(hi[:,j]>=a_)&(lo[:,j]<=b_)
    if 'sx' in c_: c_['plane'][0]*=c_['sx']/SX[0]      # numbers taken at another width
    print('cut',c_['of'],c_['plane'],slice_at(c_['plane'],q))
cen=D[T].mean(1); fn=np.cross(D[T[:,1]]-D[T[:,0]],D[T[:,2]]-D[T[:,0]]); area=np.linalg.norm(fn,axis=1)/2
# ---- what is seen
seen=W('out')>0; far=which=='low'
if not far:
    for k in ('glass','nodoor','noboot','cabin','door_dside_f','door_pside_f','door_dside_r','door_pside_r','boot'): seen=seen|(W(k)>0)
seen|=(W('glass')>0)
if not far:      # and with the bonnet open: straight and slanting looks down into the engine bay
    from trimesh.ray.ray_pyembree import RayMeshIntersector; import trimesh
    ix_=np.flatnonzero(PT!='bonnet'); rg_=np.random.default_rng(3); ray_=RayMeshIntersector(trimesh.Trimesh(D,T[ix_],process=False)); hit_=np.zeros(len(T))
    for _ in range(24):
        v_=rg_.normal(size=3)*[1,1,.6]; v_[2]=1+abs(v_[2]); v_/=np.linalg.norm(v_); o_=np.c_[rg_.uniform(-.75,.75,40000),rg_.uniform(.85,2.15,40000),np.full(40000,.45)]+v_*3; h_=ray_.intersects_first(o_,np.tile(-v_,(40000,1))); np.add.at(hit_,ix_[h_[h_>=0]],1)
    V['nobonnet']=hit_*(cen[:,1]>.8)*(cen[:,2]<.75); seen|=V['nobonnet']>1
    # and in through both windscreens: some downloads have a film, heating wires or a tint on them, behind which the cabin counted as hidden
    pane_=np.char.startswith(BN,'windscreen'); ix_=np.flatnonzero(~pane_&(sh!='7C98D207')); ray_=RayMeshIntersector(trimesh.Trimesh(D,T[ix_],process=False)); hit_[:]=0
    for w_ in('windscreen','windscreen_r'):
        q_=np.flatnonzero((BN==w_)&(sh=='7C98D207')&(area>1e-7))
        if not len(q_): continue
        out_=np.abs(fn[q_])/area[q_,None]/2*np.sign(cen[q_]-[0,cen[q_,1].mean()-(1 if w_=='windscreen' else -1),0])       # out of the car
        for _ in range(12):
            k_=rg_.choice(len(q_),40000,p=area[q_]/area[q_].sum()); b_=rg_.dirichlet((1,1,1),40000); v_=out_[k_]+.8*rg_.normal(size=(40000,3)); v_/=np.linalg.norm(v_,axis=1)[:,None]
            h_=ray_.intersects_first((D[T[q_[k_]]]*b_[:,:,None]).sum(1),-v_); np.add.at(hit_,ix_[h_[h_>=0]],1)
    seen|=hit_*(sh!='F9FB7331')>1
weld=np.unique(np.round(P,4),axis=0,return_inverse=True)[1].reshape(-1); TW=weld[T]
if not far: # one ring more, so no pinholes are left between seen triangles
    for _ in range(1):
        v=np.zeros(weld.max()+1,bool); v[TW[seen]]=1; k=v[TW].sum(1)>=2; seen|=k
strip=REV=np.zeros(len(T),bool)      # REV: the glass that gets a reversing lamp behind it
exec(open(donor.car()).read())   # keep, grp (slot group), fin (finish), bone, F-free names: what each triangle is
bone=bone.astype(str);fin=fin.astype(str);grp=grp.astype(str)
# ---- the small pane behind the divider of a rear door goes on the donor's own bone for it (a car's QUARTER: the divider's y in the donor's frame):
# the donor's crack map for the big pane ends at its divider
if 'QUARTER' in globals():
    yd=donor.J.get('scale',1)*(cen[:,1]-donor.J.get('from',[0,0,0])[1])+donor.J.get('to',[0,0,0])[1]; p_=grp=='glass'; q=p_&np.isin(bone,['window_lr','window_rr'])
    import scipy.sparse as sp, scipy.sparse.csgraph as cg; w_=np.unique(np.round(P,4),axis=0,return_inverse=True)[1].reshape(-1)[T]; c_=cg.connected_components(sp.coo_matrix((np.ones(q.sum()*2),(np.r_[w_[q,0],w_[q,1]],np.r_[w_[q,1],w_[q,2]])),shape=(w_.max()+1,)*2),False)[1][w_[:,0]]
    for k in np.unique(c_[q]):
        m=q&(c_==k)
        if yd[m].max()<QUARTER+.03: bone=bone.astype(object); bone[m]=['window_quarter_'+str(b)[-2:] for b in bone[m]]; bone=bone.astype(str); print('quarter pane',int(m.sum()))
# ---- the cabin's materials: one dark plastic over everything looked like clay beside a stock car's. A car's CABIN names the textures that are
# seats, carpet, headlining ..., and transplant_donor.py gives each the donor's own material for that
if not far:
    q=(grp=='int')&(fin=='int'); fin=fin.astype(object); fin[q]='idash'
    for f_,w_ in globals().get('CABIN',{}).items(): fin[q&(w_ if isinstance(w_,np.ndarray) else np.isin(tx,w_))]=f_
    q&=(bone=='steeringwheel')&np.isin(fin,['idash','ilow','iroof','iseat','iseatb']); fin[q]='iwheel'; fin=fin.astype(str); print('cabin',{str(k):round(float(area[(fin==k)&keep].sum()),2) for k in np.unique(fin) if k[0]=='i'})
# ---- the panels that dent and come off by themselves: bonnet, bumpers, wings. On the body's bone they followed the body's damage
# cells, which hardly move at the back, and never fell off (m340i_intruder)
PANELS=globals().get('PANELS')
if PANELS and not far:
    own=(bone=='bodyshell')&np.isin(grp,['paint','trim'])&(PT!='boot'); ax_=np.abs(cen[:,0]); bone=bone.astype(object)
    for name,q in PANELS(ax_,cen[:,1],cen[:,2]).items():
        q=q&own
        if name=='wing':
            for sd,sg in(('l',-1),('r',1)): bone[q&(cen[:,0]*sg>0)]='wing_'+sd+'f'
        else: bone[q]=name
        own&=~q
    bone=bone.astype(str); print('panels',{str(k):int((bone==k).sum()) for k in np.unique(bone) if k.startswith(('bumper','wing','bonnet'))})
grp[~keep]=''
# ---- the wipers: long thin pieces that lie on the foot of the windscreen. They go on the donor's wiper bones, and donor_places.py takes those to
# the near end of each arm, which both turn about (the driver's blade reaches past the middle, so the two arms sweep the same way)
WIPERS={}
if not far:
    import scipy.sparse as sp, scipy.sparse.csgraph as cg; from scipy.spatial import cKDTree
    gl_=D[T[(grp=='glass')&(bone=='windscreen')]]; q=keep&(grp=='trim')&(cen[:,1]>.6)&(cen[:,1]<1.3)&(cen[:,2]>.25)&(bone=='bodyshell'); tk=TW[q]; c_=cg.connected_components(sp.coo_matrix((np.ones(len(tk)*2),(np.r_[tk[:,0],tk[:,1]],np.r_[tk[:,1],tk[:,2]])),shape=(weld.max()+1,)*2),False)[1][TW[:,0]]
    kd_=cKDTree(np.einsum('kj,njc->nkc',np.random.default_rng(0).dirichlet([1,1,1],60),gl_).reshape(-1,3)); arms={'l':[],'r':[]}; caps=[]; small=[]
    for k in np.unique(c_[q]):
        p=D[np.unique(T[q&(c_==k)])]; o=np.ptp(p,0); m=p.mean(0)
        if len(p)<12 or o[2]>.14 or o[0]<.1 or abs(m[0])>.6: continue
        _,_,ax_=np.linalg.svd(p-m,full_matrices=False); L_,w_=np.ptp((p-m)@ax_[0]),np.ptp((p-m)@ax_[1]); d_=kd_.query(p[::max(1,len(p)//60)])[0].min()
        if .1<L_<.26 and w_<.06 and d_<.16: caps.append((k,p))
        elif len(p)<30: small.append((k,p))
        elif .26<L_<.75 and w_<.066 and d_<globals().get('WIPER_NEAR',.016): arms['l' if m[0]<0 else 'r'].append((k,p))
    for s_,l_ in arms.items():
        if len(l_)!=2: continue
        l_.sort(key=lambda x:x[1][:,0].min()); arm=l_[0][1]; end=arm[arm[:,0].argmin()]; ks=[x[0] for x in l_]; ends=[p[p[:,0].argmin()] for _,p in l_]
        near_=[(np.linalg.norm(p-e_,axis=1).min(),k,p) for k,p in caps for e_ in ends if p[:,0].min()<e_[0]-.05]
        if near_ and (g_:=min(near_,key=lambda x:x[0]))[0]<.12: ks.append(g_[1]); end=g_[2][g_[2][:,0].argmin()]
        ks+=[k for k,p in small if any((p.min(0)>o.min(0)-.03).all() and (p.max(0)<o.max(0)+.03).all() for _,o in l_)]
        bone=bone.astype(object); bone[q&np.isin(c_,ks)]=f'wiper_arm_{s_}f'; bone=bone.astype(str); WIPERS[f'wiper_arm_{s_}f_parent']=(end+[.015,0,0]).tolist()
    print('wipers',{k:np.round(v,3).tolist() for k,v in WIPERS.items()})
# importance: whole connected pieces hardly seen from outside get a coarser error
import scipy.sparse as sp, scipy.sparse.csgraph as cg
tk=TW[keep]; gk=sp.coo_matrix((np.ones(len(tk)*2),(np.r_[tk[:,0],tk[:,1]],np.r_[tk[:,1],tk[:,2]])),shape=(weld.max()+1,)*2); lab=cg.connected_components(gk,False)[1][TW[:,0]]
wo=np.bincount(lab,W('out')*keep,lab.max()+1); wa=np.bincount(lab,area*keep,lab.max()+1); dens=wo/np.maximum(wa,1e-9)
rate=np.median((W('out')[paint&out_]/area[paint&out_])); lowimp=(dens<.03*rate)[lab]
under=cen[:,2]<-.34
allv=sum(W(k) for k in V if k not in('PT','BN','glass','out'))*.5+W('out'); cv=np.bincount(lab,allv*keep,lab.max()+1)[lab]; ca=wa[lab]
if far:
    # big outer pieces only; the glass a second time in black in place of the cabin
    keep&=glass|(ca>np.where(grp=='paint',.035,.02))&(dens[lab]>.12*rate)&np.isin(grp,['paint','trim'])&np.isin(fin,['paint','gloss'])
last=np.isin(bone.astype(str),list(set(bone[keep&(grp=='lamps')].astype(str))-set(bone[keep&(grp=='lamps')&(cv>=250)].astype(str))))&(grp=='lamps')     # all that a lamp has: the M5's third brake lamp, small and behind the rear window
keep&=glass|last|(cv>=np.where((grp=='paint'),40,250))&~((grp=='int')&(ca<.0006)); grp[~keep]=''
if not far:
    q=keep&(V['nobonnet']>1)&(W('out')==0)&(grp=='trim')&(bone=='bodyshell')&(cen[:,1]>.8)
    if 'BAY' in globals():        # a bay with one light texture on everything came out as a mirror (the M4): big pieces dull, pieces under BAY m2 glossy
        fin[q]=np.where(np.bincount(lab,area*q,lab.max()+1)[lab[q]]<BAY,'gloss','black')
    else: q&=(fin=='black'); fin[q&(lum>.30)]='steel'
    print('engine bay',int((keep&(V['nobonnet']>1)&(W('out')==0)).sum()))
soft=(which=='low')|(grp=='int')|((grp=='trim')&lowimp)
# parts so finely modelled that their hard edges alone fill a slot (a car's `SOFT`): welded first, edges found again after
soft|=np.isin(grp,['trim','lamps'])&globals().get('SOFT',np.zeros(len(T),bool))
# gloss outside and black behind it, but one finish for a small piece: every change of finish is a seam simplifying can't cross
if globals().get('ONE_FINISH'):
    q=(grp=='trim')&np.isin(fin,['gloss','black']); g_=np.bincount(lab,area*(q&(fin=='gloss')),lab.max()+1)[lab]; b_=np.bincount(lab,area*(q&(fin=='black')),lab.max()+1)[lab]
    q&=(g_+b_<.35); fin[q]=np.where(g_[q]>=b_[q]*.6,'gloss','black')
F=np.where(lowimp|under,3.0,1.0); F[(grp=='paint')&(F>1)]=5.0; F[grp=='int']=1.3; F[(grp=='int')&(bone=='steeringwheel')]=.45; F[(grp=='int')&(bone=='Interior')&(cen[:,1]>.25)&(cen[:,2]>.15)&(~lowimp)]=.8
F=F*globals().get('ROUGH',1.)     # a car's own list of parts that may be coarser
if donor.J.get('paint_share') and which!='low':      # the donor's slots for paint are too small: painted lids and doors share the trim's, as some of its own paint does
    q=(grp=='paint')&(np.char.startswith(bone.astype(str),'door_')|np.isin(bone.astype(str),['bonnet','boot'])); grp[q]='trim'; F[q]*=donor.J['paint_share']
FACT={}      # finer or coarser than the rest of its group: parts on a bone that only some slots can hold (fill)
groups={k:[] for k in ('paint','trim','int','glass','lamps','lens_f','lens_r')}
print({k:int((grp==k).sum()) for k in groups},'of',n)
# ---- wheels: the car's own, on the wheel bones
WB=donor.J.get('wheels') or json.load(open(donor.path('wheels.json')))
# where to put them: the game turns the right ones about their bone, so there they sit as the left ones do
WAT={'lf':(-.831934,1.470317),'rf':(.831934,1.470317),'lr':(-.811957,-1.476118),'rr':(.811957,-1.476118)}
WAT=donor.pairs(donor.J.get('wheel_bones',WAT))
for k_,d_ in donor.J.get('track',{}).items(): WAT[k_[-2:]]=(WAT[k_[-2:]][0]+d_,WAT[k_[-2:]][1])      # build_cars.py takes the bones out by this much
WF=dict(WB)
for e_ in 'fr':
    l,r_=WB['wheel_l'+e_],WB['wheel_r'+e_]; WF['wheel_r'+e_]=[WAT['r'+e_][0]+l[0]-WAT['l'+e_][0],WAT['r'+e_][1]-(l[1]-WAT['l'+e_][1]),*r_[2:]]
print('wheels',WF)
WG=Glb('wheel.glb'); wh=[]
for i,p in enumerate(WG.g['meshes'][1]['primitives']):
    a=p['attributes']; wh.append((WG.acc(a['POSITION']).astype(float),WG.acc(a['NORMAL']).astype(float),WG.acc(p['indices']).reshape(-1,3).astype(int)))
def crease(p,t,ang=62 if which=='low' else 40):
    """corner normals with hard edges kept where faces turn by more than ang degrees"""
    fn=np.cross(p[t[:,1]]-p[t[:,0]],p[t[:,2]]-p[t[:,0]]); a=np.linalg.norm(fn,axis=1); u=fn/(a[:,None]+1e-15); c0=np.cos(np.radians(ang))
    of=[[] for _ in range(len(p))]
    for f,tr in enumerate(t):
        for v in tr: of[v].append(f)
    P2=[];N2=[];key={};T2=np.empty_like(t)
    for f,tr in enumerate(t):
        for c,v in enumerate(tr):
            fs=np.array(of[v]); g_=fs[(u[fs]@u[f])>c0]; m=fn[g_].sum(0); m=m/(np.linalg.norm(m)+1e-15); k=(v,*np.round(m,2))
            if k not in key: key[k]=len(P2); P2.append(p[v]); N2.append(m)
            T2[f,c]=key[k]
    return np.array(P2),np.array(N2),T2
def shade(p,n,t,src=[]):
    """The original car's own normals back on corners that are still its vertices: crease() sees one part at a time, so
    reflections broke up along the panel edges (v8). Corners that then agree become one."""
    from scipy.spatial import cKDTree
    if not src:
        ok=np.unique(T); src.append((cKDTree(D[ok]),N[ok]/(np.linalg.norm(N[ok],axis=1)[:,None]+1e-12)))
    tr,sn=src[0]; d,i=tr.query(p,k=24,distance_upper_bound=2e-4); hit=np.isfinite(d); i=np.where(hit,i,0); g=np.where(hit,(sn[i]*n[:,None]).sum(2),-2); b=g.argmax(1); r=np.arange(len(p)); q=g[r,b]>.7
    n=n.copy(); n[q]=sn[i[r,b]][q]
    _,f,inv=np.unique(np.hstack([np.round(p,5),np.round(n,2)]),axis=0,return_index=True,return_inverse=True); return p[f],n[f],inv.reshape(-1)[t]
def simp(p,nr,t,e,nw=.004,weld=False,ang=62 if which=='low' else 40):
    if not len(t): return p[:0],nr[:0],t
    if weld:
        _,f,inv=np.unique(np.round(p[t.reshape(-1)],4),axis=0,return_index=True,return_inverse=True); pp=p[t.reshape(-1)[f]].astype(np.float32); ix=inv.reshape(-1,3); ix=ix[(ix[:,0]!=ix[:,1])&(ix[:,1]!=ix[:,2])&(ix[:,0]!=ix[:,2])]
        if not len(ix): return p[:0],nr[:0],t[:0]
        ix=ix.reshape(-1).astype(np.uint32); d=np.zeros_like(ix)
        c=mo.simplify(d,ix,pp,target_index_count=0,target_error=float(e),options=mo.SIMPLIFY_ERROR_ABSOLUTE|mo.SIMPLIFY_PRUNE); ix=d[:c].reshape(-1,3).astype(int)
        q=pp[ix]; ix=ix[np.linalg.norm(np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0]),axis=1)>1e-8]
        if not len(ix): return p[:0],nr[:0],ix
        u,inv=np.unique(ix.reshape(-1),return_inverse=True); r=crease(pp[u].astype(float),inv.reshape(-1,3),ang); return shade(*r) if which!='low' else r
    k=np.hstack([np.round(p,5),np.round(nr,2)]); _,f,inv=np.unique(k[t.reshape(-1)],axis=0,return_index=True,return_inverse=True)
    ids=t.reshape(-1)[f]; pp=p[ids].astype(np.float32); nn=nr[ids].astype(np.float32); ix=inv.reshape(-1).astype(np.uint32)
    d=np.zeros_like(ix); c=mo.simplify_with_attributes(d,ix,pp,nn,np.array([nw]*3,np.float32),target_index_count=0,target_error=float(e),options=mo.SIMPLIFY_ERROR_ABSOLUTE|mo.SIMPLIFY_PRUNE)
    ix=d[:c].reshape(-1,3).astype(int); q=pp[ix]; ok=np.linalg.norm(np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0]),axis=1)>1e-9; ix=ix[ok]
    u,inv=np.unique(ix.reshape(-1),return_inverse=True); return pp[u],nn[u],inv.reshape(-1,3)
def far_wheels():
    """plain wheels for the far model: tread, sidewall, dark face, ten spokes"""
    r=[]; k=16; a=np.arange(k)*2*np.pi/k
    for name,(cx,cy,cz,rad) in WF.items():
        o=-1; hw=.177*S*WX; c=np.cos(a);s_=np.sin(a); i=np.arange(k); j=(i+1)%k
        ring=lambda x,q:np.c_[np.full(k,x*o),c*q,s_*q]
        def add(p,n_,t,f):
            p=np.asarray(p,float);n_=np.asarray(n_,float);t=np.array(t,int); q=p[t]; g_=np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0]); bad=(g_*n_[t[:,0]]).sum(1)<0; t[bad]=t[bad][:,::-1]
            r.append((p+[cx,cy,cz],n_,t,f+'@b.'+name))
        rd=np.c_[np.zeros(k),c,s_]; ax=np.tile([[o,0,0]],(k,1)); quad=np.r_[np.c_[i,j,i+k],np.c_[j,j+k,i+k]]
        add(np.r_[ring(hw*.94,rad),ring(-hw,rad)],np.r_[rd,rd],quad,'tyre')
        add(np.r_[ring(hw*.94,rad),ring(hw,rad*.80)],np.r_[ax,ax],quad,'tyre')
        add(np.r_[[[hw*.8*o,0,0]],ring(hw*.8,rad*.80)],np.r_[ax,ax[:1]],np.c_[np.zeros(k,int),1+i,1+j],'black')
        add(np.r_[ring(hw,rad*.80),ring(hw*.97,rad*.73)],np.r_[ax,ax],quad,'steel')
        for b in np.arange(10)*np.pi/5:
            d=np.array([0,np.cos(b),np.sin(b)]);w=np.array([0,-np.sin(b),np.cos(b)]); add([d*0-w*.03+[hw*.92*o,0,0],d*0+w*.03+[hw*.92*o,0,0],d*rad*.76+[hw*.97*o,0,0]],ax[:3],[[0,1,2]],'steel')
    return r
# The game draws the donor's own wheels at these bones too: rims.py puts whole wheels of the car's over them.
def wheels(et,er):
    # all four face left (-x): the game turns the ones on the right half way round, as the Tulip's far model shows
    if far: return far_wheels()
    if donor.J.get('stock_wheels'): return []      # the game draws the donor's own wheels, which a mod shop can change
    unit=donor.J.get('scale',1); shape={**({} if donor.DIR else rims.CLASSIC),**donor.J.get('rims',{})}; r=[]; R0=globals().get('WHEEL_R',.334)
    cat=lambda ids:(np.concatenate([wh[i][0] for i in ids]),np.concatenate([wh[i][1] for i in ids]),np.concatenate([wh[i][2]+o for i,o in zip(ids,np.cumsum([0]+[len(wh[j][0]) for j in ids]))]))
    mesh=[(*cat(ids),f) for ids,f in globals().get('WHEEL',[([1],'steel')])]
    for name,(_,cy,cz,rad) in WF.items():
        c=name[-2:]; bx=WAT[c][0]; k=rad/R0; u_,iv=np.unique(T[BN=='hub_'+c].reshape(-1),return_inverse=True)
        cal=simp((D[u_]-Q(JP[name]))*[1,k,k],N[u_],iv.reshape(-1,3),er*1.5,weld=True) if len(u_) else None
        for p,m,t,f in rims.build(mesh,(S,k),lambda p,n,t:simp(p,n,t,er,nw=.03,weld=which=='mid' and len(t)>9000),c[1],shape,unit,cal,c[0],rad,which=='hi'):
            f,_,at=f.partition('@'); r.append((p+[bx,cy,cz],m,t,f+'@b.'+(at+'_'+c if at else name)))
            print(name,f,len(p),len(t),'x from the bone %.3f to %.3f'%(p[:,0].min()*unit,p[:,0].max()*unit))
    return r
WX=.80
# ---- parts that keep a texture, each on a slot of its own, named in the budget file with its room. PLAIN=1 leaves out those that need
# the changed texture pack (texture_pack.py), for a build that does without it. A part: (positions, normals, triangles, tag, UVs, v down)
B_=json.load(open(donor.path(f'budget_{which}.json'))); PICTURE={}; plain=bool(os.environ.get('PLAIN'))
def part(q,tag,uv_of,back=0.):
    u_,iv=np.unique(T[q].reshape(-1),return_inverse=True); return D[u_]-N[u_]*back,N[u_],iv.reshape(-1,3),tag,uv_of(u_)
# the pictures donor.json lists: emblems with their own triangles, flat screens as one rectangle 3 mm in front of the glass, each on its place in
# the textures ../atlas.py draws for the donor's slots. Such a slot's bone numbers are bytes: too small for the wheels' on every donor so far
def pieces(p):
    """the triangles whose middle lies in the box 'on' (or 'from') of a picture's texture, and which repeat of the texture they are on.
    Decals are never counted as seen and may lie there twice, so 'decal' takes them all, once each"""
    b=p.get('on',p['from']); c=UV[T].mean(1); o=np.floor(c); c=c-o; q=np.flatnonzero((np.char.lower(tx)==p['texture'].lower())&(c[:,0]>=b[0])&(c[:,0]<=b[2])&(c[:,1]>=b[1])&(c[:,1]<=b[3])&(area>1e-9))
    if p.get('decal'): q=q[np.sort(np.unique(np.round(np.c_[cen[q],fn[q]/area[q][:,None]],3),axis=0,return_index=True)[1])]
    else: q=q[keep[q]&np.isin(grp[q],['trim','int'])]
    if not len(q): print('no part shows',p['texture'],b)
    return q,o
def outlines(p):
    """lettering cut along the edge of the picture's alpha (or of the bright parts of the channel in 'by', on top of that), for donors
    without a slot for the picture: flat parts in a finish, 1.5 mm out"""
    from skimage.measure import find_contours, approximate_polygon; from shapely.geometry import Polygon; from shapely.ops import triangulate, unary_union; import mapbox_earcut
    q,o=pieces(p); out=[]
    f=next(f for f in os.listdir('tex') if f.lower()==p['texture'].lower()+'.png'); ch,over=p.get('by',['A',.5]); a=np.asarray(Image.open('tex/'+f).convert('RGBA').getchannel(ch))/255.; h,w=a.shape; shape=Polygon(); lift=.0015 if ch=='A' else .0022
    for c in sorted((approximate_polygon(c,p.get('fine',1.)) for c in find_contours(np.pad(a,1),over)),key=lambda c:-abs(Polygon(c).area) if len(c)>3 else 0):
        if len(c)>3: shape=shape.symmetric_difference(Polygon((c[:,::-1]-.5)/[w,h]).buffer(0))      # holes lie inside what they are cut from
    r={}
    for k in q:
        uv=UV[T[k]]-o[k]
        if abs(np.linalg.det(np.c_[uv,np.ones(3)]))<1e-4: continue     # one spot of the picture: a plain color
        s=shape.intersection(Polygon(uv)); L=np.linalg.inv(np.c_[uv,np.ones(3)])
        for g_ in getattr(s,'geoms',[s]):
            if g_.geom_type!='Polygon' or g_.area*w*h<4: continue
            rings=[np.array(x.coords)[:-1] for x in(g_.exterior,*g_.interiors)]; v=np.concatenate(rings); t=mapbox_earcut.triangulate_float64(v,np.cumsum([len(x) for x in rings]).astype(np.uint32)).reshape(-1,3).astype(int)
            z=np.c_[v,np.ones(len(v))]@L; m=fn[k]/np.linalg.norm(fn[k]); pos=z@D[T[k]]+m*lift; g3=np.cross(pos[t[:,1]]-pos[t[:,0]],pos[t[:,2]]-pos[t[:,0]])@m; t[g3<0]=t[g3<0][:,::-1]
            r.setdefault(bone[k],[]).append((pos,np.tile(m,(len(v),1)),t))
    for b_,l in r.items():
        n_=np.cumsum([0]+[len(x[0]) for x in l]); out.append((np.concatenate([x[0] for x in l]),np.concatenate([x[1] for x in l]),np.concatenate([x[2]+k for x,k in zip(l,n_)]),f"{p['finish']}@b.{p.get('bone',b_)}"))
        print('lettering',p['texture'],b_,len(out[-1][2]),'triangles')
    return out
def placed(p):
    """a flat picture where donor.json says: 'at' (middle), 'face' (which way) and 'size' (wide, high) in the source car's own frame; 'round': a disc
    of so many corners. What was there of the textures 'over' goes"""
    m=np.array(p['face'],float)/SX; m/=np.linalg.norm(m); up=np.array([0,0,1.])-m[2]*m; up/=np.linalg.norm(up); rt=np.cross(up,m); s=np.array(p['size'])*S/2; c=Q(np.array([p['at']],float))[0]
    a=np.arange(p['round'])*2*np.pi/p['round'] if 'round' in p else None; e=np.c_[np.cos(a),np.sin(a)] if a is not None else np.array([[-1,1],[1,1],[1,-1],[-1,-1.]])
    if 'over' in p: q=np.isin(tx,p['over'])&(np.linalg.norm(cen-c,axis=1)<s.max()*1.1); print('replaced by a picture',int((q&keep).sum()),'triangles'); keep[q]=False; grp[q]=''
    n_=len(e); t=np.c_[np.zeros(n_-2,int),np.arange(1,n_-1),np.arange(2,n_)]; v=c+e[:,:1]*s[0]*rt+e[:,1:]*s[1]*up; t=t if np.cross(v[t[0,1]]-v[t[0,0]],v[t[0,2]]-v[t[0,0]])@m>0 else t[:,::-1]
    x0,y0,x1,y1=p['to']; return [(v,np.tile(m,(n_,1)),t,f"{p['finish']}@b.{p['bone']}",np.c_[x0+(e[:,0]+1)/2*(x1-x0),y0+(1-e[:,1])/2*(y1-y0)])]
def picture(p):
    if p['as']=='placed': return placed(p)
    q,o=pieces(p); r=[]
    if not len(q): return r
    l_,t0,r_,b0=p['from']; x0,y0,x1,y1=p['to']; at=lambda uv:np.c_[x0+(uv[:,0]-l_)/(r_-l_)*(x1-x0),y0+(uv[:,1]-t0)/(b0-t0)*(y1-y0)]
    if p['as']=='flat':
        m=fn[q].sum(0); m/=np.linalg.norm(m); q=q[fn[q]@m>.95*2*area[q]]; k_=T[q].reshape(-1); A_=np.c_[UV[k_]-np.repeat(o[q],3,0),np.ones(len(k_))]
        fit=np.linalg.lstsq(A_,D[k_],rcond=None)[0]; e=np.array([[l_,t0],[r_,t0],[r_,b0],[l_,b0]]); v=np.c_[e,np.ones(4)]@fit
        if 'on' in p:          # the whole part shows the picture upright, whatever it had on it
            up=np.array([0,0,1.])-m[2]*m; up/=np.linalg.norm(up); w_=D[k_]@np.c_[np.cross(up,m),up,m]; (a_,b_,z_),(c_,d_,_)=w_.min(0),w_.max(0); v=np.array([[a_,d_,z_],[c_,d_,z_],[c_,b_,z_],[a_,b_,z_]])@np.c_[np.cross(up,m),up,m].T
        t=np.array([[0,1,2],[0,2,3]]); t=t if np.cross(v[1]-v[0],v[2]-v[0])@m>0 else t[:,::-1]
        print(p['texture'],'%.0f x %.0f cm, off its plane by %.1f mm'%(100*np.linalg.norm(v[1]-v[0]),100*np.linalg.norm(v[2]-v[1]),1000*np.abs((A_@fit-D[k_])@m).max()))
        return [(v+m*.003,np.tile(m,(4,1)),t,f"{p.get('finish','screen')}@b.{Counter(bone[q].tolist()).most_common(1)[0][0]}",at(e))]
    f_=np.where(grp[q]=='int',np.where(lum[q]>.35,'chrome','gloss'),fin[q]) if 'finish' not in p else np.full(len(q),p['finish'])
    for w_ in sorted(set(zip(bone[q],f_,o[q,0],o[q,1]))):
        k=q[(bone[q]==w_[0])&(f_==w_[1])&(o[q]==w_[2:]).all(1)]; u_,iv=np.unique(T[k].reshape(-1),return_inverse=True)
        if 'thin' in p:        # fewer corners on what is round, that many metres off at most
            pf=D[u_].astype(np.float32).copy(); ii=iv.astype(np.uint32); dst=np.zeros_like(ii); e_=ct.c_float(0)
            c_=_l.meshopt_simplify(dst.ctypes.data_as(_u),ii.ctypes.data_as(_u),len(ii),pf.ctypes.data_as(_f),len(pf),12,3,p['thin'],4,ct.byref(e_)); w2,iv=np.unique(dst[:c_].astype(int),return_inverse=True); u_=u_[w2]
        r.append((D[u_]+N[u_]*(.0015 if p.get('decal') else 0),N[u_],iv.reshape(-1,3),f'{w_[1]}@b.{w_[0]}',np.clip(at(UV[u_]-w_[2:]),[x0,y0],[x1,y1])))
    grp[q]=''; return r
LETTERS=[x for p in donor.J.get('pictures',[]) if p['as']=='outline' and not far for x in outlines(p)]
if not plain:
    keep&=~np.isin(tx,donor.J.get('picture_covers',[])); grp[~keep]=''     # what the game drew needles on lies in front of the dials
    for p in donor.J.get('pictures',[]):
        if p.get('group') in B_: PICTURE.setdefault(p['group'],[]).extend(picture(p))
# the front grilles' mesh, on the donor's cut-out grille material, whose texture is a honeycomb that repeats: MESH times a metre. What was a
# flat panel stays 12 mm behind it, so nobody looks through the car
MESH=18
def whole(w): return w-np.round((w.min(0)+w.max(0))/2)     # near 0, where the stored numbers are finest
if 'mesh' in B_:
    r=[]
    for t_ in B_['mesh'].get('textures',['grille7a_gloss','bmw_m4coupe_2021_grille1a_diffuseaoso','grill1']):
        t_=np.char.lower(tx)==t_.lower(); w_=t_&(grp=='trim')&np.char.startswith(bone.astype(str),'wing_'); bone[w_]='bumper_f'      # the slot's bone numbers are bytes, a wing's can be past 255
        for b_ in np.unique(bone[t_&(grp=='trim')]):
            q=t_&(grp=='trim')&(bone==b_); m=fn[q].sum(0); up=np.array([0,-m[2],m[1]])/np.hypot(m[1],m[2])*np.sign(m[1])
            r.append(part(q,f'mesh@b.{b_}',lambda u:whole(np.c_[-np.sign(m[1])*D[u,0],-D[u]@up]*MESH))); v_=np.unique(T[q]); D=np.array(D); D[v_]-=N[v_]*.012
    PICTURE['mesh']=r
# ---- simplify a group to its caps
tags=np.char.add(np.char.add(fin,'@b.'),bone)
def chunks(gname):
    r=[]
    for tg in np.unique(tags[np.isin(grp,gname.split('+'))]):
        for w_ in (False,True):
            q=(np.isin(grp,gname.split('+')))&(tags==tg)&(soft==w_)
            for f in np.unique(F[q]): r.append((tg,f,T[q&(F==f)],w_))
    return r
def thinned(a):
    gname,e,(tg,f,t,w_)=a
    # a paint normal off by 0.1 counts as 1.5 cm: reflections show it long before the shape does
    r=simp(D,N,t,e*f*FACT.get(tg.partition('@b.')[2],1.),nw=.15 if tg.startswith('paint@') else {'trim':.03}.get(gname,.004),weld=w_,ang=(50 if which=='hi' else 85) if gname=='int' else 40)
    return (grain(*r) if gname=='int' and which=='hi' and len(r[2]) else r)+(tg,)
def grain(p,m,t):
    """Corners parted where the faces they join lie nearest different axes: transplant_groups.py lays the leather's grain along those"""
    k=np.repeat(np.abs(np.cross(p[t[:,1]]-p[t[:,0]],p[t[:,2]]-p[t[:,0]])).argmax(1),3); u,inv=np.unique(np.c_[t.reshape(-1),k],axis=0,return_inverse=True)
    return p[u[:,0]],m[u[:,0]],inv.reshape(-1,3)
LAST={}      # a group that is cut again for a little less room starts from the error it had
def pool(gname,vcap,tcap,extra=None,emin=.0002,emax=.4):
    ch=sorted(chunks(gname),key=lambda c:-len(c[2])); lo=LAST.get(gname,emin); hi=min(emax,lo*1.15) if gname in LAST else emax; best=None; again=gname in LAST
    for it in range(24):
        e=(hi if again else emin) if it==0 or (again and best is None) else np.sqrt(lo*hi)
        with multiprocessing.get_context('fork').Pool(min(4,os.cpu_count() or 1)) as work: r=[x for x in work.map(thinned,[(gname,e,c) for c in ch],1) if len(x[2])]
        if extra: r+=extra
        if far and 'trim' in gname:
            for b_ in np.unique(bone[grp=='glass']):
                p,nr,tt=simp(D,N,T[(grp=='glass')&(bone==b_)],max(e*.3,.01),weld=True)
                if len(tt): r.append((p-nr*.012,nr,tt,'black@b.'+('chassis' if 'wind' in b_ else b_)))
            fl=np.array([[-.86,1.1,-.25],[.86,1.1,-.25],[.86,-1.1,-.25],[-.86,-1.1,-.25],[-.55,2.2,-.2],[.55,2.2,-.2],[-.55,-2.3,-.2],[.55,-2.3,-.2]]) # a plain floor
            r.append((fl,np.tile([[0,0,-1.]],(8,1)),np.array([[0,1,2],[0,2,3],[4,5,1],[4,1,0],[3,2,7],[3,7,6]]),'black@b.chassis'))
        nv=sum(len(x[0]) for x in r); nt=sum(len(x[2]) for x in r)
        ok=nv<=vcap and nt<=tcap
        if ok: best=(e,nv,nt,r); hi=e
        else: lo=e; hi=min(emax,e*1.3) if best is None and again else hi
        if (ok and it==0 and not again) or hi<lo*1.01 or (best is None and e>=emax): break
    if best is None: raise SystemExit(sorted([(len(x[2]),len(x[0]),x[3]) for x in r])[-12:])
    LAST[gname]=best[0]
    print(f'{gname}: error {best[0]*1000:.2f} mm, {best[1]}/{vcap} v {best[2]}/{tcap} t'); return best[3]
def strip_lens():
    """red glass just behind the third brake lamp in the diffuser"""
    t=T[strip&keep]
    if not len(t): return []
    u,inv=np.unique(t.reshape(-1),return_inverse=True); p=D[u].copy(); c=p.mean(0); p=c+(p-c)*[1.3,1,1.03]+[0,-.004,0]
    return [(p,np.tile([[0,-1.,0]],(len(p),1)),inv.reshape(-1,3),'lens@b.brakelight_l_glass')]
def reversing():
    """a lamp 6 mm behind the glass a car sets apart for it (REV), a little smaller, so none of it shows past the edge"""
    if not REV.any(): return []
    r=[]
    for sd,sg in(('l',-1),('r',1)):
        t=T[REV&keep&(np.sign(cen[:,0])==sg)&(fn[:,1]<0)]; u,inv=np.unique(np.round(D[t.reshape(-1)],5),axis=0,return_inverse=True); t=inv.reshape(-1,3); t=t[(t[:,0]!=t[:,1])&(t[:,1]!=t[:,2])&(t[:,0]!=t[:,2])]
        p,nr,t=simp(u,np.zeros_like(u),t,.0008,weld=True); c=p.mean(0); q=c+(p-c)*[.94,1,.80]; b=nr.mean(0); b/=np.linalg.norm(b)
        r.append((q-b*.006,np.tile(b,(len(p),1)),t,'lamprev@b.reversinglight_'+sd)); print('reversing',sd,len(t),q.min(0).round(3),q.max(0).round(3))
    return r
def backing():
    """What a car shows once a bumper has come off: a dark wall that follows the bumper a hand's width inside it, a steel beam across it and,
    in front, a radiator; flat sheets there were black squares standing in the air (sedan_bmws). And a sheet under the bonnet."""
    if not PANELS or far: return []
    from trimesh.ray.ray_pyembree import RayMeshIntersector; import trimesh
    y1=float(D[T[keep]][:,:,1].max()); q=np.array([[-.6,.98,.22],[.6,.98,.22],[.6,y1-.34,.22],[-.6,y1-.34,.22]]); r=[(q,np.tile([[0,0,1.]],(4,1)),np.array([[0,1,2],[0,2,3]]),'black@b.chassis')]
    for name,sg,axle,inside in(('bumper_r',-1,re_,.055),('bumper_f',1,fr,.10)):
        t=T[keep&(bone==name)&np.isin(grp,['paint','trim'])]
        if not len(t): continue
        ray=RayMeshIntersector(trimesh.Trimesh(D,t,process=False)); wy=Q(axle)[1]; o=np.array([0,wy+sg*.10,0]); arch=wy+sg*.40      # the wall ends where the wheel's arch begins
        zs=D[t][:,:,2]; z=np.linspace(max(np.percentile(zs,3)+.05,-.27),np.percentile(zs,99.5)+.01,7); an=np.radians(np.linspace(-84,84,25)); n_,m_=len(z),len(an); dr=np.c_[np.sin(an),sg*np.cos(an),0*an]
        O=np.repeat(o+np.c_[0*z,0*z,z],m_,0); V_=np.tile(dr,(n_,1)); l,i,_=ray.intersects_location(O,V_,multiple_hits=True); far_=np.full(n_*m_,np.nan); d_=np.linalg.norm(l-O[i],axis=1)
        for k in np.unique(i): far_[k]=d_[i==k].max()
        far_=far_.reshape(n_,m_)
        lid_=T[keep&(bone=='boot')&np.isin(grp,['paint','trim'])]      # and behind the lid, where that reaches down inside the bumper
        if sg<0 and len(lid_):
            l,i,_=RayMeshIntersector(trimesh.Trimesh(D,lid_,process=False)).intersects_location(O,V_,multiple_hits=True); near2=np.full(n_*m_,np.inf); np.minimum.at(near2,i,np.linalg.norm(l-O[i],axis=1)); far_=np.fmin(far_,near2.reshape(n_,m_)+.3*inside-.015); far_[np.isinf(far_)]=np.nan
        for row in far_:      # openings: from the skin on both sides of them
            ok=np.isfinite(row)
            if ok.any(): row[~ok]=np.interp(np.flatnonzero(~ok),np.flatnonzero(ok),row[ok])
        far_=far_[np.isfinite(far_).all(1)]; z=z[-len(far_):] if len(far_)<n_ else z; n_=len(z)
        f=np.pad(far_,1,mode='edge'); f=np.min([f[a:a+n_,b:b+m_] for a in range(3) for b in range(3)],0); f=np.pad(f,1,mode='edge'); f=np.mean([f[a:a+n_,b:b+m_] for a in range(3) for b in range(3)],0)-inside
        w=o+dr[None]*f[:,:,None]; w[:,:,2]=z[:,None]; w[:,:,1]=np.where(w[:,:,1]*sg<arch*sg,arch,w[:,:,1])
        foot=w[0]*[.82,1,1]; foot[:,1]-=sg*.12; head=w[-1].copy(); head[:,1]-=sg*.12      # turned in above and below
        # inside the body's own sides everywhere: they draw in towards the arch and the lamps
        side_=lambda q:RayMeshIntersector(trimesh.Trimesh(D,T[keep&(grp=='paint')],process=False)).intersects_location(q*[0,1,1],np.c_[np.sign(q[:,0]+1e-9),0*q[:,0],0*q[:,0]],multiple_hits=True)
        for h_ in(-.03,.03):
            for part_ in(w,foot[None],head[None]):
                q=part_.reshape(-1,3)+[0,0,h_]; l,i,_=side_(q); far2=np.full(len(q),9.); [far2.__setitem__(k,np.abs(l[i==k,0]).max()-.045) for k in np.unique(i)]; far2[far2<.55]=9.
                x_=part_.reshape(-1,3)[:,0]; part_[...,0]=(np.sign(x_)*np.minimum(np.abs(x_),far2)).reshape(part_.shape[:-1])
        def sheet(w,f,flat=False):
            n_,m_=w.shape[:2]; i=np.arange(n_*m_).reshape(n_,m_); t=np.concatenate([np.stack([i[:-1,:-1],i[:-1,1:],i[1:,:-1]],2).reshape(-1,3),np.stack([i[:-1,1:],i[1:,1:],i[1:,:-1]],2).reshape(-1,3)]); p=w.reshape(-1,3)
            g_=np.cross(p[t[:,1]]-p[t[:,0]],p[t[:,2]]-p[t[:,0]]); a_=np.linalg.norm(g_,axis=1); t,g_=t[a_>1e-7],g_[a_>1e-7]
            if g_[:,1].sum()*sg<0: t,g_=t[:,::-1],-g_
            if flat: p=p[t].reshape(-1,3); m=np.repeat(g_,3,0); t=np.arange(len(p)).reshape(-1,3)
            else: m=np.zeros_like(p); [np.add.at(m,t[:,c],g_) for c in range(3)]
            r.append((p,m/(np.linalg.norm(m,axis=1)[:,None]+1e-12),t,f+'@b.chassis'))
        sheet(np.concatenate([foot[None],w,head[None]]),'black')
        k=np.flatnonzero(np.abs(an)<np.radians(62)); at=lambda h:np.array([[np.interp(h,z,w[:,j,c]) for c in range(3)] for j in k]); mid_=z[0]+(z[-1]-z[0])*.52; out_=.7*inside*np.array([0,sg,0]); b0,b1=at(mid_-.05),at(mid_+.05); y_=sg*np.max([sg*at(mid_+h)[:,1] for h in np.linspace(-.05,.05,5)],0); b0[:,1]=b1[:,1]=y_
        an_=np.radians(np.linspace(-90,90,7)); sheet(np.stack([(b0+b1)/2+(b1-b0)/2*np.sin(a_)+out_*(.35+.65*np.cos(a_)) for a_ in an_]),'gloss')      # round and dark: flat and bright it looked like a strip of paper
        if sg>0:      # the radiator's fins, above and below the beam
            k=np.flatnonzero(np.abs(an)<np.radians(24))
            for h in np.r_[np.arange(z[0]+.03,mid_-.06,.018),np.arange(mid_+.075,z[-1]-.02,.018)]: a_=at(h)+out_*.25; sheet(np.stack([a_,a_+[0,0,.007]]),'gloss')
        print('behind',name,'z',z[[0,-1]].round(2),'y',w[:,:,1].min().round(2),w[:,:,1].max().round(2),'x',np.abs(w[:,:,0]).max().round(2))
    return r
def save(name,parts,uv=None):
    if not parts: return
    pos=np.concatenate([p[0] for p in parts]); nr=np.concatenate([p[1] for p in parts]); o=np.cumsum([0]+[len(p[0]) for p in parts]); idx=np.concatenate([p[2]+k for p,k in zip(parts,o)])
    tl=sorted({p[3] for p in parts}); tag=np.concatenate([np.full(len(p[0]),tl.index(p[3])) for p in parts])
    nr=nr/(np.linalg.norm(nr,axis=1)[:,None]+1e-9)
    # triangles in a local order, so meshlets are compact
    np.savez(f'{out}/{name}.npz',pos=pos.astype(np.float32),nrm=nr.astype(np.float32),uv=np.zeros((len(pos),2),np.float32) if uv is None else uv.astype(np.float32),idx=idx.astype(np.uint32),tag=tag.astype(np.uint8 if len(tl)<256 else np.uint16),tags=np.array(tl))
    print('  ',name,len(pos),len(idx))
def cutp(p,k):
    """first k triangles (by y) and the rest"""
    pos,nr,t,tg=p; o=np.argsort(-pos[t].mean(1)[:,1]); r=[]
    for s in (o[:k],o[k:]):
        u,inv=np.unique(t[s].reshape(-1),return_inverse=True); r.append((pos[u],nr[u],inv.reshape(-1,3),tg))
    return r
BONES=json.load(open(donor.path('bones.json'))) if donor.DIR and os.path.exists(donor.path('bones.json')) else {}
def allowed(b_,slots):
    """The slots whose model has the bone: the importer refuses it in any other. All, if none has it"""
    none=BONES.get('none',{}).get(which,{}); far_=b_ in BONES.get('far_bones',[])
    r=[s for s in slots if b_ not in none.get(s,[]) and not(far_ and s in BONES.get(which,[])) and (s!='lamps_t' or far_)]; return r or list(slots)      # lamps_t: see transplant_donor.py
def tight(parts,slots):
    """The bones whose slots can't hold what is on them, or None"""
    names=[s[0] for s in slots]; on={}
    for p in parts: b_=p[3].partition('@b.')[2]; x=on.setdefault(frozenset(allowed(b_,names)),[set(),0,0]); x[0].add(b_); x[1]+=len(p[0]); x[2]+=len(p[2])
    for S in on:
        if len(S)==len(names): continue
        v,t=(sum(x[k] for A,x in on.items() if A<=S) for k in(1,2)); V,T_=(sum(s[k] for s in slots if s[0] in S) for k in(1,2))
        if v>.97*V or t>.97*T_: return set().union(*(x[0] for A,x in on.items() if A<=S)),max(v/V,t/T_)
def fill(parts,slots):
    """spread parts over slots [(name,vcap,tcap)], splitting a part where a slot is full"""
    names=[s[0] for s in slots]; free=lambda p:len(allowed(p[3].partition('@b.')[2],names)); parts=sorted([p for p in parts if len(p[2])],key=lambda p:(free(p),-len(p[2]))); left=[[s,v,t,[]] for s,v,t in slots]; q=list(parts)
    while q:
        p=q.pop(0); fit=[l for l in left if l[1]>=len(p[0]) and l[2]>=len(p[2])]
        # doors go where the donor has its own: the importer looks a bone up in the masks of the donor's slots
        door='@b.door_' in p[3] or 'wiper' in p[3]; big=p[3].partition('@b.')[2] in BONES.get('far_bones',[])
        if big: fit=[l for l in fit if l[0] not in BONES.get(which,[])]      # these slots number their bones in one byte
        ok_=allowed(p[3].partition('@b.')[2],names); fit=[l for l in fit if l[0] in ok_]
        if fit and BONES.get('none'): l=min(fit,key=lambda l:(-len(BONES['none'][which].get(l[0],[])),l[2]))      # keep the slots that hold more kinds of parts
        elif fit: l=min(fit,key=lambda l:(door!=('door' in l[0] or l[0]=='int_b'),l[2]))
        else:
            l=max([l for l in left if l[0] in ok_],key=lambda l:min(l[1],l[2])); k=int(min(l[1]/len(p[0]),l[2]/len(p[2]))*len(p[2])*.93)
            if k<20: raise SystemExit(f'slots full: {p[3]} {len(p[2])} left')
            p,rest=cutp(p,k); q.insert(0,rest)
            while len(p[0])>l[1]: p,x=cutp(p,int(len(p[2])*.95)); q.insert(0,x)
        l[1]-=len(p[0]); l[2]-=len(p[2]); l[3].append(p)
    for s,_,_,ps in left: save(s,ps)
B_=json.load(open(donor.path(f'budget_{which}.json'))); spill=[]
def divert(parts,slots,room):
    """Door panels that the cabin's slots with doors can't hold go to the trim's, as far as `room` [vertices, triangles] goes: (what stays, what goes)"""
    names=[s[0] for s in slots]; doors=sorted([p for p in parts if '@b.door_' in p[3]],key=lambda p:len(p[2])); rest=[p for p in parts if '@b.door_' not in p[3]]; go=[]
    if not doors or not room[0] or len(ok:=allowed(doors[0][3].partition('@b.')[2],names))==len(names): return parts,[]
    V,T_=(.95*sum(s[k] for s in slots if s[0] in ok) for k in(1,2)); v,t=(sum(len(p[k]) for p in doors) for k in(0,2)); gv=gt=0
    while doors and (v>V or t>T_):
        p=doors.pop(0); f=min(1,max((v-V)/len(p[0]),(t-T_)/len(p[2]))*1.05,(room[0]-gv)/len(p[0]),(room[1]-gt)/len(p[2]))
        if f*len(p[2])<20: doors.insert(0,p); break
        if f<1: p,q=cutp(p,int(f*len(p[2]))); doors.insert(0,q)
        go.append(p); v-=len(p[0]); t-=len(p[2]); gv+=len(p[0]); gt+=len(p[2])
        if f<1 and (gv>.97*room[0] or gt>.97*room[1]): break
    return rest+doors,go
order=sorted(B_['groups'].items(),key=lambda x:x[0]!='int')      # the cabin first: what its slots can't hold goes into the trim's
for gname,slots in order:
    FACT.clear()
    k=B_.get('fill',.985); ex=wheels(*B_['wheel'])+spill+backing()+LETTERS if 'trim' in gname else strip_lens() if gname=='lens_r' and not far else reversing() if gname=='lamps' and not far else None
    if ex: print('wheels and cabin',sum(len(x[0]) for x in ex),sum(len(x[2]) for x in ex))
    more=B_.get('spill',[0,0]) if gname=='int' else [0,0]
    while True:
        parts=pool(gname,int((sum(s[1] for s in slots)+more[0])*k),int((sum(s[2] for s in slots)+more[1])*k),ex)
        away=[]
        if more[0] and not far: parts,away=divert(parts,slots,B_.get('door_spill',[0,0]))
        for _ in range(12):
            if far or not BONES.get('none') or not (x:=tight(parts,slots)): break
            for b_ in x[0]: FACT[b_]=FACT.get(b_,1.)*max(1.12,x[1]**1.4)
            print('coarser',round(max(FACT[b_] for b_ in x[0]),2),sorted(x[0])); LAST.pop(gname,None); parts=pool(gname,int((sum(s[1] for s in slots)+more[0])*k),int((sum(s[2] for s in slots)+more[1])*k),ex)
            if more[0]: parts,away=divert(parts,slots,B_.get('door_spill',[0,0]))
        if more[0]:
            # doors and steering wheel stay in the cabin's slots, the fixed cabin is cut by length
            fixed=sorted([p for p in parts if p[3].endswith('@b.Interior')],key=lambda p:-len(p[2])); own=[p for p in parts if not p[3].endswith('@b.Interior')]; spill=[]
            rv=sum(s[1] for s in slots)*k-sum(len(p[0]) for p in own); rt=sum(s[2] for s in slots)*k-sum(len(p[2]) for p in own)
            for p in fixed:
                n_=int(min(1,rv/len(p[0]),rt/len(p[2]))*len(p[2])*.97) if len(p[0])>rv or len(p[2])>rt else len(p[2])
                if n_<200 and n_<len(p[2]): spill.append(p); continue
                if n_<len(p[2]):
                    a_,b_=cutp(p,n_)
                    while len(a_[0])>rv: n_=int(n_*.97); a_,b_=cutp(p,n_)
                    spill.append(b_); p=a_
                own.append(p); rv-=len(p[0]); rt-=len(p[2])
            spill+=away; parts=own; print('spilled into the trim',sum(len(p[0]) for p in spill),sum(len(p[2]) for p in spill))
        try: fill(parts,[tuple(s) for s in slots]); break
        except SystemExit as x: print(x); k-=.012
for k_,r in PICTURE.items():   # Blender's v, up, as in every group
    if not r: continue
    name,vc_,tc_=B_[k_]['slot']; uv=np.concatenate([p[4] for p in r]); nt=sum(len(p[2]) for p in r)
    if len(uv)>vc_ or nt>tc_: raise SystemExit(f'{k_} slot full: {len(uv)} v {nt} t, room for {vc_} {tc_}')
    save(name,[p[:4] for p in r],np.c_[uv[:,0],1-uv[:,1]])
pl=P[T[PLATE]].reshape(-1,3); pl=Q(pl[pl[:,1]<0])     # some cars bring a front plate as well
json.dump({'plate_r':[0.0,float(pl[:,1].min()),float((pl[:,2].min()+pl[:,2].max())/2)-globals().get('PLATE_DOWN',0.)],'body_rear_y':float(D[T[keep]][:,:,1].min()),
 'hinges':{**{k:Q(JP[k]).tolist() for k in('door_dside_f','door_pside_f','door_dside_r','door_pside_r','boot','steeringwheel') if k in JP},**globals().get('HINGES',{})},'lamps':{k:Q(JP[k]).tolist() for k in JP if 'light' in k},'marks':{**{k:Q(JP[k]).tolist() for k in JP if k.startswith(('exhaust','handle_','seat_'))},**WIPERS}},open(f'{out}/anchors.json','w'),indent=1)
print(open(f'{out}/anchors.json').read())

"""Cut the source car into slot groups for one donor model (hi, mid or low): only triangles that can be seen,
simplified to one error per group so detail goes where the shape needs it. Usage: cut.py <hi|mid|low> <out dir>"""
import sys,json,donor
from src import *
import meshoptimizer as mo, ctypes as ct
from meshoptimizer._loader import lib as _l
_z,_u,_f=ct.c_size_t,ct.POINTER(ct.c_uint),ct.POINTER(ct.c_float)
_l.meshopt_simplify.argtypes=[_u,_u,_z,_f,_z,_z,_z,ct.c_float,ct.c_uint,_f]; _l.meshopt_simplify.restype=_z
_l.meshopt_simplifyWithAttributes.argtypes=[_u,_u,_z,_f,_z,_z,_f,_z,_f,_z,ct.POINTER(ct.c_ubyte),_z,ct.c_float,ct.c_uint,_f]; _l.meshopt_simplifyWithAttributes.restype=_z
which,out=sys.argv[1:3]; os.makedirs(out,exist_ok=True)
for f in os.listdir(out): os.remove(f'{out}/{f}')
V=np.load('vis.npz'); PT=V['PT'].astype(str); BN=V['BN'].astype(str)
W=lambda k:V[k]
sh=np.array(SHD)[PR]; tx=np.array(TEXN)[PR].astype(str); prim=PR
# ---- frame
A=G.acc(g['skins'][0]['inverseBindMatrices']).reshape(-1,4,4).transpose(0,2,1); JP={nm[k]:np.linalg.inv(m)[:3,3] for k,m in zip(sk,A)}
fr=(JP['wheel_lf']+JP['wheel_rf'])/2; re_=(JP['wheel_lr']+JP['wheel_rr'])/2; S=donor.J.get('wheelbase',2.946)/(fr[1]-re_[1]); sc=(fr+re_)/2; dc=np.array([0,-.003,-.0525])
sc[0]=0; Q=lambda p:(p-sc)*S+dc
SX=np.array([donor.J.get('sx',1.),1,1]); Q0=Q; Q=lambda p:Q0(p)*SX; N=N/SX; N/=np.linalg.norm(N,axis=1)[:,None]+1e-12   # a car too wide for the donor is made narrower
D=Q(P); cen=D[T].mean(1); fn=np.cross(D[T[:,1]]-D[T[:,0]],D[T[:,2]]-D[T[:,0]]); area=np.linalg.norm(fn,axis=1)/2
# ---- what is seen
seen=W('out')>0; far=which=='low'
if not far:
    for k in ('glass','nodoor','noboot','cabin','door_dside_f','door_pside_f','door_dside_r','door_pside_r','boot'): seen=seen|(W(k)>0)
seen|=(W('glass')>0)
weld=np.unique(np.round(P,4),axis=0,return_inverse=True)[1].reshape(-1); TW=weld[T]
if not far: # one ring more, so no pinholes are left between seen triangles
    for _ in range(1):
        v=np.zeros(weld.max()+1,bool); v[TW[seen]]=1; k=v[TW].sum(1)>=2; seen|=k
exec(open(donor.car()).read())   # keep, grp (slot group), fin (finish), bone, F-free names: what each triangle is
bone=bone.astype(str);fin=fin.astype(str);grp=grp.astype(str)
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
# importance: whole connected pieces hardly seen from outside get a coarser error
import scipy.sparse as sp, scipy.sparse.csgraph as cg
tk=TW[keep]; gk=sp.coo_matrix((np.ones(len(tk)*2),(np.r_[tk[:,0],tk[:,1]],np.r_[tk[:,1],tk[:,2]])),shape=(weld.max()+1,)*2); lab=cg.connected_components(gk,False)[1][TW[:,0]]
wo=np.bincount(lab,W('out')*keep,lab.max()+1); wa=np.bincount(lab,area*keep,lab.max()+1); dens=wo/np.maximum(wa,1e-9)
rate=np.median((W('out')[paint&out_]/area[paint&out_])); lowimp=(dens<.03*rate)[lab]
under=cen[:,2]<-.34
allv=sum(W(k) for k in V.files if k not in('PT','BN','glass','out'))*.5+W('out'); cv=np.bincount(lab,allv*keep,lab.max()+1)[lab]; ca=wa[lab]
if far:
    # big outer pieces only; the glass a second time in black in place of the cabin
    keep&=glass|(ca>np.where(grp=='paint',.035,.02))&(dens[lab]>.12*rate)&np.isin(grp,['paint','trim'])&np.isin(fin,['paint','gloss'])
keep&=glass|(cv>=np.where((grp=='paint'),40,250))&~((grp=='int')&(ca<.0006)); grp[~keep]=''
soft=(which=='low')|(grp=='int')|((grp=='trim')&lowimp)
F=np.where(lowimp|under,3.0,1.0); F[(grp=='paint')&(F>1)]=5.0; F[grp=='int']=2.0; F[(grp=='int')&(bone=='steeringwheel')]=.45; F[(grp=='int')&(bone=='Interior')&(cen[:,1]>.25)&(cen[:,2]>.15)&(~lowimp)]=1.1
groups={k:[] for k in ('paint','trim','int','glass','lamps','lens_f','lens_r')}
print({k:int((grp==k).sum()) for k in groups},'of',n)
# ---- wheels: the car's own, on the wheel bones
WB=donor.J.get('wheels') or json.load(open(donor.path('wheels.json')))
# where to put them: the game turns the right ones about their bone, so there they sit as the left ones do
WAT={'lf':(-.831934,1.470317),'rf':(.831934,1.470317),'lr':(-.811957,-1.476118),'rr':(.811957,-1.476118)}
WAT=donor.pairs(donor.J.get('wheel_bones',WAT))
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
# The game draws the donor's own wheels at these bones too, and nothing in the registry has made them go. So its tyre is the
# tyre: no tyre of the car's own, and the rim is moved out until its lip (LIP from the bone) stands clear of that tyre's side
# (bulges to about -.135). A dark disc behind the spokes hides the donor's rim, and in front of it sit a brake disc, turning with
# the wheel, and the car's caliper, on the caliper's bone, so that the wheel looks open (v10's looked solid).
LIP=-.141; CAL=.108
def wheels(et,er):
    # all four face left (-x): the game turns the ones on the right half way round, as the Tulip's far model shows
    if far: return far_wheels()
    if 'lip' in donor.J: return rims(er)
    r=[]; p,nr,t=wh[1]
    for name,(cx,cy,cz,rad) in WF.items():
        k=rad/.334; bx=WAT[name[-2:]][0]; q=p*[S*WX,k,k]; cx=bx+LIP-q[:,0].min(); rr=np.hypot(q[:,1],q[:,2]); dx=-.108*S*WX
        # what the disc hides goes: the barrel and the backs
        tt=t[(q[t][:,:,0].min(1)<dx+.002)&(q[t][:,:,0].max(1)<dx+.06)]; pp,nn,tt=simp(p,nr,tt,er,nw=.03)
        q=pp*[S*WX,k,k]; m=nn/np.array([S*WX,k,k]); m/=np.linalg.norm(m,axis=1)[:,None]+1e-9
        r.append((q+[cx,cy,cz],m,tt,'steel@b.'+name))
        a=np.linspace(0,2*np.pi,49)[:-1]; ring=np.c_[np.full(48,dx),np.cos(a)*.258*k,np.sin(a)*.258*k]; q=np.r_[[[dx,0,0]],ring]+[cx,cy,cz]
        r.append((q,np.tile([[-1.,0,0]],(49,1)),np.array([[0,1+(i+1)%48,1+i] for i in range(48)]),'black@b.'+name))
        n_=36; a=np.arange(n_)*2*np.pi/n_; ro=[np.c_[np.full(n_,dx-d_),np.cos(a)*r_*k,np.sin(a)*r_*k]+[cx,cy,cz] for r_,d_ in((.187,.001),(.187,.006),(.112,.006),(.112,.010),(.075,.013))]
        i=np.arange(n_); j=(i+1)%n_; out_n=np.c_[np.zeros(n_),np.cos(a),np.sin(a)]; ax=np.tile([[-1.,0,0]],(n_,1)); quad=np.r_[np.c_[i,i+n_,j],np.c_[j,i+n_,j+n_]]
        for u_,v_,nn_ in((0,1,out_n),(1,2,ax),(3,4,ax)):
            q=np.r_[ro[u_],ro[v_]]; t_=quad.copy(); e_=np.cross(q[t_[:,1]]-q[t_[:,0]],q[t_[:,2]]-q[t_[:,0]]); w_=(e_*np.r_[nn_,nn_][t_[:,0]]).sum(1)<0; t_[w_]=t_[w_][:,::-1]
            r.append((q,np.r_[nn_,nn_],t_,('steel' if u_<3 else 'black')+'@b.'+name))
        # the caliper does not turn and is not turned round by the game: it keeps its own side
        sg=np.sign(bx); hb='hub_'+name[-2:]; tc=T[BN==hb]; u_,iv=np.unique(tc.reshape(-1),return_inverse=True); q=(D[u_]-Q(JP[name]))*[1,k,k]; q[:,0]+=sg*CAL-(q[:,0].max() if sg>0 else q[:,0].min()); m=iv.reshape(-1,3)
        qf=q[m]; m=m[(np.abs(qf[:,:,0]).max(1)>-dx)]; pp2,nn2,m=simp(q,N[u_],m,er*1.5,weld=True)
        r.append((pp2+[bx,cy,cz],nn2,m,'gloss@b.caliper_'+name[-2:])); print(name,'caliper',len(m),(pp2.min(0)).round(3),(pp2.max(0)).round(3))
        print(name,'steel',len(pp),len(tt),'x from the bone',round(cx-bx+pp[:,0].min()*S*WX,3),'disc',round(cx-bx+dx,3))
    return r
def rims(e):
    """The rim alone, its edge clear of the donor's tyre: the game draws the donor's wheel whatever the registry says, so a
    tyre of ours only fights with it (m340i_v9). The barrel ends at a dark disc that covers the donor's rim. Where the new car
    is wider than the donor's track, the rim stands further out and a band of tyre fills the gap from the donor's sidewall."""
    r=[]; k=donor.J['scale']; n_=32; a=np.arange(n_)*2*np.pi/n_; depth=donor.J.get('rim_depth',.055)
    parts=[(simp(np.concatenate([wh[i][0] for i in ids]),np.concatenate([wh[i][1] for i in ids]),np.concatenate([wh[i][2]+o for i,o in zip(ids,np.cumsum([0]+[len(wh[j][0]) for j in ids]))]),e,nw=.03),f) for ids,f in WHEEL]
    for name,(_,cy,cz,rad) in WF.items():
        bx=WAT[name[6:]][0]; lip=donor.J['lip'][name[7]]/k; s=rad/WHEEL_R; q=np.concatenate([p for (p,_,_),_ in parts])*[S*WX,s,s]; rr=np.hypot(q[:,1],q[:,2]); R0=rr.max(); dx=-lip-np.percentile(q[rr>.9*R0,0],1); end=-lip+depth/k
        for (p,nr,t),f in parts:
            q=p*[S*WX,s,s]; m=nr/np.array([S*WX,s,s]); m/=np.linalg.norm(m,axis=1)[:,None]+1e-9; q[:,0]+=dx
            t=t[(q[t,0]<end).any(1)]; q[:,0]=np.minimum(q[:,0],end); g_=np.cross(q[t[:,1]]-q[t[:,0]],q[t[:,2]]-q[t[:,0]]); t=t[np.linalg.norm(g_,axis=1)>1e-9]
            if not len(t): continue
            u,inv=np.unique(t.reshape(-1),return_inverse=True); r.append((q[u]+[bx,cy,cz],m[u],inv.reshape(-1,3),f+'@b.'+name))
        x=end-.004; R=R0*.985; ring=np.c_[np.full(n_,x),np.cos(a)*R,np.sin(a)*R]; c=np.r_[[[x,0,0]],ring]+[bx,cy,cz]
        r.append((c,np.tile([[-1.,0,0]],(n_+1,1)),np.array([[0,1+(i+1)%n_,1+i] for i in range(n_)]),'black@b.'+name))
        side=donor.J.get('sidewall',{}).get(name[7])
        if side and lip-side/k>.025: r+=tyre_band(name,bx,cy,cz,rad,-side/k+.01,-lip+.004,R0*.985)
    return r
def tyre_band(name,bx,cy,cz,rad,x0,x1,ri):
    """tread from the donor's sidewall (x0) out to the rim's edge (x1), then the sidewall down to the rim"""
    n_=40; a=np.arange(n_)*2*np.pi/n_; c=np.cos(a); s_=np.sin(a); R=rad*.997; row=lambda x,q:np.c_[np.full(n_,x),c*q,s_*q]+[bx,cy,cz]; rd=np.c_[np.zeros(n_),c,s_]; i=np.arange(n_); j=(i+1)%n_
    P_=[row(x0,R),row(x1+.018,R),row(x1+.004,R-.012),row(x1,(R+ri)/2),row(x1+.008,ri)]; out=np.array([-1.,0,0]); nr=[rd,rd*.95+out*.3,rd*.5+out*.85,np.tile(out,(n_,1)),-rd*.3+out*.95]
    t=np.concatenate([np.r_[np.c_[i+h*n_,j+h*n_,i+h*n_+n_],np.c_[j+h*n_,j+h*n_+n_,i+h*n_+n_]] for h in range(4)]); p=np.concatenate(P_); m=np.concatenate(nr); m/=np.linalg.norm(m,axis=1)[:,None]
    g_=np.cross(p[t[:,1]]-p[t[:,0]],p[t[:,2]]-p[t[:,0]]); b_=(g_*m[t[:,0]]).sum(1)<0; t[b_]=t[b_][:,::-1]; return [(p,m,t,'tyre@b.'+name)]
WX=.80
# ---- simplify a group to its caps
tags=np.char.add(np.char.add(fin,'@b.'),bone)
def chunks(gname):
    r=[]
    for tg in np.unique(tags[np.isin(grp,gname.split('+'))]):
        for w_ in (False,True):
            q=(np.isin(grp,gname.split('+')))&(tags==tg)&(soft==w_)
            for f in np.unique(F[q]): r.append((tg,f,T[q&(F==f)],w_))
    return r
def pool(gname,vcap,tcap,extra=None,emin=.0002,emax=.4):
    ch=chunks(gname); lo,hi=emin,emax; best=None
    for it in range(14):
        e=np.sqrt(lo*hi) if it else emin; r=[]
        for tg,f,t,w_ in ch:
            # a paint normal off by 0.1 counts as 1.5 cm: reflections show it long before the shape does
            p,nr,tt=simp(D,N,t,e*f,nw={'paint':.15,'trim':.03}.get(gname,.004),weld=w_,ang=60 if gname=='int' else 40)
            if len(tt): r.append((p,nr,tt,tg))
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
        else: lo=e
        if ok and it==0: break
    if best is None: raise SystemExit(sorted([(len(x[2]),len(x[0]),x[3]) for x in r])[-12:])
    print(f'{gname}: error {best[0]*1000:.2f} mm, {best[1]}/{vcap} v {best[2]}/{tcap} t'); return best[3]
def strip_lens():
    """red glass just behind the third brake lamp in the diffuser"""
    t=T[strip&keep]
    if not len(t): return []
    u,inv=np.unique(t.reshape(-1),return_inverse=True); p=D[u].copy(); c=p.mean(0); p=c+(p-c)*[1.3,1,1.03]+[0,-.004,0]
    return [(p,np.tile([[0,-1.,0]],(len(p),1)),inv.reshape(-1,3),'lens@b.brakelight_l_glass')]
def reversing():
    """a lamp 6 mm behind each reflector's glass, a little smaller, so none of it shows past the edge"""
    if not REV.any(): return []
    r=[]
    for sd,sg in(('l',-1),('r',1)):
        t=T[REV&keep&(np.sign(cen[:,0])==sg)&(fn[:,1]<0)]; u,inv=np.unique(np.round(D[t.reshape(-1)],5),axis=0,return_inverse=True); t=inv.reshape(-1,3); t=t[(t[:,0]!=t[:,1])&(t[:,1]!=t[:,2])&(t[:,0]!=t[:,2])]
        p,nr,t=simp(u,np.zeros_like(u),t,.0008,weld=True); c=p.mean(0); q=c+(p-c)*[.94,1,.80]; b=nr.mean(0); b/=np.linalg.norm(b)
        r.append((q-b*.006,np.tile(b,(len(p),1)),t,'lamprev@b.reversinglight_'+sd)); print('reversing',sd,len(t),q.min(0).round(3),q.max(0).round(3))
    return r
def backing():
    """plain black sheets behind the bumpers and under the bonnet, so that a car without them can't be looked through"""
    if not PANELS or far: return []
    y=D[T[keep]][:,:,1]; y0,y1=float(y.min()),float(y.max()); r=[]
    for q,nn in(([[-.7,y0+.40,-.2],[.7,y0+.40,-.2],[.7,y0+.40,.10],[-.7,y0+.40,.10]],[0,-1.,0]),([[-.66,y1-.34,-.2],[.66,y1-.34,-.2],[.66,y1-.34,.26],[-.66,y1-.34,.26]],[0,1.,0]),([[-.6,.98,.22],[.6,.98,.22],[.6,y1-.34,.22],[-.6,y1-.34,.22]],[0,0,1.])):
        q=np.array(q); t=np.array([[0,1,2],[0,2,3]]); t=t if np.cross(q[1]-q[0],q[2]-q[0])@nn>0 else t[:,::-1]; r.append((q,np.tile([nn],(4,1)),t,'black@b.chassis'))
    return r
def save(name,parts):
    if not parts: return
    pos=np.concatenate([p[0] for p in parts]); nr=np.concatenate([p[1] for p in parts]); o=np.cumsum([0]+[len(p[0]) for p in parts]); idx=np.concatenate([p[2]+k for p,k in zip(parts,o)])
    tl=sorted({p[3] for p in parts}); tag=np.concatenate([np.full(len(p[0]),tl.index(p[3])) for p in parts])
    nr=nr/(np.linalg.norm(nr,axis=1)[:,None]+1e-9)
    # triangles in a local order, so meshlets are compact
    np.savez(f'{out}/{name}.npz',pos=pos.astype(np.float32),nrm=nr.astype(np.float32),uv=np.zeros((len(pos),2),np.float32),idx=idx.astype(np.uint32),tag=tag.astype(np.uint8 if len(tl)<256 else np.uint16),tags=np.array(tl))
    print('  ',name,len(pos),len(idx))
def cutp(p,k):
    """first k triangles (by y) and the rest"""
    pos,nr,t,tg=p; o=np.argsort(-pos[t].mean(1)[:,1]); r=[]
    for s in (o[:k],o[k:]):
        u,inv=np.unique(t[s].reshape(-1),return_inverse=True); r.append((pos[u],nr[u],inv.reshape(-1,3),tg))
    return r
def fill(parts,slots):
    """spread parts over slots [(name,vcap,tcap)], splitting a part where a slot is full"""
    parts=sorted(parts,key=lambda p:-len(p[2])); left=[[s,v,t,[]] for s,v,t in slots]; q=list(parts)
    while q:
        p=q.pop(0); fit=[l for l in left if l[1]>=len(p[0]) and l[2]>=len(p[2])]
        if fit: l=min(fit,key=lambda l:l[2]); 
        else:
            l=max(left,key=lambda l:min(l[1],l[2])); k=int(min(l[1]/len(p[0]),l[2]/len(p[2]))*len(p[2])*.93)
            if k<20: raise SystemExit(f'slots full: {p[3]} {len(p[2])} left')
            p,rest=cutp(p,k); q.insert(0,rest)
            while len(p[0])>l[1]: p,x=cutp(p,int(len(p[2])*.95)); q.insert(0,x)
        l[1]-=len(p[0]); l[2]-=len(p[2]); l[3].append(p)
    for s,_,_,ps in left: save(s,ps)
B_=json.load(open(donor.path(f'budget_{which}.json'))); spill=[]
order=sorted(B_['groups'].items(),key=lambda x:x[0]!='int')      # the cabin first: what its slots can't hold goes into the trim's
for gname,slots in order:
    k=B_.get('fill',.985); ex=wheels(*B_['wheel'])+spill+backing() if 'trim' in gname else strip_lens() if gname=='lens_r' and not far else reversing() if gname=='lamps' and not far else None
    if ex: print('wheels and cabin',sum(len(x[0]) for x in ex),sum(len(x[2]) for x in ex))
    more=B_.get('spill',[0,0]) if gname=='int' else [0,0]
    while True:
        parts=pool(gname,int((sum(s[1] for s in slots)+more[0])*k),int((sum(s[2] for s in slots)+more[1])*k),ex)
        if more[0]:
            # doors and steering wheel stay in the cabin's slots, the fixed cabin is cut by length
            fixed=[p for p in parts if p[3].endswith('@b.Interior')]; own=[p for p in parts if not p[3].endswith('@b.Interior')]
            pos=np.concatenate([p[0] for p in fixed]); nr=np.concatenate([p[1] for p in fixed]); of=np.cumsum([0]+[len(p[0]) for p in fixed]); t=np.concatenate([p[2]+q for p,q in zip(fixed,of)])
            rv=sum(s[1] for s in slots)*k-sum(len(p[0]) for p in own); rt=sum(s[2] for s in slots)*k-sum(len(p[2]) for p in own); n_=int(min(1,rv/len(pos),rt/len(t))*len(t)*.97)
            keep_,rest=cutp((pos,nr,t,'int@b.Interior'),n_); 
            while len(keep_[0])>rv: n_=int(n_*.98); keep_,rest=cutp((pos,nr,t,'int@b.Interior'),n_)
            spill=[rest]; parts=own+[keep_]; print('spilled into the trim',len(rest[0]),len(rest[2]))
        try: fill(parts,[tuple(s) for s in slots]); break
        except SystemExit as x: print(x); k-=.012
pl=P[T[PLATE]].reshape(-1,3); pl=Q(pl)
json.dump({'plate_r':[0.0,float(pl[:,1].min()),float((pl[:,2].min()+pl[:,2].max())/2)],'body_rear_y':float(D[T[keep]][:,:,1].min()),
 'hinges':{k:Q(JP[k]).tolist() for k in('door_dside_f','door_pside_f','door_dside_r','door_pside_r','boot','steeringwheel') if k in JP},'lamps':{k:Q(JP[k]).tolist() for k in JP if 'light' in k},'marks':{k:Q(JP[k]).tolist() for k in JP if k.startswith(('exhaust','handle_','seat_'))}},open(f'{out}/anchors.json','w'),indent=1)
print(open(f'{out}/anchors.json').read())

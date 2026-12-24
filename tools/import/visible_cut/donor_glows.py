"""The list of glows (coronas) registry_patch.py --glows wants, for the lamps donor_lamps.py placed.
Usage: DONOR=<folder> donor_glows.py <stock registry xml> <out.json>

The registry gives each lamp bone a run of glows (coronaLUT: bone hash, count << 16 | first), and each glow the section of the
lamp it belongs to. With donor.json "glow_spacing" (metres, what the donor's own keep) a section's glows are spread over it and never lie
closer; what is left over goes to "glow_rest", a closed place inside the car. A glow goes just outside its section; lamps this car lacks go where donor.json "glows" says (the donor's
frame), and the rest stay. "glow_out": {"<bone>": metres} moves a lamp's glows: a stock lamp's lie at its surface, behind its glass (measured on five
cars). A lamp with a single glow (a bulb) that hangs 3 cm in front dazzles at night (M8, M340i, 2026-12-24): -0.003 puts it where stock has it."""
import sys,json,re,os,numpy as np,donor
def joaat(t):
    h=0
    for ch in t.lower().encode(): h=(h+ch)&0xffffffff; h=(h+(h<<10))&0xffffffff; h^=h>>6
    h=(h+(h<<3))&0xffffffff; h^=h>>11; return (h+(h<<15))&0xffffffff
J=donor.J; k,a,b=J['scale'],np.array(J['from']),np.array(J['to'])
S={J.get('swap',{}).get(n,n):v for n,v in json.load(open('sections.json')).items()}; N={joaat(n):n for n in json.load(open(donor.path('lampbones.json')))}
x=open(sys.argv[1],encoding='utf-8').read()
e=next(q for q in re.split(r'(?=<Item type="CVehicle)',x) if q.startswith('<Item type="CVehicleModResourceData"') and f'<name value="{J["name"]}"/>' in q[:300])
c=[tuple(map(float,r)) for r in re.findall(r'x="([^"]+)" y="([^"]+)" z="([^"]+)" w="([^"]+)"',e[e.index('<coronaPositions>'):e.index('</coronaPositions>')])]
Z=np.load('g_hi/lamps.npz'); on=np.array([str(q).partition('@b.')[2] for q in Z['tags']])[Z['tag']]
M=np.load('g_mid/lamps.npz')['pos'] if os.path.exists('g_mid/lamps.npz') else Z['pos']
def outside(n,p):
    """A glow stands 3 cm outside its section's middle. A section's middle can lie in the open (an L or a ring): then on its nearest part, one
    the mid model has too"""
    v=Z['pos'][on==n]; v=v[[np.linalg.norm(M-x,axis=1).min()<.02 for x in v]] if len(v) else v; w=J.get('glow_out',{}).get(n,.03); o=np.array([0,w if p[1]>0 else -w,0])
    if len(v) and w<.03: p=v[np.linalg.norm(v-p,axis=1).argmin()]
    elif len(v) and np.linalg.norm(v-p-o,axis=1).min()>.03: p=v[np.linalg.norm(v-p,axis=1).argmin()]+o/2-o
    return p+o
GAP=J.get('glow_spacing')
def spread(n,at):
    """Places over one section of a lamp, GAP apart, the middle first. All of a section's glows used to go in one place: up to 23 on the M5, which
    then shone that many times as bright (2026-12-24, "a bright red light")"""
    I=Z['idx'].astype(int); I=I[on[I[:,0]]==n]
    if not len(I): return []
    t=Z['pos'][I]; w=np.linalg.norm(np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]),axis=1); g=np.random.default_rng(0); k=g.choice(len(t),4000,p=w/w.sum()); v=(t[k]*g.dirichlet((1,1,1),4000)[:,:,None]).sum(1)
    mid=np.array([(np.array(p)-a)*k_+b for p in S[n].values() for k_ in [J['scale']]]); v=v[np.linalg.norm(v[:,None]-mid,axis=2).argmin(1)==list(S[n]).index(at)]
    if not len(v): return []
    out=[]; d=np.full(len(v),np.inf); i=int(np.linalg.norm(v-mid[list(S[n]).index(at)],axis=1).argmin())
    while len(out)<200 and (not out or d[i]>=GAP): out.append(v[i]); d=np.minimum(d,np.linalg.norm(v-v[i],axis=1)); i=int(d.argmax())
    return out
new=[None]*len(c); lut=re.findall(r'<Key>(?:hash_)?(\w+)</Key>\s*<Value value="(\d+)"/>',e[e.index('<coronaLUT>'):])
for h,v in lut:
    n=N.get(int(h,16) if re.fullmatch('[0-9A-F]{8}',h) else joaat(h),h); first,count=int(v)&0xffff,int(v)>>16&0xffff; how='stays'; used={}; rest=0
    for i in range(first,first+count):
        if n in J['glows']: new[i]=J['glows'][n]; how='set'
        elif n in S:
            at=min(S[n],key=lambda s:abs(float(s)-c[i][3])); u=used.setdefault(at,spread(n,at) if GAP else None)
            if u is not None: p=u.pop(0)+np.array([0,1. if c[i][1]>0 else -1.,0])*J.get('glow_out',{}).get(n,.03) if u else np.array(J['glow_rest']); rest+=not u; new[i]=[round(float(q),4) for q in p]; how='over its lamp'; continue
            p=(np.array(S[n][at])-a)*k+b; new[i]=[round(float(q),4) for q in outside(n,p)]; how='on its lamp'
    print(f'{n:22s} {count:3d} from {first:3d}: {how}'+(f', {rest} put away' if rest else ''))
json.dump(new,open(sys.argv[2],'w'))

"""The list of glows (coronas) registry_patch.py --glows wants, for the lamps donor_lamps.py placed.
Usage: DONOR=<folder> donor_glows.py <stock registry xml> <out.json>

The registry gives each lamp bone a run of glows (coronaLUT: bone hash, count << 16 | first), and each glow the section of the
lamp it belongs to. A glow goes just outside its section; lamps this car lacks go where donor.json "glows" says (the donor's
frame), and the rest stay."""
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
    v=Z['pos'][on==n]; v=v[[np.linalg.norm(M-x,axis=1).min()<.02 for x in v]] if len(v) else v; o=np.array([0,.03 if p[1]>0 else -.03,0])
    if len(v) and np.linalg.norm(v-p-o,axis=1).min()>.03: p=v[np.linalg.norm(v-p,axis=1).argmin()]+o/2-o
    return p+o
new=[None]*len(c); lut=re.findall(r'<Key>(?:hash_)?(\w+)</Key>\s*<Value value="(\d+)"/>',e[e.index('<coronaLUT>'):])
for h,v in lut:
    n=N.get(int(h,16) if re.fullmatch('[0-9A-F]{8}',h) else joaat(h),h); first,count=int(v)&0xffff,int(v)>>16&0xffff; how='stays'
    for i in range(first,first+count):
        if n in J['glows']: new[i]=J['glows'][n]; how='set'
        elif n in S:
            at=min(S[n],key=lambda s:abs(float(s)-c[i][3])); p=(np.array(S[n][at])-a)*k+b; new[i]=[round(float(q),4) for q in outside(n,p)]; how='on its lamp'
    print(f'{n:22s} {count:3d} from {first:3d}: {how}')
json.dump(new,open(sys.argv[2],'w'))

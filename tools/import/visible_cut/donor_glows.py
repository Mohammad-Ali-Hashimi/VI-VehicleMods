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
new=[None]*len(c); lut=re.findall(r'<Key>(?:hash_)?(\w+)</Key>\s*<Value value="(\d+)"/>',e[e.index('<coronaLUT>'):])
for h,v in lut:
    n=N.get(int(h,16) if re.fullmatch('[0-9A-F]{8}',h) else joaat(h),h); first,count=int(v)&0xffff,int(v)>>16&0xffff; how='stays'
    for i in range(first,first+count):
        if n in J['glows']: new[i]=J['glows'][n]; how='set'
        elif n in S:
            at=min(S[n],key=lambda s:abs(float(s)-c[i][3])); p=(np.array(S[n][at])-a)*k+b; new[i]=[round(float(q),4) for q in p+[0,.03 if p[1]>0 else -.03,0]]; how='on its lamp'
    print(f'{n:22s} {count:3d} from {first:3d}: {how}')
json.dump(new,open(sys.argv[2],'w'))

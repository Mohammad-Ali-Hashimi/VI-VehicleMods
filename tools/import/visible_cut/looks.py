"""Finds a look on a stock model: where it has a material number (COLOR_0's last lane * 255, docs/vehicle-format.md), as a selector for
transplant_groups.py. Another car wears its rubber, chrome and leather on other parts, so transplant_donor.py asks here."""
import json,numpy as np
DT={5120:np.int8,5121:np.uint8,5122:np.int16,5123:np.uint16,5125:np.uint32,5126:np.float32}; NC=dict(SCALAR=1,VEC2=2,VEC3=3,VEC4=4,MAT4=16)
CLEAN='COLOR_0.0<0.05&COLOR_0.1<0.05&COLOR_0.2<0.05'
mat=lambda n:f'COLOR_0.3>{(n-.5)/255:.4f}&COLOR_0.3<{(n+.5)/255:.4f}'
class Looks:
    def __init__(s,folder,stem):
        s.g=json.load(open(f'{folder}/{stem}.gltf')); s.b=np.fromfile(f'{folder}/{stem}.bin',np.uint8); s.j=np.array([s.g['nodes'][i].get('name') for i in s.g['skins'][0]['joints']]); s.c={}
    def read(s,i):
        a=s.g['accessors'][i]; v=s.g['bufferViews'][a['bufferView']]; dt=DT[a['componentType']]; n=NC[a['type']]; e=np.dtype(dt).itemsize*n
        k=v.get('byteOffset',0)+a.get('byteOffset',0)+np.arange(a['count'])[:,None]*v.get('byteStride',e)+np.arange(e); r=np.frombuffer(s.b[k].tobytes(),dt).reshape(-1,n)
        return r/float(np.iinfo(dt).max) if a.get('normalized') else r
    def part(s,slot):
        if slot not in s.c:
            m,p=map(int,slot.split('.')); A=s.g['meshes'][m]['primitives'][p]['attributes']; c=s.read(A['COLOR_0']); s.c[slot]=(s.j[s.read(A['JOINTS_0'])[:,0].astype(int)],(c[:,3]*255).round().astype(int),(c[:,:3]<.05).all(1),s.read(A['COLOR_1'])[:,0])
        return s.c[slot]
    def spot(s,slot):
        """Where on its texture most vertices of a slot lie together: the plain spot, which every slot has elsewhere"""
        m,p=map(int,slot.split('.')); u,k=np.unique(np.round(s.read(s.g['meshes'][m]['primitives'][p]['attributes']['TEXCOORD_0']),3),axis=0,return_counts=True); return u[k.argmax()]
    def find(s,slots,numbers,prefer=(),least=4):
        """The selector for the first of `numbers` that any of `slots` has: undyed vertices first, then on a bone whose name begins with one of
        `prefer`, then on the bone with the most of them"""
        for n in numbers:
            for clean in(True,False):
                best=[]
                for o,slot in enumerate(slots):
                    b,m,c,_=s.part(slot); q=(m==n)&(c|(not clean))
                    for x in np.unique(b[q]):
                        k=int((b[q]==x).sum()); r=next((i for i,p in enumerate(prefer) if x.startswith(p)),99)
                        if k>=least: best.append((r,o,-k,slot,x))
                if best: _,_,_,slot,x=min(best); return f'{slot}:bone:{x}&{mat(n)}'+(f'&{CLEAN}' if clean else '')
        raise SystemExit(f'no material {numbers} in {slots}')
    def lens(s,slots,red,prefer):
        """A lamp's glass, by its colour (COLOR_1's first lane: about .055 red, .008 clear)"""
        best=[]
        for o,slot in enumerate(slots):
            b,m,c,u=s.part(slot); q=(u>.045)&(u<.2) if red else u<.02
            for x in np.unique(b[q]): best.append((next((i for i,p in enumerate(prefer) if x.startswith(p)),99),o,-int((b[q]==x).sum()),slot,x))
        if not best and not red:      # some far models have one look for every lamp: take a front lamp's
            for o,slot in enumerate(slots):
                x=s.part(slot)[0]
                for k in np.unique(x):
                    if k.startswith('headlight') or k.startswith('indicator') and ('_lf' in k or '_rf' in k): best.append((not k.startswith('headlight'),slot,k))
            if best: _,slot,x=min(best); return f'{slot}:bone:{x}&COLOR_1.0>0.03'
        if not best: raise SystemExit(f'no {"red" if red else "clear"} lamp glass in {slots}')
        _,_,_,slot,x=min(best); return f'{slot}:bone:{x}&COLOR_1.0'+('>0.045&COLOR_1.0<0.2' if red else '<0.02')

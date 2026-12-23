"""Put the other fragments of a downloaded car (wide arches, grille) into its main file, bones by name.
Usage: merge_parts.py <out.glb> <main.glb> <part.glb>..."""
import sys,json,struct
def rd(f):
    b=open(f,'rb').read(); n=struct.unpack('<I',b[12:16])[0]; return json.loads(b[20:20+n]),b[28+n:]
out,main,*parts=sys.argv[1:]; J,B=rd(main); B=bytearray(B); names={n.get('name'):i for i,n in enumerate(J['nodes'])}; sk=J['skins'][0]['joints']
import numpy as np
print('buffers',len(J['buffers']),[k for k in J]); 
for f in parts:
    g,b=rd(f); off=len(B); B+=b; bv=len(J['bufferViews']); ac=len(J['accessors']); mt=len(J['materials'])
    tx=len(J.get('textures',[])); im=len(J.get('images',[])); sm=len(J.get('samplers',[]))
    for v in g['bufferViews']: J['bufferViews'].append({**v,'buffer':0,'byteOffset':v.get('byteOffset',0)+off})
    for a in g['accessors']: J['accessors'].append({**a,**({'bufferView':a['bufferView']+bv} if 'bufferView' in a else {})})
    def fix(o):
        if isinstance(o,dict): return {k:(v+tx if k=='index' else fix(v)) for k,v in o.items()}
        return [fix(x) for x in o] if isinstance(o,list) else o
    for m in g['materials']: J['materials'].append(fix(m))
    for t in g.get('textures',[]): J['textures'].append({**t,**({'source':t['source']+im} if 'source' in t else {}),**({'sampler':t['sampler']+sm} if 'sampler' in t else {})})
    J.setdefault('images',[]).extend(g.get('images',[])); J.setdefault('samplers',[]).extend(g.get('samplers',[]))
    js=[g['nodes'][i].get('name') for i in g['skins'][0]['joints']]; mp=np.array([sk.index(names[x]) if x in names and names[x] in sk else 0 for x in js]); print(f,js,mp)
    done=set()
    for m in g['meshes']:
        for p in m['primitives']:
            q={**p,'attributes':{k:v+ac for k,v in p['attributes'].items()},'indices':p['indices']+ac,'material':p['material']+mt}; q.pop('targets',None)
            a=J['accessors'][q['attributes']['JOINTS_0']]
            if q['attributes']['JOINTS_0'] not in done:
                done.add(q['attributes']['JOINTS_0']); v=J['bufferViews'][a['bufferView']]; o=v['byteOffset']+a.get('byteOffset',0); st=v.get('byteStride',4 if a['componentType']==5121 else 8); dt='u1' if a['componentType']==5121 else '<u2'
                for i in range(a['count']):
                    x=np.frombuffer(bytes(B[o+i*st:o+i*st+4*np.dtype(dt).itemsize]),dt); B[o+i*st:o+i*st+4*np.dtype(dt).itemsize]=mp[np.minimum(x,len(mp)-1)].astype(dt).tobytes()
            J['meshes'][0]['primitives'].append(q)
while len(B)%4: B.append(0)
J['buffers']=[{'byteLength':len(B)}]; j=json.dumps(J).encode(); j+=b' '*(-len(j)%4)
open(out,'wb').write(struct.pack('<III',0x46546C67,2,28+len(j)+len(B))+struct.pack('<II',len(j),0x4E4F534A)+j+struct.pack('<II',len(B),0x4E4942)+bytes(B))

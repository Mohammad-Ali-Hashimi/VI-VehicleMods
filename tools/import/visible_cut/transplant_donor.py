"""All groups into the donor's three models. Usage: DONOR=<folder> transplant_donor.py <stock near export> <stock mid export> <stock far export>
(folders holding the models' own, raw exports; the mid one with every level). Run where the g_* folders are; writes out/.

What transplant.sh is for the '72 Tulip, with the slots read from donor.json. Every other part is emptied. Looks come from
stock vertices picked by material number (looks.py), or by donor.json "looks" where that picks a poor one."""
import json,os,subprocess,sys,donor,numpy as np
from looks import Looks,mat
from glaze import glaze
J=donor.J; HI,MID,FAR=sys.argv[1:4]; TG=os.path.join(donor.HERE,'..','transplant_groups.py'); os.makedirs('out',exist_ok=True)
LEDS={p:n if isinstance(n,list) else [n,n] for p,n in J['leds'].items()}   # groups, sections
SPOT={}; put_=('int_a','int_b','int_c','int_d'); CABIN=('idash','ilow','iseat','iseatb','icarpet','iroof','imetal','itrim','iwheel')
def run(src,stem,groups,dst,bone,rules):
    r=subprocess.run([sys.executable,TG,src,stem,groups,dst,bone,*rules],capture_output=True,text=True); open(f't_{groups}.txt','w').write(r.stdout+r.stderr)
    if r.returncode: sys.exit(f'{groups}: '+(r.stdout+r.stderr)[-900:])
    print(groups,'\n'.join(l for l in r.stdout.splitlines() if l.startswith('put') or 'not one' in l or 'no ' in l.lower()),sep='\n')
def meshes(src,stem): return [len(m['primitives']) for m in json.load(open(f'{src}/{stem}.gltf'))['meshes']]
def looks(folder,stem,near):
    L=Looks(folder,stem); body=[near[k] for k in('trimdoor','trim_b','trim_a','trim_c') if k in near]; lens=[near[k] for k in('lens_r','lens_t','lens_f') if k in near]; f=L.find
    r=dict(paint=f([near['paint']],[4,5,1,0],['bodyshell','bonnet']),plastic=f(body,[7],['mirrorglass']),black=f(body[1:],[7]),bulb=f([near['lamps']],[23,11],['headlight_l','indicator_l','taillight_l']),led=f([near['lamps']],J.get('led',[11]),['taillight_l','brakelight']),
           lens=L.lens(lens,True,['taillight','brakelight']),clear=L.lens(lens,False,['headlight','indicator']),int_a=f([near['int_a']],[44,46,45,47,43,7],['steering','interior','seat']),int_b=f([near['int_b']],[44,46,45,47,43,7],['doorcard','door_']),
           tyre=f(body,[30],['door_dside_f','chassis']),chrome=f(body,[12,31],['door_dside_f']),mirror=f(body+[near.get('paintdoor',near['paint'])],[34,12,31],['mirrorglass','mirror_glass']),steel=f(body,[31,17],['chassis']),pipe=f(body,[17,31],['exhaust']))
    # pictures lie on the material number donor.json names for them (enamel, on which a badge's color shows), or look like plastic and like their slot
    for k,p in(('badge',r['plastic']),('screen',None)):
        a=J.get('atlas',{}).get(k,{}).get('material')
        if k in near: r[k]=f([near[k]],[a]) if a else p or f'{near[k]}:>-5'
    # the cabin's materials (cut.py, CABIN), by what stock cars wear where: 42 the wheel's rim, 44 the dashboard and the door tops, 46 and 47 the seats,
    # 178 and 48 the floor (49 was black in the game), 184 the headlining, 57 metal, 41 the inlays, 204 and 207 the hard plastic below
    same=lambda p:'4AA38282' in json.dumps(L.g['materials'][p['material']]); cab=body+[near[k] for k in('int_a','int_b','int_c','int_d') if k in near]; cab+=[f'{m}.{p}' for m in range(3) for p,q in enumerate(L.g['meshes'][m]['primitives']) if same(q) and f'{m}.{p}' not in cab]
    for k,l_,b_ in(('idash',[44,45,43],['interior']),('ilow',[204,207,205,44],['doorcard','interior']),('iseat',[46,45,44],['seat']),('iseatb',[47,46,44],['seat']),('icarpet',[178,48,49,53,205],['interior']),('iroof',[184,52,44],['interior']),('imetal',[57,44],['interior']),('itrim',[41,40,44],['interior']),('iwheel',[42,43,44],['steering'])): r[k]=f(cab,l_,b_)
    for k in[k for k in put_ if k in near]: SPOT[stem,k]=L.spot(near[k])
    r['ledm']=r['led']; r.update(J.get('looks',{})); return r
def lit_sections(near,ends):
    """The sections that the stock lamp of these bones has geometry on. The game may have more of them, numbered on, which nothing shows"""
    L=Looks(HI,st(J['models']['hi'])); m,p=map(int,near['lamps'].split('.')); A=L.g['meshes'][m]['primitives'][p]['attributes']; b=L.part(near['lamps'])[0]
    u=L.read(A[max(k for k in A if k.startswith('TEXCOORD_'))])[:,0].round(4); s=[set(u[b==x]) for x in ends if (b==x).any()]; return np.array(sorted(set.intersection(*s) or set.union(*s))) if s else np.array([])
def level(src,stem,groups,dst,put,near,ms,K):
    """put: this level's slots; near: the most detailed level's, still stock, which the looks K are read from"""
    first=put is near; put={g:s for g,s in put.items() if os.path.exists(f'{groups}/{g}.npz')}      # a slot the cut left empty is emptied
    prims=meshes(src,stem); used={tuple(map(int,s.split('.'))) for s in put.values()}; lamp=near['lamps']
    r=[f'put={s}:{g}' for g,s in put.items()]+['empty='+','.join(f'{m}.{p}' for m in ms for p in range(prims[m]) if (m,p) not in used)]
    r+=[f"style={put[g]}:{K['paint']}" for g in('paint','paintdoor') if g in put]+[f"style={put[g]}:{K['plastic']}" for g in('trim_a','trim_b','trim_c','trimdoor','under') if g in put]+([f"tag=paint:{K['paint']}"]+[f"tag={t}:{K['plastic']}" for t in('gloss','black')] if J.get('paint_share') else [])
    r+=[f"style={put['glass']}:{near['glass']}:>-5",f"bonestyle=glass:{near['glass']}",f"style={put['lamps']}:{K['bulb']}"]+([f'bonestyle=lamp:{lamp}:{mat(23)}'] if mat(23) in K['bulb'] else [])
    for pre,n in LEDS.items():
        have=lit_sections(S['hi'],sorted({q['to'].partition('@')[2].replace('{s}',s) for q in J['lamps']+[{'to':J.get('mirror_strip',{}).get('finish','')[:-2]+'@indicator_{s}m'}] if q['to'].startswith(pre+'@') for s in 'lr'})) if pre not in J.get('own_sections',[]) else []
        for k in range(n[0]):
            u=((k+.5)/n[0]*n[1]//1+.5)/n[1]; u=float(have[np.abs(have-u).argmin()]) if len(have) else u; r+=[f'tag={pre}{k:02d}:{K["led"]}',f'section={pre}{k:02d}:{u:.4f}']
    # turn signals are bulbs, as on the FR36: a reflector (11) blinks too faintly to be seen by day (2026-12-24)
    ts=sorted({q['to'].partition('@')[0] for q in J['lamps'] if q['to'].partition('@')[2].startswith('indicator_') and 'glass' not in q['to']}|{J.get('mirror_strip',{}).get('finish','')[:-2]}-{''}); ts=[f'{t}{k:02d}' for t in ts for k in range(LEDS.get(t,[0,0])[0])]
    if ts: r+=[f"material={','.join(ts)}:23"]
    r+=[f'tag=ledm:{K["ledm"]}',f"tag=lensclear:{K['clear']}",*[f"style={put[g]}:{K[k]}" for g,k in(('lens_r','lens'),('lens_t','lens'),('lens_f','clear')) if g in put]]
    r+=[f"style={put['int_a']}:{K['int_a']}",f"style={put['int_b']}:{K['int_b']}",f"tag=int:{K['int_a']}"]+[f"style={put[g]}:{K['int_a']}" for g in put if g in('int_c','int_d')]+[f'tag={t}:{K[t]}' for t in('tyre','chrome','mirror','steel')]+[f"tag=steel@b.{b}:{K['pipe']}" for b in("bodyshell","bumper_r")]
    r+=[f"tag=chrome@b.door_{s}_f:{K['plastic']}" for s in('dside','pside')]
    r+=[f'tag={t}:{K[t]}' for t in CABIN]+[f"tag=iglass:{K['plastic']}",'uv=iglass:0.0010,0.9993']+['uv='+','.join(CABIN)+':0.0010,0.9993']+[f'slotuv={put[k]}:'+','.join((*CABIN,'iglass'))+':%.4f,%.4f'%tuple(SPOT[stem,k]) for k in put_ if k in put]+['grain='+','.join(CABIN)+':.15']
    # plain finishes on plain spots of the texture, a lamp on the middle of the picture of a bulb or an LED
    at=J.get('lamp_uv',{})      # a finish on the spot the stock lamp of that bone has: {"ledr": [u, v]}
    r+=['uv=gloss,black,steel,chrome,mirror,tyre:0.0010,0.9993','uv=paint:0.0006,0.9997','uv=lamp:0.183,0.365']+['uv='+','.join(f'{pre}{k:02d}' for k in range(n[0]))+':%.4f,%.4f'%tuple(at.get(pre,(.7809,.5311))) for pre,n in LEDS.items()]
    # the mid model may number its lamps' bones in one byte: lamps past 255 (the Drafter's tail lamps) then lie in a slot with a shader that only glows
    if 'lamps_t' in put: r+=[f"style={put['lamps_t']}:{near['lamps_t']}:bone:taillight_l"]
    if 'badge' in put: r+=[f"style={put['badge']}:{K['badge']}",f"tileuv={put['badge']}"]      # atlas.py's pictures
    if 'mesh' in put: r+=[f"style={put['mesh']}:{near['mesh']}:>-5",f"tileuv={put['mesh']}"]      # as that slot's stock parts look, with the group's UVs
    if 'screen' in put: r+=[f"style={put['screen']}:{K['screen']}",f"tileuv={put['screen']}"]
    run(src,stem,groups,dst,'bodyshell',r); glaze(Looks(src,stem) if first else Looks(MID,stem),near['glass'],dst,stem,put['glass'])
h,m,f=(J['models'][k] for k in('hi','mid','far')); st=lambda n:n.split('.')[0]; S=J['slots']
K={w:looks(d,st(J['models'][w]),S[w]) for w,d in(('hi',HI),('mid',MID))}; print(json.dumps(K,indent=1))
level(HI,st(h),'g_hi',f'out/{h}',S['hi'],S['hi'],range(3),K['hi'])
level(MID,st(m),'g_l1','out/m0',S['l1'],S['mid'],range(3,6),K['mid'])      # the looks of level 1 come from level 0, so that goes first
level('out/m0',st(m),'g_mid',f'out/{m}',S['mid'],S['mid'],range(3),K['mid'])
B,L,G=(J['far_slots'][k] for k in('body','lens','glass'))     # the far model's parts: body with wheels, lamp glass, windows
fs=st(f); F=Looks(FAR,fs); prims=meshes(FAR,fs); far=lambda n,*bones:F.find([B],n,bones); used={tuple(map(int,x.split('.'))) for x in(B,L,G)}; rest=[f'{m}.{p}' for m,n in enumerate(prims) for p in range(n) if (m,p) not in used]
run(FAR,fs,'g_low',f'out/{f}','chassis',[f'put={B}:body',f'put={L}:lens',f'put={G}:glass']+(['empty='+','.join(rest)] if rest else [])+[f'tag=paint:{far([1,0,2],"bonnet")}',f'tag=gloss:{far([7,35,30],"chassis")}',f'tag=black:{far([7,35,30],"chassis")}',f'tag=tyre:{far([35,30],"wheel_lf")}',f'tag=steel:{far([244,31,12],"wheel_lf")}',f'style={L}:{F.lens([L],not J.get("far_front_glass",True),["headlight"])}',f'bonestyle=lens:{L}:COLOR_1.0>0.045',f'style={G}:{G}:>-5',f'bonestyle=glass:{G}','uv=paint:0.0006,0.9997'])

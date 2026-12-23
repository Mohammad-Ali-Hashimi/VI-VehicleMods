"""All groups into the donor's three models. Usage: DONOR=<folder> transplant_donor.py <stock near export> <stock mid export> <stock far export>
(folders holding the models' own, raw exports; the mid one with every level). Run where the g_* folders are; writes out/.

What transplant.sh is for the '72 Tulip, with the slots read from donor.json. Every other part is emptied. Looks come from
stock vertices picked by bone and material number (COLOR_0's last lane * 255, docs/vehicle-format.md)."""
import json,os,subprocess,sys,donor
J=donor.J; HI,MID,FAR=sys.argv[1:4]; TG=os.path.join(donor.HERE,'..','transplant_groups.py'); os.makedirs('out',exist_ok=True)
mat=lambda n:f'COLOR_0.3>{(n-.5)/255:.4f}&COLOR_0.3<{(n+.5)/255:.4f}'
CLEAN='COLOR_0.0<0.05&COLOR_0.1<0.05&COLOR_0.2<0.05'
def run(src,stem,groups,dst,bone,rules):
    r=subprocess.run([sys.executable,TG,src,stem,groups,dst,bone,*rules],capture_output=True,text=True); open(f't_{groups}.txt','w').write(r.stdout+r.stderr)
    if r.returncode: sys.exit(f'{groups}: '+(r.stdout+r.stderr)[-900:])
    print(groups,'\n'.join(l for l in r.stdout.splitlines() if l.startswith('put') or 'not one' in l or 'no ' in l.lower()),sep='\n')
def meshes(src,stem): return [len(m['primitives']) for m in json.load(open(f'{src}/{stem}.gltf'))['meshes']]
def level(src,stem,groups,dst,put,near,ms):
    """put: this level's slots; near: the most detailed level's, still stock, which the looks are read from"""
    prims=meshes(src,stem); used={tuple(map(int,s.split('.'))) for s in put.values()}
    doors,trim,lamp=near['trimdoor'],near['trim_b'],near['lamps']; plastic=f'{doors}:bone:mirrorglass_l&{mat(7)}'; bulb=mat(23)
    r=[f'put={s}:{g}' for g,s in put.items()]+['empty='+','.join(f'{m}.{p}' for m in ms for p in range(prims[m]) if (m,p) not in used)]
    r+=[f"style={put[g]}:{near['paint']}:>0.9" for g in('paint','paintdoor')]+[f'style={put[g]}:{plastic}' for g in('trim_a','trim_b','trimdoor')]
    r+=[f"style={put['glass']}:{near['glass']}:>-5",f"bonestyle=glass:{near['glass']}",f"style={put['lamps']}:{lamp}:>-5&{bulb}",f'bonestyle=lamp:{lamp}:{bulb}']
    for pre,n in(('led',21),('ledb',12)):
        for k in range(n): r+=[f'tag={pre}{k:02d}:{lamp}:bone:taillight_l&{mat(11)}',f'section={pre}{k:02d}:{(k+.5)/n:.4f}']
    r+=[f'bonestyle=ledm:{lamp}',f"tag=lensclear:{near['lens_r']}:bone:headlight_l_glass&COLOR_1.0<0.02&COLOR_0.2<0.1",f"style={put['lens_r']}:{near['lens_r']}:bone:taillight_l_glass&COLOR_1.0>0.045",f"style={put['lens_f']}:{near['lens_r']}:bone:headlight_l_glass&COLOR_1.0<0.02&COLOR_0.2<0.1"]
    r+=[f"style={put['int_a']}:{near['int_a']}:bone:steeringcolumn&{mat(44)}&{CLEAN}",f"style={put['int_b']}:{near['int_b']}:bone:doorcard_dside_f&{mat(44)}&{CLEAN}",f"tag=int:{near['int_a']}:bone:steeringcolumn&{mat(44)}&{CLEAN}"]
    r+=[f'tag=tyre:{doors}:bone:door_dside_f&{mat(30)}&{CLEAN}',f'tag=chrome:{doors}:bone:door_dside_f&{mat(12)}&{CLEAN}',f'tag=mirror:{doors}:bone:mirrorglass_l&{mat(34)}',f'tag=steel:{trim}:bone:chassis&{mat(31)}&{CLEAN}',f'tag=steel@b.bodyshell:{trim}:bone:exhaust_pipe_lr&{mat(17)}&{CLEAN}']
    r+=[f'tag=chrome@b.door_{s}_f:{plastic}' for s in('dside','pside')]
    # plain finishes on plain spots of the texture, a lamp on the middle of the picture of a bulb or an LED
    r+=['uv=gloss,black,steel,chrome,mirror,tyre:0.0010,0.9993','uv=paint:0.0006,0.9997','uv=lamp:0.183,0.365','uv='+','.join([f'led{k:02d}' for k in range(21)]+[f'ledb{k:02d}' for k in range(12)])+':0.7809,0.5311']
    if 'badge' in put: r+=[f"style={put['badge']}:{plastic}",f"ownuv={put['badge']}:1,1,0,0"]      # badge_atlas.py's map
    for k in('mesh','screen'):
        if k in put: r+=[f"style={put[k]}:{near[k]}:>-5",f'tileuv={put[k]}']      # as that slot's stock parts look, with the group's UVs
    run(src,stem,groups,dst,'bodyshell',r)
h,m,f=(J['models'][k] for k in('hi','mid','far')); st=lambda n:n.split('.')[0]; S=J['slots']
level(HI,st(h),'g_hi',f'out/{h}',S['hi'],S['hi'],range(3))
level(MID,st(m),'g_l1','out/m0',S['l1'],S['mid'],range(3,6))      # the looks of level 1 come from level 0, so that goes first
level('out/m0',st(m),'g_mid',f'out/{m}',S['mid'],S['mid'],range(3))
B,L,G='0.0','0.1','0.2'     # the far model's three parts: body with wheels, lamp glass, windows
run(FAR,f,'g_low',f'out/{f}','chassis',[f'put={B}:body',f'put={L}:lens',f'put={G}:glass',f'tag=paint:{B}:bone:bonnet&{mat(1)}',f'tag=gloss:{B}:bone:chassis&{mat(7)}',f'tag=black:{B}:bone:chassis&{mat(7)}',f'tag=tyre:{B}:bone:wheel_lf&{mat(35)}',f'tag=steel:{B}:bone:wheel_lf&{mat(244)}',f'style={L}:{L}:bone:headlight_l_glass&COLOR_1.0<0.02',f'bonestyle=lens:{L}:COLOR_1.0>0.045',f'style={G}:{G}:>-5',f'bonestyle=glass:{G}','uv=paint:0.0006,0.9997'])

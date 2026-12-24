"""Measure a stock car and fill its donor folder. Usage: make_donor.py <donor folder> <stock near export> <stock mid export> <stock far export>
(raw exports, the mid one with every level: VIMOD_RAW=1 VIMOD_EVERY_LOD=1).

Write donor.json by hand first, with what only a person can decide: "about", "name" (the car's number in the registry), "wheelbase" (the one the cut
is made at, see cars/<car>.py: its limits hold for that size), "slots" (which stock part holds which group, per level; `mesh.primitive` of the
exports), "far_slots", "lamps", "leds", "looks", "rims", "atlas", "pictures", and
"budget": {"wheel": {"hi": [..], "mid": [..]}, "spill": {"hi": [v, t], "mid": [..]}, "mesh": [textures of the source car's grilles]}.
This adds what can be measured: scale and place, wheels, room, second level, far model, models, and writes budget_hi/mid/low.json, bones.json (bones
past 255, slots that number bones in one byte, and moving parts' bones each slot's model does not have) and lampbones.json. Run again after a change."""
import json,os,sys,numpy as np
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[os.path.join(HERE,'..'),os.path.join(HERE,'..','..','research')]
import vehfmt
from move_bones import worlds
ONLY='--sizes' in sys.argv; D,*src=[a for a in sys.argv[1:] if a!='--sizes']; p=lambda n:os.path.join(D,n); J=json.load(open(p('donor.json'))); B=J.get('budget'); S=J['slots']
car=dict(zip(('hi','mid','far'),map(vehfmt.load,src))); geo={l:{f'{i}.{g.index}':(m,g) for i,m in enumerate(c.models) for g in m.geometries} for l,c in car.items()}
J['models']={l:os.path.basename(s.rstrip('/')) for l,s in zip(('hi','mid','far'),src)}
size=lambda l,s:[geo[l][s][1].count,len(geo[l][s][1].triangles)]; room=lambda l,s:len(geo[l][s][1].index_data)
def on(c,m,g):
    """The bone of every vertex"""
    j=g.joints() if 20 in g.channels else None; f=c.palette_map(m); w=vehfmt.u32(g.index_data,0)
    if j is None: return np.full(g.count,c.bone_name(w>>17&0xfff))
    j=j[:,0]&0xfff; names={b:c.bone_name(f(int(b))) for b in np.unique(j)}; return np.array([names[b] for b in j])
J['most']={l:{n:size('hi' if l=='hi' else 'mid',s) for n,s in S[l].items()} for l in('hi','mid','l1')}
if ONLY:      # an older donor, set up by hand: the sizes of its slots alone
    J['room']={**J['room'],**{l:{n:room('hi' if l=='hi' else 'mid',s) for n,s in S[l].items()} for l in('hi','mid','l1')}}; json.dump(J,open(p('donor.json'),'w'),indent=1); sys.exit()
far=car['far']; at={b.name:w[1] for b,w in zip(far.bones,worlds(far.bones,[np.array(b.translation,float) for b in far.bones]))}
wb=float(at['wheel_lf'][1]-at['wheel_lr'][1]); mid=(at['wheel_lf']+at['wheel_lr'])/2; fr=np.array(J.setdefault('from',[0,-.003,-.0525])); to=np.array([0,mid[1],mid[2]+J.get('lift',0.)])      # "lift": the body higher or lower over the donor's wheels
k=J['scale']=wb/J.setdefault('wheelbase',round(wb,5)); J.setdefault('sx',1.); J['to']=to.round(5).tolist()      # one size of cut, one set of limits: the donor's size comes last
m,g=geo['far'][J['far_slots']['body']]; P,b=g.positions(),on(far,m,g); J['wheels'],J['wheel_bones']={},{}
for c in('lf','rf','lr','rr'):
    w=at['wheel_'+c]; q=P[b=='wheel_l'+c[1]]-at['wheel_l'+c[1]]; r=float(np.hypot(q[:,1],q[:,2]).max()); x=(w-to)/k+fr
    J['wheels']['wheel_'+c]=x.round(4).tolist()+[round(r/k,4)]; J['wheel_bones'][c]=x[:2].round(4).tolist()
J['l1']={n:size('mid',s) for n,s in S['l1'].items()}; J['far']={n:size('far',J['far_slots'][n]) for n in('body','glass')}
J['room']={l:{n:room('hi' if l=='hi' else 'mid',s) for n,s in S[l].items()} for l in('hi','mid','l1')}; J['room']['low']={n:room('far',s) for n,s in J['far_slots'].items()}
GROUPS={'paint':['paint','paintdoor'] if not J.get('paint_share') else ['paint'],'trim':['trim_a','trim_b','trim_c','trimdoor']+(['paintdoor'] if J.get('paint_share') else []),'int':['int_a','int_b','int_c','int_d'],'glass':['glass'],'lamps':['lamps','lamps_t'],'lens_r':['lens_r','lens_t'],'lens_f':['lens_f']}
for l in('hi','mid'):
    out={'wheel':B['wheel'][l],'groups':{n:[[s,*(int(x*.985) for x in size(l,S[l][s]))] for s in ss if s in S[l]] for n,ss in GROUPS.items()},'spill':B['spill'][l],'door_spill':B.get('door_spill',{}).get(l,[0,0])}
    for s,cap in B.get('cap',{}).get(l,{}).items():
        for q in sum(out['groups'].values(),[]):
            if q[0]==s: q[1:]=[min(a,c) for a,c in zip(q[1:],cap)]
    out.update({s:{'slot':[s,*(int(x*.985) if s!='screen' else x for x in size(l,S[l][s]))]} for s in('badge','screen','mesh') if s in S[l]})
    if 'mesh' in out and B.get('mesh'): out['mesh']['textures']=B['mesh']
    json.dump(out,open(p(f'budget_{l}.json'),'w'))
F=J['far_slots']; json.dump({'wheel':[.02,.03],'groups':{'paint+trim+int':[['body',*size('far',F['body'])]],'glass':[['glass',*size('far',F['glass'])]],'lens_r':[['lens',*size('far',F['lens'])]]}},open(p('budget_low.json'),'w'))
MOVE=[n for n in(x.name for x in car['hi'].bones) if n in('boot','bonnet','steeringwheel','bumper_f','bumper_r','wing_lf','wing_rf','wing_l','wing_r','wiper_arm_lf','wiper_blade_lf','wiper_arm_rf','wiper_blade_rf') or n.startswith(('door_dside','door_pside'))]
byte={}; none={}; back={}; [back.setdefault(v,[]).append(k) for k,v in J.get('rename',{}).items()]; cutname=lambda names:sum((back.get(n,[n]) for n in names),[])      # bones.json speaks the cut's names
for l in('hi','mid','l1'):
    c=car['hi' if l=='hi' else 'mid']; G=geo['hi' if l=='hi' else 'mid']; byte[l]=[]; none[l]={}
    for s,n in S[l].items():
        m,g=G[n]
        if 20 not in g.channels or g.channels[20].code==0x3e: byte[l].append(s)
        have=set().union(*(set(on(c,m,x)) for x in m.geometries)); none[l][s]=sorted(cutname(x for x in MOVE if x not in have and x+'_mesh' not in have))
json.dump({'far_bones':cutname(b.name for b in car['hi'].bones if b.index>255),**byte,'none':none},open(p('bones.json'),'w'))
json.dump([b.name for b in car['hi'].bones if ('light' in b.name or 'indicator' in b.name or b.name.startswith('marker')) and 'glass' not in b.name and 'case' not in b.name and 'parent' not in b.name],open(p('lampbones.json'),'w'))
json.dump(J,open(p('donor.json'),'w'),indent=1); print(D,'scale',round(k,4),'wheelbase',round(wb,3),'x wheels',J['wheel_bones']); print({l:byte[l] for l in byte})
for l in('hi','mid'): print(l,json.load(open(p(f'budget_{l}.json')))['groups'])

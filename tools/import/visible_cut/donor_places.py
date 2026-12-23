"""Where the donor's bones go on the new car, for place_bones.py. Usage: DONOR=<folder> donor_places.py <stock near export> <out.json>
Run after donor_lamps.py and to_donor.py. Lamps go to the middle of their own geometry, handles, exhausts and the steering wheel to
the source car's, and the seats along with the steering wheel: the driver is posed by the seat and reaches for the wheel, so the
two keep the distance they have in the donor (on m340i_intruder only the wheel had moved: hands through roof and windscreen)."""
import json,os,sys,numpy as np,donor
from looks import Looks
J=donor.J; k,a,b=J['scale'],np.array(J['from']),np.array(J['to']); d,out=sys.argv[1:3]; stem=os.path.basename(d.rstrip('/')).split('.')[0]; L=Looks(d,stem)
M=L.read(L.g['skins'][0]['inverseBindMatrices']).reshape(-1,4,4).transpose(0,2,1); at={str(n):np.linalg.inv(m)[:3,3] for n,m in zip(L.j,M)}
A=json.load(open('g_hi/anchors.json')); P={}
for n,s in json.load(open('sections.json')).items():
    if n in at: P[n]=(np.mean(list(s.values()),0)-a)*k+b
H=A.get('marks',{}); used={n:v for n,v in H.items() if n in at and n.startswith(('handle_','exhaust'))}
for n,v in used.items(): P[n]=np.array(v)
if 'exhaust_2' in P and 'exhaust_4' in H: P['exhaust_2']=np.array(H['exhaust_4'])      # one on each side
if 'exhaust_2' in P and 'exhaust_3' in H and 'exhaust_4' not in H: P['exhaust_2']=np.array(H['exhaust_3'])
w=np.array(A['hinges']['steeringwheel']); P['steeringwheel']=w; by=w-at['steeringwheel']
for s,sg in(('dside',1),('pside',-1)):
    if f'seat_{s}_f' in at: P[f'seat_{s}_f']=at[f'seat_{s}_f']+by*[sg,1,1]
    if f'seat_{s}_r' in at: P[f'seat_{s}_r']=at[f'seat_{s}_r']+[0,by[1]/2,by[2]]
pl=np.array(A['plate_r'])
for n,x in(('platelight',-.08 if 'platelight1' in at else 0.),('platelight1',.08)):
    if n in at: P[n]=np.array([x,pl[1]-.03,pl[2]+.09])     # above and behind the plate: soft, not a spot on it (m340i_v11)
for n in at:
    if n.startswith(('interiorlight','int_fixlight')) and '_glass' not in n: P[n]=at[n]+[0,by[1],by[2]]
P.update({n:np.array(v) for n,v in J.get('places',{}).items()}); P={n:np.round(v,4).tolist() for n,v in P.items()}
json.dump(P,open(out,'w'),indent=1); print(len(P),'places; steering wheel moved',by.round(3).tolist())

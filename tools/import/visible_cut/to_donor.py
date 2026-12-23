"""Move finished groups from the frame the cut is made in to the donor's own: scale and offset from donor.json, bones renamed.
Once per folder. Usage: DONOR=<folder> to_donor.py <groups dir> ..."""
import sys,os,json,numpy as np,donor
J=donor.J; k,a,b=J['scale'],np.array(J['from']),np.array(J['to']); f=lambda p:(np.asarray(p,float)-a)*k+b
for d in sys.argv[1:]:
    done=f'{d}/in_donor_frame'
    if os.path.exists(done): print(d,'was moved before'); continue
    for n in sorted(os.listdir(d)):
        if not n.endswith('.npz'): continue
        z=dict(np.load(f'{d}/{n}')); z['pos']=f(z['pos']).astype(np.float32); t=[]
        for x in z['tags']:
            m,_,bone=str(x).partition('@b.'); t.append(f"{m}@b.{J.get('rename',{}).get(bone,bone)}" if bone else m)
        z['tags']=np.array(t); np.savez(f'{d}/{n}',**z)
    p=f'{d}/anchors.json'
    if os.path.exists(p):
        A=json.load(open(p)); A['plate_r']=f(A['plate_r']).tolist(); A['body_rear_y']=float(f([0,A['body_rear_y'],0])[1])
        for g in[g for g in('hinges','lamps','marks') if g in A]: A[g]={n:f(v).tolist() for n,v in A[g].items()}
        json.dump(A,open(p,'w'),indent=1)
    open(done,'w').write('done\n'); print(d,'moved')

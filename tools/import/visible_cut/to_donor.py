"""Move finished groups from the frame the cut is made in to the donor's own: scale and offset from donor.json, bones renamed.
A bonnet's paint goes to the bone `bonnet_mesh`, as on stock cars: with a mod-shop bonnet fitted (some spawn with one) the game hides that bone and
draws the shop's part. On `bonnet` itself ours stayed and showed through the other (M340i and M4, 2026-12-24). See fill_parts.py.
Once per folder. Usage: DONOR=<folder> to_donor.py <groups dir> ..."""
import sys,os,json,numpy as np,donor
J=donor.J; k,a,b=J['scale'],np.array(J['from']),np.array(J['to']); f=lambda p:(np.asarray(p,float)-a)*k+b
def warp(p,bone):
    """Wheel arches made wider where the donor's tyre is bigger than the car's own: donor.json "arches", in the donor's frame: the wheel's middle
    (y, z), the radius the arch has, how far to push it out, over how much body that fades away"""
    s=lambda x:np.clip(x,0,1)**2*(3-2*np.clip(x,0,1)); p=p.copy()
    for A in J.get('arches',[]):
        q=p[:,1:]-A['at']; d=np.maximum(np.linalg.norm(q,axis=1),1e-6); w=s((A['lip']+A['fade']-d)/A['fade'])*s((q[:,1]/d+.1)/.5)*s((np.abs(p[:,0])-.55)/.15)*(d>.5*A['lip'])
        w*=~np.char.startswith(bone,'wheel'); p[:,1:]+=q/d[:,None]*(A['push']*w)[:,None]
    return p
for d in sys.argv[1:]:
    done=f'{d}/in_donor_frame'
    if os.path.exists(done): print(d,'was moved before'); continue
    for n in sorted(os.listdir(d)):
        if not n.endswith('.npz'): continue
        z=dict(np.load(f'{d}/{n}')); z['pos']=warp(f(z['pos']),np.array([str(x).partition('@b.')[2] for x in z['tags']])[z['tag']]).astype(np.float32); t=[]
        for x in z['tags']:
            m,_,bone=str(x).partition('@b.'); bone='bonnet_mesh' if (m,bone)==('paint','bonnet') else bone; t.append(f"{m}@b.{J.get('rename',{}).get(bone,bone)}" if bone else m)
        z['tags']=np.array(t); np.savez(f'{d}/{n}',**z)
    p=f'{d}/anchors.json'
    if os.path.exists(p):
        A=json.load(open(p)); A['plate_r']=f(A['plate_r']).tolist(); A['body_rear_y']=float(f([0,A['body_rear_y'],0])[1])
        for g in[g for g in('hinges','lamps','marks') if g in A]: A[g]={n:f(v).tolist() for n,v in A[g].items()}
        json.dump(A,open(p,'w'),indent=1)
    open(done,'w').write('done\n'); print(d,'moved')

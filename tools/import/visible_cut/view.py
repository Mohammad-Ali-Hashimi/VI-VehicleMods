"""Render cut groups. view.py <dir> <out.jpg> [parts...]"""
import sys; from car import *
COL={'tyre':(.09,.09,.09),'paint':(.35,.5,.75),'black':(.10,.10,.10),'gloss':(.05,.05,.07),'steel':(.55,.55,.58),'chrome':(.85,.85,.88),'int':(.35,.28,.24),'lamp':(1,.9,.6),'lens':(.8,.15,.1),'glass':(.3,.45,.5),'iglass':(.02,.02,.05),'idash':(.13,.13,.14),'ilow':(.2,.19,.18),'iseat':(.62,.45,.33),'iseatb':(.32,.2,.16),'icarpet':(.24,.26,.3),'iroof':(.66,.65,.62),'imetal':(.8,.8,.83),'itrim':(.3,.17,.08),'iwheel':(.08,.08,.08),'lensred':(.7,.1,.08),'lensclear':(.8,.85,.9),'mesh':(.02,.02,.02),'badge':(.9,.9,1),'screen':(.2,.6,.9)}
def load(d,skip=('glass',)):
    P=[];T=[];K=[];B=[];n=0
    for f in sorted(os.listdir(d)):
        if not f.endswith('.npz') or f[:-4] in skip: continue
        z=np.load(f'{d}/{f}'); t=z['idx'].astype(int); P.append(z['pos'].astype(float)); T.append(t+n); n+=len(z['pos'])
        tg=z['tags'][z['tag'][t[:,0]]]; K.append(np.array([COL.get(str(x).split('@')[0],(1,.9,.6)) for x in tg])); B.append(np.array([str(x).split('@b.')[1] for x in tg]))
    return np.concatenate(P),np.concatenate(T),np.concatenate(K),np.concatenate(B)
VV=[((4.2,5.2,1.6),(0,0,0)),((-4.2,-5.2,1.6),(0,0,0)),((6.5,0,.6),(0,0,0)),((0,-6.5,1.2),(0,0,0)),((0,6.5,.8),(0,0,0)),((.01,0,7.5),(0,0,0))]
if __name__=='__main__':
    P,T,K,B=load(sys.argv[1]); sheet([render(P,T,K,e,t,1000,560,26) for e,t in VV],2,sys.argv[2])
    # inside: the driver's view and doors-off views
    k=~np.char.startswith(B,'door_dside')
    sheet([render(P,T,K,(-.40,-.15,.66),(-.2,1,.45),900,560,80),render(P,T,K,(.3,-1.2,.75),(0,.6,.3),900,560,85),render(P,T[k],K[k],(-3,1.0,1.0),(0,-.2,.2),900,560,40),render(P,T,K,(-1.7,2.4,.9),(-.4,1.7,.2),900,560,40)],2,sys.argv[2].replace('.jpg','_in.jpg'))

"""Toyota Land Cruiser 200: which part of the car is what (see README.md, "Another car"). vis.py with PLATES=8A7A2BEF.
The donor's hatch has one red lamp, the third brake lamp: the lid's halves of the rear lamps are hung on it."""
cs=P[T].mean(1)-[sc[0],0,0]; lum=C.mean(1); ax=np.abs(cs[:,0]); has=np.isin; wide=np.abs(cen[:,0])*.94/SX[0]      # cs: middles in the source car's own frame, in metres
paint=(sh=='F9FB7331'); glass=sh=='7C98D207'; em=sh=='E515A6E7'; decal=sh=='FFE6FBEA'
# the bumpers come twice, in paint and in black at the same place: the paint stays
from scipy.spatial import cKDTree
b_=has(BN,['bumper_f','bumper_r']); dark=b_&(sh=='2A92AEE4')&(tx=='black'); c_=P[T].mean(1); twice=np.zeros(len(T),bool); twice[dark]=cKDTree(c_[b_&paint]).query(c_[dark])[0]<4e-4
print('bumper triangles that are there twice',int(twice.sum()),'of',int(dark.sum()))
drop=decal|twice|np.char.startswith(BN,'hub_')|has(BN,['baghal','st'])|(sh=='8A7A2BEF')
keep=seen&~drop&(area>1e-9)
side=np.where(cs[:,0]<0,'l','r').astype(object); n=len(T)
grp=np.full(n,'trim',object); fin=np.full(n,'black',object); bone=np.full(n,'bodyshell',object)
isdoor=np.char.startswith(PT,'door_'); bone[isdoor]=PT[isdoor]; bone[PT=='boot']='boot'; lid=PT=='boot'
out_=W('out')>0; fin[out_&(cs[:,2]>-.30)]='gloss'
box=(ax<.84)&(cs[:,1]>-2.5)&(cs[:,1]<.98)&(cs[:,2]>-.46)
INT=['salon','dashboard','dashboard2','seats','belts','backdoor','frontdoorleft','frontdoorright','doorbuttons','frontchrome','sssj','buttons','steeringwheelbuttons','steeringwheel','script_rt_dials_supergt']
inter=~paint&~glass&~em&box&((W('glass')==0)|has(tx,INT)); sw=BN=='steeringwheel'; inter|=sw&~glass
inter&=~has(tx,['frame','fram692e']); keep&=~((BN=='bodyshell')&has(tx,['frame','fram692e']))     # the ladder frame, in the file twice (dno_rama)
grp[inter]='int'; fin[inter]='int'; m=inter&~isdoor&~lid; bone[m]='Interior'; bone[sw]='steeringwheel'; keep&=~(sw&glass)
grp[paint]='paint'; fin[paint]='paint'
fin[has(tx,['bodchrom'])]='chrome'; fin[(tx=='fronchromfar')&~em&~inter]='chrome'
# the emblem in the grille: black on a black disc in the download, so in game there was none to be seen. PR 21 and 34 are the fields between its strokes
if not far:
    e_=((P[T][:,:,0]+.0395)/.099)**2+((P[T][:,:,2]-.0385)/.0635)**2; q=np.isin(PR,(35,38))&(e_.max(1)<1)&(P[T][:,:,1].min(1)>2.2); fin[q]='chrome'; print('emblem',int(q.sum()))
    q=lid&(PR==39)&(P[T][:,:,2].min(1)>.2); fin[q]='chrome'; print('emblem on the hatch',int(q.sum()))      # chrome like the lettering under it and the one in front
# ---- lamps
def lamp(q,f,b): grp[q]='lamps'; fin[q]=f; bone[q]=b[q] if isinstance(b,np.ndarray) else b
fin[em]='chrome'; DRL_TOP=.50
front=em&(cs[:,1]>1)
lamp(front&(np.char.startswith(BN,'headlight')|np.char.startswith(BN,'extralight')),'lamp','headlight_'+side)
lamp(front&np.char.startswith(BN,'headlight')&(cen[:,2]<DRL_TOP),'lampdrl','drlight_'+side+'f')     # the light bar under the projectors is the daylight, as on the M5
lamp(front&np.char.startswith(BN,'indicator_'),'lamp','indicator_'+side+'f'); lamp(front&(BN=='bumper_f'),'lamp','foglight_'+side+'f')
lamp(em&has(BN,['brakelight_l','brakelight_r']),'lamptail','taillight_'+side); lamp(em&np.char.startswith(BN,'indicator_')&(cs[:,1]<-1),'lamp','indicator_'+side+'r')
lamp(em&has(BN,['tailight_r','brakelight_m']),'lamplid','brakelight_m')
q=em&np.char.startswith(BN,'reversing'); bone[q]='boot'
# ---- glass. The rear lamps' outer glass is clear in the download, and the lamps looked like chrome in game: red as on the real car, but for the turn signal below
grp[glass]='glass'; fin[glass]='glass'
for a_,b in(('windscreen',)*2,('windscreen_r',)*2,('window_lf',)*2,('window_rf',)*2,('window_lr',)*2,('window_rr',)*2,('window_lm','window_quarter_lr'),('window_rm','window_quarter_rr')): bone[glass&(BN==a_)]=b
v=np.char.startswith(BN,'wind')
r=glass&~v&(cs[:,1]<-1.2); grp[r]='lens_r'; fin[r]=np.where((tx[r]=='glass full')&(cen[r,2]<.66),'lensclear','lens'); bone[r]='taillight_'+side[r]+'_glass'; bone[r&lid]='brakelight_m_glass'
q=r&(BN=='bumper_r'); fin[q]='lensred'; bone[q]='bumper_r'; keep&=~(q&(tx!='rearlights'))     # reflectors
REV=r&~lid&~q&(cen[:,2]<.621)&(tx!='glass full'); fin[REV]='lensclear'; bone[REV]='reversinglight_'+side[REV]+'_glass'
r=glass&~v&(cs[:,1]>1); grp[r]='lens_f'; fin[r]='lens'; bone[r]='headlight_'+side[r]+'_glass'; q=r&(BN=='bumper_f'); bone[q]='foglight_'+side[q]+'f_glass'
keep&=~(glass&~v&(cs[:,1]>=-1.2)&(cs[:,1]<=1))
PLATE=(sh=='8A7A2BEF')&(cs[:,1]<0)
WHEEL=[([0],'black'),([1],'steel')]; WHEEL_R=.417
def PANELS(ax,y,z): return {'bonnet':PT=='bonnet','bumper_f':(BN=='bumper_f')|((y>1.95)&(z<.10)&(grp=='trim')&(BN!='chassis')),'bumper_r':BN=='bumper_r','wing':(y>.84)&(y<=2.0)&(ax>.66)&(z>-.30)&(z<.60)}
ONE_FINISH=True
SOFT=has(BN,['bumper_f','bumper_r','boot','fari.001'])&has(tx,['black','vehicle_generic_detail2'])|(which=='mid')     # honeycomb grilles, modelled hole by hole
# the cabin's materials (cut.py): this car has one picture per part, so its brightness tells leather from plastic
keep&=~((tx=='black')&(BN=='bumper_f')&(wide>.86)&(cen[:,1]>1.95)&(cen[:,1]<2.05))     # the filler in the seam to the wing lies on the paint and pokes through it
CABIN={'iseat':(tx=='seats')&(lum>.16),'iseatb':(tx=='seats')&(lum<=.16),'iroof':(tx=='salon')&(cen[:,2]>.86),'icarpet':(tx=='salon')&(cen[:,2]<.12),'ilow':(tx=='salon')&(cen[:,2]<=.86)&(cen[:,2]>=.12)&(lum<.25)|np.isin(tx,['belts','bedside']),'iglass':np.isin(tx,['buttons','script_rt_dials_supergt']),'imetal':np.isin(tx,['doorbuttons','steeringwheelbuttons'])}
CABIN['iseat']|=np.isin(tx,['backdoor','frontdoorleft','frontdoorright'])&(lum>.3)
q=(grp=='glass')&np.isin(bone.astype(str),['window_lf','window_rf'])&(wide>.95); grp[q]='trim'; fin[q]='gloss'; bone[q]=np.where(cen[q,0]<0,'door_dside_f','door_pside_f')     # the lamp under the mirror counted as window, and stretched its crack map over a meter

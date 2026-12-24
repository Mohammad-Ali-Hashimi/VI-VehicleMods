"""BMW M8 coupe with the Mansory kit: which part of the car is what (see README.md, "Another car").
vis.py with PLATES=plate LOOSE=light,taillight,brakelight,indicator,reversinglight,misc_ (they hang under the boot or a door
whatever they are)."""
cs=P[T].mean(1); lum=C.mean(1); ax=np.abs(cs[:,0])      # cs: middles in the source car's own frame, in metres
paint=tx=='ms_paint'; glass=sh=='7C98D207'; em=sh=='E515A6E7'; decal=(sh=='FFE6FBEA')&(tx!='bmw_badge_d')
drop=decal|np.char.startswith(BN,'hub_')|(BN=='plate')|(em&~np.isin(tx,['lighta_d','lightb_d','lightc_d']))|np.isin(tx,['Warning_light','airbag','klaxon'])
drop|=glass&(np.isin(BN,['misc_d','misc_g'])|(np.isin(BN,['misc_v'])&(np.abs(cs[:,1])<1.2)))|(em&(BN=='brakelight_m'))
keep=seen&~drop&(area>1e-9)
side=np.where(cs[:,0]<0,'l','r').astype(object); n=len(T)
grp=np.full(n,'trim',object); fin=np.full(n,'black',object); bone=np.full(n,'bodyshell',object)
isdoor=np.char.startswith(PT,'door_'); bone[isdoor]=PT[isdoor]; bone[PT=='boot']='boot'
lid=(PT=='boot')|((cs[:,1]<-2.05)&(ax<.635)&(cs[:,2]>.36)&np.isin(BN,['light','taillight_l','taillight_r','misc_ar']))
out_=W('out')>0; fin[out_&(cs[:,2]>-.05)]='gloss'
box=(ax<.79)&(cs[:,1]>-1.75)&(cs[:,1]<.98)&(cs[:,2]>-.12)
INT=['cuir_d','cuir_bm1_d','cuir_bm2_d','cuir_bm3_d','tissus4_d','tapis_d','ceint_d','Interior_d','Interior2_d','Interior4_d']
inter=~paint&~glass&~em&box&((W('glass')==0)|np.isin(tx,INT)); sw=BN=='steeringwheel'; inter|=sw&~glass
grp[inter]='int'; fin[inter]='int'; m=inter&~isdoor; bone[m]='Interior'; bone[sw]='steeringwheel'; q=sw&glass; keep&=~q
grp[paint]='paint'; fin[paint]='paint'
q=~inter&~paint&~glass&(lum>.42)&out_; fin[q]='chrome'
# ---- lamps. The FR36 has one tail and brake lamp a side, on the body, and a third brake lamp on the boot lid
def lamp(q,f,b): grp[q]='lamps'; fin[q]=f; bone[q]=b[q] if isinstance(b,np.ndarray) else b
q=em&np.isin(tx,['lighta_d','lightb_d','lightc_d']); fin[q]='gloss'; bone[q&lid]='boot'
lamp(em&(tx=='lighta_d')&(cs[:,1]>1)&(BN!='light'),'lamp','headlight_'+side)
lamp(em&(tx=='lighta_d')&(cs[:,1]>1)&(BN=='light')&(lum>.4),'lamp','headlight_'+side)
red=em&(tx=='lightb_d')&(C[:,0]>.45); lamp(red&~lid,'lamptail','taillight_'+side); lamp(red&lid,'lamplid','brakelight_m')
amb=em&(tx=='lightc_d'); f_=amb&(cs[:,1]>1); lamp(f_&(ax<.77),'lamp','indicator_'+side+'f'); lamp(f_&(ax>=.77),'lamp','indicator_'+side+'m')
lamp(amb&(cs[:,1]<-1.5)&(ax>.635)&(lum>.4),'lamp','indicator_'+side+'r'); q=amb&(np.abs(cs[:,1])<1); fin[q]='chrome'; bone[q]=np.where(cs[q,0]<0,'door_dside_f','door_pside_f')
q=amb&(cs[:,1]<-1.5)&(ax<=.635); bone[q]='boot'; fin[q]='gloss'
lamp(em&np.char.startswith(BN,'reversinglight'),'lamp','reversinglight_'+side)
# ---- glass
grp[glass]='glass'; fin[glass]='glass'
for w_ in('windscreen','windscreen_r','window_lf','window_rf','window_lr','window_rr'):
    if (BN==w_).any(): bone[glass&(BN==w_)]=w_
r=glass&(tx=='vitre_red'); grp[r]='lens_r'; fin[r]='lens'; bone[r]='taillight_'+side[r]+'_glass'; bone[r&lid]='brakelight_m_glass'
r=glass&(tx=='vitre_t')&(cs[:,1]<-1.7)&np.isin(BN,['misc_v','misc_ar']); grp[r]='lens_r'; fin[r]='lensclear'; bone[r]='taillight_'+side[r]+'_glass'; bone[r&lid]='brakelight_m_glass'
r=glass&(cs[:,1]>1.2)&(BN=='misc_v'); grp[r]='lens_f'; fin[r]='lens'; bone[r]='headlight_'+side[r]+'_glass'
q=(grp=='lens_r')&(cen[:,2]<.30); fin[q]='lensred'; bone[q]='bumper_r'     # reflectors
strip=np.zeros(n,bool); REV=strip; PLATE=BN=='plate'
WHEEL=[([10,11,12,13,14,22,23,24,26,27],'gloss'),([15,16,17],'steel')]; WHEEL_R=.349
def PANELS(ax,y,z): return {'bonnet':PT=='bonnet','bumper_f':(y>1.84)&(z<.37),'bumper_r':(y<-1.82)&(z<.30),'wing':(y>.84)&(y<=1.84)&(ax>.6)&(z>-.25)&(z<.62)}
# the cabin's materials, by texture (cut.py)
CABIN={'iseat':['cuir_bm3_d','cuir_bm1_d'],'iseatb':['cuir_bm2_d'],'icarpet':['tapis_d'],'iroof':['tissus4_d'],'imetal':['common_black053','common_black045','39'],'itrim':['carboneT2'],'ilow':['plastic2_d','Grille2_d','ceint_d','Engine_d']}

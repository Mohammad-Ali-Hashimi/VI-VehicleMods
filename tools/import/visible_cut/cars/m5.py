"""BMW M5 (F90, 2021, with arch_1a (cabin, floor, engine bay, tail lamp glass), arch_1b, chassis and grill_1 merged in): which part of the car is what (see
README.md, "Another car"). vis.py with PLATES=extra_1,extra_2,extra_6. The donor (V-STR) has no tail lamp on
its boot lid, only the two plate lights. The lid's inner lamps hang on those (donor.json "lamps"): they open with the lid and light at night, not for braking."""
cs=P[T].mean(1); lum=C.mean(1); ax=np.abs(cs[:,0]); has=np.isin      # cs: middles in the source car's own frame, in metres
paint=sh=='E029BF8E'; glass=sh=='7C98D207'; em=sh=='E515A6E7'; decal=sh=='FFE6FBEA'
drop=decal|np.char.startswith(BN,'hub_')|has(BN,['extra_1','extra_2','extra_6'])|has(tx,['bw03r','glasscolorful'])|has(tx,['plastic_detail','amg_c','details_d'])&(BN!='1')|(sh=='2A92AEE4')&(np.char.startswith(BN,'wind')|(BN=='1'))|has(tx,['2021m5_sign','bmw_m5_18_symbols_opac','ANJIAN','amg_hud2'])
# (bone 1 is the engine and what stands round it; 2A92AEE4 on a window is the download's tint film, a solid black sheet behind the rear panes)
keep=seen&~drop&(area>1e-9)
side=np.where(cs[:,0]<0,'l','r').astype(object); n=len(T)
grp=np.full(n,'trim',object); fin=np.full(n,'black',object); bone=np.full(n,'bodyshell',object)
isdoor=np.char.startswith(PT,'door_'); bone[isdoor]=PT[isdoor]; bone[PT=='boot']='boot'; lid=PT=='boot'
mir=np.char.startswith(BN,'dplane_'); bone[mir]=np.where(cs[mir,0]<0,'door_dside_f','door_pside_f')
out_=W('out')>0; fin[out_&(cs[:,2]>-.25)]='gloss'
box=(ax<.80)&(cs[:,1]>-1.75)&(cs[:,1]<1.0)&(cs[:,2]>-.42)
INT=['leather01','leather02','leather1','interiora_didss','interiorcolourzonea_ao','bw00a','grey','red_b','buttons','script_rt_dials_race','leather01','carpet','carbon','gauges','grille3a_diff','amg_m8_dash']
inter=~paint&~glass&~em&~mir&box&((W('glass')==0)|has(tx,INT)|(BN=='chassis1')&(cs[:,1]>-1.7)&~has(tx,['shared_car_chassis_d'])); sw=BN=='steeringwheel'; inter|=sw&~glass
grp[inter]='int'; fin[inter]='int'; m=inter&~isdoor; bone[m]='Interior'; bone[sw]='steeringwheel'; keep&=~(sw&glass)
grp[paint]='paint'; fin[paint]='paint'
q=~inter&~paint&~glass&~em&(has(tx,['akrapovic_exhaust_d','mat_carbon','tianxie'])&has(BN,['akropovich','misc_a'])); fin[q]='steel'
fin[has(tx,['chrome_texture','lighta_red'])&~inter]='chrome'; fin[(BN=='misc_d6')]='gloss'
# ---- lamps. In front: the projectors, the two L strips (daylight) and the thin upper strips, which are the turn signals. Behind:
# the wing's lamp is one red block, its upper part brakes, its lower part is the tail lamp; the blue line below them turns
def lamp(q,f,b): grp[q]='lamps'; fin[q]=f; bone[q]=b[q] if isinstance(b,np.ndarray) else b
q=em; fin[q]='gloss'
lamp(em&(tx=='lightsDD')&np.char.startswith(BN,'headlight'),'lamp','headlight_'+side)
lamp(em&has(BN,['led_f','led_r']),'lampdrl','drlight_'+side+'f'); lamp(BN=='misc_d63','lampturn','indicator_'+side+'f')
r=em&(tx=='stop')&~lid&has(BN,['brakelight_l','brakelight_r']); lamp(r&(cs[:,2]>=.262),'lampstop','brakelight_'+side); lamp(r&(cs[:,2]<.262),'lamptail','taillight_'+side)
lamp(em&np.char.startswith(BN,'indicator_'),'lampblink','indicator_'+side+'r'); lamp(em&(BN=='brakelight_m'),'lampmid','brakelight_m')
q=em&has(BN,['taillight_l','taillight_r','reversinglight_l','reversinglight_r']); bone[q]='boot'; fin[q]='chrome'; lamp(q&(tx=='stop'),'lamplid','boot')
# ---- glass
grp[glass]='glass'; fin[glass]='glass'
for w_ in('windscreen','windscreen_r','window_lf','window_rf','window_lr','window_rr'): bone[glass&(BN==w_)]=w_
q=glass&mir; grp[q]='trim'; fin[q]='mirror'
r=glass&(BN=='st1'); grp[r]='lens_r'; fin[r]='lensred'; bone[r]='boot'
r=glass&(BN=='st')&(cs[:,1]<0); grp[r]='lens_r'; fin[r]='lensred'; bone[r]='taillight_'+side[r]+'_glass'     # the wings' tail lamp glass
q=glass&(BN=='bumper_r'); grp[q]='lens_r'; fin[q]='lensred'; bone[q]='bumper_r'     # reflectors
# the wing lamp's lowest band is clear: outside over the turn signal, inside over the reversing lamp
low_=glass&(BN=='st')&(cs[:,1]<0)&(cen[:,2]<.469); REV=low_&(np.abs(cen[:,0])<.615); q=low_&~REV; fin[low_]='lensclear'; bone[REV]='reversinglight_'+side[REV]+'_glass'; bone[q]='indicator_'+side[q]+'r_glass'
r=glass&np.char.startswith(BN,'headlight'); grp[r]='lens_f'; fin[r]='lens'; bone[r]='headlight_'+side[r]+'_glass'
keep&=~(glass&(BN=='chassis'))&~((BN=='windscreen')&(tx=='script_rt_dials_race'))
PLATE=has(BN,['extra_1','extra_2'])
WHEEL=[([0],'chrome'),([2],'black'),([3],'steel')]; WHEEL_R=.353
SOFT=has(tx,['black','chrome_texture','stop','lightsDD','vehicle_generic_smallspecmap','goy','mat_carbon_b'])&(BN!='wing_lf')|(which=='mid')
ROUGH=np.where(has(tx,['black','chrome_texture'])&has(BN,['chassis','boot','misc_d6','misc_d62'])&(((cs[:,1]<-1.98)&(cs[:,2]>.13)&(ax>.28))|((cs[:,1]>1.7)&(cs[:,2]>-.06)&(ax>.42))),7. if which!='mid' else 16.,1.)     # insides of the lamps
fin[(ROUGH>1)&(fin=='black')]='gloss'     # one finish, or each speck of light keeps a seam
def PANELS(ax,y,z): return {'bonnet':PT=='bonnet','bumper_f':(BN=='bumper_f')|((y>1.95)&(z<.10)&(grp=='trim')&(BN!='misc_d6')&~np.char.startswith(BN,'headlight')),'bumper_r':has(BN,['bumper_r','divus_1','divus_2'])|((y<-1.82)&(z<.26)),'wing':(y>.84)&(y<=1.95)&(ax>.6)&(z>-.25)&(z<.55)}
# the tail lamp housings mix gloss and black, and their seams alone took a third of the mid model's trim
ROUGH=np.where(has(BN,['ll_f','ll_r']),7.,ROUGH); fin[has(BN,['ll_f','ll_r'])&(grp=='trim')]='gloss'
ONE_FINISH=True
# the cabin's materials, by texture (cut.py)
CABIN={'iseat':['leather02'],'iseatb':['interiorcolourzonea_ao','red_b'],'icarpet':['carpet','shared_car_chassis_d'],'imetal':['grey','bmw logo','logo','b52'],'itrim':['carbon','bw00a'],'iglass':['amg_m8_dash','gauges','m5yibiao (2)'],'iroof':(tx=='leather01')&(cs[:,2]>.70)|(tx=='b10')&(cs[:,2]>.80),'ilow':(tx=='b10')&(cs[:,2]<=.80)|has(tx,['grille3a_diff','bw020b'])}
CABIN['itrim']+=['int_glow']; q=has(tx,['int_glow','amg_inflight']); grp[q]=np.where(tx[q]=='int_glow','int','trim'); fin[q]=np.where(tx[q]=='int_glow','int','gloss')     # light strips in the doors and at the mirrors: left out, they were holes
QUARTER=-1.07     # the divider in the rear door's window, in the donor's frame
PLATE_DOWN=.018     # the game's plates are taller than the download's: the top row was under the lid's edge

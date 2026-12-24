"""BMW M4 (G82): which part of the car is what (see README.md, "Another car"). vis.py with PLATES=extra_1,extra_2,extra_5,extra_6.
The car stands on its origin in the download; car.glb was moved down so that the wheels are at -.297 as in the others.
Lamps as on the M5: projectors, daylight bars and signals each on a lamp of their own, and the lid's own strip and reversing lamps."""
cs=P[T].mean(1); lum=C.mean(1); ax=np.abs(cs[:,0]); has=np.isin; wide=np.abs(cen[:,0])*.98/SX[0]      # cs: middles in the source car's own frame, in metres
paint=sh=='F9FB7331'; glass=sh=='7C98D207'; em=sh=='E515A6E7'; decal=sh=='FFE6FBEA'; plates=['extra_1','extra_2','extra_5','extra_6']
drop=decal|(sh=='C9866CC2')|np.char.startswith(BN,'hub_')|has(BN,plates)|(em&has(tx,['b128']))
keep=seen&~drop&(area>1e-9)
side=np.where(cs[:,0]<0,'l','r').astype(object); n=len(T)
grp=np.full(n,'trim',object); fin=np.full(n,'black',object); bone=np.full(n,'bodyshell',object)
isdoor=np.char.startswith(PT,'door_'); bone[isdoor]=PT[isdoor]; bone[PT=='boot']='boot'; lid=PT=='boot'
out_=W('out')>0; fin[out_&(cs[:,2]>-.27)]='gloss'
box=(ax<.80)&(cs[:,1]>-1.70)&(cs[:,1]<1.0)&(cs[:,2]>-.42)
INT=['Leather_1B','leather_2','RED120','carbon_interior','fabrica_surface_addedroughnessaoso','seatbeldfs_b','bmw_m2g87_2023_interior_patterna_033000','bmw_m4competitiong82_2021_interior_stitchespatterna_materialaosomask','B005','B070','B078']
inter=~paint&~glass&~em&box&((W('glass')==0)|has(tx,INT)|has(BN,['seat','dashboard','interior','dials'])); inter|=(BN=='interior')&np.char.startswith(tx,'fabrica')&(cs[:,2]>.55); sw=BN=='steeringwheel'; inter|=sw&~glass
grp[inter]='int'; fin[inter]='int'; m=inter&~isdoor&~lid; bone[m]='Interior'; bone[sw]='steeringwheel'; keep&=~(sw&glass)
grp[paint]='paint'; fin[paint]='paint'
q=paint&(BN=='interior'); grp[q]='int'; fin[q]='int'; bone[q]='Interior'     # the shelf below the rear window wears body colour in the download
# the silencer behind the tail pipes stays black: only the triangles that can be seen are kept, and in steel their edge showed as spikes
fin[(tx=='rgba3459c9ff')&~inter]='chrome'     # the badges are black, with their letters and white fields laid on (donor.json, pictures); so is the tail lamps' housing
LID_LAMPS={r['to'].partition('@')[2] for r in donor.J.get('lamps',[])}     # a donor whose lid has reversing lamps gets the car's own there, not in the wings
# ---- lamps. In front the projectors are the headlamp, both light bars and the small lamp beside them the daylight
def lamp(q,f,b): grp[q]='lamps'; fin[q]=f; bone[q]=b[q] if isinstance(b,np.ndarray) else b
fin[em]=np.where(cs[em,1]>0,'chrome','gloss'); bar=em&(tx=='lightdim_alpha50')&(cs[:,1]>1); dot=em&np.char.endswith(tx,'LightFront_A_Light_ColourB')
lamp(em&np.char.startswith(BN,'headlight'),'lamp','headlight_'+side); lamp(dot|bar,'lampdrl','drlight_'+side+'f')
lamp(em&isdoor&np.char.endswith(tx,'LightFront_A_Light_Headlight'.lower()),'lampside','indicator_'+side+'m')     # the signal in the mirror
lamp(em&np.char.startswith(BN,'taillight'),'lamptail','taillight_'+side); lamp(em&has(BN,['brakelight_l','brakelight_r']),'lampstop','brakelight_'+side)
lamp(em&np.char.startswith(BN,'indicator_'),'lamp','indicator_'+side+'r'); q=em&(BN=='brakelight_m'); fin[q]='gloss'
lamp(em&(BN=='lightsolid_boot')&(ax>.3),'lamplid','boot'); lamp(em&np.char.startswith(BN,'reversinglight'),'lampback','boot')
# ---- glass. The tail lamps' upper glass is grey in the download and looked like bare crystal in game: all red, as on the real car, but for the strip over the turn signal
grp[glass]='glass'; fin[glass]='glass'; q=glass&(tx=='black'); grp[q]='trim'; fin[q]='black'
for a_,b in(('windscreen',)*2,('windscreen_r',)*2,('window_lf',)*2,('window_rf',)*2,('window_lr',)*2,('window_rr',)*2): bone[glass&(BN==a_)]=b
v=np.char.startswith(BN,'wind'); lg=has(BN,['lightglass','lightglass_boot','lightsolid','lightsolid_boot'])
r=glass&lg&(cs[:,1]<-1.2); red_=tx=='redlightglasss_R65A50'; grp[r]='lens_r'; fin[r]='lens'; bone[r]='taillight_'+side[r]+'_glass'
q=r&lid; fin[q&red_]='lensred'; bone[q]='boot'; keep&=~(q&~red_); fin[q&red_&(cen[:,2]<.4825)]='lensback'     # below the strip it is clear, over the reversing lamp
r=glass&lg&(cs[:,1]>1); grp[r]='lens_f'; fin[r]='lens'; bone[r]='headlight_'+side[r]+'_glass'; keep&=~(r&(BN=='lightsolid'))
keep&=~(glass&(tx!='black')&~v&~(lg&(np.abs(cs[:,1])>1)))
q=glass&(BN=='lightglass')&(cs[:,1]<-1.2)&(cs[:,2]<.12); fin[q]='lensred'; bone[q]='bumper_r'     # reflectors
# under the wing's swoosh of tail light the glass is clear: inside over the turn signal, outside over the reversing lamp, on a donor that has it there
low_=(grp=='lens_r')&~lid&(cen[:,2]>.35)&(red_&(cen[:,2]<.442)|(.3617*wide+.9323*cen[:,2]<.676)&(wide<.72)); REV=low_&(cen[:,2]<.442)&(wide>.693)&('reversinglight_m' not in LID_LAMPS); q=low_&~REV
fin[low_]='lensclear'; bone[REV]='reversinglight_'+side[REV]+'_glass'; bone[q]='indicator_'+side[q]+'r_glass'
PLATE=has(BN,plates)
WHEEL=[([4,5,6,10,11,12],'gloss'),([13,14,15],'steel'),([7],'chrome')]; WHEEL_R=.340
def PANELS(ax,y,z):
    # painted bumper skins on one bone, the black grilles and the diffuser on the donor's second one: the game has spare, dented bumpers for
    # each (fill_parts.py), and one alone has too few vertices for all of it
    front=(BN=='bodyshell_f')|((y>1.95)&(z<.12)&(grp=='trim')&(BN!='lightsolid')); back=(y<-1.82)&(z<.26)
    return {'bonnet':PT=='bonnet','bumper_f2':front&(grp=='trim'),'bumper_r2':back&(grp=='trim'),'bumper_f':front,'bumper_r':back,'wing':(y>.84)&(y<=1.95)&(ax>.6)&(z>-.25)&(z<.55)}

ONE_FINISH=True
SOFT=np.full(len(T),which=='mid')
# the cabin's materials, by texture (cut.py)
keep&=~((tx=='RED120')&(BN=='windscreen_r'))     # the rear window's heating wires
CABIN={'iseat':['leather_2'],'iseatb':np.char.startswith(tx,'bmw_m4competitiong82_2021_in')|(tx=='RED120')|(tx=='generic_plastic_1B')&(BN=='seat'),'icarpet':['vehicle_generic_smallspecmap'],'iroof':(tx=='B078')|np.char.startswith(tx,'fabrica_surface'),'imetal':['b053','bmw_emblem_024_basecoloralph','B070'],'itrim':['carbon_interior'],'iglass':(tx=='bmw_m4_dash')|(tx=='bmw_m4competitiong82_2021_in')&(BN=='dashboard'),'ilow':(tx=='generic_plastic_1B')&(BN!='seat')|np.isin(tx,['B005','seatbeldfs_b','bmw_badge_003_diff'])}
WIPER_NEAR=.07     # its wipers lie on the cowl, not on the glass
HINGES={'steeringwheel':[-.36558,.23096,.50902]}     # its bone is not at the wheel; the middle of the wheel's rim, in the cut's frame
BAY=.04     # its engine is one light grey, and so is the cowl under the windscreen: both came out as mirrors

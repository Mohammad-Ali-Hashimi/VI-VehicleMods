"""BMW M340i (G20): which part of the car is what. Run by cut.py in its own names, see README.md, "Another car"."""
decal=sh=='FFE6FBEA'; drop=decal|np.char.startswith(BN,'hub_')|(BN=='extra_1')|np.isin(BN,['misc_u','misc_z'])|np.isin(tx,['b20','RAZIK_EXTRA','snowperf'])
keep=seen&~drop&(area>1e-9)
side=np.where(cen[:,0]<0,'l','r'); dp=np.where(cen[:,0]<0,'dside','pside')
n=len(T); grp=np.full(n,'',object); fin=np.full(n,'black',object); bone=np.full(n,'bodyshell',object)
isdoor=np.char.startswith(PT,'door_'); bone[isdoor]=PT[isdoor]; bone[PT=='boot']='boot'
lum=C.mean(1); red=(C[:,0]>.25)&(C[:,0]>2.2*C[:,1]); orange=(C[:,0]>.4)&(C[:,1]>.3*C[:,0])&(C[:,2]<.6*C[:,1])
paint=sh=='F9FB7331'; glass=sh=='7C98D207'; em=np.isin(sh,['E515A6E7'])
# mirrors hang on the steering bone or the glass bones in this car: put them on their door
mir=(np.abs(cen[:,0])>.84)&(cen[:,1]>.15)&(cen[:,1]<.85)&(cen[:,2]>.42)&~np.isin(PT,['bonnet'])
mb=np.array(['door_dside_f','door_pside_f'],object)[(cen[:,0]>0).astype(int)]
bone[mir]=mb[mir]
INT={'leather','leather_black','carpetblk','alcsn','grille6_diff','speakersd','harmankardonlg','dashboardtrk','midtrkscrn','aclow','mbelts','belt','beltunder','script_rt_dials_race','bmw_3_20_knopki','slip','rgbab60000ff'}
box=(np.abs(cen[:,0])<.80)&(cen[:,1]>-1.75)&(cen[:,1]<.95)&(cen[:,2]>-.2)
inter=(np.isin(tx,list(INT))&(cen[:,1]<1)&(cen[:,1]>-2.3))|(~paint&~glass&np.isin(BN,['misc_i','misc_j','dials','steeringwheel'])&box)|(~paint&~glass&box&(W('glass')==0))
inter&=~mir
sw=(BN=='misc_f')&~mir&(np.linalg.norm(cen-Q(JP['steeringwheel']),axis=1)<.32)
grp[:]='trim'
out_=W('out')>0
fin[(out_)&(cen[:,2]>-.12)]='gloss'
fin[np.isin(tx,['7','27','bronze','exhpipedown'])]='steel'
fin[np.isin(tx,['bmwlogonew'])&(lum>.35)]='chrome'
fin[(BN=='misclights')&(tx=='7')]='chrome'
grp[inter]='int'; fin[inter]='int'; m=inter&~isdoor; bone[m]='Interior'; bone[sw]='steeringwheel'; grp[sw]='int'; fin[sw]='int'
grp[paint]='paint'; fin[paint]='paint'
m=em&~inter; grp[m]='trim'; fin[m]='chrome'
f=em&(tx=='lights_lod0_a')&(cen[:,1]>1); grp[f]='lamps'; fin[f]='lamp'; bone[f]='headlight_'+side[f].astype(object)
d_=f&(BN=='misc_g'); fin[d_]='lampdrl'; bone[d_]='drlight_'+side[d_].astype(object)+'f'     # the two L strips are the daylight, on lamps of their own as on the M5
r=(em&np.isin(tx,['lights_lod0_a','lights_red'])&(cen[:,1]<-1.5)); grp[r]='lamps'; fin[r]='lamp'
kind=np.where(red&((tx=='lights_red')|(np.abs(cen[:,0])<.705)),'brakelight_',np.where(red,'taillight_',np.where(orange,'brakelight_','reversinglight_')))
bone[r]=kind[r].astype(object)+side[r].astype(object)
# Rear lamps. The Tulip's all hang on its bumper; here they are on the lid and the fenders. swap_bones.py gives the lamp's
# name to a free bone of the right parent later, so the geometry goes on that bone now: the scales are the tail lamp,
# the bars above them the brake lamp. Sections (fin lamptail: the middle one, lampbr1 and lampbr2: the brake lamp's two) are told
# apart in transplant.sh
SWAP={'taillight_l':'boot_latch','brakelight_l':'mod_spoiler_attach','taillight_r':'neon_b','brakelight_r':'neon_f','indicator_lf':'neon_l','indicator_rf':'neon_r'}
lid=PT=='boot'; bars=np.where(lid,cen[:,2]>.418,(cen[:,2]>.425)&(np.abs(cen[:,0])<.755))
q=r&(cen[:,2]>0); bone[q]=np.where(lid[q],np.where(bars[q],SWAP['brakelight_l'],SWAP['taillight_l']),np.where(bars[q],SWAP['brakelight_r'],SWAP['taillight_r'])).astype(object)
fin[q]=np.where(bars[q],np.where(cen[q,2]>.445,'lampbr1','lampbr2'),'lamptail')
strip=r&(cen[:,2]<0); fin[strip]='lampbr1'; bone[strip]=SWAP['brakelight_r']
BRK=(cen[:,1]<-1.5)&(cen[:,2]>.425)&(np.abs(cen[:,0])<.755)  # the glass over the brake lamp glows with it
# the amber strips in the headlights are the turn signals
i_=em&(tx=='lights_lod0_a')&(cen[:,1]>1)&(C[:,0]>.55)&(C[:,2]<.25)&(C[:,1]>.25); bone[i_]=np.where(cen[i_,0]<0,SWAP['indicator_lf'],SWAP['indicator_rf']).astype(object); fin[i_]='lampind'
r=(tx=='lights_red')&(sh=='D963B58B'); grp[r]='lens_r'; fin[r]='lens'; bone[r]='taillight_'+side[r].astype(object)+'_glass'
grp[glass]='glass'; fin[glass]='glass'
q=glass&(bone.astype(str)=='steeringwheel'); grp[q]='int'; fin[q]='int'  # the window slot can't hold the steering wheel's bone
for w_ in('windscreen','windscreen_r','window_lf','window_rf','window_lr','window_rr'): bone[glass&(BN==w_)]=w_
r=glass&(cen[:,1]<-1.5)&~np.isin(BN,['windscreen_r','window_lr','window_rr']); grp[r]='lens_r'; fin[r]='lens'; bone[r]='taillight_'+side[r].astype(object)+'_glass'
f=glass&(cen[:,1]>1)&(BN!='windscreen'); grp[f]='lens_f'; fin[f]='lens'; bone[f]='headlight_'+side[f].astype(object)+'_glass'
f=glass&mir; grp[f]='trim'; fin[f]='chrome'; bone[f]=mb[f]
keep&=~(glass&np.isin(BN,['miscglass','misc_g'])&(np.abs(cen[:,1])<1)&~mir)
q=(grp=='lens_r')&(PT!='boot')&BRK; bone[q]='brakelight_'+side[q].astype(object)+'_glass'
# the lid's lens goes with the lid
q=(PT=='boot')&(grp=='lens_r'); fin[q]='lensred'; bone[q]='boot'
# the reflectors in the bumper stay red and leave with it; the reversing lamp is the lowest edge of the wing's tail lamp
q=(grp=='lens_r')&(cen[:,2]>0)&(cen[:,2]<.30); fin[q]='lensred'; bone[q]='bumper_r'
REV=(grp=='lens_r')&(PT!='boot')&(cen[:,2]>.30)&(cen[:,2]<.382)&(np.abs(cen[:,0])<.755); fin[REV]='lensclear'; bone[REV]='reversinglight_'+side[REV].astype(object)+'_glass'
keep&=~strip&~((grp=='lens_r')&(cen[:,2]<0)); strip=np.zeros(n,bool)     # the diffuser's third brake lamp hung in the air once the bumper was gone
fin[(grp=='int')&(PT=='boot')&(cen[:,1]<-1.5)]='int'; q=(grp=='int')&(PT=='boot')&(cen[:,1]<-1.78); bone[q]='boot'
PLATE=BN=='extra_1'
WHEEL=[([1],'steel')]; WHEEL_R=.334   # wheel.glb's rim, and the radius of its tyre
def PANELS(ax,y,z): return {'bumper_f':(BN=='misc_n')|((y>1.95)&(z<.38)&(grp=='trim')),'bumper_r':(y<-1.82)&(z<.27),'bonnet':PT=='bonnet','wing':BN=='misc_a'}
# the cabin's materials, by texture (cut.py)
CABIN={'iseat':['leather'],'iseatb':['dinghyblack'],'iroof':['alcsn'],'icarpet':['carpetblk','underbody'],'imetal':['7','bmwlogonew','badgea_diff','vehicle_generic_smallspecmap','harmankardonlg'],'itrim':['carbon1'],'iglass':['midtrkscrn','dashboardtrk','aclow'],'ilow':['grille6_diff','mbelts','speakersd']}
q=(tx=='dinghyblack')&(BN!='misc_i')&(BN!='misc_j'); CABIN['iseatb']=(tx=='dinghyblack')&~q; CABIN['ilow']=np.isin(tx,CABIN['ilow'])|(q&(cen[:,2]<.35))
QUARTER=-.945     # the divider in the rear door's window, in the donor's frame

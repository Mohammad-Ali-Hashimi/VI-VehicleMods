#!/bin/sh
# The '72 Tulip's three models with the M340i's groups. transplant.sh <stock export> <stock mid export with every level>
set -e
T=$(dirname "$0")/../transplant_groups.py; E=$1; MID=$2; PY=${PYTHON:-python}
H=hash_c414b4a1b312090f; M=hash_4d1922da7a173f69
# materials are COLOR_0's last lane * 255: 7 black plastic, 12 chrome, 17 exhaust tip, 23 glowing bulb, 30 rubber, 31 steel, 34 mirror
CLEAN="COLOR_0.0<0.05&COLOR_0.1<0.05&COLOR_0.2<0.05"
PLASTIC="bone:mirrorglass_l&COLOR_0.3<0.03"
RUBBER="bone:door_dside_f&COLOR_0.3>0.11&COLOR_0.3<0.119&$CLEAN"
CHROME="bone:headlightcase_lf&COLOR_0.3>0.045&COLOR_0.3<0.049&$CLEAN"
TIP="bone:exhaust_pipe_lr&COLOR_0.3>0.06&COLOR_0.3<0.07&COLOR_0.0<0.2&COLOR_0.1<0.1&COLOR_0.2<0.1"
MIRROR="bone:mirrorglass_l&COLOR_0.3>0.13&COLOR_0.3<0.14"
STEEL="COLOR_0.3>0.121&COLOR_0.3<0.124"
CASE="bone:taillight_l&COLOR_0.3>0.04&COLOR_0.3<0.05"
# TEXCOORD_3.0 is the middle of the lamp's section: of the tail lamp's three only the middle one lit in game
S2="TEXCOORD_3.0>0.49&TEXCOORD_3.0<0.51"; B1="TEXCOORD_3.0>0.24&TEXCOORD_3.0<0.26"; B2="TEXCOORD_3.0>0.74&TEXCOORD_3.0<0.76"
FLAT="uv=black,gloss,steel,chrome,tyre,mirror:0.0025,0.9935 uv=paint:0.0005,0.9996" # the plain spots of the two body textures
rules() { # $1 = glow condition
echo "put=1.0:paint style=1.0:1.0:>0.95 put=0.0:paintdoor style=0.0:1.0:>0.95 put=2.1:trim_a style=2.1:0.1:$PLASTIC put=1.1:trim_b style=1.1:0.1:$PLASTIC put=0.1:trimdoor style=0.1:0.1:$PLASTIC
 put=0.10:glass style=0.10:0.10:>-5 bonestyle=glass:0.10 put=0.3:lamps style=0.3:0.3:>-5&$1 bonestyle=lamp:0.3:$1 tag=lamptail:0.3:bone:taillight_l&$1&$S2 tag=lampbr1:0.3:bone:brakelight_l&$1&$B1 tag=lampbr2:0.3:bone:brakelight_l&$1&$B2 tag=int:2.3:bone:steeringcolumn&COLOR_0.3<0.2 put=0.8:lens_r style=0.8:0.8:bone:taillight_l_glass&COLOR_0.2<0.1 put=0.9:lens_f style=0.9:0.9:>-5&COLOR_0.2>0.2 bonestyle=lens:0.8:COLOR_0.2<0.1
 put=2.3:int_a style=2.3:2.3:bone:steeringcolumn&COLOR_0.3<0.2 put=0.5:int_b style=0.5:0.5:bone:doorcard_dside_f&COLOR_0.3<0.2&COLOR_1.3<0.3&COLOR_0.0<0.05
 empty=0.2,0.4,0.6,0.7,0.11,1.2,1.3,2.0,2.2,2.4,2.5,2.6,2.7,2.8,2.9,2.10
 tag=tyre:0.1:$RUBBER tag=chrome:1.1:$CHROME tag=mirror:0.1:$MIRROR tag=steel:1.1:bone:chassis&$STEEL&$CLEAN tag=steel@b.bodyshell:1.1:$TIP
 tag=chrome@b.door_dside_f:0.1:$PLASTIC tag=chrome@b.door_pside_f:0.1:$PLASTIC
 tag=lampind:0.3:bone:indicator_lf&${2:-$1} tag=lamprev:0.3:bone:reversinglight_l&${2:-$1} tag=lensred:0.8:bone:taillight_l_glass&COLOR_0.2<0.1 tag=lensclear:0.8:bone:reversinglight_l_glass&COLOR_0.2<0.1
 $FLAT"; }
GLOW_HI="COLOR_0.3>0.08&TEXCOORD_0.0>0.17&TEXCOORD_0.0<0.2&TEXCOORD_0.1>0.35&TEXCOORD_0.1<0.38"
GLOW_MID="COLOR_0.3>0.08&TEXCOORD_0.0>0.83&TEXCOORD_0.0<0.86&TEXCOORD_0.1>0.45&TEXCOORD_0.1<0.49"
R1="put=4.0:paint style=4.0:4.0:>0.95 put=3.0:paintdoor style=3.0:4.0:>0.95 put=5.1:trim_a style=5.1:3.1:$PLASTIC put=4.1:trim_b style=4.1:3.1:$PLASTIC put=3.1:trimdoor style=3.1:3.1:$PLASTIC
 put=3.9:glass style=3.9:3.9:>-5 bonestyle=glass:3.9 put=3.3:lamps style=3.3:3.3:>-5 put=3.7:lens_r style=3.7:3.7:bone:taillight_l_glass put=3.8:lens_f style=3.8:3.8:>-5&COLOR_0.2>0.2
 put=5.3:int_a style=5.3:5.3:bone:steeringcolumn&COLOR_0.0<0.05 put=3.5:int_b style=3.5:3.5:bone:steeringwheel&COLOR_0.3<0.2&COLOR_0.0<0.05
 empty=3.2,3.4,3.6,3.10,4.2,4.3,5.0,5.2,5.4,5.5,5.6,5.7,5.8,5.9
 tag=tyre:3.1:$RUBBER tag=chrome:4.1:$CHROME tag=mirror:3.1:$MIRROR tag=steel:3.1:>-9&$STEEL&COLOR_0.0<0.2&COLOR_0.1<0.1&COLOR_0.2<0.1 tag=steel@b.bodyshell:4.1:$TIP
 tag=chrome@b.door_dside_f:3.1:$PLASTIC tag=chrome@b.door_pside_f:3.1:$PLASTIC
 tag=lensred:3.7:bone:taillight_l_glass tag=lensclear:3.7:bone:reversinglight_l_glass $FLAT bonestyle=lamp:3.3 tag=lampind:3.3:bone:indicator_lf tag=lamprev:3.3:bone:reversinglight_l tag=lamptail:3.3:bone:taillight_l&$S2 tag=lampbr1:3.3:bone:brakelight_l&$B1 tag=lampbr2:3.3:bone:brakelight_l&$B2 tag=int:5.3:bone:steeringcolumn&COLOR_0.0<0.05 bonestyle=hlamp:3.3:$GLOW_MID bonestyle=lens:3.7
 look=lamp:3.3:bone:headlight_l&$GLOW_MID:COLOR_0,COLOR_1,TEXCOORD_0,TEXCOORD_1 look=lamptail:3.3:bone:headlight_l&$GLOW_MID:COLOR_0,COLOR_1,TEXCOORD_0,TEXCOORD_1 look=lampind:3.3:bone:headlight_l&$GLOW_MID:COLOR_0,COLOR_1,TEXCOORD_0,TEXCOORD_1 look=lamprev:3.3:bone:headlight_l&$GLOW_MID:COLOR_0,COLOR_1,TEXCOORD_0,TEXCOORD_1 look=lampbr1:3.3:bone:headlight_l&$GLOW_MID:COLOR_0,COLOR_1,TEXCOORD_0,TEXCOORD_1 look=lampbr2:3.3:bone:headlight_l&$GLOW_MID:COLOR_0,COLOR_1,TEXCOORD_0,TEXCOORD_1"
O=out; rm -rf $O; mkdir -p $O
$PY $T $E/$H.fragment $H g_hi $O/$H.fragment bodyshell $(rules "$GLOW_HI") > t_hi.txt || { tail -3 t_hi.txt; exit 1; }
$PY $T $MID/$M.fragment $M g_mid $O/m0 bodyshell $(rules "$GLOW_MID" "COLOR_0.3>0.08") "look=lamp:0.3:bone:headlight_l&$GLOW_MID:TEXCOORD_3" "look=lampind:0.3:bone:headlight_l&$GLOW_MID:COLOR_0,COLOR_1,TEXCOORD_0,TEXCOORD_1" "look=lamprev:0.3:bone:headlight_l&$GLOW_MID:COLOR_0,COLOR_1,TEXCOORD_0,TEXCOORD_1" > t_mid.txt || { tail -3 t_mid.txt; exit 1; }
$PY $T $O/m0 $M g_l1 $O/$M.fragment bodyshell $R1 > t_l1.txt || { tail -3 t_l1.txt; exit 1; }
rm -rf $O/m0
$PY $T $E/tulip tulip g_low $O/tulip chassis put=0.0:body put=0.2:lens put=0.3:glass empty=0.1 "tag=paint:0.0:@0,-0.39,1.0,0,0,1" "tag=gloss:0.0:@-0.2,0.18,-0.09,0,0.99,-0.12" "tag=black:0.0:@-0.2,0.18,-0.09,0,0.99,-0.12" "tag=tyre:0.0:@-0.95,1.47,0.17,-0.99,0,0.14" "tag=steel:0.0:@-0.91,1.58,0.09,-0.7,-0.39,-0.6" "style=0.2:0.2:>-5" "bonestyle=lens:0.2" "style=0.3:0.3:>-5" "bonestyle=glass:0.3" > t_low.txt || { tail -3 t_low.txt; exit 1; }
cp g_hi/anchors.json $O/; grep -h "^put\|not one" t_*.txt

#!/bin/sh
# The '72 Tulip's three models with the M340i's groups. transplant.sh <stock export> <stock mid export with every level>
set -e
T=$(dirname "$0")/../transplant_groups.py; E=$1; MID=$2; PY=${PYTHON:-python}
H=hash_c414b4a1b312090f; M=hash_4d1922da7a173f69
BULB="COLOR_1.1<0.1&COLOR_2.0>0.9"
R="put=1.0:paint style=1.0:1.0:>0.95 put=0.0:paintdoor style=0.0:1.0:>0.95 put=2.1:trim_a style=2.1:2.1:<-0.15 put=1.1:trim_b style=1.1:2.1:<-0.15 put=0.1:trimdoor style=0.1:2.1:<-0.15
 put=0.10:glass style=0.10:0.10:>-5 bonestyle=glass:0.10 put=0.3:lamps style=0.3:0.3:>-5&$BULB bonestyle=lamp:0.3:$BULB put=0.8:lens_r style=0.8:0.8:bone:taillight_l_glass&COLOR_0.2<0.1 put=0.9:lens_f style=0.9:0.9:>-5&COLOR_0.2>0.2 bonestyle=lens:0.8:COLOR_0.2<0.1
 put=2.3:int_a style=2.3:2.3:bone:steeringcolumn&COLOR_0.3<0.2 put=0.5:int_b style=0.5:0.5:bone:doorcard_dside_f&COLOR_0.3<0.2&COLOR_1.3<0.3&COLOR_0.0<0.05
 empty=0.2,0.4,0.6,0.7,0.11,1.2,1.3,2.0,2.2,2.4,2.5,2.6,2.7,2.8,2.9,2.10
 tag=gloss:0.1:bone:wiper_arm_lf&COLOR_0.0<0.05&COLOR_0.1<0.05 tag=chrome:1.1:bone:grill&COLOR_1.3>0.5 tag=steel:1.1:bone:exhaust_pipe_lr tag=lampred:0.3:bone:taillight_l&$BULB tag=lampclear:0.3:bone:reversinglight_l&$BULB tag=lensred:0.8:bone:taillight_l_glass&COLOR_0.2<0.1"
R1="put=4.0:paint style=4.0:4.0:>0.95 put=3.0:paintdoor style=3.0:4.0:>0.95 put=5.1:trim_a style=5.1:3.1:bone:wiper_blade_lf put=4.1:trim_b style=4.1:3.1:bone:wiper_blade_lf put=3.1:trimdoor style=3.1:3.1:bone:wiper_blade_lf
 put=3.9:glass style=3.9:3.9:>-5 bonestyle=glass:3.9 put=3.3:lamps style=3.3:3.3:>-5 put=3.7:lens_r style=3.7:3.7:bone:taillight_l_glass put=3.8:lens_f style=3.8:3.8:>-5&COLOR_0.2>0.2
 put=5.3:int_a style=5.3:5.3:bone:steeringcolumn&COLOR_0.0<0.05 put=3.5:int_b style=3.5:3.5:bone:steeringwheel&COLOR_0.3<0.2&COLOR_0.0<0.05
 empty=3.2,3.4,3.6,3.10,4.2,4.3,5.0,5.2,5.4,5.5,5.6,5.7,5.8,5.9
 tag=black:3.1:bone:wiper_blade_lf&COLOR_0.0<0.1&COLOR_0.1<0.1 tag=gloss:3.1:bone:wiper_blade_lf&COLOR_0.0<0.1&COLOR_0.1<0.1 tag=tyre:3.1:bone:wiper_blade_lf&COLOR_0.0<0.1&COLOR_0.1<0.1 tag=chrome:4.1:bone:grill&COLOR_1.3>0.5&COLOR_0.0<0.05 tag=steel:4.1:bone:exhaust_pipe_lr tag=lampred:3.3:bone:taillight_l tag=lampclear:3.3:bone:reversinglight_l tag=lensred:3.7:bone:taillight_l_glass bonestyle=lamp:3.3:COLOR_0.3>0 bonestyle=hlamp:3.3:COLOR_1.1<0.1 bonestyle=lens:3.7"
rm -rf out; mkdir -p out
$PY $T $E/$H.fragment $H g_hi out/$H.fragment bodyshell $R > t_hi.txt || { tail -3 t_hi.txt; exit 1; }
$PY $T $MID/$M.fragment $M g_mid out/m0 bodyshell $R > t_mid.txt || { tail -3 t_mid.txt; exit 1; }
$PY $T out/m0 $M g_l1 out/$M.fragment bodyshell $R1 > t_l1.txt || { tail -3 t_l1.txt; exit 1; }
rm -rf out/m0
$PY $T $E/tulip tulip g_low out/tulip chassis put=0.0:body put=0.2:lens put=0.3:glass empty=0.1 "tag=paint:0.0:@0,-0.39,1.0,0,0,1" "tag=gloss:0.0:@-0.2,0.18,-0.09,0,0.99,-0.12" "tag=black:0.0:@-0.2,0.18,-0.09,0,0.99,-0.12" "tag=tyre:0.0:@-0.95,1.47,0.17,-0.99,0,0.14" "tag=steel:0.0:@-0.91,1.58,0.09,-0.7,-0.39,-0.6" "style=0.2:0.2:>-5" "bonestyle=lens:0.2" "style=0.3:0.3:>-5" "bonestyle=glass:0.3" > t_low.txt || { tail -3 t_low.txt; exit 1; }
cp g_hi/anchors.json out/; grep -h "^put\|not one" t_*.txt

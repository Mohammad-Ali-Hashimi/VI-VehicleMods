#!/usr/bin/env python3
"""Channel 33 (damage) census of stock vehicles: its forms, and whether lane 0 (a cell) is shared
between bones.   python tools/research/ch33_census.py [root] [car ...]"""
import sys
from collections import Counter, defaultdict
sys.path.insert(0, "tools/research")
import vehfmt
from skin_census import vertex_bones

root = "game/research/raw"
args = sys.argv[1:]
if args and "/" in args[0]:
    root = args.pop(0)
for car in vehfmt.cars(root):
    if args and car.name not in args:
        continue
    forms = Counter()
    cell_bones = defaultdict(Counter)   # lane0 -> bones
    bone_cells = defaultdict(set)
    nobone = Counter()
    for m in car.models:
        for g in m.geometries:
            c = g.ch33()
            if c is None:
                forms["no ch33"] += g.count
                continue
            vb = vertex_bones(car, m, g)
            for i in range(g.count):
                l0 = int(c[i, 0])
                if l0 & 0x8000:
                    forms[f"ref form lane0={l0:#06x}"] += 1
                    continue
                forms["cell form"] += 1
                if vb is None:
                    bones = {("word", ml.bone_word) for ml in g.meshlets}  # approximate
                    nobone[l0] += 1
                    continue
                for b in vb[i]:
                    cell_bones[l0][car.bone_name(b)] += 1
                    bone_cells[car.bone_name(b)].add(l0)
    print(f"== {car.name}: {dict(forms.most_common(8))}")
    print(f"   cells used: {len(cell_bones)}, lane0 range {min(cell_bones, default=0)}..{max(cell_bones, default=0)}")
    shared = {c: b for c, b in cell_bones.items() if len(b) > 1}
    print(f"   cells holding vertices of >1 bone: {len(shared)}")
    for b in ["bodyshell", "chassis", "door_dside_f", "door_pside_f", "door_dside_r", "bonnet_mesh", "boot_mesh", "boot",
              "window_lf", "windscreen", "bumper_f", "wing_lf", "steeringwheel", "seat_back_lf", "headlight_l"]:
        if b in bone_cells:
            cs = sorted(bone_cells[b])
            print(f"   {b:14s} cells {len(cs):3d}: {cs[:12]}{' ...' if len(cs) > 12 else ''}")
    ex = sorted(shared.items(), key=lambda kv: -sum(kv[1].values()))[:6]
    for c, b in ex:
        print(f"   shared cell {c}: {dict(b.most_common(5))}")

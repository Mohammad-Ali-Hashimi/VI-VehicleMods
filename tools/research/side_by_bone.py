#!/usr/bin/env python3
"""Draw one side of a car model's triangles from outside, coloured by bone (painter's order).
    python tools/research/side_by_bone.py <out.png> <raw folder>:<model>:<geometry>[,...] ...
Red door_*_f, orange door_*_r, grey body/chassis, blue boot, green bonnet, black other."""
import sys
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, "tools/research")
import vehfmt
from skin_census import vertex_bones


def colour(b):
    if b.startswith("door_") and b.endswith("_f"): return (220, 40, 40)
    if b.startswith("door_"): return (255, 150, 0)
    if b in ("bodyshell", "chassis"): return (190, 190, 190)
    if b.startswith("boot"): return (40, 80, 230)
    if b.startswith("bonnet"): return (40, 170, 60)
    return (30, 30, 30)


W, H, S = 1100, 340, 200   # px, px, px per metre
out, panels = sys.argv[1], sys.argv[2:]
img = Image.new("RGB", (W, H * len(panels)), "white")
d = ImageDraw.Draw(img)
for k, spec in enumerate(panels):
    path, mi, gis = spec.split(":")
    c = vehfmt.load(path)
    m = c.models[int(mi)]
    tris = []
    for gi in gis.split(","):
        g = m.geometries[int(gi)]
        vb, P = vertex_bones(c, m, g), g.positions()
        for t in g.triangles:
            q = P[t]
            if q[:, 0].mean() > -0.3:
                continue
            tris.append((q[:, 0].mean(), q, c.bone_name(next(iter(vb[t[0]])))))
    tris.sort(key=lambda x: -x[0])          # inner first, outer (most negative x) last
    for _, q, b in tris:
        pts = [(W / 2 + S * p[1], H * k + H / 2 - S * p[2]) for p in q]
        d.polygon(pts, fill=colour(b))
    d.text((5, H * k + 5), spec, fill="black")
img.save(out)

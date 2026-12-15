#!/usr/bin/env python3
"""Triangles per skin bone of a GTA V add-on car converted to .glb (by its strongest weight).
    python tools/research/source_bones.py <car_hi.glb> [prefix ...]"""
import json
import struct
import sys
from collections import Counter

import numpy as np

f = open(sys.argv[1], "rb").read()
n = struct.unpack_from("<I", f, 12)[0]
js = json.loads(f[20:20 + n])
binary = f[20 + n + 8:]
joints = [js["nodes"][j]["name"] for j in js["skins"][0]["joints"]]


def acc(i):
    a = js["accessors"][i]
    bv = js["bufferViews"][a["bufferView"]]
    o = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
    ct = {5126: "<f4", 5123: "<u2", 5121: "u1", 5125: "<u4"}[a["componentType"]]
    nc = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
    return np.frombuffer(binary, ct, a["count"] * nc, o).reshape(a["count"], nc)


cnt = Counter()
for m in js["meshes"]:
    for p in m["primitives"]:
        J, W = acc(p["attributes"]["JOINTS_0"]), acc(p["attributes"]["WEIGHTS_0"])
        I = acc(p["indices"]).reshape(-1, 3)
        b = J[I[:, 0], np.argmax(W[I[:, 0]], axis=1)]
        cnt.update(joints[k] for k in b)
prefixes = tuple(sys.argv[2:]) or ("mod_", "misc_", "door_", "handle_", "window_")
total = sum(cnt.values())
print(f"{sys.argv[1]}: {total} triangles")
for name, k in sorted(cnt.items()):
    if name.startswith(prefixes):
        print(f"  {name:20s} {k}")

#!/usr/bin/env python3
"""Blank the mod-shop parts of a car in an openrage export, for `rpf9 import`: every primitive of
each matching part keeps one 1 mm triangle, so the part no longer shows on the car.

  python tools/import/blank_parts.py <export archive dir> <out archive dir> <name regex> [--except NAME,...]

A part is matched by the name openrage gives its first nodes (e.g. `tulip_bonnet_mu_01_hi.#ft`).
Writes <out>/<entry>/<entry>.gltf/.bin for each matched entry.
"""
import json
import os
import re
import sys

import numpy as np

src_root, out_root, pattern = sys.argv[1:4]
skip = set()
if "--except" in sys.argv:
    skip = set(sys.argv[sys.argv.index("--except") + 1].split(","))
rx = re.compile(pattern)
DT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}

done = 0
for entry in sorted(os.listdir(src_root)):
    folder = os.path.join(src_root, entry)
    if not os.path.isdir(folder):
        continue
    stem = entry.rsplit(".", 1)[0]
    gpath = os.path.join(folder, stem + ".gltf")
    if not os.path.exists(gpath):
        continue
    g = json.load(open(gpath))
    names = [n.get("name", "") for n in g["nodes"][:3]]
    name = next((n.split(".#")[0] for n in names if rx.search(n)), None)
    if not name or name in skip:
        continue
    buf = bytearray(open(os.path.join(folder, stem + ".bin"), "rb").read())

    def read(ai):
        a = g["accessors"][ai]
        v = g["bufferViews"][a["bufferView"]]
        dt, nc = DT[a["componentType"]], NC[a["type"]]
        esz = np.dtype(dt).itemsize * nc
        start = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        stride = v.get("byteStride") or esz
        idx = start + np.arange(min(a["count"], 3))[:, None] * stride + np.arange(esz)[None, :]
        return np.frombuffer(bytes(np.frombuffer(buf, np.uint8)[idx].reshape(-1)), dt).reshape(-1, nc)

    def write(ai, arr):
        a = dict(g["accessors"][ai])
        data = np.ascontiguousarray(arr.astype(DT[a["componentType"]])).tobytes()
        while len(buf) % 4:
            buf.append(0)
        g["bufferViews"].append({"buffer": 0, "byteOffset": len(buf), "byteLength": len(data)})
        buf.extend(data)
        a.pop("byteOffset", None)
        a.pop("sparse", None)
        a["bufferView"] = len(g["bufferViews"]) - 1
        a["count"] = int(arr.shape[0])
        if a["type"] == "VEC3" and a["componentType"] == 5126:
            a["min"], a["max"] = arr.min(0).tolist(), arr.max(0).tolist()
        else:
            a.pop("min", None)
            a.pop("max", None)
        g["accessors"].append(a)
        return len(g["accessors"]) - 1

    for mesh in g["meshes"]:
        for prim in mesh["primitives"]:
            attrs = prim["attributes"]
            if g["accessors"][attrs["POSITION"]]["count"] < 3:
                continue
            new = {}
            for k, ai in attrs.items():
                arr = read(ai).astype(np.float64)
                if k == "POSITION":
                    c = arr[0]
                    arr = np.array([c, c + [0.001, 0, 0], c + [0, 0.001, 0]])
                new[k] = write(ai, arr)
            prim["attributes"] = new
            prim["indices"] = write(prim["indices"], np.array([[0], [1], [2]]))
    g["buffers"][0]["byteLength"] = len(buf)
    g["buffers"][0]["uri"] = stem + ".bin"
    od = os.path.join(out_root, entry)
    os.makedirs(od, exist_ok=True)
    open(os.path.join(od, stem + ".bin"), "wb").write(bytes(buf))
    json.dump(g, open(os.path.join(od, stem + ".gltf"), "w"))
    done += 1
print(f"blanked {done} parts")

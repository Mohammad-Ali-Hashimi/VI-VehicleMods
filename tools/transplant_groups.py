#!/usr/bin/env python3
"""Put new geometry into an openrage glTF export of a GTA VI car, for `rpf9 import`.

  python tools/transplant_groups.py <src_dir> <stem> <groups_dir> <out_dir> <bone> \
      put=<mesh>.<prim>:<group> ... empty=<mesh>.<prim>[,<mesh>.<prim>...]

put:   the primitive's vertices and triangles become the group's (groups_dir/<group>.npz from
       tools/suzuki_groups.py: pos, nrm, uv, idx), every vertex bound wholly to <bone>. Each
       attribute keeps its accessor's format; tangents are made from the normals, every UV set
       takes the group's UVs, and each colour set takes the primitive's most common colour.
empty: the primitive keeps only one tiny triangle (its first three vertices, 1 mm apart at the
       bone's origin), so the part disappears.
The geometry must stay within the old vertex and triangle counts to be patched in place.
"""
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

src_dir, stem, groups_dir, out_dir, bone = sys.argv[1:6]
puts, empties = {}, set()
for a in sys.argv[6:]:
    if a.startswith("put="):
        where, grp = a[4:].split(":")
        m, p = map(int, where.split("."))
        puts[(m, p)] = grp
    elif a.startswith("empty="):
        for w in a[6:].split(","):
            m, p = map(int, w.split("."))
            empties.add((m, p))

g = json.load(open(f"{src_dir}/{stem}.gltf"))
buf = bytearray(open(f"{src_dir}/{stem}.bin", "rb").read())
DT = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32, 5120: np.int8, 5122: np.int16}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}

joints = [g["nodes"][j].get("name") for j in g["skins"][0]["joints"]]
bone_index = joints.index(bone)


def read(ai):
    a = g["accessors"][ai]
    v = g["bufferViews"][a["bufferView"]]
    dt, nc = DT[a["componentType"]], NC[a["type"]]
    esz = np.dtype(dt).itemsize * nc
    start = v.get("byteOffset", 0) + a.get("byteOffset", 0)
    stride = v.get("byteStride") or esz
    idx = start + np.arange(a["count"])[:, None] * stride + np.arange(esz)[None, :]
    return np.frombuffer(bytes(np.frombuffer(buf, np.uint8)[idx].reshape(-1)), dt).reshape(a["count"], nc)


def write(ai_template, arr, target="ARRAY_BUFFER"):
    a = dict(g["accessors"][ai_template])
    dt = DT[a["componentType"]]
    data = np.ascontiguousarray(arr.astype(dt)).tobytes()
    while len(buf) % 4:
        buf.append(0)
    g["bufferViews"].append({"buffer": 0, "byteOffset": len(buf), "byteLength": len(data)})
    buf.extend(data)
    a.pop("byteOffset", None)
    a.pop("sparse", None)
    a["bufferView"] = len(g["bufferViews"]) - 1
    a["count"] = int(arr.shape[0])
    if a["type"] == "VEC3" and a["componentType"] == 5126:
        a["min"] = arr.min(0).astype(float).tolist()
        a["max"] = arr.max(0).astype(float).tolist()
    else:
        a.pop("min", None)
        a.pop("max", None)
    g["accessors"].append(a)
    return len(g["accessors"]) - 1


def tangents(n):
    up = np.where(np.abs(n[:, 2:3]) < 0.9, [[0, 0, 1]], [[1, 0, 0]])
    t = np.cross(up, n)
    t /= np.linalg.norm(t, axis=1, keepdims=True) + 1e-9
    return np.hstack([t, np.ones((len(n), 1))])


def joints_weights(a_j, a_w, n):
    jt = np.zeros((n, NC[g["accessors"][a_j]["type"]]))
    jt[:, 0] = bone_index
    w = np.zeros((n, NC[g["accessors"][a_w]["type"]]))
    w[:, 0] = 255 if g["accessors"][a_w]["componentType"] == 5121 else (65535 if g["accessors"][a_w]["componentType"] == 5123 else 1.0)
    return jt, w


for mi, mesh in enumerate(g["meshes"]):
    for pi, prim in enumerate(mesh["primitives"]):
        key = (mi, pi)
        attrs = prim["attributes"]
        old_n = g["accessors"][attrs["POSITION"]]["count"]
        old_t = g["accessors"][prim["indices"]]["count"] // 3
        if key in puts:
            grp = np.load(Path(groups_dir) / f"{puts[key]}.npz")
            pos, nrm, uv, idx = grp["pos"], grp["nrm"], grp["uv"], grp["idx"]
            n = len(pos)
            if n > old_n or len(idx) > old_t:
                sys.exit(f"{mi}.{pi} {puts[key]}: {n} verts / {len(idx)} tris > {old_n} / {old_t}")
            new = {}
            for name, ai in attrs.items():
                if name == "POSITION":
                    arr = pos
                elif name == "NORMAL":
                    arr = nrm / (np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-9)
                elif name == "TANGENT":
                    arr = tangents(nrm)
                elif name.startswith("TEXCOORD_"):
                    arr = np.column_stack([uv[:, 0], 1.0 - uv[:, 1]])  # Blender UV origin is bottom-left
                    arr = np.where(np.abs(arr) > 3.9, arr - np.floor(arr), arr)  # the game stores -4..4
                elif name.startswith("COLOR_"):
                    old = read(ai)
                    common = Counter(map(tuple, old.tolist())).most_common(1)[0][0]
                    arr = np.tile(np.array(common), (n, 1))
                elif name == "JOINTS_0":
                    arr = joints_weights(ai, attrs["WEIGHTS_0"], n)[0]
                elif name == "WEIGHTS_0":
                    arr = joints_weights(attrs["JOINTS_0"], ai, n)[1]
                else:
                    sys.exit(f"{mi}.{pi}: no rule for attribute {name}")
                new[name] = write(ai, np.asarray(arr))
            prim["attributes"] = new
            prim["indices"] = write(prim["indices"], idx.reshape(-1, 1))
            print(f"put   {mi}.{pi:<2} {puts[key]:<6} {n:6d} verts {len(idx):6d} tris (was {old_n} / {old_t})")
        elif key in empties:
            new = {}
            for name, ai in attrs.items():
                arr = read(ai)[:3].astype(np.float64)
                if name == "POSITION":
                    arr = np.array([[0, 0, 0], [0.001, 0, 0], [0, 0.001, 0]], np.float64)
                elif name in ("JOINTS_0", "WEIGHTS_0"):
                    jt, w = joints_weights(attrs["JOINTS_0"], attrs["WEIGHTS_0"], 3)
                    arr = jt if name == "JOINTS_0" else w
                new[name] = write(ai, arr)
            prim["attributes"] = new
            prim["indices"] = write(prim["indices"], np.array([[0], [1], [2]]))
            print(f"empty {mi}.{pi:<2} (was {old_n} / {old_t})")

g["buffers"][0]["byteLength"] = len(buf)
Path(out_dir).mkdir(parents=True, exist_ok=True)
g["buffers"][0]["uri"] = f"{stem}.bin"
open(f"{out_dir}/{stem}.bin", "wb").write(bytes(buf))
json.dump(g, open(f"{out_dir}/{stem}.gltf", "w"))
print("written", f"{out_dir}/{stem}.gltf")

#!/usr/bin/env python3
"""Offline check of a built car before any console test, from its raw export (openrage glTF):
- every triangle on one bone (by the vertices' first blend index, weight lane 0);
- no triangle with an edge over 0.8 m (slivers);
- an OBJ of the car with the doors, bonnet and boot opened about their bones, to render
  (tools/blender: render the OBJ, or any glTF viewer).
    python tools/research/open_parts_check.py <raw export dir> <out.obj> [--closed]
Exit status 1 when a check fails."""
import glob
import json
import sys

import numpy as np

DT = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32, 5120: np.int8, 5122: np.int16}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
MAX_EDGE = 0.8
# hinge bone: (axis, degrees); the driver's side opens to -x, the passenger's to +x
OPEN = {"door_dside_f": ("z", -60), "door_pside_f": ("z", 60), "door_dside_r": ("z", -60),
        "door_pside_r": ("z", 60), "bonnet": ("x", 45), "boot": ("x", -60)}


def main():
    raw, out = sys.argv[1], sys.argv[2]
    closed = "--closed" in sys.argv
    path = glob.glob(f"{raw}/**/*.gltf", recursive=True)[0]
    g = json.load(open(path))
    buf = open(path[:-5] + ".bin", "rb").read()

    def acc(i):
        a = g["accessors"][i]
        v = g["bufferViews"][a["bufferView"]]
        dt, nc = DT[a["componentType"]], NC[a["type"]]
        esz = np.dtype(dt).itemsize * nc
        start = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        stride = v.get("byteStride") or esz
        idx = start + np.arange(a["count"])[:, None] * stride + np.arange(esz)[None, :]
        return np.frombuffer(bytes(np.frombuffer(buf, np.uint8)[idx].reshape(-1)), dt).reshape(a["count"], nc)

    nodes = g["nodes"]
    joints = g["skins"][0]["joints"]
    jname = [nodes[j].get("name") for j in joints]
    parent = {}
    for i, n in enumerate(nodes):
        for c in n.get("children", []):
            parent[c] = i
    ibm = acc(g["skins"][0]["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1)
    # bind-pose world of each joint, model frame (the meshes' frame)
    world = {jname[k]: np.linalg.inv(ibm[k]) for k in range(len(joints))}

    def under(k, hinge):
        n = joints[k]
        while True:
            if nodes[n].get("name") == hinge:
                return True
            if n not in parent:
                return False
            n = parent[n]

    def rotation(axis, deg):
        a = np.radians(deg)
        c, s = np.cos(a), np.sin(a)
        return {"x": np.array([[1, 0, 0], [0, c, -s], [0, s, c]]),
                "z": np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])}[axis]

    moves = {}  # joint index -> (pivot, R)
    if not closed:
        for k in range(len(joints)):
            for hinge, (axis, deg) in OPEN.items():
                if hinge in world and under(k, hinge):
                    moves[k] = (world[hinge][:3, 3], rotation(axis, deg))

    fails, lines, vbase = 0, [], 1
    for mi, mesh in enumerate(g["meshes"]):
        for pi, p in enumerate(mesh["primitives"]):
            a = p["attributes"]
            pos = acc(a["POSITION"]).astype(np.float64)
            idx = acc(p["indices"]).reshape(-1, 3).astype(np.int64)
            jo, wt = acc(a["JOINTS_0"]).astype(np.int64), acc(a["WEIGHTS_0"]).astype(np.float64)
            bone = jo[np.arange(len(jo)), wt.argmax(1)]
            mixed = (bone[idx] != bone[idx][:, :1]).any(1)
            p3 = pos[idx]
            edge = np.stack([np.linalg.norm(p3[:, i] - p3[:, (i + 1) % 3], axis=1) for i in range(3)], 1).max(1)
            longs = edge > MAX_EDGE
            if len(idx) > 1 and (mixed.any() or longs.any()):
                fails += 1
                bad = sorted({jname[b] for b in bone[idx[mixed]].reshape(-1)})
                print(f"FAIL {mi}.{pi}: {int(mixed.sum())} triangles on two bones {bad[:6]}, "
                      f"{int(longs.sum())} with an edge over {MAX_EDGE} m (longest {edge.max():.2f})")
            moved = pos.copy()
            for k, (pivot, R) in moves.items():
                sel = bone == k
                moved[sel] = (pos[sel] - pivot) @ R.T + pivot
            if len(idx) > 1:
                lines.append(f"o m{mi}_{pi}")
                lines += [f"v {x:.4f} {y:.4f} {z:.4f}" for x, y, z in moved]
                lines += [f"f {a_ + vbase} {b_ + vbase} {c_ + vbase}" for a_, b_, c_ in idx]
                vbase += len(pos)
    open(out, "w").write("\n".join(lines) + "\n")
    print("opened:", sorted({h for h in OPEN if h in world}) if not closed else "none", "->", out)
    print("checks:", "PASS" if not fails else f"FAIL in {fails} geometries")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

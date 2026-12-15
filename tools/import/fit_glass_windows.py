#!/usr/bin/env python3
"""Refit each breakable window of a built car to its new glass, in place in the archive.

    python tools/import/fit_glass_windows.py <archive.rpf> <row start> <raw export folder> [--dry-run]

A vehicle fragment's glass block (root +0xF0, HWGV) has one window per glass piece. The first 64
bytes of a window are a row-vector 4x4 matrix: [x y z 1] @ M = (u, v, d, w) maps a model-space
point of that window's glass to its shattermap cell (u in 0..width, v in 0..rows) and its distance
d from the window's plane (stock glass: |d| < 0.06 m). See docs/vehicle-format.md, "Glass".

New glass that lies off its window's plane or outside its map is broken wrongly by the game
(the M3 G80 on the Bogan: black shards and streaks after a break-in, findings 2026-12-10). This
rewrites each matrix from the new glass on that window's bone: the plane through the glass, the
stock axes' directions projected onto it, and the stock scale (cells per metre), shrunk where the
glass would not fit the map; centred on the map. The map's size and contents are kept.

<row start>: `rpf9 list --json` "start" of the fragment's row; the body is stored raw at start+0x10.
<raw export folder>: `VIMOD_RAW=1 rpf9 export` of that fragment from <archive.rpf>.
"""
import struct
import sys

import numpy as np

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent / "research"))
import fragdebug  # noqa: E402
import vehfmt  # noqa: E402
from skin_census import vertex_bones  # noqa: E402

GLASS = 0xFA9CC069   # vehicle_vehglass


def main():
    archive, start, raw = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    dry = "--dry-run" in sys.argv
    car = vehfmt.load(raw)
    frag = fragdebug.parse(car.path + ".debug.txt")
    pts = {}
    for m in car.models:
        for g in m.geometries:
            if g.shader_hash != GLASS:
                continue
            vb, P = vertex_bones(car, m, g), g.positions()
            used = set(np.unique(g.triangles).tolist())
            if vb is None:
                continue
            for i in used:
                for b in vb[i]:
                    pts.setdefault(b, []).append(P[i])
    with open(archive, "rb") as f:
        f.seek(start + 0x10)
        assert f.read(len(car.v)) == car.v, "the archive's row is not this export"
    patches = []
    for w in frag["windows"]:
        bone = frag["groups"][frag["children"][w["child"]]["group"]]["bone"]
        name = car.bone_name(bone)
        M = np.array(struct.unpack_from("<16f", w["header"], 0), dtype=np.float64).reshape(4, 4)
        P = np.array(pts.get(bone, []))
        if len(P) < 3:
            print(f"  {name:20s} no new glass on this bone: kept")
            continue
        H = np.c_[P, np.ones(len(P))]
        before = H @ M
        su, sv = np.linalg.norm(M[:3, 0]), np.linalg.norm(M[:3, 1])
        n_old = M[:3, 2] / np.linalg.norm(M[:3, 2])
        c = P.mean(axis=0)
        _, _, vt = np.linalg.svd(P - c)
        n = vt[2] * (1 if vt[2] @ n_old >= 0 else -1)
        u = M[:3, 0] / su
        u = u - (u @ n) * n
        u /= np.linalg.norm(u)
        v = np.cross(n, u)
        if v @ M[:3, 1] < 0:
            v = -v
        pu, pv = (P - c) @ u, (P - c) @ v
        width, rows = w["width"], w["rows"]
        su = min(su, (width - 1.0) / max(np.ptp(pu), 1e-6))
        sv = min(sv, (rows - 1.0) / max(np.ptp(pv), 1e-6))
        mu, mv = (pu.max() + pu.min()) / 2, (pv.max() + pv.min()) / 2
        N = M.copy()
        N[:3, 0], N[:3, 1], N[:3, 2] = su * u, sv * v, n
        N[3, 0] = width / 2 - su * (u @ c + mu)
        N[3, 1] = rows / 2 - sv * (v @ c + mv)
        N[3, 2] = -(n @ c)
        after = H @ N
        print(f"  {name:20s} n={len(P):4d} map {width}x{rows}: "
              f"u {before[:, 0].min():6.1f}..{before[:, 0].max():6.1f} -> {after[:, 0].min():5.1f}..{after[:, 0].max():5.1f}  "
              f"v {before[:, 1].min():6.1f}..{before[:, 1].max():6.1f} -> {after[:, 1].min():5.1f}..{after[:, 1].max():5.1f}  "
              f"d {np.abs(before[:, 2]).max():.2f} -> {np.abs(after[:, 2]).max():.2f}")
        at = car.v.find(bytes(w["header"]))
        assert at >= 0 and car.v.find(bytes(w["header"]), at + 1) < 0, "window header not unique"
        patches.append((start + 0x10 + at, struct.pack("<16f", *N.astype(np.float32).ravel())))
    if dry:
        print("dry run: nothing written")
        return
    with open(archive, "r+b") as f:
        for at, b in patches:
            f.seek(at)
            f.write(b)
    print(f"{len(patches)} window matrices written into {archive}")


if __name__ == "__main__":
    main()

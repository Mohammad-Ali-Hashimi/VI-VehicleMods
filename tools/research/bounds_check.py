#!/usr/bin/env python3
"""Bounds of a vehicle model: drawable box, geometry boxes and meshlet spheres against the vertices.
    python tools/research/bounds_check.py <raw export folder> ..."""
import struct
import sys

import numpy as np

sys.path.insert(0, "tools/research")
import vehfmt  # noqa: E402


def half(h):
    return float(np.frombuffer(struct.pack("<H", h), np.float16)[0])


def sphere(ml):
    w0, _, w2, w3 = ml.words
    e = (w2 >> 28) & 0xF
    f = [w2 & 0xFFF, (w2 >> 12) & 0xFFF, w3 & 0xFFF]
    return np.array([(x - 2048) * 2.0 ** (e - 4) for x in f]), half(w0 >> 16)


for path in sys.argv[1:]:
    c = vehfmt.load(path)
    allp, bad_box, bad_sph, nsph, loose = [], 0, 0, 0, []
    for m in c.models:
        for g in m.geometries:
            P = g.positions()
            Q = P[np.unique(g.triangles)]
            allp.append(Q)
            lo, hi = np.array(g.box[0]), np.array(g.box[1])
            if np.abs(Q.min(0) - lo).max() > 0.01 or np.abs(Q.max(0) - hi).max() > 0.01:
                bad_box += 1
            for ml in g.meshlets:
                ctr, r = sphere(ml)
                d = np.linalg.norm(P[ml.vertices] - ctr, axis=1).max()
                nsph += 1
                loose.append(r - d)
                if d > r * 1.001 + 1e-3:
                    bad_sph += 1
    A = np.vstack(allp)
    print(f"{c.name}: drawable box {np.round(c.box, 3).tolist()} vertices {A.min(0).round(3)} .. {A.max(0).round(3)}; "
          f"geometry boxes off by >1 cm: {bad_box}; meshlet spheres not holding their vertices: {bad_sph}/{nsph}; "
          f"median slack {np.median(loose):.3f} m")

#!/usr/bin/env python3
"""Rewrite channel 33 of a built car's glass in the stock bone form, in place: lane 0 = 0x8000 | the
vertex's own bone, lanes 1-3 = its model position * 8192 + 32768 (stock side windows: bone form,
reference = position, measured 2026-12-09). Nothing else changes.
    python tools/research/glass_boneform.py <archive in> <archive out> <row start> <raw export> [shader hex]"""
import shutil
import struct
import sys

import numpy as np

sys.path.insert(0, "tools/research")
import vehfmt  # noqa: E402
from skin_census import vertex_bones  # noqa: E402

src, out, start, raw = sys.argv[1:5]
start = int(start)
shader = sys.argv[5] if len(sys.argv) > 5 else "FA9CC069"   # a shader hash, or "all"
c = vehfmt.load(raw)
with open(src, "rb") as f:
    f.seek(start + 0x10)
    assert f.read(len(c.v)) == c.v, "archive and export differ"
shutil.copyfile(src, out)
phys = start + 0x10 + len(c.v)
with open(out, "r+b") as f:
    for m in c.models:
        for g in m.geometries:
            if (shader != "all" and g.shader_hash != int(shader, 16)) or g.count < 10 or 33 not in g.channels:
                continue
            ch = g.channels[33]
            assert ch.size == 8
            vb, P = vertex_bones(c, m, g), g.positions()
            if vb is None:
                continue
            q = np.clip(np.round(P * 8192 + 32768), 0, 65535).astype(np.uint16)
            rows = bytearray()
            for i in range(g.count):
                b = max(vb[i], key=vb[i].get) if isinstance(vb[i], dict) else min(vb[i])
                rows += struct.pack("<4H", 0x8000 | b, *q[i])
            f.seek(phys + g.data_at + ch.offset)
            f.write(rows)
            print(f"M{m.index}g{g.index}: {g.count} vertices in bone form")

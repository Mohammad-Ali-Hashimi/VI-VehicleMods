#!/usr/bin/env python3
"""Hide geometries of a built car in place for an in-game bisection: every vertex's position
(channel 0) is set to the first vertex's, so the geometry draws nothing. Nothing else changes.
    python tools/research/collapse_slot.py <archive in> <archive out> <row start> <raw export> M.G [M.G ...]"""
import shutil
import sys

sys.path.insert(0, "tools/research")
import vehfmt  # noqa: E402

src, out, start, raw = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
want = {tuple(int(x) for x in s.split(".")) for s in sys.argv[5:]}
c = vehfmt.load(raw)
with open(src, "rb") as f:
    f.seek(start + 0x10)
    assert f.read(len(c.v)) == c.v, "archive and export differ"
shutil.copyfile(src, out)
phys = start + 0x10 + len(c.v)
with open(out, "r+b") as f:
    for m in c.models:
        for g in m.geometries:
            if (m.index, g.index) in want:
                ch = g.channels[0]
                f.seek(phys + g.data_at + ch.offset)
                f.write(g.data[ch.offset:ch.offset + ch.size] * g.count)
                print(f"collapsed M{m.index}g{g.index}: {g.count} vertices")

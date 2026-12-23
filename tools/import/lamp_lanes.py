#!/usr/bin/env python3
"""Give the vertices of a built car's lamps the damage lanes stock lamps have, in place.

Channel 33 ties a vertex to a damage cell, or (bit 15 of the first lane) to a bone with its own place as
the other three lanes: 0x8000 | bone, then x, y, z * 8192 + 32768. The import gives new vertices the lanes
of the nearest old one, and in a slot that holds the lamps of both ends that put the M340i's headlights in
cells of the rear lamps (2026-12-23). Every vertex of the lamp slots gets the bone form of its own bone.

    python tools/import/lamp_lanes.py <archive> <row start> <raw export> <level>:<model>.<geometry> ..."""
import collections
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "research"))
import vehfmt  # noqa: E402
from skin_census import vertex_bones  # noqa: E402


def main():
    archive, start, raw = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    c = vehfmt.load(raw)
    with open(archive, "rb") as f:
        f.seek(start + 0x10)
        assert f.read(len(c.v)) == c.v, "archive and export differ"
    wanted = set(sys.argv[4:])
    with open(archive, "r+b") as f:
        for m in c.models:
            for g in m.geometries:
                key = f"{m.level}:{m.index}.{g.index}"
                if key not in wanted:
                    continue
                wanted.discard(key)
                lanes, on, pos = g.ch33().copy(), vertex_bones(c, m, g), g.positions()
                assert lanes.shape[1] == 4 and on is not None, f"{key}: other form"
                bones = np.array([next(iter(b)) for b in on])
                lanes[:, 0] = 0x8000 | bones
                lanes[:, 1:] = np.clip(np.round(pos * 8192) + 32768, 0, 65535)
                f.seek(start + 0x10 + len(c.v) + g.data_at + g.channels[33].offset)
                f.write(lanes.astype("<u2").tobytes())
                n = collections.Counter(c.bone_name(int(b)) for b in bones)
                print(f"{key}: {g.count} vertices in bone form,", ", ".join(f"{k} {x}" for k, x in n.most_common()))
    assert not wanted, f"no such geometry: {wanted}"


if __name__ == "__main__":
    main()

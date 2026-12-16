#!/usr/bin/env python3
"""Free new vertices from the damage cells of the donor's opening parts, in place.

transplant_groups.py gives each new vertex the channel-33 lanes (damage cell and its parameters) of the
nearest stock vertex. A body vertex near the donor's bonnet or boot then lands in a cell that belongs to
that part, and in game it is dragged along when the part opens: on the i8-on-Coquette the front of the
body rose with the bonnet and fans of slabs stood up with the boot (2026-12-17). A vertex in another
part's cell that is itself on that part is fine (test A, 2026-12-09: a cell does not stop a vertex
following its own bone).

Every vertex in cell form whose cell belongs, in the stock donor, to an opening part it is not on takes
the lanes of the nearest stock vertex in a body cell instead (a cell no opening part owns), so it still
crumples with the body. (The first version gave such vertices the bone form; crash damage then tore the
body into shards, since bone-form vertices do not follow the cells around them: 2026-12-17.)

    python tools/import/fix_cells.py <archive> <row start> <raw export of the built car>
        <raw export of the stock donor>
"""
import collections
import struct
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "research"))
import vehfmt  # noqa: E402
from skin_census import vertex_bones  # noqa: E402

MOVING = ("bonnet", "boot", "door_", "window_", "windscreen", "hatch")  # parts that open, not ones that only break off


def part(name):
    """The opening part a bone belongs to (bonnet_mesh -> bonnet), or None for the body."""
    for p in MOVING:
        if name.startswith(p):
            return name.replace("_mesh", "")
    return None


def cell_owners(car):
    """{cell: the bone most stock vertices in that cell are on}."""
    own = collections.defaultdict(collections.Counter)
    for m in car.models:
        if m.level:
            continue
        for g in m.geometries:
            c, vb = g.ch33(), vertex_bones(car, m, g)
            if c is None or vb is None or c.shape[1] != 4:
                continue
            for i in range(g.count):
                if not c[i, 0] & 0x8000:
                    for b in vb[i]:
                        own[int(c[i, 0])][car.bone_name(b)] += 1
    return {cell: cnt.most_common(1)[0][0] for cell, cnt in own.items()}


def body_cells(car, owners):
    """Stock vertices in cell form whose cell no opening part owns: (positions, their 4 lanes)."""
    pos, lanes = [], []
    for m in car.models:
        if m.level:
            continue
        for g in m.geometries:
            c = g.ch33()
            if c is None or c.shape[1] != 4:
                continue
            keep = np.array([not (int(x) & 0x8000) and owners.get(int(x)) is not None and part(owners[int(x)]) is None
                             for x in c[:, 0]])
            if keep.any():
                pos.append(g.positions()[keep])
                lanes.append(c[keep])
    return np.concatenate(pos), np.concatenate(lanes)


def nearest(points, ref, chunk=512):
    """Index of the nearest ref point for each point (|p|^2 - 2 p.r + |r|^2, float32, in chunks)."""
    ref = ref.astype(np.float32)
    rr = (ref * ref).sum(1)
    out = np.empty(len(points), np.int64)
    for i in range(0, len(points), chunk):
        p = points[i:i + chunk].astype(np.float32)
        out[i:i + chunk] = (rr[None, :] - 2 * p @ ref.T).argmin(1)
    return out


def main():
    archive, start, built_raw, donor_raw = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
    built, donor = vehfmt.load(built_raw), vehfmt.load(donor_raw)
    owners = cell_owners(donor)
    ref_pos, ref_lanes = body_cells(donor, owners)
    with open(archive, "rb") as f:
        f.seek(start + 0x10)
        assert f.read(len(built.v)) == built.v, "archive and export differ"
    phys = start + 0x10 + len(built.v)
    total = 0
    with open(archive, "r+b") as f:
        for m in built.models:
            if m.level:  # only level 0 holds our geometry; the mid model's level 1 is still stock
                continue
            for g in m.geometries:
                if 33 not in g.channels or g.channels[33].size != 8 or g.count < 10:
                    continue
                vb = vertex_bones(built, m, g)
                if vb is None:
                    continue
                c, P = g.ch33().copy(), g.positions()
                bad = []
                for i in range(g.count):
                    if c[i, 0] & 0x8000:
                        continue
                    owner = owners.get(int(c[i, 0]))
                    cell_part = part(owner) if owner else None
                    if cell_part and not any(part(built.bone_name(b)) == cell_part for b in vb[i]):
                        bad.append(i)
                if bad:
                    bad = np.array(bad)
                    c[bad] = ref_lanes[nearest(P[bad], ref_pos)]
                    f.seek(phys + g.data_at + g.channels[33].offset)
                    f.write(c.astype("<u2").tobytes())
                    print(f"M{m.index}g{g.index}: {len(bad)} of {g.count} vertices moved to body cells")
                    total += len(bad)
    print(f"cells: {total} vertices moved out of opening parts' cells")


if __name__ == "__main__":
    main()

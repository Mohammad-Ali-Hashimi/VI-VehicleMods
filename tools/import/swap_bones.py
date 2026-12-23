#!/usr/bin/env python3
"""Let two bones trade names, in place, so that a part the game finds by bone name hangs on another
parent. The game puts the rear plate at the bone `plate_r`, which on the '72 Tulip is a child of
`bumper_r`: on a car whose plate sits on the boot lid it stays in the air when the boot opens. Bones are
stored parents first with sibling and subtree indices, so one can't be given another parent in place; but
`boot_breakin` (where a thief works at the lock) is a child of `boot` without geometry, and the two trade.

    python tools/import/swap_bones.py <archive> <row start> <raw export> <bone> <bone on the wanted parent> [<bone> <bone> ...]

Afterwards the first name belongs to the second bone, which gets the first one's place and direction; the
first bone keeps its place under the second's name, so the physics that hang on its index stay right. A bone's
children stay with the old one (a lamp's `_glass`, bound to its own place), and the second must have none. The
names are swapped everywhere the file holds them: bone record (hash at +0x1C, name pointer +0x30, tag
+0x4A), the hash map at skeleton +0x20, the w of the second table of locals (+0x38, move_hinges.py), and
the physics groups, whose hash at +0x08 must be that of the bone they name at +0x10.

Not for lamps: a lamp whose name moved goes dark in the game, all but its glow point."""
import struct
import sys

import numpy as np

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent / "research"))
import vehfmt  # noqa: E402
from move_hinges import rot  # noqa: E402


def quaternion(m):
    """x, y, z, w of a rotation matrix."""
    k = np.array([[m[0, 0] - m[1, 1] - m[2, 2], 0, 0, 0],
                  [m[0, 1] + m[1, 0], m[1, 1] - m[0, 0] - m[2, 2], 0, 0],
                  [m[0, 2] + m[2, 0], m[1, 2] + m[2, 1], m[2, 2] - m[0, 0] - m[1, 1], 0],
                  [m[2, 1] - m[1, 2], m[0, 2] - m[2, 0], m[1, 0] - m[0, 1], m[0, 0] + m[1, 1] + m[2, 2]]])
    return np.linalg.eigh(k)[1][:, -1]


def main():
    archive, start, raw, names = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4:]
    if not names or len(names) % 2 or len(set(names)) < len(names):
        sys.exit(__doc__)
    c = vehfmt.load(raw)
    v = bytearray(c.v)
    with open(archive, "rb") as f:
        f.seek(start + 0x10)
        assert f.read(len(v)) == bytes(v), "archive and export differ"
    sk = vehfmt.ptr(v, c.drawable + 0x18)
    map_at, bones_at, inv_at, locals_at = (vehfmt.ptr(v, sk + o) for o in (0x20, 0x28, 0x30, 0x38))

    world = []
    for bone in c.bones:
        r, p = rot(bone.rotation), np.array(bone.translation, float)
        if bone.parent >= 0:
            pr, pp = world[bone.parent]
            r, p = pr @ r, pr @ p + pp
        world.append((r, p))

    def rows(at):
        return np.frombuffer(bytes(v[at:at + 0x40]), "<f4").reshape(4, 4)[:, :3]

    for a, b in zip(map(c.bone_by_name.__getitem__, names[::2]), map(c.bone_by_name.__getitem__, names[1::2])):
        assert not any(y.parent == b.index for y in c.bones), f"{b.name} has children"
        ra, rb = bones_at + 0x50 * a.index, bones_at + 0x50 * b.index
        la, lb = locals_at + 0x40 * a.index, locals_at + 0x40 * b.index
        for x in (a, b):    # the tables must read as described before anything is written
            r, p = world[x.index]
            assert np.abs(rows(locals_at + 0x40 * x.index) - np.vstack([rot(x.rotation).T, x.translation])).max() < 1e-3
            assert np.abs(rows(inv_at + 0x40 * x.index)[:3] - r).max() < 1e-3, f"{x.name}: inverse bind"

        # the hash map: 8-byte entries (hash, index)
        slots = {}
        for x in (a, b):
            key = struct.pack("<II", x.hash, x.index)
            at = bytes(v).find(key, map_at)
            assert 0 <= at < map_at + 0x10000 and (at - map_at) % 8 == 0, f"{x.name}: not in the hash map"
            slots[x.name] = at
        struct.pack_into("<I", v, slots[a.name] + 4, b.index)
        struct.pack_into("<I", v, slots[b.name] + 4, a.index)

        for off, size in ((0x1C, 4), (0x30, 8), (0x4A, 2)):
            v[ra + off:ra + off + size], v[rb + off:rb + off + size] = v[rb + off:rb + off + size], v[ra + off:ra + off + size]
        v[la + 0x3C:la + 0x40], v[lb + 0x3C:lb + 0x40] = v[lb + 0x3C:lb + 0x40], v[la + 0x3C:la + 0x40]

        groups_at = vehfmt.ptr(v, 0x20)
        for gi in range(vehfmt.u16(v, 0x34) if groups_at is not None else 0):
            at, pair = groups_at + 0x70 * gi, {a.index: (a, b), b.index: (b, a)}
            if vehfmt.u16(v, at + 0x10) in pair:
                was, now = pair[vehfmt.u16(v, at + 0x10)]
                assert vehfmt.u32(v, at + 0x08) == was.hash, f"physics group {gi}: hash"
                struct.pack_into("<I", v, at + 0x08, now.hash)
                print(f"  physics group {gi}: stays on bone {was.index}, now {now.name}")

        # the second bone, now called `first`, goes where the first one is
        r, p = world[a.index]
        pr, pp = world[b.parent] if b.parent >= 0 else (np.eye(3), np.zeros(3))
        lr, lp = pr.T @ r, pr.T @ (p - pp)
        struct.pack_into("<4f", v, rb, *quaternion(lr))
        struct.pack_into("<3f", v, rb + 0x10, *lp)
        for k in range(3):
            struct.pack_into("<3f", v, lb + 16 * k, *lr[:, k])
            struct.pack_into("<3f", v, inv_at + 0x40 * b.index + 16 * k, *r[k, :])
        struct.pack_into("<3f", v, lb + 0x30, *lp)
        struct.pack_into("<3f", v, inv_at + 0x40 * b.index + 0x30, *(-r.T @ p))
        print(f"{a.name}: bone {a.index} -> {b.index}, on {c.bones[b.parent].name}, at {np.round(p, 3).tolist()}")
    with open(archive, "r+b") as f:
        f.seek(start + 0x10)
        f.write(v)


if __name__ == "__main__":
    main()

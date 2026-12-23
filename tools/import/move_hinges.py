#!/usr/bin/env python3
"""Move hinge bones (doors, boot, bonnet) of a built car to the new body's hinge line, in place, without
moving anything at rest:
- the hinge bone's local translation moves by the offset, so the part turns about the new point;
- each direct child's local translation moves back by the same offset (in the hinge's frame), so the
  children (door_dside_f -> mirror, handle, doorcard; boot -> boot_mesh) stay where they were;
- the hinge bone's inverse bind is rewritten for its new place, so vertices bound to the hinge bone
  itself stay put too.
    python tools/import/move_hinges.py <archive> <row start> <raw export> bone=x,y,z ...
x, y, z: the new world position (model space, metres); "-" keeps that coordinate, "~d" moves it by d.
Bone record: rotation (quaternion x, y, z, w) at +0x00, translation at +0x10; inverse binds 0x40 bytes
each at skeleton +0x30, four columns of xyz+pad, the last the translation (vehicle-format.md section 3).
The skeleton holds every bone's local transform a second time at +0x38 (0x40 bytes each, the translation
at +0x30, the bone's hash in its w). The game puts a closed door back by that one: with only the bone
record moved, a door that had been opened shut 15 cm off its opening (2026-12-23), so both are written."""
import struct
import sys

import numpy as np

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent / "research"))
import vehfmt  # noqa: E402


def rot(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def main():
    archive, start, raw = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    c = vehfmt.load(raw)
    v = c.v
    with open(archive, "rb") as f:
        f.seek(start + 0x10)
        assert f.read(len(v)) == v, "archive and export differ"
    sk = vehfmt.ptr(v, c.drawable + 0x18)
    bones_at, inv_at = vehfmt.ptr(v, sk + 0x28), vehfmt.ptr(v, sk + 0x30)
    locals_at = vehfmt.ptr(v, sk + 0x38)
    n = len(c.bones)

    world = [None] * n
    for i, b in enumerate(c.bones):  # parents come first
        M = np.eye(4)
        M[:3, :3] = rot(b.rotation)
        M[:3, 3] = b.translation
        world[i] = M if b.parent < 0 else world[b.parent] @ M

    def inv_bind(i):
        cols = [struct.unpack_from("<3f", v, inv_at + 0x40 * i + 16 * k) for k in range(4)]
        M = np.eye(4)
        for k in range(4):
            M[:3, k] = cols[k]
        return M

    # the reading must agree with the stored inverse binds before anything is changed (bones moved by
    # move_bones.py, the seats, no longer do: nothing is bound to them)
    err = [np.abs(world[i] @ inv_bind(i) - np.eye(4)).max() for i in range(n)]
    off = [c.bones[i].name for i in range(n) if err[i] > 1e-3]
    assert len(off) < n // 20, f"bone worlds do not match the inverse binds: {off[:10]}"
    if off:
        print("bones whose inverse bind is not their world (left alone):", ", ".join(off))

    writes = []

    def place(index, xyz):
        """A bone's new local translation, in both places that hold it."""
        data = struct.pack("<3f", *xyz)
        writes.append((bones_at + 0x50 * index + 0x10, data))
        writes.append((locals_at + 0x40 * index + 0x30, data))

    for spec in sys.argv[4:]:
        name, xyz = spec.split("=")
        b = c.bone_by_name[name]
        i = b.index
        assert err[i] < 1e-3, f"{name}: world does not match its inverse bind"
        old = world[i][:3, 3]
        new = np.array([old[k] if s == "-" else old[k] + float(s[1:]) if s[0] == "~" else float(s) for k, s in enumerate(xyz.split(","))])
        d = new - old
        parent_R = world[b.parent][:3, :3] if b.parent >= 0 else np.eye(3)
        t = np.array(b.translation) + parent_R.T @ d
        place(i, t)
        R = world[i][:3, :3]
        for ch in c.bones:
            if ch.parent == i:
                tc = np.array(ch.translation) - R.T @ d
                place(ch.index, tc)
                print(f"  child {ch.name}: kept in place")
        # physics: each fragment child is placed by its group's bone times its own transform (openrage
        # checks this against the composite's matrices), and the bounds listed by bone sit at an offset
        # from their bone: move both back so the collision stays where it was
        groups_at, children_at = vehfmt.ptr(v, 0x20), vehfmt.ptr(v, 0x28)
        for gi in range(vehfmt.u16(v, 0x34) if groups_at is not None else 0):
            gr = groups_at + 0x70 * gi
            if vehfmt.u16(v, gr + 0x10) != i:
                continue
            first, last = vehfmt.u16(v, gr + 0x1A), vehfmt.u16(v, gr + 0x1E)
            for ci in range(first, last):
                at = children_at + 0x50 * ci + 0x10
                t = np.array(struct.unpack_from("<3f", v, at)) - R.T @ d
                writes.append((at, struct.pack("<3f", *t)))
            print(f"  physics group {gi}: children {first}..{last - 1} kept in place")
        bb = vehfmt.ptr(v, 0x38)
        if bb is not None:
            entries = vehfmt.ptr(v, bb)
            for k in range(vehfmt.u32(v, bb + 0x10)):
                e = entries + 0x40 * k
                if vehfmt.u32(v, e + 0x38) == b.hash:
                    t = np.array(struct.unpack_from("<3f", v, e + 0x10)) - R.T @ d
                    writes.append((e + 0x10, struct.pack("<3f", *t)))
                    print(f"  bone bound {k} kept in place")
        W = world[i].copy()
        W[:3, 3] = new
        Wi = np.linalg.inv(W)
        writes.append((inv_at + 0x40 * i + 0x30, struct.pack("<3f", *Wi[:3, 3])))
        print(f"{name}: {np.round(old, 3)} -> {np.round(new, 3)} (moved {np.linalg.norm(d):.3f} m)")
    with open(archive, "r+b") as f:
        for at, data in writes:
            f.seek(start + 0x10 + at)
            f.write(data)


if __name__ == "__main__":
    main()

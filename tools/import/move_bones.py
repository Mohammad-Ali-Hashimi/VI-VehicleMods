#!/usr/bin/env python3
"""Move bones of a built car's skeleton in place (local translation, metres), for bones no geometry
uses, such as the seat bones a driver sits at: the i8 on the Bogan is 13 cm lower, and Jason's head
came through its roof (2026-12-10).
    python tools/import/move_bones.py <archive in> <archive out> <row start> <raw export> name:dz ...
    ... name=dx,dy,dz ...   (a move in the car's frame, metres; turned into the parent's frame)
The children of a moved bone move with it. Everything that restates where a moved bone is follows it, so
the file stays consistent (2026-12-23: a moved plate_r alone left the fragment unreadable, since the plate
is a physics group whose transform must agree with the composite's):
- the inverse bind of the bone and of each bone under it;
- the skeleton's second table of local transforms (skeleton +0x38, see move_hinges.py);
- the transform of the physics children on those bones and the bounds listed by bone, which move back by
  the same offset, so the collision stays where it was.
Bone record: rotation at +0x00, translation at +0x10; inverse binds and physics as in move_hinges.py
(vehicle-format.md section 3)."""
import shutil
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


def worlds(bones, translations):
    """Each bone's rotation and position in the car's frame (parents come first)."""
    out = []
    for b, t in zip(bones, translations):
        r, p = rot(b.rotation), np.array(t, float)
        if b.parent >= 0:
            pr, pp = out[b.parent]
            r, p = pr @ r, pr @ p + pp
        out.append((r, p))
    return out


def main():
    src, out, start, raw = sys.argv[1:5]
    start = int(start)
    c = vehfmt.load(raw)
    v = c.v
    with open(src, "rb") as f:
        f.seek(start + 0x10)
        assert f.read(len(v)) == v, "archive and export differ"
    if src != out:
        shutil.copyfile(src, out)
    sk = vehfmt.ptr(v, c.drawable + 0x18)
    bones_at, inv_at = vehfmt.ptr(v, sk + 0x28), vehfmt.ptr(v, sk + 0x30)
    locals_at = vehfmt.ptr(v, sk + 0x38)

    local = [np.array(b.translation, float) for b in c.bones]
    was = worlds(c.bones, local)
    writes = []
    for spec in sys.argv[5:]:
        if "=" in spec:
            name, d = spec.split("=")
            d = np.array([float(x) for x in d.split(",")])
        else:
            name, dz = spec.split(":")
            d = np.array([0.0, 0.0, float(dz)])
        b = c.bone_by_name[name]
        pr = was[b.parent][0] if b.parent >= 0 else np.eye(3)
        before = local[b.index]
        local[b.index] = before + pr.T @ d
        writes.append((bones_at + 0x50 * b.index + 0x10, local[b.index]))
        writes.append((locals_at + 0x40 * b.index + 0x30, local[b.index]))
        print(f"{name}: local {tuple(np.round(before, 3).tolist())} -> {tuple(np.round(local[b.index], 3).tolist())}")

    now = worlds(c.bones, local)
    back = {}    # bone -> the offset, in its own frame, that puts what hangs on it back
    for i, ((r, p), (_, q)) in enumerate(zip(was, now)):
        if np.abs(q - p).max() > 1e-6:
            back[i] = r.T @ (p - q)
            stored = np.array(struct.unpack_from("<3f", v, inv_at + 0x40 * i + 0x30))
            if np.abs(stored + r.T @ p).max() < 1e-3:    # one that never was its bone's world stays
                writes.append((inv_at + 0x40 * i + 0x30, -r.T @ q))
    groups_at, children_at = vehfmt.ptr(v, 0x20), vehfmt.ptr(v, 0x28)
    for gi in range(vehfmt.u16(v, 0x34) if groups_at is not None else 0):
        gr = groups_at + 0x70 * gi
        i = vehfmt.u16(v, gr + 0x10)
        if i in back:
            first, last = vehfmt.u16(v, gr + 0x1A), vehfmt.u16(v, gr + 0x1E)
            for ci in range(first, last):
                at = children_at + 0x50 * ci + 0x10
                writes.append((at, np.array(struct.unpack_from("<3f", v, at)) + back[i]))
            print(f"  physics group {gi} ({c.bones[i].name}): collision kept in place")
    bb = vehfmt.ptr(v, 0x38)
    if bb is not None:
        entries, of_hash = vehfmt.ptr(v, bb), {c.bones[i].hash: i for i in back}
        for k in range(vehfmt.u32(v, bb + 0x10)):
            e = entries + 0x40 * k
            i = of_hash.get(vehfmt.u32(v, e + 0x38))
            if i is not None:
                writes.append((e + 0x10, np.array(struct.unpack_from("<3f", v, e + 0x10)) + back[i]))
                print(f"  bone bound {k} ({c.bones[i].name}): kept in place")
    with open(out, "r+b") as f:
        for at, xyz in writes:
            f.seek(start + 0x10 + at)
            f.write(struct.pack("<3f", *xyz))


if __name__ == "__main__":
    main()

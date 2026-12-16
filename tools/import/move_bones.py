#!/usr/bin/env python3
"""Move bones of a built car's skeleton in place (local translation, metres), for bones no geometry
uses, such as the seat bones a driver sits at: the i8 on the Bogan is 13 cm lower, and Jason's head
came through its roof (2026-12-10).
    python tools/import/move_bones.py <archive in> <archive out> <row start> <raw export> name:dz ...
    ... name=dx,dy,dz ...   (a move in the car's frame, metres; turned into the parent's frame)
Bone record: translation at +0x10 (findings, vehicle-format.md section 3).
The children of a moved bone move with it."""
import shutil
import struct
import sys

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent / "research"))
import vehfmt  # noqa: E402

src, out, start, raw = sys.argv[1:5]
start = int(start)
c = vehfmt.load(raw)
with open(src, "rb") as f:
    f.seek(start + 0x10)
    assert f.read(len(c.v)) == c.v, "archive and export differ"
if src != out:
    shutil.copyfile(src, out)


def rot(q):
    x, y, z, w = q
    return [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]


def mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def world_rot(b):
    """The rotation of bone b in the car's frame (its parents' rotations and its own)."""
    r = rot(b.rotation)
    while b.parent >= 0:
        b = c.bones[b.parent]
        r = mul(rot(b.rotation), r)
    return r


with open(out, "r+b") as f:
    for spec in sys.argv[5:]:
        if "=" in spec:
            name, d = spec.split("=")
            d = [float(x) for x in d.split(",")]
        else:
            name, dz = spec.split(":")
            d = [0.0, 0.0, float(dz)]
        b = c.bone_by_name[name]
        at = c.v.find(b.raw)
        assert at >= 0 and c.v.find(b.raw, at + 1) < 0, f"bone record of {name} not unique"
        pr = world_rot(c.bones[b.parent]) if b.parent >= 0 else [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
        # local = parent rotation transposed x car-frame move
        local = [sum(pr[k][i] * d[k] for k in range(3)) for i in range(3)]
        t = [b.translation[i] + local[i] for i in range(3)]
        f.seek(start + 0x10 + at + 0x10)
        f.write(struct.pack("<3f", *t))
        print(f"{name}: local {tuple(round(v, 3) for v in b.translation)} -> {tuple(round(v, 3) for v in t)}")

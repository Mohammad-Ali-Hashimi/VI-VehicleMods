#!/usr/bin/env python3
"""Move bones of a built car's skeleton in place (local translation, metres), for bones no geometry
uses, such as the seat bones a driver sits at: the i8 on the Bogan is 13 cm lower, and Jason's head
came through its roof (2026-12-10).
    python tools/import/move_bones.py <archive in> <archive out> <row start> <raw export> name:dz ...
Bone record: translation at +0x10 (findings, vehicle-format.md section 3)."""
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
with open(out, "r+b") as f:
    for spec in sys.argv[5:]:
        name, dz = spec.split(":")
        b = c.bone_by_name[name]
        at = c.v.find(b.raw)
        assert at >= 0 and c.v.find(b.raw, at + 1) < 0, f"bone record of {name} not unique"
        t = list(b.translation)
        t[2] += float(dz)
        f.seek(start + 0x10 + at + 0x10)
        f.write(struct.pack("<3f", *t))
        print(f"{name}: local z {b.translation[2]:.3f} -> {t[2]:.3f}")

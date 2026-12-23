#!/usr/bin/env python3
"""Bring the rig's bone table of a built car up to its skeleton.
    python tools/import/rig_table.py <archive> <row start> <raw export>

The base fragment of a car (the far model, the one the entity is made from) states where every bone rests
once more, beside the skeleton: fragment +0xA0 -> rig, rig +0x20 -> table, count at +0x28; 0x30 bytes per
bone: 16 bytes of links, then the bone's position (vec4) and rotation (quaternion) in the car's frame.
The people in the car use this table: with the seats and the steering wheel moved in the skeleton only, the
driver still sat at the stock seat, head through the roof and hand through the windscreen (sedan_bmws,
2026-12-23). The hi and mid fragments have no rig, and are left as they are. Run it after every other step
that moves or turns a bone."""
import struct
import sys

import numpy as np

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent / "research"))
import vehfmt  # noqa: E402
from move_bones import rot, worlds  # noqa: E402

RIG, RECORD = 0xA0, 0x30


def quat(m):
    """The quaternion (x, y, z, w) of a rotation matrix."""
    k = np.array([[m[0, 0] - m[1, 1] - m[2, 2], 0, 0, 0],
                  [m[0, 1] + m[1, 0], m[1, 1] - m[0, 0] - m[2, 2], 0, 0],
                  [m[0, 2] + m[2, 0], m[1, 2] + m[2, 1], m[2, 2] - m[0, 0] - m[1, 1], 0],
                  [m[2, 1] - m[1, 2], m[0, 2] - m[2, 0], m[1, 0] - m[0, 1], np.trace(m)]]) / 3
    w, e = np.linalg.eigh(k)
    q = e[:, -1]
    return q if q[3] >= 0 else -q


def table(c):
    """Offset of the rig's bone table in the export's virtual part, None if the fragment has no rig."""
    v = c.v
    rig = vehfmt.ptr(v, RIG)
    if rig is None:
        return None
    at, n = vehfmt.ptr(v, rig + 0x20), vehfmt.u16(v, rig + 0x28)
    assert n == len(c.bones), f"the rig lists {n} bones, the skeleton has {len(c.bones)}"
    parents = [vehfmt.u16(v, at + RECORD * i + 2) for i in range(n)]
    assert parents == [b.parent & 0xFFFF for b in c.bones], "the rig's bones are not in the skeleton's order"
    return at


def stale(c, at):
    """(bone, position error, stored position) of each bone whose record is not where the skeleton has it."""
    out = []
    for b, (r, p) in zip(c.bones, worlds(c.bones, [np.array(b.translation, float) for b in c.bones])):
        rec = struct.unpack_from("<3f4x4f", c.v, at + RECORD * b.index + 0x10)
        far, turned = np.abs(p - rec[:3]).max(), np.abs(rot(rec[3:]) - r).max()
        if far > 1e-4 or turned > 2e-3:
            out.append((b, r, p, far, turned, rec))
    return out


def main():
    archive, start, raw = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    c = vehfmt.load(raw)
    at = table(c)
    if at is None:
        print("no rig in this fragment")
        return
    with open(archive, "r+b") as f:
        f.seek(start + 0x10)
        assert f.read(len(c.v)) == c.v, "archive and export differ"
        for b, r, p, far, turned, rec in stale(c, at):
            f.seek(start + 0x10 + at + RECORD * b.index + 0x10)
            f.write(struct.pack("<3f", *p))
            if turned > 2e-3:
                f.seek(start + 0x10 + at + RECORD * b.index + 0x20)
                f.write(struct.pack("<4f", *quat(r)))
            print(f"{b.name}: rig {np.round(rec[:3], 3).tolist()} -> {np.round(p, 3).tolist()}"
                  + (" and turned" if turned > 2e-3 else ""))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Read the skeletons the bonescan payload saved: each bone's live local transform against the
donor's rest pose (its fragment's bone records).
    python tools/research/bonescan_read.py <dump folder> <raw export folder of the donor>
Layout found 2026-12-10: 0x30 bytes per bone: translation xyz (+pad), scale xyz (+pad), quaternion xyzw."""
import glob
import re
import struct
import sys

import numpy as np

sys.path.insert(0, "tools/research")
import vehfmt  # noqa: E402

folder, raw = sys.argv[1], sys.argv[2]
car = vehfmt.load(raw)
n = len(car.bones)
seen = {}
for fn in sorted(glob.glob(folder + "/*.bin")):
    base = int(re.search(r"_([0-9a-f]+)\.bin$", fn).group(1), 16)
    d = open(fn, "rb").read()
    hit = 12 * 1024
    start = hit - 18 * 0x30               # the boot is bone 18; its translation leads its record
    if start < 0 or start + n * 0x30 > len(d):
        continue
    ok = sum(np.allclose(struct.unpack_from("<3f", d, start + b * 0x30), car.bones[b].translation, atol=1e-4)
             for b in (6, 41, 337 if 337 < n else 6))
    if ok < 2:
        continue
    addr = base + start
    if addr in seen:
        continue
    seen[addr] = 1
    print(f"== skeleton at 0x{addr:x} ({fn.split('/')[-1].split(chr(92))[-1]})")
    for b in range(n):
        t = np.array(struct.unpack_from("<3f", d, start + b * 0x30))
        s = np.array(struct.unpack_from("<3f", d, start + b * 0x30 + 0x10))
        q = np.array(struct.unpack_from("<4f", d, start + b * 0x30 + 0x20))
        bone = car.bones[b]
        r0 = np.array(bone.rotation)
        dt = np.linalg.norm(t - np.array(bone.translation))
        dq = 1 - abs(float(np.dot(q, r0)))
        ds = np.abs(s - 1).max()
        if dt > 1e-3 or dq > 1e-4 or ds > 1e-3:
            ang = 2 * np.degrees(np.arccos(min(1.0, abs(float(np.dot(q, r0))))))
            print(f"  {b:3d} {bone.name:28s} moved {dt:6.3f} m  turned {ang:6.1f} deg  scale {np.round(s, 3).tolist()}")

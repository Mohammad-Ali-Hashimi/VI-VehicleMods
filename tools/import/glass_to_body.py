#!/usr/bin/env python3
"""Fixed glass: bind every vertex of a built car's window glass (vehicle_vehglass) to one bone, in
place. The game's breakable-glass system finds a window's glass by its window bone; on new glass it drew
huge cracked-glass sheets off the car after a door opened or a window broke (findings 2026-12-10). On
another bone the glass is static: it neither breaks nor rolls down.
    python tools/import/glass_to_body.py <archive in> <archive out> <row start> <raw export> [bone]"""
import shutil
import struct

import numpy as np
import sys

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent / "research"))
import vehfmt  # noqa: E402

src, out, start, raw = sys.argv[1:5]
start = int(start)
car = vehfmt.load(raw)
bone = car.bone_by_name[sys.argv[5] if len(sys.argv) > 5 else "bodyshell"].index
with open(src, "rb") as f:
    f.seek(start + 0x10)
    assert f.read(len(car.v)) == car.v, "archive and export differ"
if src != out:
    shutil.copyfile(src, out)
WINDOW = [b.index for b in car.bones if b.name.startswith(("window", "windscreen"))]
phys = start + 0x10 + len(car.v)
with open(out, "r+b") as f:
    for m in car.models:
        for g in m.geometries:
            if g.shader_hash != 0xFA9CC069 or 20 not in g.channels:
                continue
            ch = g.channels[20]
            dt = {(0x3E, 1): "<u1", (0x39, 2): "<u2"}.get((ch.code, ch.size))
            if dt is None:
                raise SystemExit(f"M{m.index}g{g.index}: blend index form {ch.code:#x}/{ch.size} not handled")
            f.seek(phys + g.data_at + ch.offset)
            idx = np.frombuffer(f.read(ch.size * g.count), dt).copy()
            # only glass on window bones: glass on a door or the boot (a model car's fixed door windows and
            # glass hatch) is already static glass and moves with its part
            on_window = np.isin(idx, WINDOW)
            idx[on_window] = bone
            f.seek(phys + g.data_at + ch.offset)
            f.write(idx.astype(dt).tobytes())
            print(f"M{m.index}g{g.index}: {int(on_window.sum())} of {g.count} glass vertices -> {car.bones[bone].name}")

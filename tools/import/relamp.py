#!/usr/bin/env python3
"""Make a lamp of a built car light up with another lamp, or in another way. In place.

    python tools/import/relamp.py <archive> <row start> <raw export of the built car> <json>

The json: {lamp bone: {"to": another lamp bone, "24": [r, g, b, m], "26": [...], "w": .5}}, each part optional; null in a list
keeps that byte. "to" moves the lamp's surface to another bone, "w" puts all of it in that lamp's section.

What the numbers do (stock cars compared, 2026-12-24): channel 24's last lane is the material, 23 for a bulb that is lit all
over, 11 for a reflector that only shows its glows. Channel 26's last lane is the kind of light: 1 on headlights, 2 on
daylights, brake lamps and turn signals, 3 on some tail lamps.

The M8's headlight strips are `headlight_l`, 23 and 1, and shine as one bar. The M340i's were `drlight_lf`, 11 and 3, copied from
its tail lamp: at night only the glows showed, a row of dots. Run fix_cells.py --lattice and fix_bone_masks.py after it."""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "research"))
import vehfmt  # noqa: E402
from fix_cells import one_bone  # noqa: E402

LAMP_SHADER = 0x03B27476
FORMS = {(0x3E, 1): "<u1", (0x39, 2): "<u2"}


def main():
    archive, start, car, plan = sys.argv[1], int(sys.argv[2]), vehfmt.load(sys.argv[3]), json.load(open(sys.argv[4]))
    phys, done = start + 0x10 + len(car.v), {}
    with open(archive, "r+b") as f:
        for m in car.models:
            for g in m.geometries:
                names = one_bone(car, m, g) if g.shader_hash == LAMP_SHADER and g.count >= 10 else None
                if names is None:
                    continue
                c = g.channels[20]
                new = {20: np.frombuffer(g.stream(20), FORMS[c.code, c.size]).copy(),
                       24: np.frombuffer(g.stream(24), "<u1").reshape(-1, 4).copy(),
                       26: np.frombuffer(g.stream(26), "<u1").reshape(-1, 4).copy(),
                       31: np.frombuffer(g.stream(31), "<i2").reshape(-1, 2).copy()}
                for lamp, how in plan.items():
                    on = names == lamp
                    if not on.any():
                        continue
                    if "to" in how:
                        new[20][on] = car.bone_by_name[how["to"]].index
                    for ch in (24, 26):
                        for lane, x in enumerate(how.get(str(ch), ())):
                            if x is not None:
                                new[ch][on, lane] = x
                    if "w" in how:
                        new[31][on, 0] = round(how["w"] * 8192)
                    done[lamp] = done.get(lamp, 0) + int(on.sum())
                for ch, data in new.items():
                    f.seek(phys + g.data_at + g.channels[ch].offset)
                    f.write(data.tobytes())
    print("lamps:", ", ".join(f"{k} {v} vertices" for k, v in done.items()) or "none found")


if __name__ == "__main__":
    main()

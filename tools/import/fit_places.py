#!/usr/bin/env python3
"""Move the named places of a rebuilt car with its body, in place in the archive.

    python tools/import/fit_places.py <archive.rpf> <row start> <raw export of that row> <raw export of the stock model>
        <raw export of the stock near model> <raw export of the new near model> [--dry-run]

Named places (root +0x38: where hands go, where items lie in the boot, where someone leans on a wing; 0x40 bytes each, turn as a
quaternion, place at +0x10, bone's hash at +0x38) are the donor's. With the M340i's boot 27 cm shorter than the Intruder's,
ammunition boxes lay outside its lid. Those in the cabin go with the cabin (the bone `interior`, which carry_parts.py moved),
those on the ground, wheels, seats and steering stay on their bones, the rest follows the part they are on, or the body.

The collision shapes stay the donor's. The builds of 2026-12-24 (`full_*`) scaled each hull to the new body; in game every pane then
broke and the doors went out of line at the slightest bump, while the same cars on the donor's hulls (`final_*`) dented as they
should. A fragment's damage lattice (+0xA0) holds 860 node places and about 2,000 links fitted to the donor's hulls, and part of it is
not read yet, so hulls can't be changed alone. A donor of the right size is what keeps shots and body together."""
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "research")]
import vehfmt  # noqa: E402
from carry_parts import Fragment  # noqa: E402
from fix_cells import one_bone  # noqa: E402
from move_bones import worlds  # noqa: E402

STAY_ON = ("seat_", "steer", "wheel_", "brakedisc", "caliper", "mirror", "wiper", "plate", "sus_", "handle", "window_")
BODY = ("bodyshell", "chassis", "wing_", "door_", "bumper_", "bonnet", "boot")
LOW = .3            # metres: below this no mirror stands out of a door
LIMITS = (.6, 1.6)  # how much a part may be stretched


def meshes(car):
    """{bone name: triangles (n, 3, 3)} of the most detailed level"""
    out = {}
    for m in car.models:
        for g in m.geometries:
            on = one_bone(car, m, g) if m.level == 0 and g.count >= 10 else None
            if on is None:
                j = g.joints(20) if m.level == 0 and g.count >= 10 and 20 in g.channels else None
                if j is None:
                    continue
                pm = car.palette_map(m)
                names = {b: car.bone_name(pm(int(b))) for b in np.unique(j[:, 0] & 0xFFF)}
                on = np.array([names[b] for b in j[:, 0] & 0xFFF])
            t = np.asarray(g.triangles).reshape(-1, 3)
            for n in set(on[t[:, 0]]):
                out.setdefault(str(n), []).append(g.positions()[t[on[t[:, 0]] == n]].astype(float))
    return {n: np.concatenate(x) for n, x in out.items()}


def box(tri, cut=.004):
    """The box round a mesh, without the outermost `cut` of its area at each side"""
    area = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    ends = []
    for x, sign in ((tri.min(1), 1), (tri.max(1), -1)):
        o = np.argsort(sign * x, axis=0)
        ends.append([x[o[np.searchsorted(np.cumsum(area[o[:, k]]), cut * area.sum()), k], k] for k in range(3)])
    return np.array(ends)


def part_box(name, parts):
    tri = [parts[n] for n in (name, name + "_mesh") if n in parts]     # a lid's skin hangs on a bone of its own
    tri = np.concatenate(tri) if tri else None
    if tri is None or len(tri) < 20:
        return None
    if name.startswith("door_"):                    # without its mirror and window frame sideways
        out, low = box(tri), tri[tri.mean(1)[:, 2] < LOW]
        out[:, 0] = box(low)[:, 0]
        return out
    return box(tri, .08 if name == "boot" else .004)    # a wing on the lid is not the lid


def body_box(parts):
    boxes = [b for n in parts if n.startswith(BODY) and "glass" not in n and "droop" not in n and (b := part_box(n, parts)) is not None]
    roof = max(box(parts[n])[1, 2] for n in ("bodyshell", "chassis", "windscreen", "windscreen_r") if n in parts)
    out = np.array([np.min([b[0] for b in boxes], 0), np.max([b[1] for b in boxes], 0)])
    out[1, 2] = roof
    return out


def between(a, b):
    """(scale, shift) along the car's axes from box a to box b"""
    s = np.clip(np.ptp(b, axis=0) / np.maximum(np.ptp(a, axis=0), 1e-3), *LIMITS)
    return s, b.mean(0) - s * a.mean(0)


def refit_places(f, stock, whole, own):
    """The table of named places. own: {bone: (scale, shift)} of the parts with a mesh in both cars"""
    bones = f.c.bones
    was, now = (worlds(b, [np.array(x.translation, float) for x in b]) for b in (stock.bones, bones))
    names = {b.hash: b for b in bones}
    cabin = names[f.c.bone_by_name["interior"].hash].index if "interior" in f.c.bone_by_name else None
    drop = now[cabin][1] - was[cabin][1] if cabin is not None else np.zeros(3)
    table, moved = vehfmt.ptr(f.v, 0x38), 0
    if table is None:
        return
    at = vehfmt.ptr(f.v, table)
    for e in range(at, at + 0x40 * vehfmt.u32(f.v, table + 0x10), 0x40):
        b = names.get(vehfmt.u32(f.v, e + 0x38))
        if b is None or b.name.startswith(STAY_ON):
            continue
        r, p = was[b.index]
        w = r @ np.frombuffer(stock.v, "<f4", 3, e + 0x10) + p
        inside = abs(w[0]) < .68 and -1.2 < w[1] < .95
        if w[2] < -.42:
            to = w
        elif b.name in ("chassis", "interior") and inside and w[2] < .72:
            to = w + drop
        else:
            s, d = whole if inside and b.name in ("chassis", "interior", "bodyshell") else own.get(b.name, whole)
            to = w * s + d
        f.put(e + 0x10, now[b.index][0].T @ (to - now[b.index][1]))
        moved += np.abs(to - w).max() > .01
    print(f"  {moved} named places moved")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    archive, start = args[0], int(args[1])
    f, stock = Fragment(vehfmt.load(args[2])), vehfmt.load(args[3])
    old, new = (meshes(vehfmt.load(a)) for a in args[4:6])
    was, now = body_box(old), body_box(new)
    whole = between(was, now)
    whole[0][2] = (now[1, 2] - was[0, 2]) / (was[1, 2] - was[0, 2])     # the floor stays where the donor has it
    whole[1][2] = was[0, 2] * (1 - whole[0][2])
    fits = {}
    for name in {b.name for b in f.c.bones} - {"chassis", "bodyshell"}:
        a, b = part_box(name, old), part_box(name, new)
        if a is not None and b is not None:
            fits[name] = between(a, b)
    refit_places(f, stock, whole, fits)
    if "--dry-run" not in sys.argv:
        with open(archive, "r+b") as a:
            a.seek(start + 0x10)
            assert a.read(len(f.c.v)) == f.c.v, "archive and export differ"
            a.seek(start + 0x10)
            a.write(bytes(f.v))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Fit the donor's collision shapes to a new body, in place in the archive.

    python tools/import/fit_shapes.py <archive.rpf> <row start> <raw export of that row> <raw export of the stock model>
        <raw export of the stock near model> <raw export of the new near model> [--dry-run]

A car's shapes are convex hulls, one or two per breakable part, a finger's width round the stock part. With a new body on the
donor they stand elsewhere: 14 cm inside the M8's doors, 25 cm in front of the M340i's bumper. A bullet is stopped by a shape,
not by what is drawn, so shots flew through the part of the body that lies outside, and the side windows, whose glass
breaks where a shot meets its shape, stayed whole; the one car whose panes lay within a centimetre of them (the M5) did break.

- A window's shape goes with its glass: from the stock pane's frame into the new one's (the two matrices of its glass block,
  so run this after fit_glass_windows.py).
- A part with a mesh in both cars is scaled and shifted along the car's axes, from the stock part's box to the new part's.
- What is inside, or has no mesh of its own, follows the whole body: engine, radiator, lamp housings, the two chassis hulls.
- The underside never comes lower than the donor's: a car would scrape on its new lip.
- Seats, steering, wheels, boot space and plates are placed by carry_parts.py or belong to the donor and stay.

Then the named places (root +0x38: where hands go, where items lie in the boot, where someone leans on a wing; 0x40 bytes each,
turn as a quaternion, place at +0x10, bone's hash at +0x38). With the M340i's boot 27 cm shorter than the Intruder's, ammunition
boxes lay outside its lid. Those in the cabin go with the cabin (the bone `interior`, which carry_parts.py moved), those on the
ground, wheels, seats and steering stay on their bones, the rest follows the body.

A hull (type 4): +0x14 radius, +0x20/+0x30 bounds, +0x40 centre, +0x50 centre of mass, +0x78 a slightly smaller copy of its
corners, +0x90 step and +0xA0 origin of the packed corners, +0xB0 corners (3 x i16), +0xD0 how many."""
import struct
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "research")]
import vehfmt  # noqa: E402
from carry_parts import Fragment  # noqa: E402
from fit_glass_windows import panes, windows  # noqa: E402
from fix_cells import one_bone  # noqa: E402
from move_bones import worlds  # noqa: E402

STAY = ("seat_", "steer", "brakedisc", "wheel_", "cargo", "body_storage", "plate", "exhaust", "fuel_tank", "mirror_mount",
        "shifter", "door_droop", "mirror", "chassis_dummy")
SUNK = .45          # metres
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


def refit_hull(f, rank, move):
    """Every corner of a hull through move(points in the car's frame)"""
    v, s, m = f.v, f.shape(rank), f.matrices + 0x40 * rank
    axes, o = np.array([f.vec(m + 16 * a) for a in range(3)]), f.vec(m + 0x30)

    def through(p):
        return (move(p @ axes + o) - o) @ axes.T
    n, step, origin = vehfmt.u32(v, s + 0xD0), f.vec(s + 0x90), f.vec(s + 0xA0)
    sets = [vehfmt.ptr(v, s + k) for k in (0xB0, 0x78) if struct.unpack_from("<Q", v, s + k)[0]]
    was = [np.frombuffer(v, "<i2", 3 * n, at).reshape(-1, 3) * step + origin for at in sets]
    now = [through(p) for p in was]
    rim = [f.vec(s + 0x30) - was[0].min(0), f.vec(s + 0x20) - was[0].max(0)]     # the hull's margin round its corners
    both = np.concatenate(now)
    mid, half = (both.min(0) + both.max(0)) / 2, np.maximum(np.ptp(both, axis=0) / 2, 1e-5)
    for at, p in zip(sets, now):
        q = np.clip(np.round((p - mid) / (half / 32767)), -32767, 32767).astype("<i2")
        v[at:at + 6 * n] = q.tobytes()
    f.put(s + 0x90, half / 32767)
    f.put(s + 0xA0, mid)
    centre = f.vec(s + 0x40)
    reach = np.linalg.norm(was[0] - centre, axis=1).max()
    for at in (0x40, 0x50):
        f.put(s + at, through(f.vec(s + at)[None])[0])
    grown = np.linalg.norm(now[0] - f.vec(s + 0x40), axis=1).max() / reach
    struct.pack_into("<f", v, s + 0x14, struct.unpack_from("<f", v, s + 0x14)[0] * grown)
    f.put(s + 0x30, now[0].min(0) + rim[0])
    f.put(s + 0x20, now[0].max(0) + rim[1])


def corners(f, rank):
    s, m = f.shape(rank), f.matrices + 0x40 * rank
    axes, o = np.array([f.vec(m + 16 * a) for a in range(3)]), f.vec(m + 0x30)
    a, b = f.vec(s + 0x30), f.vec(s + 0x20)
    return np.array([[(a, b)[i >> j & 1][j] for j in range(3)] for i in range(8)]) @ axes + o


def refit_whole(f):
    """The composite's bounds and its tree round the new shapes"""
    n = vehfmt.u16(f.v, f.composite + 0x98)
    p = np.concatenate([corners(f, k) for k in range(n)])
    lo, hi = p.min(0), p.max(0)
    c, tree = f.composite, vehfmt.ptr(f.v, f.composite + 0xA0)
    f.put(c + 0x30, lo)
    f.put(c + 0x20, hi)
    f.put(c + 0x40, (lo + hi) / 2)
    struct.pack_into("<f", f.v, c + 0x14, float(np.linalg.norm(hi - lo) / 2))
    if tree is not None:
        half = (hi - lo) / 2 * 1.0001 + 1e-4
        f.put(tree, lo)
        f.put(tree + 0x10, hi)
        f.put(tree + 0x20, (lo + hi) / 2)
        f.put(tree + 0x30, 32767 / half)
        f.put(tree + 0x40, half / 32767)
        f.refit(range(n))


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
    c = f.c
    old, near = meshes(vehfmt.load(args[4])), vehfmt.load(args[5])
    new, glazed = meshes(near), panes(near)
    whole = between(body_box(old), body_box(new))
    floor = body_box(old)[0, 2]
    whole[0][2] = (body_box(new)[1, 2] - floor) / (body_box(old)[1, 2] - floor)
    whole[1][2] = floor * (1 - whole[0][2])
    glass = {k: (np.frombuffer(stock.v, "<f4", 16, a).reshape(4, 4).astype(float), np.frombuffer(c.v, "<f4", 16, b).reshape(4, 4).astype(float))
             for (k, a), (_, b) in zip(windows(stock.v), windows(c.v))}
    lowest = min(corners(f, k)[:, 2].min() for i, kids in f.children.items() for _, k in kids if c.bones[i].name.startswith(("chassis", "bumper")))
    fits = {}
    for i, kids in f.children.items():
        name = c.bones[i].name
        for child, rank in kids:
            if f.v[f.shape(rank) + 0x10] != 4 or name.startswith(STAY):
                continue
            before = corners(f, rank)
            if child in glass:
                a, b = glass[child]
                if name not in glazed:      # the new car has no such pane (a quarter light): out of the way, into the door below it
                    def move(p):
                        return p - [0, 0, SUNK]
                elif np.abs(a - b).max() < 1e-5:
                    continue
                else:
                    t = a @ np.linalg.inv(b)

                    def move(p, t=t):
                        return (np.c_[p, np.ones(len(p))] @ t)[:, :3]
            else:
                a, b = part_box(name, old), part_box(name, new)
                own = a is not None and b is not None and name not in ("chassis", "bodyshell")
                s, d = between(a, b) if own else whole
                if own:
                    fits[name] = (s, d)
                if "grill" in name or "headlight" in name or not own and before[:, 1].min() > 1.5:
                    # at the nose, where the whole body's stretch is not the front's own
                    p, q = part_box("bumper_f", old), part_box("bumper_f", new)
                    if p is not None and q is not None:
                        d = np.array([d[0], q[1, 1] - s[1] * p[1, 1], d[2]])

                def move(p, s=s, d=d):
                    q = p * s + d
                    q[:, 2] = np.maximum(q[:, 2], min(lowest, p[:, 2].min()))
                    return q
            refit_hull(f, rank, move)
            after = corners(f, rank)
            print(f"  {name:20s} {np.round(before.min(0), 2).tolist()}..{np.round(before.max(0), 2).tolist()} -> "
                  f"{np.round(after.min(0), 2).tolist()}..{np.round(after.max(0), 2).tolist()}")
    refit_whole(f)
    refit_places(f, stock, whole, fits)
    if "--dry-run" not in sys.argv:
        with open(archive, "r+b") as a:
            a.seek(start + 0x10)
            assert a.read(len(c.v)) == c.v, "archive and export differ"
            a.seek(start + 0x10)
            a.write(bytes(f.v))


if __name__ == "__main__":
    main()

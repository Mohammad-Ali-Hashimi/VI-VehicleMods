#!/usr/bin/env python3
"""Second tangents (channel 9, for the normal map on texcoord 1) of the wheels, in place in the patched archive.

transplant_groups.py gives glTF tangents that run round a wheel's axle, but channel 9 has no place in glTF: openrage
makes it from each normal and a fixed axis. A finish lies on one point of the texture, so with such tangents the light on
a wheel changes as it turns, all of it at once (m340i_v9 flashed between silver and black). Here they run round the
axle too, so every turn of the wheel looks the same.

    python tools/import/wheel_tangents.py <archive> <row start> <raw export of the built car>
"""
import re
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent / "research")]
import fix_cells  # noqa: E402
import vehfmt  # noqa: E402

WHEEL = re.compile(r"wheel_[lr][fmr]\d?")


def normals(g):
    """From channel 4: an octahedral pair of 10 bits each, then the tangent's angle."""
    w = np.frombuffer(g.stream(4), "<u4").astype(np.int64)
    p = np.stack([w & 1023, w >> 10 & 1023], 1) / 1023 * 2 - 1
    z = 1 - np.abs(p).sum(1)
    folded = (1 - np.abs(p[:, ::-1])) * np.where(p >= 0, 1, -1)
    n = np.column_stack([np.where(z[:, None] < 0, folded, p), z])
    return n / np.linalg.norm(n, axis=1, keepdims=True)


def second_tangents(g):
    """From channel 9: x, y and z of 10 bits each. The two bits above are the sign of the bitangent."""
    w = np.frombuffer(g.stream(9), "<u4").astype(np.int64)
    return np.stack([w & 1023, w >> 10 & 1023, w >> 20 & 1023], 1) / 1023 * 2 - 1


def round_the_axle(n, d):
    """Tangents for normals n at places d from the wheel's bone: round the axle (x), or along it where a normal
    points that way round."""
    around = np.column_stack([np.zeros(len(d)), -d[:, 2], d[:, 1]])
    around /= np.linalg.norm(around, axis=1, keepdims=True) + 1e-9
    a = around - (around * n).sum(1, keepdims=True) * n
    b = np.array([[1.0, 0, 0]]) - n[:, :1] * n
    t = np.where(np.linalg.norm(a, axis=1, keepdims=True) > 0.3, a, b)
    return t / (np.linalg.norm(t, axis=1, keepdims=True) + 1e-9)


def wheels(car):
    """(model, geometry, bone name, its vertices, their places from the bone) of every wheel."""
    at = fix_cells.places(car)
    for m in car.models:
        for g in m.geometries:
            names = fix_cells.one_bone(car, m, g)
            if names is None or g.count < 10:
                continue
            for n in sorted(set(names.tolist())):
                if WHEEL.fullmatch(n):
                    on = np.flatnonzero(names == n)
                    yield m, g, n, on, g.positions()[on] - at[car.bone_by_name[n].index]


def main():
    archive, start, raw = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    car = vehfmt.Car(raw, archive, start)
    phys, words, total = start + 0x10 + len(car.v), {}, 0
    for m, g, n, on, d in wheels(car):
        if 9 not in g.channels:
            continue
        w = words.setdefault(phys + g.data_at + g.channels[9].offset, np.frombuffer(g.stream(9), "<u4").copy())
        t = np.round((round_the_axle(normals(g)[on], d) + 1) / 2 * 1023).astype(np.uint32)
        w[on] = w[on] & 0xC0000000 | t[:, 0] | t[:, 1] << 10 | t[:, 2] << 20
        total += len(on)
    with open(archive, "r+b") as f:
        for at, w in words.items():
            f.seek(at)
            f.write(w.astype("<u4").tobytes())
    print(f"wheels: second tangents of {total} vertices run round the axle")


if __name__ == "__main__":
    main()

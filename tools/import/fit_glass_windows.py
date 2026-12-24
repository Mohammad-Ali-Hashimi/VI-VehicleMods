#!/usr/bin/env python3
"""Refit each breakable window of a built car to its new glass, in place in the archive.

    python tools/import/fit_glass_windows.py <archive.rpf> <row start> <raw export of that row> [<raw export of the near model>] [<raw export of the stock near model>] [<raw export of this row's stock model>] [--dry-run]

A vehicle fragment's glass block (root +0xF0, HWGV) has one window per glass piece, tied to a child on a window bone. Its
first 64 bytes are a row-vector matrix: [x y z 1] @ M = (u, v, d, w) takes a point in the car's frame to its cell of the
window's map (u in 0..width, v in 0..rows, about 40 cells a metre) and its distance d from the window's plane (stock: under
5 cm for a windscreen, 1.2 cm for a side window). The map says how deep inside the pane a cell lies: 51 a cell from the
edge, 255 from the fifth on. A row is `first, last, values` of the cells from the left edge to the fifth one in, then the
same from the right, 255 for "none" (one span when the whole row is near an edge). See docs/vehicle-format.md, "Glass".

Glass off its window's plane or outside its map breaks wrongly (the M3 G80 on the Bogan, findings 2026-12-10). So for each
window the matrix is made anew from the new glass on its bone: the plane through it, the stock axes laid into that plane,
and the pane's bounds where the stock pane's were; and the map from the new pane's outline, where it fits in the old one's
bytes. All three models have the block, but only the near one has every pane as a shape of its own: give it as the source.

A door window without a frame has 1 at +0x60 and a map of five or six rows: it covers only the foot of the pane, where shards
stay in the seal, and the glass reaches 12 rows beyond it. There the stock scale and the place of the lower edge are kept.
Stock glass lies a centimetre or so outside its plane, not on both sides of it: with the stock near model given, the new one does too.
The three models' windows differ (the FR36's near one covers more of the pane than its far one): the row's own stock model says where
this row's lower edge was. Taken from the near one, the far model's side windows, the ones shots hit, were 9 to 32 cm too high."""
import struct
import sys
from pathlib import Path

import numpy as np
from scipy.ndimage import distance_transform_edt

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "research"))
import vehfmt  # noqa: E402

GLASS = 0xFA9CC069   # vehicle_vehglass
HEAD = 0x70          # a window's bytes before its row table
A_CELL = 51


def windows(v):
    """[(child, where its header is)]"""
    at = vehfmt.ptr(v, 0xF0)
    return [(c, at + o) for c, o in (struct.unpack_from("<2I", v, at + 12 + 8 * k) for k in range(vehfmt.u16(v, at + 6)))]


def bone_of_child(v):
    groups, out = vehfmt.ptr(v, 0x20), {}
    for g in range(vehfmt.u16(v, 0x34)):
        at = groups + 0x70 * g
        for k in range(vehfmt.u16(v, at + 0x1A), vehfmt.u16(v, at + 0x1E)):
            out[k] = vehfmt.u16(v, at + 0x10)
    return out


def panes(car):
    """{bone name: triangles (n, 3, 3) of the most detailed level}"""
    out = {}
    for m in car.models:
        for g in m.geometries:
            j = g.joints(20) if g.shader_hash == GLASS and m.level == 0 and g.count >= 10 else None
            if j is None:
                continue
            t = np.asarray(g.triangles).reshape(-1, 3)
            on = j[t[:, 0], 0] & 0xFFF
            for b in np.unique(on):
                out.setdefault(car.bones[int(b)].name, []).append(g.positions()[t[on == b]].astype(float))
    return {n: np.concatenate(x) for n, x in out.items()}


def stock_bounds(v, at):
    """The cells the stock pane's outline runs through: where the map has values, half a cell in from its ends."""
    width, rows, _ = struct.unpack_from("<3H", v, at + 0x48)
    return np.array([.5, 1.5]), np.array([width - .5, rows - 1.5])


def ends(m, tri):
    """The least and the most of (u, v, d) over a pane"""
    q = (np.c_[tri.reshape(-1, 3), np.ones(3 * len(tri))] @ m)[:, :3]
    return q.min(0), q.max(0)


def refit(m, tri, low, high, off=0., foot=None):
    """The new matrix, and how far the glass lies off its plane. off: where the middle of the glass lies, in metres from the plane;
    foot: the row of the lower edge, for a map that covers the foot of the pane only"""
    p = tri.reshape(-1, 3)
    area = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    c = (tri.mean(1) * area[:, None]).sum(0) / area.sum()
    q = tri.mean(1) - c
    n = np.linalg.eigh((q * area[:, None]).T @ q + 1e-9 * np.eye(3))[1][:, 0]
    old = m[:3, 2] / np.linalg.norm(m[:3, 2])
    n = n if n @ old > 0 else -n
    u = m[:3, 0] / np.linalg.norm(m[:3, 0])
    u = u - (u @ n) * n
    u /= np.linalg.norm(u)
    v = np.cross(n, u)
    v = v if v @ m[:3, 1] > 0 else -v
    out = m.copy()
    for k, axis in ((0, u), (1, v)):
        x = p @ axis
        s = (high[k] - low[k]) / np.ptp(x)
        if k and foot is not None:
            s = np.linalg.norm(m[:3, 1])
            out[:3, k], out[3, k] = s * axis, foot - s * x.max()
            continue
        out[:3, k], out[3, k] = s * axis, low[k] - s * x.min()
    d = p @ n
    out[:3, 2], out[3, 2] = n, off - (d.min() + d.max()) / 2
    return out, np.ptp(d) / 2, float(n @ old)


def outline(cells, width, rows, fine=8, pad=2):
    """How deep in the pane, given as triangles in cells, the middle of each cell lies (negative outside it), in cells"""
    size = np.array([width + 2 * pad, rows + 2 * pad]) * fine
    got = np.zeros(size[::-1], bool)
    for t in (cells[:, :, :2] + pad) * fine:
        a, b = np.floor(t.min(0)).astype(int).clip(0), np.minimum(np.ceil(t.max(0)).astype(int) + 1, size)
        if (b <= a).any():
            continue
        y, x = np.mgrid[a[1]:b[1], a[0]:b[0]]
        e = [(t[(k + 1) % 3] - t[k]) for k in range(3)]
        s = np.array([e[k][0] * (y + .5 - t[k][1]) - e[k][1] * (x + .5 - t[k][0]) for k in range(3)])
        got[y, x] |= (s >= -1e-6).all(0) | (s <= 1e-6).all(0)
    deep = (distance_transform_edt(got) - distance_transform_edt(~got)) / fine
    return deep[pad * fine + fine // 2::fine, pad * fine + fine // 2::fine][:rows, :width]


def map_of(deep, size):
    """The packed map, or None. Stock maps reach about a cell and a half past the pane; a little less where the bytes would not do."""
    for edge in (85, 70):
        body = packed(np.clip(np.round(deep * A_CELL + edge), 0, 255).astype(int))
        if len(body) <= size:
            return body
    return None


def packed(values):
    """A map's row table and rows"""
    table, body = [], bytearray()
    for row in values:
        table.append(len(body))
        on = np.flatnonzero(row)
        if not len(on):
            body.append(255)
            continue
        a, b = int(on[0]), int(on[-1])
        full = np.flatnonzero(row >= 255)
        if len(full) and full[-1] - full[0] > 3:
            c, d = int(full[0]), int(full[-1])
            body += bytes([a, c - 1, *row[a:c]]) if c > a else bytes([a, a, 255])
            body += bytes([d + 1, b, *row[d + 1:b + 1]]) if b > d else bytes([b, b, 255])
        else:
            body += bytes([a, b, *row[a:b + 1], 255])
    return struct.pack(f"<{len(table)}H", *table) + bytes(body)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    archive, start = args[0], int(args[1])
    car = vehfmt.load(args[2])
    glass = panes(vehfmt.load(args[3]) if len(args) > 3 else car)
    stock = vehfmt.load(args[4]) if len(args) > 4 else None
    was = {}        # child -> the stock pane in its window's (u, v, d)
    if stock:
        glass0 = panes(stock)
        stock = vehfmt.load(args[5]) if len(args) > 5 else stock
        bones0 = bone_of_child(stock.v)
        for child, at in windows(stock.v):
            name = stock.bones[bones0[child]].name
            if name in glass0:
                was[name] = ends(np.frombuffer(stock.v, "<f4", 16, at).reshape(4, 4).astype(float), glass0[name])
    v, bones, patches = bytearray(car.v), bone_of_child(car.v), 0
    with open(archive, "rb") as f:
        f.seek(start + 0x10)
        assert f.read(len(v)) == car.v, "the archive's row is not this export"
    for child, at in windows(car.v):
        name = car.bones[bones[child]].name
        width, rows, size = struct.unpack_from("<3H", v, at + 0x48)
        if name not in glass:
            print(f"  {name:18s} no new glass on this bone: kept")
            continue
        old = np.frombuffer(car.v, "<f4", 16, at).reshape(4, 4).astype(float)
        low, high = stock_bounds(v, at)
        aside = (was[name][0][2] + was[name][1][2]) / 2 if name in was else 0.
        foot = None
        if struct.unpack_from("<H", v, at + 0x60)[0] == 1:
            foot = was[name][1][1] if name in was else rows - 1.9
        h = np.concatenate([glass[name], np.ones((len(glass[name]), 3, 1))], 2)
        for smaller in np.arange(1, .69, -.03):        # on fewer cells where the map's bytes would not do
            new, off, turned = refit(old, glass[name], low, low + (high - low) * smaller, aside, foot)
            body = map_of(outline(h @ new, width, rows), size)
            if body:
                break
        else:
            new, off, turned = refit(old, glass[name], low, high, aside, foot)
        away = np.abs(h @ old)[:, :, 2].max()
        struct.pack_into("<16f", v, at, *new.ravel())
        if body:
            v[at + HEAD:at + HEAD + size] = body.ljust(size, b"\xff")
        patches += 1
        print(f"  {name:18s} map {width}x{rows}, {np.linalg.norm(new[:3, 0]):.0f} x {np.linalg.norm(new[:3, 1]):.0f} cells a metre, "
              f"glass within {100 * off:.1f} cm of its plane (was {100 * away:.1f} cm off), turned {np.degrees(np.arccos(min(1, turned))):.0f} degrees, "
              + (f"outline in {len(body)} of {size} bytes" if body else "stock outline kept, the new one is too long"))
    if "--dry-run" not in sys.argv:
        with open(archive, "r+b") as f:
            f.seek(start + 0x10)
            f.write(bytes(v))
    print(f"{patches} windows refitted")


if __name__ == "__main__":
    main()

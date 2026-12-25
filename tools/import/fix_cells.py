#!/usr/bin/env python3
"""Give every vertex of a built car damage lanes that hold on a dented car, in place.

Channel 33 ties a vertex to a damage cell (lane 0 its number, lanes 1 to 3 its place in it) or, with bit 15 of
lane 0, to a bone (0x8000 | bone, then x, y, z * 8192 + 32768 in the car's frame). While a car is whole the game
moves a vertex by its blend index; from the first dent on it goes by this channel instead.

A cell is a box with eight corners, and the lanes are the vertex's trilinear place between them: over the stock
vertices of a cell the corners can be solved for, and give every place back to 0.01 mm. The '72 Tulip's body is one
grid of 3 x 5 x 2 such boxes (cells 0 to 29), and each door has a copy of the boxes it lies in, so a door and the
body beside it bend alike. A dented vertex moves by what the corners of its cell moved, so

- a new vertex needs the lanes of its own place, not those of the nearest stock vertex, or neighbours move by
  different amounts and a smooth panel turns wavy (M340i v8, 2026-12-23);
- it has to be in cells of its part: body vertices in the boot's rise with it, door vertices in the body's stay
  behind (i8 on the Coquette, 2026-12-17; M340i v7);
- the corners hang on the part's bone at the donor's place for it. If the hinge was moved (move_hinges.py), the
  whole part jumps by that much at the first bump: 15 cm at the M340i v8's front doors.

So, at every level of detail:

- a slot with the bone form only in stock (lamps, their glass, windows), and a bone whose stock vertices have the
  bone form or that has none in the donor (wheels): bone form;
- a part whose hinge is not where the donor's is: bone form. It turns about its own hinge and stays shut on a dented
  car, but does not dent itself. Run move_hinges.py first. With --dent-moved it stays in its part's cells, for
  hinges moved by carry_parts.py, which moves the damage lattice's record of them as well: the M340i v8 jumped because
  that one had stayed at the donor's place. Not proven on the console;
- a slot left with one tiny triangle: bone form, or its three corners end up in three places;
- everything else: its own place in the cells of its part, or for the body in the grid. Beyond the outermost cell it
  gets that cell's edge.

(Single body vertices in bone form tear a crashed car into shards, 2026-12-17: a part is in one form as a whole.)

    python tools/import/fix_cells.py <archive> <row start> <raw export of the built car>
        <raw export of the stock donor> [<raw export with the cells>] [--dent-moved] [--lattice <raw far export>]
All levels of detail share one numbering, but a coarse one has too few vertices to solve every cell for: give the
stock near model (the .fragment with the most vertices) as the last argument there.
With --lattice the cells are read from the file instead of solved for: the far model's fragment holds them (read_lattice),
and says which cells belong together. Use it. Solving misses the cells whose stock vertices lie in one plane, and took the
Jugular's and the Drafter's body, whose cell 3 mostly carries the rear window, to be cells 0 to 2: every front hit bent
nothing, and the bumpers came off whole (full7, 2026-12-24).
The vertices are read from the archive as it is; the export only gives their places in it."""
import collections
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "research"))
import vehfmt  # noqa: E402
from skin_census import vertex_bones  # noqa: E402

MOVING = ("bonnet", "boot", "door_", "window_", "windscreen", "hatch")  # parts that open, not ones that only break off
BONE = 0x8000
AGREE = 1e-4        # metres: a cell is used if 90% of its stock vertices are given back this well
SAME_PLACE = 0.005  # metres a hinge may be off the donor's and count as unmoved


def part(name):
    """The opening part a bone belongs to (bonnet_mesh -> bonnet, doorcard_dside_f -> its door), or None."""
    name = name.replace("doorcard_", "door_")
    for p in MOVING:
        if name.startswith(p):
            return name.replace("_mesh", "")
    return None


def cell_part(car, owners):
    """A function: bone name -> the part whose cells its vertices belong in, or None for the body's grid.

    Besides the parts that open, the bumpers and wings have cells of their own in stock, and so has what hangs on a part: the
    brake lamps of a boot lid lie in the lid's cells. In the body's grid the lamps stayed behind when the lid opened, and a
    rear bumper took no damage (m340i_intruder, 2026-12-23)."""
    own = collections.defaultdict(set)
    for cell, name in owners.items():
        own[name.replace("_mesh", "")].add(cell)
    has = {name for name, cells in own.items() if cells}

    def find(name):
        b = car.bone_by_name.get(name)
        if name.startswith("window_") and part(name) not in has:    # a quarter light set in a door lies in the door's cells
            while b is not None:
                if part(b.name) in has and b.name.startswith("door_"):
                    return part(b.name)
                b = car.bones[b.parent] if b.parent >= 0 else None
        if part(name):
            return part(name)
        while b is not None:
            base = b.name.replace("_mesh", "").rstrip("2") if b.name.startswith("bumper") else b.name.replace("_mesh", "")
            if part(b.name) or base.startswith(("bumper_", "wing_")) and base in has:
                return part(b.name) or base
            b = car.bones[b.parent] if b.parent >= 0 else None
        return None
    return find


def one_bone(car, m, g):
    """Per vertex its first bone's name; None for a geometry without blend indices or four-lane cells."""
    lanes, on = g.ch33(), vertex_bones(car, m, g)
    if lanes is None or on is None or lanes.shape[1] != 4:
        return None
    return np.array([car.bone_name(next(iter(b))) for b in on])


def cell_owners(car):
    """{cell: the bone most stock vertices in that cell are on}."""
    own = collections.defaultdict(collections.Counter)
    for m in car.models:
        for g in m.geometries:
            c, vb = g.ch33(), vertex_bones(car, m, g)
            if m.level or c is None or vb is None or c.shape[1] != 4:
                continue
            for i in range(g.count):
                if not c[i, 0] & BONE:
                    for b in vb[i]:
                        own[int(c[i, 0])][car.bone_name(b)] += 1
    return {cell: cnt.most_common(1)[0][0] for cell, cnt in own.items()}


def tied_bones(car):
    """{bone: whether its stock vertices have the bone form}"""
    forms = collections.defaultdict(lambda: [0, 0])
    for m in car.models:
        for g in m.geometries:
            names = one_bone(car, m, g)
            if names is None:
                continue
            tied = g.ch33()[:, 0] & BONE != 0
            for n in set(names.tolist()):
                on = names == n
                forms[n][0] += int((on & tied).sum())
                forms[n][1] += int(on.sum())
    return {n: tied > count / 2 for n, (tied, count) in forms.items()}


def corner_weights(place):
    """Weights of a cell's eight corners at places (n, 3) in it; bit k of a corner's number is its side along lane k + 1."""
    return np.stack([np.prod([place[:, k] if i >> k & 1 else 1 - place[:, k] for k in range(3)], axis=0)
                     for i in range(8)], axis=1)


def lattice(car):
    """{cell: its eight corners}, for the cells whose stock vertices agree on them."""
    pos, place = collections.defaultdict(list), collections.defaultdict(list)
    for m in car.models:
        for g in m.geometries:
            c = g.ch33()
            if m.level or c is None or c.shape[1] != 4:
                continue
            p = g.positions()
            for cell in np.unique(c[c[:, 0] & BONE == 0, 0]):
                on = c[:, 0] == cell
                pos[int(cell)].append(p[on])
                place[int(cell)].append(c[on, 1:] / 65535)
    cells = {}
    for cell in pos:
        p, w = np.concatenate(pos[cell]), corner_weights(np.concatenate(place[cell]))
        corners, _, rank, _ = np.linalg.lstsq(w, p, rcond=1e-6)
        if rank == 8 and np.percentile(np.linalg.norm(w @ corners - p, axis=1), 90) < AGREE:
            cells[cell] = corners
    return cells


def read_lattice(far):
    """({cell: its eight corners in the order of corner_weights}, [the cells of one block]) from a far model's fragment.

    Fragment +0xA0 points to the lattice: at +0x30 its blocks (22 bytes: bone, kind, nodes, first node, cells, first cell,
    ...), at +0x40 the nodes (three floats in the car's frame), at +0x60 the cells (32 bytes, the first eight u16 are the
    corners, x running fastest; the rest are neighbours). Agrees with lattice() within 0.03 mm on four cars."""
    v = far.v
    at = vehfmt.ptr(v, 0xA0)

    def array(o, dtype, width):
        count = int(np.frombuffer(v, "<u2", 1, at + o + 8)[0])
        return np.frombuffer(v, dtype, count * width, vehfmt.ptr(v, at + o)).reshape(-1, width)
    nodes, cells, blocks = array(0x40, "<f4", 3), array(0x60, "<u2", 16)[:, :8], array(0x30, "<u2", 11)
    corners = {i: nodes[c[[0, 4, 2, 6, 1, 5, 3, 7]]].astype(float) for i, c in enumerate(cells)}
    return corners, [list(range(b[5], b[5] + b[4])) for b in blocks.astype(int)]


def block_owners(near, blocks):
    """cell_owners, with every cell of a block given to the part that most of the block's stock vertices are on."""
    seen, out = collections.defaultdict(collections.Counter), {}
    of = {cell: i for i, b in enumerate(blocks) for cell in b}
    for m in near.models:
        for g in m.geometries:
            names = one_bone(near, m, g)
            if m.level or names is None:
                continue
            lane = g.ch33()[:, 0]
            for cell in np.unique(lane[lane & BONE == 0]):
                seen[of[int(cell)]].update(names[lane == cell].tolist())
    for i, count in seen.items():
        out.update(dict.fromkeys(blocks[i], count.most_common(1)[0][0]))
    return out


def all_cells(near, far=None):
    """(corners, {part: its cells}, part_of), read from the far model if there is one, else solved from the near one."""
    if far is None:
        corners, owners = lattice(near), cell_owners(near)
        part_of = cell_part(near, owners)
        return corners, cells_of(corners, owners, part_of), part_of
    corners, blocks = read_lattice(far)
    owners = block_owners(near, blocks)
    part_of = cell_part(near, owners)
    cells = collections.defaultdict(list)
    for cell, name in owners.items():
        if part_of(name):
            cells[part_of(name)].append(cell)
    cells[None] = next(b for b in blocks if 0 in b)     # the body's grid; the engine's and the exhaust's blocks stay out
    return corners, dict(cells), part_of


def cells_of(cells, owners, part_of=part):
    """{part, or None for the body: its cells}. The body's are the grid, numbered from 0 without a gap."""
    out = collections.defaultdict(list)
    for cell in cells:
        p = part_of(owners.get(cell, "?"))
        if p:
            out[p].append(cell)
    n = 0
    while n in cells and not part_of(owners.get(n, "?")):
        out[None].append(n)
        n += 1
    return dict(out)


def place_in(corners, points):
    """Places (n, 3), kept to 0..1, of points in a cell, and how far off the cell each point is."""
    u = np.full((len(points), 3), 0.5)
    for _ in range(12):
        step = corner_weights(u) @ corners - points
        jac = np.stack([(corner_weights(np.where(np.arange(3) == k, 1.0, u))
                         - corner_weights(np.where(np.arange(3) == k, 0.0, u))) @ corners for k in range(3)], axis=2)
        u = np.clip(u - np.linalg.solve(jac, step[:, :, None])[:, :, 0], -0.5, 1.5)
    u = np.clip(u, 0, 1)
    return u, np.linalg.norm(corner_weights(u) @ corners - points, axis=1)


def cell_lanes(cells, numbers, points):
    """Channel 33 of points in the nearest of these cells, and how far off it each is."""
    best, lanes = np.full(len(points), np.inf), np.zeros((len(points), 4), np.int64)
    for n in numbers:
        low, high = cells[n].min(0), cells[n].max(0)
        near = np.flatnonzero(np.linalg.norm(points - np.clip(points, low, high), axis=1) < best)
        if not len(near):
            continue
        u, off = place_in(cells[n], points[near])
        better = off < best[near] - 1e-5
        at = near[better]
        best[at] = off[better]
        lanes[at] = np.column_stack([np.full(len(at), n), np.round(u[better] * 65535)])
    return lanes, best


def cell_places(cells, lanes):
    """Where rows of cell lanes are on an undented car."""
    out = np.empty((len(lanes), 3))
    for n in np.unique(lanes[:, 0]):
        on = lanes[:, 0] == n
        out[on] = corner_weights(lanes[on, 1:] / 65535) @ cells[int(n)]
    return out


def moved_parts(built, donor):
    """Opening parts whose hinge is not where the donor's is."""
    a, b = places(built), places(donor)
    return {n: float(np.linalg.norm(a[x.index] - b[donor.bone_by_name[n].index])) for n, x in built.bone_by_name.items()
            if (part(n) == n or n.startswith(("bumper_", "wing_"))) and n in donor.bone_by_name
            and np.linalg.norm(a[x.index] - b[donor.bone_by_name[n].index]) > SAME_PLACE}


def turn(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def places(car):
    """Every bone's place in the car's frame."""
    out = []
    for b in car.bones:
        r, p = turn(b.rotation), np.array(b.translation, float)
        if b.parent >= 0:
            r, p = out[b.parent][0] @ r, out[b.parent][0] @ p + out[b.parent][1]
        out.append((r, p))
    return [p for _, p in out]


def cell_free(car):
    """The geometries whose vertices are all in the bone form."""
    return {(m.level, m.index, g.index) for m in car.models for g in m.geometries
            if one_bone(car, m, g) is not None and (g.ch33()[:, 0] & BONE != 0).all()}


def bone_lanes(bones, positions):
    """The bone form of vertices on these bones."""
    return np.column_stack([BONE | np.asarray(bones), np.clip(np.round(positions * 8192) + 32768, 0, 65535)]).astype(np.int64)


def wanted_form(name, count, free, tied, cells, moved, part_of=part):
    """"bone", an opening part's name (its cells), or None (the body's)."""
    if count < 10 or free or tied.get(name, name.startswith("wheel_")):
        return "bone"
    panel = part_of(name)
    if panel is None or panel not in cells and (not part(panel) or name in tied):  # a rear window in the body's cells
        return None
    return panel if panel in cells and panel not in moved else "bone"


def main():
    dent = "--dent-moved" in sys.argv
    if dent:
        sys.argv.remove("--dent-moved")
    far_raw = None
    if "--lattice" in sys.argv:
        i = sys.argv.index("--lattice")
        far_raw = sys.argv[i + 1]
        del sys.argv[i:i + 2]
    archive, start, built_raw, donor_raw = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
    built, donor = vehfmt.Car(built_raw, archive, start), vehfmt.load(donor_raw)
    near = vehfmt.load(sys.argv[5]) if len(sys.argv) > 5 else donor
    corners, cells, part_of = all_cells(near, vehfmt.load(far_raw) if far_raw else None)
    tied, free, moved = tied_bones(donor), cell_free(donor), moved_parts(built, donor)
    for n, d in sorted(moved.items()):
        print(f"{n}: hinge {100 * d:.1f} cm from the donor's, " + ("in cells all the same" if dent else "so the part does not dent"))
    if dent:
        moved = {}
    phys = start + 0x10 + len(built.v)
    total, far = collections.Counter(), {}
    with open(archive, "r+b") as f:
        for m in built.models:
            for g in m.geometries:
                names = one_bone(built, m, g)
                if names is None:
                    continue
                was, pos = g.ch33(), g.positions()
                c = was.copy()
                for n in sorted(set(names.tolist())):
                    on = np.flatnonzero(names == n)
                    form = wanted_form(n, g.count, (m.level, m.index, g.index) in free, tied, cells, moved, part_of)
                    if form == "bone":
                        c[on] = bone_lanes(np.full(len(on), built.bone_by_name[n].index), pos[on])
                        total["to their bone"] += len(on)
                    else:
                        c[on], off = cell_lanes(corners, cells[form], pos[on])
                        total[f"in {form or 'body'} cells"] += len(on)
                        far[form or "body"] = max(far.get(form or "body", 0), float(off.max()))
                if (c != was).any():
                    f.seek(phys + g.data_at + g.channels[33].offset)
                    f.write(c.astype("<u2").tobytes())
    print("cells:", ", ".join(f"{k} {v}" for k, v in total.items()))
    print("farthest off the cells:", ", ".join(f"{k} {100 * v:.1f} cm" for k, v in far.items()))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Give every vertex of a built car the damage lanes a stock car's vertex on that bone has, in place.

Channel 33 ties a vertex to a damage cell (lane 0 its number, lanes 1 to 3 its place in it) or, with bit 15 of
lane 0, to a bone (0x8000 | bone, then x, y, z * 8192 + 32768 in the car's frame). While a car is whole the game
moves a vertex by its blend index; from the first dent on it goes by this channel instead. transplant_groups.py
gives a new vertex the lanes of the nearest stock one, whatever part that belongs to, so on a dented car

- body vertices in the bonnet's or boot's cells rise with those parts (i8 on the Coquette, 2026-12-17);
- door and boot vertices in the body's cells stay behind when the part opens, and a door card half in door cells
  is torn into black shards (M340i v7, 2026-12-23);
- wheels in the body's cells no longer steer or turn (M340i v7: "wheel inside wheel").

In a stock car a part that opens has all its vertices in cells of its own (100% of the Tulip's doors, bonnet and
boot), and lamps, windows, hubs and the steering wheel have the bone form. The same here, at every level of detail:

- a slot with the bone form only (lamps, their glass, windows): bone form;
- a bone whose stock vertices have the bone form, or that has none in the donor (wheels): bone form;
- a vertex on an opening part, in another part's cell: the lanes of the nearest stock vertex of that part;
- a body vertex in an opening part's cell: the lanes of the nearest stock vertex in a body cell. (Not the bone
  form: crash damage tore a body with such vertices into shards, 2026-12-17.)
- a slot left with one tiny triangle: bone form, or its three corners end up in three places.

    python tools/import/fix_cells.py <archive> <row start> <raw export of the built car>
        <raw export of the stock donor>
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


def part(name):
    """The opening part a bone belongs to (bonnet_mesh -> bonnet, doorcard_dside_f -> its door), or None."""
    name = name.replace("doorcard_", "door_")
    for p in MOVING:
        if name.startswith(p):
            return name.replace("_mesh", "")
    return None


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


def references(car, owners):
    """What new vertices copy from: ({panel or None for the body: (places, lanes)}, bones in bone form)."""
    pos, lanes = collections.defaultdict(list), collections.defaultdict(list)
    forms = collections.defaultdict(lambda: [0, 0])
    for m in car.models:
        for g in m.geometries:
            names = one_bone(car, m, g)
            if names is None:
                continue
            c, p = g.ch33(), g.positions()
            tied = c[:, 0] & BONE != 0
            for n in set(names.tolist()):
                on = names == n
                forms[n][0] += int((on & tied).sum())
                forms[n][1] += int(on.sum())
            if m.level:
                continue
            whose = np.array([part(owners.get(int(x), "?")) or "" for x in c[:, 0]])
            mine = np.array([part(n) or "" for n in names])
            for panel in set(whose[~tied].tolist()):
                keep = ~tied & (whose == panel) & (mine == panel)
                if keep.any():
                    pos[panel or None].append(p[keep])
                    lanes[panel or None].append(c[keep])
    ref = {k: (np.concatenate(pos[k]), np.concatenate(lanes[k])) for k in pos}
    return ref, {n: tied > count / 2 for n, (tied, count) in forms.items()}


def cell_free(car):
    """The geometries whose vertices are all in the bone form."""
    return {(m.level, m.index, g.index) for m in car.models for g in m.geometries
            if one_bone(car, m, g) is not None and (g.ch33()[:, 0] & BONE != 0).all()}


def nearest(points, ref, chunk=512):
    """Index of the nearest ref point for each point (|p|^2 - 2 p.r + |r|^2, float32, in chunks)."""
    ref = ref.astype(np.float32)
    rr = (ref * ref).sum(1)
    out = np.empty(len(points), np.int64)
    for i in range(0, len(points), chunk):
        p = points[i:i + chunk].astype(np.float32)
        out[i:i + chunk] = (rr[None, :] - 2 * p @ ref.T).argmin(1)
    return out


def bone_lanes(bones, positions):
    """The bone form of vertices on these bones."""
    return np.column_stack([BONE | np.asarray(bones), np.clip(np.round(positions * 8192) + 32768, 0, 65535)]).astype(np.int64)


def wanted_form(name, count, free, tied, ref):
    """"bone", a panel's name (its cells), or None (any body cell)."""
    if count < 10 or free or tied.get(name, name.startswith("wheel_")):
        return "bone"
    panel = part(name)
    if panel is None:
        return None
    return panel if panel in ref else "bone"


def main():
    archive, start, built_raw, donor_raw = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
    built, donor = vehfmt.Car(built_raw, archive, start), vehfmt.load(donor_raw)
    owners = cell_owners(donor)
    ref, tied = references(donor, owners)
    free = cell_free(donor)
    phys = start + 0x10 + len(built.v)
    total = collections.Counter()
    with open(archive, "r+b") as f:
        for m in built.models:
            for g in m.geometries:
                names = one_bone(built, m, g)
                if names is None:
                    continue
                was, pos = g.ch33(), g.positions()
                c = was.copy()
                whose = np.array(["" if x & BONE else part(owners.get(int(x), "?")) or "" for x in c[:, 0]])
                done = collections.Counter()
                for n in sorted(set(names.tolist())):
                    on = names == n
                    form = wanted_form(n, g.count, (m.level, m.index, g.index) in free, tied, ref)
                    if form == "bone":
                        new = bone_lanes(np.full(int(on.sum()), built.bone_by_name[n].index), pos[on])
                        changed = (new != c[on]).any(1)
                        c[on] = new
                        done["to their bone"] += int(changed.sum())
                        continue
                    bad = np.flatnonzero(on & ((whose != (form or "")) | (c[:, 0] & BONE != 0)))
                    if len(bad):
                        places, lanes = ref[form]
                        c[bad] = lanes[nearest(pos[bad], places)]
                        done[f"to {form or 'body'} cells"] += len(bad)
                if (c != was).any():
                    f.seek(phys + g.data_at + g.channels[33].offset)
                    f.write(c.astype("<u2").tobytes())
                    print(f"{m.level}:{m.index}.{g.index}: {g.count} vertices,",
                          ", ".join(f"{k} {v}" for k, v in done.items() if v))
                    total += done
    print("cells:", ", ".join(f"{k} {v}" for k, v in total.items() if v) or "nothing to change")


if __name__ == "__main__":
    main()

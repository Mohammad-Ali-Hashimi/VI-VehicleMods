#!/usr/bin/env python3
"""Give a built car's vertices the panel they belong to, as the donor's stock model has it. In place.

    python tools/import/like_stock.py <archive> <row start> <raw export of the built car> <raw export of the stock donor>
        <raw far export of the donor> [<raw near export of the donor>] [--dry-run]

Three things every stock car has and a cut one had not (found by comparing them bone by bone, 2026-12-24):

- **Paint has a number for each panel** (channel 24, last lane; the same on every car): 1 bonnet, 2 and 3 the bumpers, 4 the
  body, 5 the boot, 59 and 60 the front doors, 61 and 62 the wings, 63 and 64 the rear doors. The cut gave all of it 4.
- **Mirrors hang on `mirror_l` and `mirror_r`**, which break off by themselves. In the cut they were the door's, while their
  lamps, which do hang there, would have gone alone.
- **Only what is on a bumper or a wing goes with it.** Pieces of the lamps and the engine bay hung on one behind which they lie.

A piece is a set of triangles that share vertices, so none is stretched when its part comes off. Run fix_cells.py --lattice and
fix_bone_masks.py after it."""
import collections
import sys
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "research"))
import vehfmt  # noqa: E402
from fix_cells import block_owners, one_bone, read_lattice  # noqa: E402

PAINT = 4
PAINTS = {1, 2, 3, 4, 5, 59, 60, 61, 62, 63, 64}
PAINT_SHADERS = (0x4AA38282, 0x476AC73A)
FORMS = {(0x3E, 1): "<u1", (0x39, 2): "<u2", (0x0C, 8): "<u2"}      # the last has four lanes, with weights
BEHIND = 0.05       # metres a piece lies behind its panel's cells to count as the body's
ROOM = 0.10         # metres a mirror may stand out of the donor's mirror cell


def pieces(g):
    """Per vertex the number of its piece."""
    t = np.asarray(g.triangles).reshape(-1, 3)
    edges = coo_matrix((np.ones(2 * len(t)), (np.r_[t[:, 0], t[:, 1]], np.r_[t[:, 1], t[:, 2]])), shape=(g.count,) * 2)
    return connected_components(edges, directed=False)[1]


def paint_numbers(near):
    """{bone: its paint number} from the stock near model"""
    seen = collections.defaultdict(collections.Counter)
    for m in near.models:
        for g in m.geometries:
            names = one_bone(near, m, g) if m.level == 0 and g.shader_hash in PAINT_SHADERS else None
            if names is None:
                continue
            number = g.colours(24)[:, 3]
            for k in PAINTS & set(number.tolist()):
                seen[k].update(names[number == k].tolist())
    best = {}
    for k, count in seen.items():
        bone, n = count.most_common(1)[0]
        bone = bone.replace("_mesh", "")
        best[bone] = max(best.get(bone, (0, 0)), (n, k))      # the Drafter's boot also has a strip in the rear doors' number
    return {b + end: k for b, (_, k) in best.items() for end in ("", "_mesh")}


def boxes(near, far):
    """{part: the box round its damage cells}"""
    corners, blocks = read_lattice(far)
    owners = block_owners(near, blocks)
    out = {}
    for b in blocks:
        if owners.get(b[0]):
            p = np.concatenate([corners[i] for i in b])
            out[owners[b[0]].replace("_mesh", "")] = (p.min(0), p.max(0))
    return out


def new_bone(name, p, box, bones):
    """The bone a piece should be on, or None to leave it. p: its vertices"""
    mid = (p.min(0) + p.max(0)) / 2
    if name in ("door_dside_f", "door_pside_f"):
        mirror = "mirror_l" if name == "door_dside_f" else "mirror_r"
        if mirror in box and mirror in bones:
            low, high = box[mirror]
            out = abs(mid[0]) > min(abs(low[0]), abs(high[0])) + BEHIND
            if out and (p > low - ROOM).all() and (p < high + ROOM).all():
                return mirror
        return None
    base = name.rstrip("2")
    if base not in box or not base.startswith(("bumper_", "wing_")):
        return None
    low, high = box[base]
    inside = {"bumper_f": p[:, 1].max() < low[1] - BEHIND, "bumper_r": p[:, 1].min() > high[1] + BEHIND}.get(base)
    if inside is None:
        inside = (mid[1] < low[1] - BEHIND or mid[1] > high[1] + BEHIND
                  or abs(p[:, 0]).max() < min(abs(low[0]), abs(high[0])) - BEHIND / 2)
    return "bodyshell" if inside and "bodyshell" in bones else None


def main():
    dry = "--dry-run" in sys.argv
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    archive, start, built, donor, far = args[0], int(args[1]), vehfmt.load(args[2]), vehfmt.load(args[3]), vehfmt.load(args[4])
    near = vehfmt.load(args[5]) if len(args) > 5 else donor
    paint, box, bones = paint_numbers(near), boxes(near, far), built.bone_by_name
    phys, painted, moved = start + 0x10 + len(built.v), collections.Counter(), collections.defaultdict(list)
    with open(archive, "r+b") as f:
        def put(g, ch, data):
            if not dry:
                f.seek(phys + g.data_at + g.channels[ch].offset)
                f.write(data.tobytes())
        for m in built.models:
            for g in m.geometries:
                names = one_bone(built, m, g)
                form = FORMS.get((g.channels[20].code, g.channels[20].size)) if 20 in g.channels else None
                if names is None or g.count < 10 or form is None:
                    continue
                piece, pos, joint = pieces(g), g.positions(), np.frombuffer(g.stream(20), form).reshape(g.count, -1).copy()
                first = names.copy()
                order = np.argsort(piece, kind="stable")
                for on in np.split(order, np.flatnonzero(np.diff(piece[order])) + 1):
                    name = str(first[on[0]])
                    if len(on) < 3 or (first[on] != name).any():
                        continue
                    to = new_bone(name, pos[on], box, bones)
                    if to:
                        lanes = joint[on]
                        lanes[lanes == bones[name].index] = bones[to].index
                        joint[on] = lanes
                        names[on] = to
                        moved[f"{name} -> {to}"].append(len(on))
                if (names != first).any():
                    put(g, 20, joint)
                if g.shader_hash in PAINT_SHADERS:
                    colour = np.frombuffer(g.stream(24), "<u1").reshape(-1, 4).copy()
                    for n in set(names.tolist()) & set(paint):
                        on = (names == n) & (colour[:, 3] == PAINT)
                        if on.any() and paint[n] != PAINT:
                            colour[on, 3] = paint[n]
                            painted[f"{n} {paint[n]}"] += int(on.sum())
                    put(g, 24, colour)
    print("paint numbers:", ", ".join(f"{k}: {v}" for k, v in sorted(painted.items())) or "none changed")
    print("moved:", ", ".join(f"{k}: {len(v)} pieces, {sum(v)} vertices" for k, v in sorted(moved.items())) or "nothing")


if __name__ == "__main__":
    main()

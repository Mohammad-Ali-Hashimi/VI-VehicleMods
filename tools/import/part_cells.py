#!/usr/bin/env python3
"""Give a spare panel (`<car>_dmg_mod_bonnet_001`, one the game puts on a car at random) the damage cells of its new shape.

    python tools/import/part_cells.py <archive> <row start> <raw export of the built panel> <donor's name for its bone>
        <raw export of the stock panel> <raw export of the stock near car> <folder with raw exports of all its stock panels>

A panel's vertices name cells of the whole car's damage lattice, at their places on the car: panel's own place plus the
donor's bone (checked on the Dominator Classic: within 0.1 mm in every cell the car's own vertices settle). fix_cells.py
finds a car's cells from one model and so can't do it: a panel alone has too few vertices for most of its cells. Here the
car and all its panels are asked together. The few vertices that lie beyond a cell are left out of the sum, step by step.
With --check nothing is written, and vertices that would dent like another place count as a problem."""
import collections
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "research")]
import vehfmt  # noqa: E402
from fix_cells import AGREE, BONE, cell_lanes, cell_owners, cell_part, cell_places, cells_of, corner_weights  # noqa: E402
from move_bones import worlds  # noqa: E402

NEAR_ENOUGH = 0.005     # metres a vertex may dent off its own place


def corners_of(cars):
    """{cell: its eight corners} from (car, offset) pairs."""
    pos, lane = collections.defaultdict(list), collections.defaultdict(list)
    for car, at in cars:
        for m in car.models:
            for g in m.geometries:
                c = g.ch33()
                if c is None or c.shape[1] != 4:
                    continue
                p = g.positions() + at
                for cell in np.unique(c[c[:, 0] & BONE == 0, 0]):
                    on = c[:, 0] == cell
                    pos[int(cell)].append(p[on])
                    lane[int(cell)].append(c[on, 1:] / 65535)
    cells = {}
    for cell in pos:
        p, place = np.concatenate(pos[cell]), np.concatenate(lane[cell])
        inner = ((place > 0) & (place < 1)).all(axis=1)     # one at the edge may lie beyond it
        p, w = p[inner], corner_weights(place[inner])
        for _ in range(6):
            if len(p) < 8:
                break
            corners, _, rank, _ = np.linalg.lstsq(w, p, rcond=1e-6)
            off = np.linalg.norm(w @ corners - p, axis=1)
            if rank < 8:
                break
            if np.percentile(off, 90) < AGREE:
                cells[cell] = corners
                break
            keep = off <= max(np.median(off), AGREE)
            p, w = p[keep], w[keep]
    return cells


def main():
    check = "--check" in sys.argv
    if check:
        sys.argv.remove("--check")
    archive, start, built_raw, bone, stock_raw, near_raw, folder = sys.argv[1:8]
    built, stock, near = vehfmt.Car(built_raw, archive, int(start)), vehfmt.load(stock_raw), vehfmt.load(near_raw)
    at = worlds(near.bones, [np.array(b.translation, float) for b in near.bones])
    place = {b.name: at[b.index][1] for b in near.bones}
    cars = [(near, np.zeros(3))]
    for raw in sorted(Path(folder).glob("*.fragment")):
        panel = vehfmt.load(str(raw))
        root = next(b.name for b in panel.bones if b.parent < 0)
        name = re.sub(r"_\d+$", "", root.split("_dmg_mod_")[-1])
        name = name if name in place else name.split("_")[-1]       # <car>_bonnet_01
        if name in place:
            cars.append((panel, place[name]))
    corners = corners_of(cars)
    used = {int(n) for m in stock.models for g in m.geometries for n in np.unique(g.ch33()[:, 0])}
    grid = set(cells_of(corners, cell_owners(near), cell_part(near, cell_owners(near)))[None])
    if used & grid:         # a rear bumper in the body's cells: its new shape may reach into the next one
        used |= grid
    cells = sorted(used & set(corners))
    if not cells:
        sys.exit("no cells")
    phys, total, wrong, far = int(start) + 0x10 + len(built.v), 0, 0, 0.0
    with open(archive, "rb" if check else "r+b") as f:
        for m in built.models:
            for g in m.geometries:
                was = g.ch33()
                if was is None or was.shape[1] != 4:
                    continue
                pos = g.positions() + place[bone]
                want, off = cell_lanes(corners, cells, pos)
                total, far = total + len(pos), max(far, float(off.max()))
                if check:
                    known = np.isin(was[:, 0], cells)
                    wrong += int((~known).sum()) + int((np.linalg.norm(
                        cell_places(corners, was[known]) - cell_places(corners, want[known]), axis=1) > NEAR_ENOUGH).sum())
                else:
                    f.seek(phys + g.data_at + g.channels[33].offset)
                    f.write(want.astype("<u2").tobytes())
    print(f"{total} vertices in cells {cells} of {len(used)}, farthest beyond them {100 * far:.1f} cm")
    if check:
        print(f"{wrong} dent like another place" if wrong else "no problems found")
    sys.exit(bool(wrong))


if __name__ == "__main__":
    main()

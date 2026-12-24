#!/usr/bin/env python3
"""Mark every window pane of a built car as the pane that breaks, in place in the archive.

    python tools/import/glass_layers.py <archive.rpf> <row start> <raw export of that row>

Channel 25 of the glass shader (vehicle_vehglass) names a vertex's layer in its last lane. Stock near models: 0 the outer pane,
1 the inner one (4 mm further in, facing the cabin), 2 and 3 narrow strips along the edge, the rim that stays in the seal when the
pane is gone. The import gives a new vertex the lanes of the nearest old one, and in a side window that is mostly the strip at
the edge: on every car built up to 2026-12-24 the side windows were layer 3 as a whole, so they never broke, though shots hit
them; the windscreens happened to be layer 0 and broke. The new cars have single panes, so all of it is layer 0."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "research"))
import vehfmt  # noqa: E402

GLASS = 0xFA9CC069   # vehicle_vehglass


def layers(car):
    """[(mesh, its channel 25 lanes)] of every window mesh, all levels"""
    return [(m, g, np.asarray(g.elements(25))) for m in car.models for g in m.geometries
            if g.shader_hash == GLASS and g.count >= 10 and 25 in g.channels]


def main():
    archive, start, car = sys.argv[1], int(sys.argv[2]), vehfmt.load(sys.argv[3])
    with open(archive, "r+b") as f:
        f.seek(start + 0x10)
        assert f.read(len(car.v)) == car.v, "archive and export differ"
        for m, g, lanes in layers(car):
            assert lanes.shape[1] == 4, "other form"
            wrong, new = int((lanes[:, 3] != 0).sum()), lanes.copy()
            new[:, 3] = 0
            f.seek(start + 0x10 + len(car.v) + g.data_at + g.channels[25].offset)
            f.write(new.astype(lanes.dtype).tobytes())
            print(f"level {m.level} mesh {m.index}.{g.index}: {wrong} of {g.count} vertices were in another layer")


if __name__ == "__main__":
    main()

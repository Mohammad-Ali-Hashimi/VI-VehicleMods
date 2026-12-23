#!/usr/bin/env python3
"""Put bones of a built car where the new car has the thing they stand for, in place (same size): lamps
(the glow and its mirror image on the road), door handles (where a hand reaches), exhausts (where the smoke
comes out). Geometry on them stays where it is, since vertices are in the car's frame.

    python tools/import/place_bones.py <archive> <row start> <raw export of the built car>
        <places.json | name=x,y,z ...>
Metres in the donor's frame. places.json is {"name": [x, y, z], ...}. A bone the car lacks is passed over.
The move itself, with the tables and the physics that restate it, is move_bones.py's."""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "research")]
import vehfmt  # noqa: E402
from finish_car import world_pos  # noqa: E402

SAME = 1e-4


def main():
    if len(sys.argv) < 5:
        sys.exit(__doc__)
    archive, start, raw = sys.argv[1:4]
    if "=" in sys.argv[4]:
        want = {n: [float(x) for x in p.split(",")] for n, p in (a.split("=") for a in sys.argv[4:])}
    else:
        want = json.load(open(sys.argv[4]))
    car = vehfmt.load(raw)
    moves = []
    for name, place in want.items():
        if name not in car.bone_by_name:
            print(f"{name}: not on this car")
            continue
        bone = car.bone_by_name[name]
        parent = bone.parent
        while parent >= 0:
            if car.bones[parent].name in want:
                sys.exit(f"{name} hangs under {car.bones[parent].name}, which moves too: place them in two runs")
            parent = car.bones[parent].parent
        d = [a - b for a, b in zip(place, world_pos(car, bone))]
        if max(map(abs, d)) > SAME:
            moves.append(f"{name}=" + ",".join(f"{x:.5f}" for x in d))
    if moves:
        subprocess.run([sys.executable, str(HERE / "move_bones.py"), archive, archive, start, raw, *moves], check=True)
    print(f"{len(moves)} bones placed")


if __name__ == "__main__":
    main()

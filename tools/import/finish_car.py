#!/usr/bin/env python3
"""Last steps of a build, in place in the patched archive (same size):

- fixed glass: the new window glass on the body bone, so the game's breakable-glass system leaves it
  alone (on window bones it drew huge cracked-glass sheets off the car; findings 2026-12-10);
- seat height: when the new car's roof is lower than the donor's, the seat bones go down by the
  difference, so the driver's head stays inside (no geometry is on those bones).

    python tools/import/finish_car.py <archive> <row start> <raw export of the built car>
        <raw export of the donor> [--breakable-glass] [--keep-seats]
Raw exports: `VIMOD_RAW=1 openrage-cli rpf9 export ...` (our patch 0003).
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "research"))
import vehfmt  # noqa: E402

SEATS = ("seat_dside_f", "seat_pside_f", "seat_dside_r", "seat_pside_r")
MIN_DROP = 0.03   # metres: a roof within 3 cm of the donor's keeps its seats


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    archive, start, built_raw, donor_raw = args[0], args[1], args[2], args[3]
    built, donor = vehfmt.load(built_raw), vehfmt.load(donor_raw)
    if "--breakable-glass" not in sys.argv:
        subprocess.run([sys.executable, str(HERE / "glass_to_body.py"), archive, archive, start, built_raw],
                       check=True)
    else:
        print("glass: left on the window bones (--breakable-glass)")
    drop = built.box[1][2] - donor.box[1][2]
    print(f"roof: {built.box[1][2]:.3f} m, donor {donor.box[1][2]:.3f} m")
    if "--keep-seats" in sys.argv or drop > -MIN_DROP:
        print("seats: kept")
        return
    moves = [f"{b}:{drop:.3f}" for b in SEATS if b in built.bone_by_name]
    subprocess.run([sys.executable, str(HERE / "move_bones.py"), archive, archive, start, built_raw, *moves],
                   check=True)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Put a changed vehicle texture pack on the console, or take it off again.

  python tools/import/texture_pack.py check <name>     compare game/custom/<name>/ttdb_vehicles.ttpf with the stock pack, on this PC only
  python tools/import/texture_pack.py install <name>   the same check, then upload it as a ShadowMount+ backport
  python tools/import/texture_pack.py restore          remove the backport: the game uses its own pack again

The game's own pack is never touched. There is one pack for all vehicles, so every import's textures have to be in the same one.
Make it from the stock pack, game/ttdb_vehicles.ttpf, one texture after the other (`#N` is the number `ttpf info` shows):

  openrage-cli ttpf replace <pack> '#703' badge.png -o <new pack> --quality high

That keeps the size, which ampr_emu's index states, and every other byte. Only textures that no other car uses may change
(docs/findings.md, "Which textures are a car's own")."""
import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / "console")]
import import_car  # noqa: E402
import ps5  # noqa: E402

NAME = "ttdb_vehicles.ttpf"
STOCK = import_car.ROOT / "game" / NAME
APP0 = f"data/ttdb/vehicles/{NAME}"
SIZE = 554_217_472      # PS5 01.002.001
PIECE = 1 << 24


def profile():
    """What import_car's console functions want to know, for the pack instead of a car archive."""
    title = import_car.load_profile("tulip")["game"]["title_id"]
    return {"game": {"title_id": title}, "archive": {"name": NAME, "app0_path": APP0, "size": SIZE}}


def check(pack):
    """The pack has the stock size and head; returns how many bytes differ."""
    if not pack.exists():
        sys.exit(f"{import_car.rel(pack)} is missing")
    if pack.stat().st_size != SIZE:
        sys.exit(f"{import_car.rel(pack)} has {pack.stat().st_size:,} bytes, the game's pack has {SIZE:,}: nothing was uploaded")
    if not STOCK.exists() or STOCK.stat().st_size != SIZE:
        sys.exit(f"{import_car.rel(STOCK)}, the game's own pack, is missing or incomplete: nothing was uploaded")
    differ = 0
    with open(pack, "rb") as new, open(STOCK, "rb") as old:
        first = True
        while a := new.read(PIECE):
            b = old.read(PIECE)
            if first and a[:4096] != b[:4096]:
                sys.exit(f"{import_car.rel(pack)} does not start like the game's pack: nothing was uploaded")
            first = False
            if a != b:
                differ += sum(x != y for x, y in zip(a, b))
    if not differ:
        sys.exit(f"{import_car.rel(pack)} is the same as the game's own pack: nothing to install")
    if differ > SIZE // 20:
        sys.exit(f"{import_car.rel(pack)} differs in {differ:,} bytes, far more than a few textures: nothing was uploaded")
    print(f"{import_car.rel(pack)}: right size, {differ:,} bytes changed")


def restore():
    """Remove the backport. The index entry stays: it is the game's own file, which is there without the backport too."""
    folder, name = import_car.backport_path(profile()).rsplit("/", 1)
    ftp = ps5.connect()
    try:
        ftp.cwd(folder)
        ftp.delete(name)
    except Exception as e:  # noqa: BLE001  (ftpsrv answers 226, which ftplib reports as an error)
        if not str(e).startswith("226"):
            sys.exit(f"could not delete {folder}/{name}: {e}")
    print(f"removed {folder}/{name}; close the game and start it again")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cmd", choices=["check", "install", "restore"])
    p.add_argument("name", nargs="?", help="folder in game/custom")
    a = p.parse_args()
    if a.cmd != "restore" and not a.name:
        p.error(f"{a.cmd} needs a name")
    if a.cmd != "check" and not ps5.HOST:
        sys.exit("PS5_HOST is not set: copy vimod.env.example to vimod.env and fill it in")
    if a.cmd == "restore":
        return restore()
    pack = import_car.ROOT / "game" / "custom" / a.name / NAME
    check(pack)
    if a.cmd == "install":
        prof = profile()
        import_car.ensure_index(prof)
        import_car.step(f"uploading 554 MB to {import_car.backport_path(prof)}")
        ps5.put(str(pack), import_car.backport_path(prof))
        print("\nClose the game and start it again. To undo: python tools/import/texture_pack.py restore")


if __name__ == "__main__":
    main()

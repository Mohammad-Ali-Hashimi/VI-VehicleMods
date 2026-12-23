#!/usr/bin/env python3
"""Copy the game's car archives from the console to this PC, to measure which stock car suits an import.

  python tools/import/copy_cars.py --list     show the archives, their sizes and the free disk space
  python tools/import/copy_cars.py            copy them all (run it again to carry on where it stopped)
  python tools/import/copy_cars.py suv sedan  copy only these
  python tools/import/copy_cars.py wheels     copy the game's own wheels (797 MB; only when asked for by name)

Only reads from the console: nothing is written, changed or removed there. The game must be running (FTP sees
its files only then) and is best left paused at the main menu: a copy during play broke a session once.
The archives are cut out of the game's own levels_concat.rpf, so a car installed as a backport does not matter.
They go to game/donor/<archive>/, where import_car.py looks for them. Pickups, vans, trucks and other work
vehicles are left out.

Needs game/eboot.self.bin (import_car.py fetch) and openrage-cli (Docker on Windows and macOS).
"""
import argparse
import hashlib
import json
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / "console")]
import import_car  # noqa: E402
import ps5  # noqa: E402
from gta6hash import hash64  # noqa: E402

ROOT = import_car.ROOT
FOLDER = "levels/americas/vehicles"
CONTAINER = "levels_concat.rpf"
# The first group is in 01.002.001. The second is guessed: looked up, and copied if there.
KNOWN = ["compact", "coupe", "sedan", "sport", "super", "luxury", "suv", "muscle", "classic", "convertible",
         "electric", "custom", "off-road", "hyper"]
# One more lies between sport and super in 01.002.001 (177,652,752 bytes); its name is not known.
GUESSED = ["hatchback", "wagon", "exotic", "crossover", "lowrider", "tuner", "race", "special"]
LEFT_OUT = ["vehicles_cars_pickup"] + [f"vehicles_{k}" for k in ("vans", "trucks", "utility", "industrial", "military", "bus", "farm",
                                                               "fire", "construction", "coastguard", "flyers")]
EXTRA = {"wheels": "vehicles_wheels"}      # copied only when named: no cars, but the wheels the game puts on them
HEAD = 32 << 20     # the container's table lies in its first 32 MB
PIECE = 8 << 20     # small pieces: one long read has hung ftpsrv
SPARE = 2 << 30     # disk space to leave free


def names(ftp, folder):
    """The names in a folder on the console; None where the folder is not there."""
    lines = []
    try:
        ftp.cwd(folder)
        ftp.retrlines("LIST", lines.append)
    except ps5.ftplib.error_perm:
        return None
    return [line.split(None, 8)[8] for line in lines if len(line.split(None, 8)) == 9]


def game_folder():
    """The running game's folder: /mnt/sandbox/<title>_<number>/app0, which is there only while it runs."""
    title = import_car.load_profile("tulip")["game"]["title_id"]
    ftp = ps5.connect()
    there = names(ftp, "/mnt/sandbox") or []
    looked = [f"/mnt/sandbox/{n}/app0" for n in sorted(there) if n.startswith(f"{title}_")]
    looked = looked or [f"/mnt/sandbox/{title}_000/app0"]
    for folder in looked:
        if CONTAINER in (names(ftp, folder) or []):
            ftp.close()
            return folder
    ftp.close()
    games = [n for n in there if n[:4] in ("PPSA", "CUSA")]
    sys.exit(f"The game's files are not there: no {CONTAINER} in {' or '.join(looked)}\n"
             f"Games running on the PS5: {', '.join(games) or 'none'}\n"
             "The PS5 shows the files only while the game is running. Start GTA VI, wait for the main menu, "
             "leave it there, and run the same command again. Nothing was copied.")


def ranged(offset, size, out):
    """ps5.get_range with a few tries; it carries on from what is already in `out`."""
    for left in (3, 2, 1, 0):
        folder = game_folder()    # looked up each time: the game may have been closed meanwhile
        try:
            return ps5.get_range(f"{folder}/{CONTAINER}", offset, size, out, PIECE)
        except (OSError, EOFError, SystemExit, *ps5.ftplib.all_errors) as e:
            if not left:
                sys.exit(f"{e}\nThe copy stopped. What is there is kept: check that the game and ftpsrv are "
                         "running, then run the same command again.")
            print(f"  {e}; trying again in 10 s", flush=True)
            time.sleep(10)


def rows():
    """The container's rows (hash, start, stored), read from its first 32 MB."""
    folder = ROOT / "game" / "heads"
    saved, head = folder / "levels_concat.json", folder / CONTAINER
    if not saved.exists():
        if not import_car.EXE.exists():
            sys.exit("game/eboot.self.bin is missing: run `import_car.py fetch` first")
        folder.mkdir(parents=True, exist_ok=True)
        import_car.step("reading the game's list of archives (32 MB)")
        ranged(0, HEAD, head)
        out = "\n".join(import_car.openrage("rpf9", "list", import_car.rel(head), "--json", "--exe",
                                            import_car.rel(import_car.EXE), quiet=True))
        table = json.loads(out[out.index("["):out.rindex("]") + 1])
        table.sort(key=lambda r: r["start"])
        # a row that states no size ends, at the latest, where the next one starts
        ends = [r["start"] for r in table[1:]] + [None]
        saved.write_text(json.dumps([
            {"hash": r["hash"], "start": r["start"], "stated": bool(r["stored"]),
             "stored": r["stored"] or (end - r["start"] if end else 0)} for r, end in zip(table, ends)]))
    return json.loads(saved.read_text())


def find(table):
    """([(kind, archive name, start, size)], [unnamed rows between the car archives])."""
    by = {int(r["hash"], 16): r for r in table}
    found, missing = [], []
    for kind in KNOWN + GUESSED:
        r = by.get(hash64(f"{FOLDER}/vehicles_cars_{kind}"))
        if r:
            found.append((kind, f"vehicles_cars_{kind}.rpf", r["start"], r["stored"]))
        elif kind in KNOWN:
            missing.append(kind)
    if missing:
        print("not in this version of the game: " + ", ".join(missing))
    # the places measured before must come out the same, or the list was read wrong
    stated = {r["start"]: r["stated"] for r in table}
    for f in sorted((HERE / "profiles").glob("*.json")):
        a = json.loads(f.read_text())["archive"]
        for i, (kind, name, start, size) in enumerate(found):
            if name != a["name"]:
                continue
            if start == a["offset"] and not stated[start] and size > a["size"]:
                size = a["size"]    # only the next row's start was known
                found[i] = (kind, name, start, size)
            if (start, size) != (a["offset"], a["size"]):
                sys.exit(f"{name} is at {start:,} ({size:,} bytes), but {f.name} says {a['offset']:,} "
                         f"({a['size']:,}): another game version? Nothing was copied.")
    if not found:
        sys.exit("no car archives found in the game's list")
    lo, hi = min(f[2] for f in found), max(f[2] for f in found)
    for kind, name in EXTRA.items():
        r = by.get(hash64(f"{FOLDER}/{name}"))
        if r:
            found.append((kind, f"{name}.rpf", r["start"], r["stored"]))
    named = {hash64(f"{FOLDER}/vehicles_cars_{k}") for k in KNOWN + GUESSED} | \
        {hash64(f"{FOLDER}/{n}") for n in LEFT_OUT}
    odd = [r for r in table if lo < r["start"] < hi and int(r["hash"], 16) not in named]
    return found, odd


def target(name):
    return ROOT / "game" / "donor" / Path(name).stem / name


def have(name):
    p = target(name)
    return p.stat().st_size if p.exists() else 0


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while b := f.read(1 << 24):
            h.update(b)
    return h.hexdigest()


def check(name):
    """The copy starts like an archive and, where a profile knows its checksum, has that one."""
    p = target(name)
    with open(p, "rb") as f:
        if f.read(4) != b"9FPR":
            sys.exit(f"{import_car.rel(p)} does not start like a game archive. Rename it and run this again.")
    sums = {a["name"]: a.get("sha256") for a in
            (json.loads(f.read_text())["archive"] for f in (HERE / "profiles").glob("*.json"))}
    got = digest(p)
    if sums.get(name) and got != sums[name]:
        sys.exit(f"{import_car.rel(p)} has the wrong checksum. Rename it and run this again.")
    return got


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("kinds", nargs="*", help="only these, such as: suv sedan")
    p.add_argument("--list", action="store_true", help="show what would be copied, copy nothing")
    a = p.parse_args()
    if not ps5.HOST:
        sys.exit("PS5_HOST is not set: copy vimod.env.example to vimod.env and fill it in")
    found, odd = find(rows())
    if a.kinds:
        unknown = set(a.kinds) - {f[0] for f in found}
        if unknown:
            sys.exit(f"no such archive: {', '.join(sorted(unknown))} (there are: {', '.join(f[0] for f in found)})")
        found = [f for f in found if f[0] in a.kinds]
    elif not a.list:
        found = [f for f in found if f[0] not in EXTRA]
    print(f"\n{'archive':32}{'size':>10}")
    for _, name, _, size in found:
        got = have(name)
        state = "already copied" if got == size else f"{got * 100 // size}% copied" if got else ""
        print(f"{name:32}{size / 1e6:>7,.0f} MB  {state}")
    for r in odd:
        print(f"{'(no name) ' + r['hash']:32}{r['stored'] / 1e6:>7,.0f} MB  not copied")
    todo = sum(max(0, f[3] - have(f[1])) for f in found)
    free = shutil.disk_usage(ROOT).free
    print(f"\nto copy: {todo / 1e9:.1f} GB, free on this disk: {free / 1e9:.1f} GB")
    if a.list:
        return
    if todo + SPARE > free:
        sys.exit("not enough free space: nothing was copied")
    sums = {}
    for kind, name, start, size in found:
        out = target(name)
        if have(name) > size:
            sys.exit(f"{import_car.rel(out)} is bigger than the game's: rename it and run this again")
        if have(name) < size:
            import_car.step(f"copying {name}")
            out.parent.mkdir(parents=True, exist_ok=True)
            ranged(start, size, out)
        print(f"checking {name}", flush=True)
        sums[name] = {"kind": kind, "offset": start, "size": size, "sha256": check(name)}
    note = ROOT / "game" / "donor" / "archives.json"
    old = json.loads(note.read_text()) if note.exists() else {}
    note.write_text(json.dumps({**old, **sums}, indent=2) + "\n")
    print(f"\ndone: {len(found)} archives are on this PC, in game/donor/")


if __name__ == "__main__":
    main()

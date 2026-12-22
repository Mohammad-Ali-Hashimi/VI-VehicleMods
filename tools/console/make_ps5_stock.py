#!/usr/bin/env python3
"""Remove everything the car-mod setup put on the PS5. Shows the list and asks before deleting.

    python make_ps5_stock.py          run from the VI-VehicleMods folder, GTA VI closed, ftpsrv running

It only ever deletes the files named in OURS, inside the folders named in PLACES, and then folders left
empty by that. The game, saves, ShadowMount+ settings and anything it does not know are left alone.
"""
import ftplib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd() / "tools" / "console"))

# (folder, names in it that the mod setup made or that were renamed during testing)
PLACES = [
    ("/data/shadowmount", re.compile(r"fakelib(_(off|new|old2|saved))?")),
    ("/data/homebrew/backports", re.compile(r"PPSA38500")),
    ("/data/homebrew", re.compile(r"PPSA38500_(off|saved)")),
    ("/data", re.compile(r"ViceModMenu")),
]
OURS = re.compile(r"libSceAmpr\.sprx|ampr_emu\.index|vehicles_cars_(sedan|muscle)\.rpf|config\.json")


def listing(ftp, folder):
    """[(name, is folder, size)] or None when the folder does not exist."""
    lines = []
    try:
        ftp.cwd(folder)
        ftp.retrlines("LIST", lines.append)
    except ftplib.error_perm:
        return None
    out = []
    for line in lines:
        p = line.split(None, 8)
        if len(p) == 9 and p[8] not in (".", ".."):
            out.append((p[8], line.startswith("d"), int(p[4])))
    return out


def walk(ftp, folder, files, folders, unknown):
    for name, is_dir, size in listing(ftp, folder) or []:
        path = f"{folder}/{name}"
        if is_dir:
            walk(ftp, path, files, folders, unknown)
        elif OURS.fullmatch(name):
            files.append((path, size))
        else:
            unknown.append(path)
    folders.append(folder)  # after its contents, so the deepest come first


def scan(ftp):
    files, folders, unknown = [], [], []
    for parent, names in PLACES:
        for name, is_dir, _ in listing(ftp, parent) or []:
            if is_dir and names.fullmatch(name):
                walk(ftp, f"{parent}/{name}", files, folders, unknown)
    return files, folders, unknown


def main():
    try:
        import ps5
    except ImportError:
        sys.exit("Run this from the VI-VehicleMods folder.")
    ftp = ps5.connect()
    files, folders, unknown = scan(ftp)
    if not files and not folders:
        print("Nothing from the car mod is on the PS5. It is already clean.")
        return
    print("These will be deleted from the PS5:")
    for path, size in files:
        print(f"  {path}  ({size:,} bytes)")
    for path in folders:
        print(f"  {path}/  (if empty)")
    for path in unknown:
        print(f"  KEPT, not ours: {path}")
    if input("\nIs GTA VI closed, and delete these? Type yes: ").strip().lower() != "yes":
        sys.exit("Nothing was deleted.")
    for path, _ in files:
        parent, name = path.rsplit("/", 1)
        ftp.cwd(parent)
        ftp.voidcmd("DELE " + name)
        print("deleted", path)
    for path in folders:
        if listing(ftp, path):
            continue
        parent, name = path.rsplit("/", 1)
        ftp.cwd(parent)
        ftp.rmd(name)
        print("removed folder", path)
    left, _, _ = scan(ftp)
    print("\nCLEAN: the car mod is off the PS5. Restart the PS5 now." if not left else
          "\nSTILL THERE: " + ", ".join(p for p, _ in left))


if __name__ == "__main__":
    main()

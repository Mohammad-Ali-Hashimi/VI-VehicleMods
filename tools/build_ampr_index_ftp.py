#!/usr/bin/env python3
"""Build ampr_emu.index for the game's /app0 over FTP, fast.

ampr_emu's own builder (third_party/ampr_emu/tools/build_ampr_index.py) asks for MLSD, which
ftpsrv does not answer, and then falls back to several round trips per file with no timeout.
This walks the tree with one LIST per folder (size from the listing) and writes the index with
that tool's own writer, so the format stays its own.

  python tools/build_ampr_index_ftp.py [host] [port] [app0 path] [output]
"""
import ftplib
import importlib.util
import sys
from pathlib import Path

host = sys.argv[1] if len(sys.argv) > 1 else "192.168.0.12"
port = int(sys.argv[2]) if len(sys.argv) > 2 else 2121
root = sys.argv[3] if len(sys.argv) > 3 else "/mnt/sandbox/PPSA38500_000/app0"
output = Path(sys.argv[4] if len(sys.argv) > 4 else "game/ampr/ampr_emu.index")

here = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location(
    "build_ampr_index", here / "third_party/ampr_emu/tools/build_ampr_index.py")
tool = importlib.util.module_from_spec(spec)
sys.modules["build_ampr_index"] = tool  # its dataclasses look the module up
spec.loader.exec_module(tool)

ftp = ftplib.FTP()
ftp.connect(host, port, timeout=30)
ftp.login()
rows, seen, stack, dirs = [], {}, [root], 0
while stack:
    current = stack.pop()
    dirs += 1
    lines = []
    ftp.retrlines(f"LIST {current}", lines.append)
    for line in lines:
        parts = line.split(None, 8)
        if len(parts) < 9 or parts[8] in (".", ".."):
            continue
        name, path = parts[8], f"{current}/{parts[8]}"
        if line.startswith("d"):
            stack.append(path)
            continue
        indexed = "/app0/" + path[len(root) + 1:]
        if not tool.validate_and_add_row(rows, seen, int(parts[4]), 0, indexed, False):
            sys.exit("case collision")
ftp.quit()
rows.sort(key=lambda r: tool.key_for(r[2]))
output.parent.mkdir(parents=True, exist_ok=True)
tool.write_index(rows, output)
print(f"\n{len(rows)} files in {dirs} folders -> {output} ({output.stat().st_size} bytes)")

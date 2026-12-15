#!/usr/bin/env python3
"""Add files to an existing ampr_emu.index (AMPRIDX3) and write it again.

The index lists every file under /app0 and is authoritative: the emulator answers "not found"
for any /app0 path that is not in it. To serve an extra loose file (one that a ShadowMount+
backport puts under /app0), its path and size must be added.

  python tools/console/add_ampr_index_entry.py <in.index> <out.index> /app0/<path>=<size> [...]

A leading "-" removes a file instead (-/app0/<path>): every listed /app0 file must exist, or the
game crashes when it reads it (indexed-path-missing, then SIGBUS).
"""
import importlib.util
import struct
import sys
from pathlib import Path

here = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "build_ampr_index", here / "third_party/ampr_emu/tools/build_ampr_index.py")
tool = importlib.util.module_from_spec(spec)
sys.modules["build_ampr_index"] = tool  # its dataclasses look the module up
spec.loader.exec_module(tool)

src, dst, adds = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:]
data = src.read_bytes()
magic, version, entry_size, count, path_bytes = struct.unpack_from("<8sIIQQ", data, 0)
if magic != b"AMPRIDX3" or version != 3 or entry_size != 24:
    sys.exit(f"not an AMPRIDX3 v3 index: {magic!r} v{version} entry {entry_size}")
entries_at = 0x30
paths_at = entries_at + count * entry_size

rows, seen = [], {}
for i in range(count):
    off, length, size, mtime = struct.unpack_from("<IIQQ", data, entries_at + i * entry_size)
    path = data[paths_at + off:paths_at + off + length].decode()
    if not tool.validate_and_add_row(rows, seen, size, mtime, path, False):
        sys.exit(f"bad row {path}")
for item in [a for a in adds if a.startswith("-")]:
    path = item[1:]
    if path not in {r[2] for r in rows}:
        sys.exit(f"not in the index: {path}")
    rows = [r for r in rows if r[2] != path]
    seen = {k: v for k, v in seen.items() if v != path}
    print(f"removed {path}")
adds = [a for a in adds if not a.startswith("-")]
old = {r[2] for r in rows}
for item in adds:
    path, size = item.rsplit("=", 1)
    if path in old:
        rows = [r for r in rows if r[2] != path]
        seen = {k: v for k, v in seen.items() if v != path}
    if not tool.validate_and_add_row(rows, seen, int(size), 0, path, False):
        sys.exit(f"cannot add {path}")
    print(f"added {path} ({int(size):,} bytes)")
rows.sort(key=lambda r: tool.key_for(r[2]))
tool.write_index(rows, dst)
print(f"{len(rows)} files -> {dst} ({dst.stat().st_size} bytes)")

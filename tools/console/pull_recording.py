#!/usr/bin/env python3
"""The game's video recordings on the console: list them, or copy one to this computer.

  python tools/console/pull_recording.py list [N]          newest N (default 8), as JSON lines
  python tools/console/pull_recording.py get <dir>/<file> [folder]
      copies /user/av_contents/video/NPXS40087/<title>/<dir>/<file> into folder (default: Videos/GTA6
      mods in the user's home), in 32 MB pieces.
Settings (console address, title) come from vimod.env, as for ps5.py.
"""
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ps5  # noqa: E402

TITLE = os.environ.get("VIMOD_TITLE", "PPSA38500")
BASE = f"/user/av_contents/video/NPXS40087/{TITLE}"
DEFAULT_OUT = Path.home() / "Videos" / "GTA6 mods"


def recordings():
    ftp = ps5.connect()
    out = []
    try:
        # ftpsrv has no NLST: names are the last field of LIST
        for d in (line.split()[-1] for line in _lines(ftp, BASE) if line.startswith("d")):
            if d in (".", ".."):
                continue
            for line in _lines(ftp, f"{BASE}/{d}"):
                parts = line.split()
                name = parts[-1] if parts else ""
                if name.endswith(".webm"):
                    out.append({"path": f"{d}/{name}", "name": name, "size": int(parts[4])})
    finally:
        ftp.close()
    # The file name starts with the local date and time: 20261210_011559_...
    return sorted(out, key=lambda r: r["name"], reverse=True)


def _lines(ftp, path):
    lines = []
    ftp.retrlines(f"LIST {path}", lines.append)
    return lines


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "list"
    if cmd == "list":
        n = int(sys.argv[2]) if len(sys.argv) > 2 else 8
        for r in recordings()[:n]:
            print(json.dumps(r))
    elif cmd == "get":
        rel = sys.argv[2]
        if not re.fullmatch(r"[\w]+/[\w.-]+\.webm", rel):
            sys.exit(f"not a recording: {rel}")
        folder = Path(sys.argv[3]) if len(sys.argv) > 3 else DEFAULT_OUT
        folder.mkdir(parents=True, exist_ok=True)
        size = next((r["size"] for r in recordings() if r["path"] == rel), None)
        if size is None:
            sys.exit(f"{rel} is not on the console")
        out = folder / rel.split("/")[-1]
        print(f"copying {rel} ({size >> 20} MB) to {out}", flush=True)
        ps5.get_range(f"{BASE}/{rel}", 0, size, str(out))
        if out.stat().st_size != size:
            sys.exit(f"copied {out.stat().st_size} of {size} bytes")
        print(f"saved {out}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()

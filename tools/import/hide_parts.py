#!/usr/bin/env python3
"""Take a donor's mod-shop bonnets and spoilers out of sight, in place: each keeps its own mesh, 64 times smaller, at its bone.

    python tools/import/hide_parts.py <archive> <openrage-cli> <eboot.self.bin> <parts.json> [...]

Any car can spawn with `<car>_bonnet_01`, `<car>_spoiler_01` and so on. The game then hides only the bone `bonnet_mesh`, so with the
imported bonnet on `bonnet` nothing of the import goes missing, and the part itself only has to be out of the way.

Until `full6_*` these parts were rebuilt: bonnets thinned to the part's room, whose edges tore over the headlights, and empty parts as one
flat triangle of 1 mm, with a box of no thickness, that was still handed to the ray tracer (2026-12-24; the game shimmered and stuttered
everywhere with those builds and not before). So here no triangle, vertex or count changes. The boxes and spheres go with the mesh, and the
part leaves the ray tracer (render mask 0x20), whose shipped structure has the part's full size.

parts.json: [{"name": ..., "hide": true, "hi": "<hash>", "mid": "<hash>", "far": "<hash>", "shift": [x, y, z]}, ...]; "shift" (metres) for a bone that lies
in the open, as the M8's bonnet and boot hinges do. The archive's rows must still hold the stock parts."""
import json
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "research"))
import vehfmt  # noqa: E402

SMALLER = 64
TRACED = 0x20
LEVELS = ("hi", "mid", "far")


def half(x):
    return struct.unpack("<H", np.float16(x).tobytes())[0]


def patches(car, shift=(0, 0, 0)):
    """[(where in the row, bytes)] for one part; the row is 16 bytes of head, the virtual section, the physical one."""
    out, virtual, physical = [], 0x10, 0x10 + len(car.v)
    shift = np.array(shift, float)

    def small(old, add):
        return struct.pack(f"<{len(old)}f", *(x / SMALLER + a for x, a in zip(old, add)))

    def floats(at, add):
        out.append((virtual + at, small(struct.unpack_from(f"<{len(add)}f", car.v, at), add)))
    d = car.drawable
    floats(d + 0x20, (*shift, 0))       # sphere, then the box (its corners' 4th words are not lengths)
    floats(d + 0x30, shift)
    floats(d + 0x40, shift)
    for m in car.models:
        n = len(m.geometries)
        boxes = vehfmt.ptr(car.v, m.at + 0x18)
        for k in range(n + (n > 1)):
            floats(boxes + 32 * k, (*shift, shift[0]) * 2)      # a corner's 4th word is its x again
        out.append((virtual + m.at + 0x34, bytes([car.v[m.at + 0x34] & ~TRACED])))
        for g in m.geometries:
            if g.channels[0].code != 16:
                raise SystemExit(f"positions of form {g.channels[0].code} are not handled")
            for at, add in ((0x60, "origin"), (0x70, "step")):      # where the positions start, and their step, in the packed lanes' order
                lanes = {0: (2, 1, 0), 1: (2, 0, 1), 2: (0, 1, 2)}[struct.unpack_from("<I", g.data, 0x6C)[0]]
                out.append((physical + g.data_at + at, small(struct.unpack_from("<3f", g.data, at),
                                                             [shift[a] for a in lanes] if add == "origin" else (0, 0, 0))))
            reach = float(np.linalg.norm(g.positions() / SMALLER + shift, axis=1).max()) * 1.05
            for k, meshlet in enumerate(g.meshlets):        # a sphere's middle has steps of 6 cm at least: all in one round the bone
                w0, w1, w2, w3 = meshlet.words
                new = (w0 & 0xFFFF | half(reach) << 16, w1, w2 & 0x0F000000 | 0x800800, w3 & ~0xFFF | 0x800)
                out.append((physical + g.index_at + 12 + 16 * k, struct.pack("<4I", *new)))
    return out


def main():
    archive, cli, exe, lists = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
    name = os.path.basename(archive)
    listed = subprocess.run([cli, "rpf9", "list", archive, "--json", "--exe", exe], capture_output=True, text=True, check=True)
    start = {r["hash"]: r["start"] for r in json.loads(listed.stdout) if r["kind"] == "fragment"}
    for path in lists:
        for part in json.load(open(path)):
            for level in LEVELS if part.get("hide") else ():       # the others are dented panels: visible_cut/fill_parts.py
                with tempfile.TemporaryDirectory() as tmp:
                    model = f"hash_{part[level]}.fragment"
                    subprocess.run([cli, "rpf9", "export", archive, "--out", tmp, "--kind", "fragment", "--under", f"{name}/{model}",
                                    "--exe", exe], capture_output=True, env={**os.environ, "VIMOD_EVERY_LOD": "1", "VIMOD_RAW": "1"})
                    car = vehfmt.load(os.path.join(tmp, name, model))
                row = start["0x" + part[level]]
                todo = patches(car, part.get("shift", (0, 0, 0)))
                with open(archive, "r+b") as f:
                    f.seek(row + 0x10)
                    if f.read(len(car.v)) != car.v or f.read(len(car.p)) != car.p:
                        raise SystemExit(f"{model}: the row does not hold what was exported")
                    if not car.models[0].raw[0x34] & TRACED:
                        raise SystemExit(f"{part['name']} {level}: was hidden before")
                    for at, data in todo:
                        f.seek(row + at)
                        f.write(data)
                size = max(b - a for a, b in zip(*car.box)) / SMALLER
                print(f"{part['name']} {level}: {size * 100:.1f} cm across")


if __name__ == "__main__":
    main()

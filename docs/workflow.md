# Workflow

Lower-level commands, for working on the tools themselves. To import a car, use
[importing-cars.md](importing-cars.md): `tools/import/import_car.py` runs all of this for you.

Commands for the parts that work. Run from the repo root in Git Bash. openrage runs in Docker:

```sh
OR() { MSYS_NO_PATHCONV=1 docker run --rm -v "$PWD:/work" -w /work rust:1-bookworm \
  bin/openrage-cli "$@" --exe game/eboot.self.bin --names game/names; }
```

The game must be running for FTP to see its files (`/mnt/sandbox/PPSA38500_000/app0/`).

## Build the tools

```sh
# openrage, with our patches from tools/patches/openrage/
MSYS_NO_PATHCONV=1 docker run --rm -v "$PWD:/work" -v vi-target:/target \
  -v vi-cargo:/usr/local/cargo/registry -v vi-rustup:/usr/local/rustup \
  rust:1-bookworm sh /work/tools/build-openrage.sh

# a payload (OUT and EXTRA are optional)
MSYS_NO_PATHCONV=1 docker run --rm -v "$PWD:/work" -v vi-ps5sdk:/opt/sdk debian:trixie \
  sh -c 'cd /work && OUT=ganado sh payload/build.sh carmass'
```

## Edit handling in the running game

1. Start GTA VI and load into story mode.
2. `python tools/console/ps5.py ports`: the ELF loader (9021) must be open.
3. `python tools/console/ps5.py send payload/carmass/ganado.elf --wait 120`
   It prints how many matches it found and the values it wrote. The console shows a notification.
4. Get into a Ganado (enter or spawn one after the edit).
5. Undo: `python tools/console/ps5.py send payload/carmass/ganado-restore.elf --wait 120`, or restart
   the game.

The patch set (which blocks, old and new values) is the `g_patch` table in
`payload/carmass/main.c`. Patterns come from `game/extract/data/vehiclehandling`: the game keeps
handling in memory in the same layout as the file.

## Close game fix (without VI-Patch)

VI-Patch's "close game fix" on its own, for when VI-Patch is not running (Vice Mod Menu cannot run next to
it, and turns the same fix on itself when it attaches):

```sh
python tools/console/ps5.py send payload/closefix/closefix.elf --wait 30
```

Send it once the game has started. It writes one byte (eboot +0x065743B2, 0x20 -> 0x01) after checking the
bytes around it against the stock eboot, and shows "Close game fix: on". A game restart undoes it.

## Get a car model out

Downloading a whole 202 GB archive is not needed. Download the parts and build a sparse copy:

```sh
# 1. The nested archive's table: its first 16 MB (offsets from game/heads/levels_concat.json)
A=193735701456   # start of nested 0x0e0300ff2423460c in levels_concat.rpf
curl -r $A-$((A+16777215)) -o game/heads/big/0x0e0300ff2423460c.rpf \
  ftp://$PS5_HOST:2121/mnt/sandbox/PPSA38500_000/app0/levels_concat.rpf

# 2. Entry offsets: rpf9 list --json; a model runs to the next entry's start
OR rpf9 list game/heads/big/0x0e0300ff2423460c.rpf --json > game/heads/veh_main.json
python tools/gta6hash.py ganado ganado_hi      # the hashes to look up in the listing

# 3. Download each model's bytes, then write head + models into a file of the archive's
#    full size at their own offsets (a sparse copy; see docs/findings.md)

# 4. Export to glTF
OR rpf9 export game/heads/veh_main.sparse.rpf --out game/extract/models/ganado \
  --kind fragment --under veh_main.sparse.rpf/hash_2dddc8f3a6c671ec.fragment
```

## Put an edited model back (offline)

1. Copy the exported folder (`<name>.gltf` and `<name>.bin`) to `game/rt/from/<archive>/...`,
   keeping the same path the export wrote.
2. Edit vertex positions only. Keep the vertex count, the vertex order and the triangles.
   Blender's glTF export does not keep them (it splits vertices at seams), so change the
   positions in the `.bin` directly, or with a tool that keeps the order.
3. Import. This writes a patched copy with every table byte-identical:
   ```sh
   OR rpf9 import game/heads/veh_main.sparse.rpf --from game/rt/from --out game/rt/out
   ```
4. Check: export again from `game/rt/out/...` and compare, or render it in Blender.

To get it into the game, serve it through the AMPR emulator: see "Serving a changed car archive"
in [findings.md](findings.md), or `import_car.py install`, which does it for the Tulip's archive.

## Render a model

Blender 5.3 is installed. A headless render (no window):

```sh
"/c/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b --factory-startup \
  --python tools/blender/render_model.py -- <model.gltf> <output prefix>
```

`tools/blender/render_model.py` imports the glTF and renders three views with the Workbench engine.

## Make a downloaded car game-ready (Blender side)

```sh
"/c/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b --factory-startup --disable-autoexec \
  <car.blend> --python tools/blender/make_game_ready.py -- <out folder> <name> --front=-y --target-tris=150000
```

`--front` is the axis the car's nose points along in the source file (`-y`, `+y`, `x`, `-x`); find it
from where the headlights sit. `--wheel-tris` (default 8000) caps each wheel. The output folder gets
`<name>.blend`, `<name>.glb` and `<name>_report.txt`. Render it with `tools/blender/render_model.py`.

Then the skeleton, LODs and collision, using an exported GTA VI car as the template:

```sh
"/c/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b --factory-startup \
  <out folder>/<name>.blend --python tools/blender/add_vehicle_rig.py -- <template.gltf> <out folder> <name>
"/c/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b --factory-startup \
  <out folder>/<name>_rigged.blend --python tools/blender/render_rig.py -- <out folder>/<name>
```

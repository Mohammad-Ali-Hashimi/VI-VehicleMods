# Firmware 12.70 and backported game packages

Status 2026-12-22: the emulator fix is confirmed on a 12.70 console. Taking rebuilt cars from the ray tracer did
**not** stop the GPU hang, and neither did openrage patch 0005 (the bone bits of the index header). Patch 0006
(normal cones) did not either. Patch 0007 (bone lists and key words) is **not yet tested on a console**. The
reasoning is at the end of [findings.md](findings.md).

## What differs from the normal setup

- **The emulator** is built without its debug log (the default in `tools/build-ampr-emu.sh`). With the log the
  game dies at launch with `0xa0020101`.
- **The executable:** a package with a backport built in has a changed `eboot.bin`. Put the original one from
  your own copy of the game at `game/eboot.self.bin` before `fetch`; `fetch` checks it.
- **Rebuilt cars are not ray traced** (`--rt off`, the default), so they are missing from ray traced
  reflections.
- `build` ends with a check of the finished model and stops when something is wrong.

## Steps

Close frame generation mods. Back up your save.

1. With the emulator **not** on the console, start the game, wait for the main menu, and load ftpsrv:
   `python tools/import/import_car.py fetch`
2. Game still running: `python tools/import/import_car.py setup`, then close the game.
3. `python tools/import/import_car.py build C:/cars/m340i.7z`
4. `python tools/import/import_car.py install m340i` (use the car name `build` printed)
5. Record the log: `python -u tools/console/ps5.py klog > klog.txt`
6. Start the game, load the save, and only then send Vice Mod Menu. Spawn a '72 Tulip.

## If it still hangs

Build and install these one at a time, and write down which ones hang. Each is a Tulip with part of its own body
missing, so a missing panel is expected.

| Order | Command | If it draws |
|---|---|---|
| 1 | `python tools/research/control_build.py off` | the ray tracing fix works; the fault is in the imported car |
| 2 | `python tools/research/control_build.py anchor` | meshlets culled whole are the cause: build cars with `--anchor` |
| 3 | `python tools/research/control_build.py newkey` | the game needs the car ray traced: build cars with `--rt newkey` |
| 4 | `python tools/research/control_build.py keep` | the old behaviour, to confirm the hang is still there |

Install each with `python tools/import/import_car.py install tulipself_off` (or `_anchor`, `_newkey`, `_keep`).
To take everything off the console: `python tools/console/make_ps5_stock.py`.

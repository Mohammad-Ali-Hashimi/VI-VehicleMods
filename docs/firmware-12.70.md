# Firmware 12.70 and backported game packages

Status 2026-12-23: the emulator fix is confirmed on a 12.70 console. The GPU hang on rebuilt cars came from the way
openrage cut triangles into meshlets: they reached back past the 32 vertices the GPU keeps (openrage patch 0008,
**confirmed on a console**: a rebuilt BMW M340i draws and drives; evidence at the end of [findings.md](findings.md)). Patches 0004 to 0007 fixed other
differences from stock and did not stop the hang.

## What differs from the normal setup

- **The emulator** is built without its debug log (the default in `tools/build-ampr-emu.sh`). With the log the
  game dies at launch with `0xa0020101`.
- **The executable:** a package with a backport built in has a changed `eboot.bin`. Put the original one from
  your own copy of the game at `game/eboot.self.bin` before `fetch`; `fetch` checks it.
- **Rebuilt cars are ray traced under a new key** (`--rt newkey`, the default since the build that drew on the
  console used it). `--rt off` leaves them out of ray traced reflections.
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

`python tools/research/control_build.py newkey`, then `python tools/import/import_car.py install tulipself_newkey`: a
Tulip with part of its own body missing. If that draws, the fault is in the imported car; if not, in the writer.
To take everything off the console: `python tools/console/make_ps5_stock.py`.

# VI-VehicleMods

Custom cars in GTA VI on a jailbroken PS5: tools that take a GTA V add-on car and put it into the
game in place of a stock car's body (the '72 Tulip, the Bravado Bogan or the Karin Asterope GZ).

![A BMW i8 add-on in GTA VI, on the Tulip](docs/img/i8_ingame_first.jpg)

**Firmware 12.70, or a game package with a backport built in:** read [docs/firmware-12.70.md](docs/firmware-12.70.md).

Game: GTA VI `PPSA38500` version 01.002.001 (fpkg), on a jailbroken PS5 with ShadowMount+.

**To import a car, read [docs/importing-cars.md](docs/importing-cars.md).** The easiest way is the
local web interface (below). Everything it does can also be done from the command line:

```sh
cp vimod.env.example vimod.env                         # set PS5_HOST
python tools/import/import_car.py fetch                # once: the Tulip's archive and the keys
python tools/import/import_car.py setup                # once: AMPR emulator and its file index
python tools/import/import_car.py build path/to/car.rar
python tools/import/import_car.py install <car>
```

## The web interface

```sh
python tools/import/ui.py        # opens http://127.0.0.1:8765, reachable from this computer only
```

![The web interface: setup checklist, car library and console status](docs/img/import_ui.png)

- **Setup checklist:** what is still missing (console address, Blender, Docker, the built tools, the
  donor's archive), with **Fetch** and **Set up console** buttons for the one-time steps.
- **Drop a car in:** drag a GTA V add-on's download (`.zip`, `.rar`, `.7z`) or its `dlc.rpf` onto the
  page and it builds. Pick the car to replace at the top ("Replace"), then **Install** it on the console, or go back to the stock car.
- **Car library:** search it (press <kbd>/</kbd>), filter it (on the console, built, not built), sort it by date, name or size.
- **Console status:** whether FTP, the ELF loader and klog answer, refreshed every 5 seconds.
- **Live log** of the running step, with its running time: search it, show only the errors, copy it,
  or save it as a text file. **Recent steps** lists the last 20 with result and duration, and a desktop
  notification can tell you when a long build finishes.
- **Recordings:** copy the game's video recordings from the console to `Videos/GTA6 mods`.

**Details** on a car opens its renders, a 3D view, and its credits:

![A car's details: renders, build info and credits](docs/img/import_details.png)

The **3D** tab shows the car's model, which you can turn and zoom. It is drawn in grey clay because the
GTA V textures are not in it yet. It uses [model-viewer](https://modelviewer.dev), downloaded from Google the first time.

![The 3D view of the i8 and the M3](docs/img/import_3d.png)

Fill in the **credits** for each car (the original mod, its author, a link, notes and known issues):
most add-on cars are ports of someone else's model, and their licences ask for credit. They are kept in
`game/custom/<car>/credits.json` and shown on the car's card. A link like
`http://127.0.0.1:8765/#car=i8&view=3d` opens a car's details straight away.

## What works

| What | Status |
|---|---|
| Read the game's archives, export car models to glTF | Works (openrage, with our patches) |
| Game loads a changed archive | Works: AMPR emulator + ShadowMount+ backport |
| Change a car's shape (same vertex and triangle counts) | Works in game (the flat-roof Tulip) |
| New geometry in a car's slots | Works in game: a Suzuki, then a BMW i8 on the Tulip |
| Import a GTA V add-on car | Works: `tools/import/import_car.py`, on the Tulip; Bogan and Asterope GZ profiles being tested |
| Hide a donor car's mod-shop parts | Works (archive), not yet checked in game |
| Handling edits in the running game | Works (payload `payload/carmass`, the Ganado) |
| Read any car's handling | Works: `tools/import/handling.py <car>`, and the Handling panel of the web page |
| The car seen from 15 to 30 m | Built (the donor's mid model), not yet checked in game; past 30 m the donor shows |
| The car's own textures, collision, wheels | Not yet: they stay the Tulip's |
| A new car next to the stock ones | Not yet: a car replaces the Tulip |

## Build the tools

Run from the repo root in Git Bash (Windows), or any shell on Linux and macOS.

```sh
# openrage-cli (archives and models) -> bin/openrage-cli
MSYS_NO_PATHCONV=1 docker run --rm -v "$PWD:/work" -v vi-target:/target \
  -v vi-cargo:/usr/local/cargo/registry -v vi-rustup:/usr/local/rustup \
  rust:1-bookworm sh /work/tools/build-openrage.sh

# the AMPR emulator -> bin/libSceAmpr.sprx. Needs a PS5 payload SDK image with C++ headers
# (llvm 18, ps5-payload-sdk 0.42); the plain SDK image has no libc++. The first line makes that image, once.
docker build -t ps5-sdk-cpp tools/docker/ps5-sdk
MSYS_NO_PATHCONV=1 docker run --rm -v "$PWD:/work" ps5-sdk-cpp sh /work/tools/build-ampr-emu.sh

# a payload (OUT and EXTRA are optional)
MSYS_NO_PATHCONV=1 docker run --rm -v "$PWD:/work" -v vi-ps5sdk:/opt/sdk debian:trixie \
  sh -c 'cd /work && OUT=ganado sh payload/build.sh carmass'
```

Both scripts clone their upstream (openrage, ampr_emu) into `third_party/` at the commit our
patches in `tools/patches/` are made against.

## Layout

```
tools/import/              import a car: import_car.py runs the whole chain
  import_car.py              setup, fetch, build, install, restore
  ui.py, ui.html             the same in a local web page (python tools/import/ui.py)
  profiles/*.json            the donor cars (tulip, bogan, asterope2): archive, slots, budgets
  gta5_car_groups.py         cut a GTA V car into slot groups (Blender)
  transplant_groups.py       write groups into an exported GTA VI model
  check_build.py             check a built model against the stock one before it is installed
  place_bones.py             put lamps, door handles and exhausts where the new car has them
  blank_parts.py             hide a car's mod-shop parts
  ytd_texture.py             list / save textures of a GTA V .ytd
  handling.py                a car's handling from data/vehiclehandling (needs game/extract/vehiclehandling.xml)
tools/console/             talk to the PS5
  ps5.py                     send a payload, read klog, FTP get and put, port check
  build_ampr_index_ftp.py    ampr_emu's file index of the game, over FTP
  add_ampr_index_entry.py    add files to that index
  pull-game-files.sh         copy game files to game/
  make_ps5_stock.py          take everything this repo put on the PS5 off again (asks first)
  ps5_hdr_shot.py            PS5 HDR screenshot (.jxr) to PNG
tools/blender/             headless Blender: renders, inspection, making a car game-ready
tools/research/            one-off tools from earlier experiments
tools/patches/             our patches to openrage, ampr_emu and pldmgr
tools/gta6hash.py          GTA VI 64-bit entry-name hash
payload/                   PS5 payloads: handling edit (carmass), paint, probes
docs/importing-cars.md     the guide to importing a car
docs/findings.md           everything found so far, with the details
docs/workflow.md           commands for the lower-level steps
game/                      game files and work folders (git-ignored, never commit)
third_party/, bin/         upstream sources and built tools (git-ignored)
```

## Next steps

1. Use the car's own textures, not the Tulip's.
2. Spawn a car on demand: the scripthook-vi trainer runs, but its menu is not drawn yet.
3. Spend the slot budget on the visible parts (the underside takes much of it now).
4. Finish the Bogan and Asterope GZ donors: doors on the Bogan (it has no door slots).

Car models are other people's work and Rockstar's data is in every patched archive: share the
tools, not the archives. See the licence note in [docs/importing-cars.md](docs/importing-cars.md).

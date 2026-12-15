# VI-VehicleMods

Custom cars in GTA VI on a jailbroken PS5: tools that take a GTA V add-on car and put it into the
game in place of the '72 Tulip's body.

![A BMW i8 add-on in GTA VI, on the Tulip](docs/img/i8_ingame_first.jpg)

Game: GTA VI `PPSA38500` version 01.002.001 (fpkg), on a jailbroken PS5 with ShadowMount+.

**To import a car, read [docs/importing-cars.md](docs/importing-cars.md).** The easiest way is the
local web interface: `python tools/import/ui.py` opens it in your browser. It shows what is still
missing, runs each step with a live log, and takes a car's download (.zip, .rar, .7z or dlc.rpf) dropped onto it.

The same from the command line:

```sh
cp vimod.env.example vimod.env                         # set PS5_HOST
python tools/import/import_car.py fetch                # once: the Tulip's archive and the keys
python tools/import/import_car.py setup                # once: AMPR emulator and its file index
python tools/import/import_car.py build path/to/car.rar
python tools/import/import_car.py install <car>
```

## What works

| What | Status |
|---|---|
| Read the game's archives, export car models to glTF | Works (openrage, with our patches) |
| Game loads a changed archive | Works: AMPR emulator + ShadowMount+ backport |
| Change a car's shape (same vertex and triangle counts) | Works in game (the flat-roof Tulip) |
| New geometry in a car's slots | Works in game: a Suzuki, then a BMW i8 on the Tulip |
| Import a GTA V add-on car | Works: `tools/import/import_car.py` (Tulip donor only) |
| Hide a donor car's mod-shop parts | Works (archive), not yet checked in game |
| Handling edits in the running game | Works (payload `payload/carmass`, the Ganado) |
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
# (llvm 18, ps5-payload-sdk 0.42); the plain SDK image has no libc++.
MSYS_NO_PATHCONV=1 docker run --rm -v "$PWD:/work" <ps5 sdk image> sh /work/tools/build-ampr-emu.sh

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
  profiles/tulip.json        the donor car: archive, slots, budgets
  gta5_car_groups.py         cut a GTA V car into slot groups (Blender)
  transplant_groups.py       write groups into an exported GTA VI model
  blank_parts.py             hide a car's mod-shop parts
  ytd_texture.py             list / save textures of a GTA V .ytd
tools/console/             talk to the PS5
  ps5.py                     send a payload, read klog, FTP get and put, port check
  build_ampr_index_ftp.py    ampr_emu's file index of the game, over FTP
  add_ampr_index_entry.py    add files to that index
  pull-game-files.sh         copy game files to game/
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
4. A profile for a second donor car.

Car models are other people's work and Rockstar's data is in every patched archive: share the
tools, not the archives. See the licence note in [docs/importing-cars.md](docs/importing-cars.md).

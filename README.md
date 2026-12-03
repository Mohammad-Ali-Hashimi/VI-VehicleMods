# VI-VehicleMods

Goal: custom vehicle mods for GTA VI on a jailbroken PS5.

- Game: `PPSA38500`, version `01.002.001`, installed as an fpkg.
- Console: `192.168.0.12`. FTP on port `2121`, ELF loader on port `9021`, klog on port `3232`.
- Game files on the console: `/mnt/sandbox/PPSA38500_000/app0/`, only while the game is running.

## Where things stand (2026-12-03)

| What | Status |
|---|---|
| Read the archives (keys, listings, names) | Works |
| Find vehicle data and models | Done: handling in `data.rpf`, car models in `levels_concat.rpf` |
| **Handling edits in the running game** | **Works in game** (payload `payload/carmass`, Ganado steering and brakes) |
| Export a car model to glTF | Works (patched openrage) |
| Put an edited car model back into an archive | Works offline: vertices can move, triangles stay |
| Game loads a changed archive | **Blocked**: the game reads archives through kernel APR, which only takes files from its own pkg |
| Brand-new cars | Not possible yet: needs the archive loading above, plus the meshlet triangle format |

## Layout

```
payload/carmass/           handling memory edit (Ganado), payload source
payload/probe/             read-only probe of filesystems and mounts
payload/build.sh           build a payload with ps5-payload-sdk in Docker
tools/ps5.py               send a payload, read klog, fetch a file (standard-library Python)
tools/gta6hash.py          GTA VI 64-bit entry-name hash
tools/render_model.py      headless Blender render of a glTF model
tools/build-openrage.sh    build openrage-cli in Docker -> bin/, applying tools/openrage-patches/
tools/openrage-patches/    our openrage fixes for car models
tools/pull-game-files.sh   copy the executable and archives from the PS5 into game/
game/                      game files, extracts and downloads (git-ignored, never commit)
third_party/               openrage, ps5-payload-sdk, ShadowMount+ sources (git-ignored)
docs/findings.md           everything found so far, with the details
docs/workflow.md           step-by-step commands for the things that work
```

## Next steps

1. Get the game to load a changed archive (a payload that hooks the game's file reads). Nothing
   from a model edit reaches the screen without it.
2. A Blender add-on that keeps the exported vertex order, so model edits can be made in Blender.
3. The meshlet triangle format, needed for models with a new shape.
4. Handling: a tuner for any car (find the fields for top speed, acceleration and grip).

See [docs/findings.md](docs/findings.md) and [docs/workflow.md](docs/workflow.md).

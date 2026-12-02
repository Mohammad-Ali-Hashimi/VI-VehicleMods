# VI-VehicleMods

Goal: custom vehicle mods for GTA VI on a jailbroken PS5.

- Game: `PPSA38500`, version `01.002.001`, installed as an fpkg.
- Console: `192.168.0.12`, FTP on port `2121`.
- Game files on the console: `/mnt/sandbox/PPSA38500_000/app0/` (while mounted).

## Layout

```
tools/pull-game-files.sh   copy the executable + archives from the PS5 into game/
tools/build-openrage.sh    build openrage-cli in a rust container -> bin/
game/                      game files (git-ignored, never commit)
third_party/openrage/      archive tool source (git-ignored, cloned by the build script)
docs/findings.md           what we know so far
```

## Plan

1. Build `openrage-cli`, read the keys from `game/eboot.bin`, list the vehicle files.
2. Extract the handling and vehicle data.
3. Try a same-size handling edit on one car (keeps the signed table) and test it in the game.
4. If that loads: handling and texture tweaks for existing cars work.
5. New cars need a payload that turns off the archive signature check and loads
   a changed archive from outside the pkg. Not started.

See [docs/findings.md](docs/findings.md).

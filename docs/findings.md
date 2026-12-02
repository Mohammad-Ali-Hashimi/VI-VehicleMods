# Findings (2026-12-02)

## The game on the console

- Installed pkg: `/user/app/PPSA38500/app.pkg` (220 GB, `"fake": true`).
- Mounted files: `/mnt/sandbox/PPSA38500_000/app0/`:
  `eboot.bin`, `anim(_concat).rpf`, `audio_concat.rpf`, `common.rpf`, `data(_concat).rpf`,
  `levels(_concat).rpf` (202 GB), `movies.rpf`, `navmeshes(_concat).rpf`,
  `packs(_concat).rpf`, `script_concat.rpf`, `shaders.rpf`, `textures(_concat).rpf`,
  and folders `pack/` (core_*, story000*, shared_minigame000*), `data/ttdb`, `sce_module`, `sce_sys`.
- `eboot.bin` is already a plain ELF (decrypted). sha256
  `02f33b9f5c72b8e2e43ee32e5d44c358b5b3dda278563e11cf135da44c978f6a`.
- Archives are RPF9: magic `9FPR` at 0. Bytes from `0x40` on are the enciphered table of contents.

## Tools

- VI-Patch (ZiZc3/VI-Patch): runtime memory patches only (FOV, gyro, radio, Lucia model swap).
  No mod loader, no vehicle support. Proof that a payload can patch the running game.
- openrage (ragetools/openrage, MIT): supports the PS5 build. Reads keys from `eboot.bin`.
  - `openrage-cli keys gta6 --exe game/eboot.bin`
  - `openrage-cli rpf9 list <archive> [--nested] [--json]`
  - `openrage-cli rpf9 extract <archive> <folder> --entry <path> --decrypt`
  - `openrage-cli rpf9 patch <archive> --entry <path> --with <file> --out <new.rpf>` (same-size, keeps signed table)
  - `openrage-cli rpf9 verify-patch <archive> <copy>`
  - PS5 limit: only 2D textures replace in place so far.
- ViceViewerVI: Windows viewer for PS5 RPF9, read-only.
- vicerpf, forge9, OpenSix: Xbox-focused; vicerpf says PS5 is not supported.

## The blocker

The game checks a signature over each archive's table of contents when it mounts it.
Rebuilt archives (new or bigger files) are refused. Same-size patched copies keep the
signed table and may load; nobody has tested one in the game yet.

New cars therefore need:
1. a payload that skips the signature check (like VI-Patch's runtime patches), and
2. a way for the game to read a changed archive from outside the 220 GB pkg
   (path redirect, or repack the fpkg).

## Status

- Game files pulled into `game/`.
- openrage build in Docker was blocked by a permission check; needs the owner's OK to run.

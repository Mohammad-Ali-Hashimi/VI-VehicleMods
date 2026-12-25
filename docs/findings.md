# Findings (2026-12-02, updated 2026-12-09)

## Summary

- **Works in game (2026-12-08):** a GTA V add-on car (a BMW i8) in place of the '72 Tulip's body.
  The game loads a changed archive through the AMPR emulator (ampr_emu, our build) and a
  ShadowMount+ backport. See "AMPR emulator with an index" and "BMW i8 on the Tulip".
- **One command for it (2026-12-09):** `tools/import/import_car.py` runs the whole chain; it
  rebuilt the i8 archive byte for byte. Guide: [importing-cars.md](importing-cars.md).
- **Works in game:** handling edits in the running game's memory (`payload/carmass`).
- **Not yet:** the car's own textures and collision, spawning a car on demand, a new car next to
  the stock ones.
- The sections below are in the order things were found. Early ones describe blockers that later
  sections got past ("The blockers", "Why the redirect crashes").
- Lower-level commands: [workflow.md](workflow.md).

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

## The blockers

1. **Signed tables.** The game checks a signature over each archive's table of contents. Rebuilt
   archives (new or bigger files) are refused. Same-size patched copies keep the signed table;
   none has been tested in game yet.
2. **Loading from outside the pkg (APR).** The game resolves and reads archives through kernel
   APR, which needs the file on the app's own PFS. A redirect from `/data` crashes at startup
   (2026-12-02). Remaining routes: a full repack of the 220 GB fpkg with the patched archive, or
   a payload that hooks the game's file reads.

## Local files

- Game files pulled into `game/`: `eboot.bin`, `common.rpf`, `data.rpf`, `packs.rpf`,
  `script_concat.rpf`, `textures.rpf`, `appdata0.rpf`. The big archives are not pulled whole:
  only their heads (`game/heads/`) and the entries needed (see "Car models").
- openrage-cli builds in Docker (`bin/openrage-cli`, Linux binary; run it in the same
  `rust:1-bookworm` image). The build script needed `libasound2-dev libudev-dev` (for `alsa-sys`).

## Keys (2026-12-02)

- openrage reads keys only from the **SELF** eboot (sha256 `f32c890c…c078772`, PS5 1.0.2.1),
  not the decrypted ELF. ftpsrv decrypts SELFs on download by default; send `SITE SELF` in the
  same session to turn that off:
  `curl -Q "SITE SELF" -o game/eboot.self.bin ftp://192.168.0.12:2121/mnt/sandbox/PPSA38500_000/app0/eboot.bin`
- Run in Docker with `--exe game/eboot.self.bin` (the snapshot from `keys gta6` is masked and
  needs the exe anyway).
- Entry names are 64-bit hashes. `hashes mine game --out game/names/mined.txt` recovers ~1,100;
  copy it to `game/names/resolved-names.tsv` and pass `--names game/names`.

## Vehicle files

| File | Archive | Notes |
|---|---|---|
| `data/vehiclehandling` | data.rpf | PSO, 3,811,200 bytes, 1,096 `HandlingEntries`. **The handling.** |
| `data/vehicles/handling/tyredata.meta` | common.rpf | tyres |
| `data/vehicles/performance/vehicleperformancedata_{nonwater,water}.meta` | common.rpf | |
| `data/vehicles/performance/vehicleratingsandestimatesbase.meta` | common.rpf | ratings |
| `data/vehicles/controls/vehicle_abilities.meta`, `vehicle_input_mappings.meta` | common.rpf | |
| `data/vehiclecomponentsets.meta`, `data/ai/vehiclelayoutsets` | common / data | |
| `data/levels/americas/ai/vehiclepoints/<car>.meta` | common.rpf | one per car, gives car names |

- Models (`.yft`/`.ytd`): in `levels_concat.rpf` (see "Car models" below).
- Handling entry fields are hashed. Known: handling name `hash_93DB5464`, `fMass` `hash_23762435`,
  `fBrakeForce` `hash_E490391B`, `fSteeringLock` `hash_D9CD734B`, `fInitialDragCoeff`
  `hash_864AAADD`. Car names are joaat (`openrage-cli hash`); 57 of 1,096 named so far.
- Every entry has a `ParentName` but still carries its own values.
- `meta to-xml` needs `--anyway` (entry 282 has an unknown member); use XML for reading only.

## Same-size handling test: sultan

- `sultan` (`hash_39DA2754`): fMass 1360.0, the only `1360.0` float in the file, at body offset
  `0x2A4568`. A copy with 5000.0 is in `game/mod/data/vehiclehandling`.
- `rpf9 fits` says it fits in place (stored uncompressed, 0 bytes to spare), so the table
  signature stays valid.
- Risk: the PSO has a `CHKS` section that openrage does not recompute; the game may reject the
  body. Not tested in game.
- Built: `game/mod/data.rpf` (same size; `rpf9 verify-patch` passes: 3 bytes differ, every
  header, table and names span identical). The original `game/data.rpf` is unchanged.
- Never tested in game: the archive route is blocked (APR). The memory edit below does the same
  change without touching files.

## Loading a changed archive: ShadowMount+ backport (2026-12-02)

- The game's `app0` is an `nsfs` mount (Sony's layering fs): `src0` = `/mnt/sandbox/pfsmnt/PPSA38500-app0`.
  Found with `payload/probe` (read-only, sent to the ELF loader on port 9021).
- ShadowMount+ 1.7beta12 (installed copy was 1.7beta4 and not running) redirects files from
  `/data/homebrew/backports/<TITLE_ID>/` into an installed pkg's `app0` via NSFS. Log line:
  `[BKP][NSFS] package file fallback active: title=PPSA38500 ... redirects=1`.
- Result: the game crashes ~1 s after start (SIGBUS, general protection fault), **also with the
  unmodified `data.rpf`**, so the redirect itself breaks it, not the Sultan edit.
- The crash RIP (`0x7358195`) is not an instruction boundary in `eboot.bin` at base 0; the load
  base is unknown, so the crash site is not identified.
- Backport removed afterwards; the game starts normally again.
- Untested idea: the game may read archives through AMPR (PFS-only I/O). ShadowMount+ can install
  an AMPR emulator (`auto_update_ampr`, `libSceAmpr.sprx` from drakmor/ampr_emu).
- AMPR emulator test: `libSceAmpr.sprx` (ampr_emu 0.4.2.1) in `/data/shadowmount/fakelib/`
  (log: `[FAKELIB] global mounted for PPSA38500`) plus the unmodified `data.rpf` backport:
  still SIGBUS ~1 s after start (RIP `0x7357a8f`, same caller `0x45eba9a`). AMPR is not the fix.
  Both files removed afterwards. Saves backed up first to `game/save-backup-20261202-2028/`.
- Guess (untested): the game needs `data.rpf` to sit on a PFS mount (e.g. it maps archive files
  in a way only PFS supports). A redirect from a PFS image instead of `/data` would test that.

## AMPR emulator with an index: the game boots (2026-12-07)

- Setup: our ampr_emu 0.4.2.1 build in `/data/shadowmount/fakelib/libSceAmpr.sprx`, plus `ampr_emu.index` (AMPRIDX3 format, 182 files, built over FTP by `tools/console/build_ampr_index_ftp.py`) as a ShadowMount+ backport in `/data/homebrew/backports/PPSA38500/`. ShadowMount+ 1.7beta12 is running, with no frame gen. VI-Patch was running.
- Result: GTA VI gets past the old startup assert and reaches the game. This is the first time the game has started with the emulator in place.
- Run 1 sat on a black screen, at about 1 lookup per second. Cause: debug-log critical lines wait up to 500 ms (`AMPR_EMU_DEBUG_LOG_CRITICAL_SYNC_WAIT_US`) for a flush to `/app0/ampr_emu.log`, which is read-only. Our earlier path change in `ampr_debug_log.cpp` had no effect, because `ampr_emu_config.h` defines the path first.
- Fix (run 2): build in `evo-player/ps5-dev:llvm18-sdk-v0.42-radv` with `make -B AMPR_DEBUG_LOG=1 'LOG_DEFINES=-DAMPR_EMU_DEBUG_LOG=1 -DAMPR_EMU_COMMAND_LOG=0 -DAMPR_EMU_DEBUG_LOG_CRITICAL_SYNC_FSYNC=0'`. The `ps5-payload-sdk-pldmgr` image has no C++ headers. With this build, startup took about 70 s while klog printed every miss. The old build is kept as `game/ampr/libSceAmpr.debugwait.sprx`.
- **Key observation:** before using each archive, the game asks APR (`sceKernelAprResolveFilepathsWithPrefixToIdsAndFileSizes`) for a *loose* copy at `/app0/./<path>`: 2,493 probes by the time the save loads. Examples are `data/models/models.rpf`, `data/levels/americas/map/...`, `pack/story000/data/...`, and `pack/core_restofworld/data/content.xml.meta`. All of them return ENOENT, and the game falls back to its packed data. If the emulator answers one of these with our file, that is a file override without rebuilding any archive.
- Logs: `game/ampr/klog_20261207_run1.txt` (slow build), `game/ampr/klog_20261207_run2.txt` (boots).
- Next: serve one loose file through the emulator's pack/loose support (`ampr_emu_pack`, `apr.pack.index`) and see whether the game takes it.

### Serving a changed car archive (2026-12-07)

- The loose probes are the nested archives of `levels_concat.rpf`. A nested entry's hash is `hash64(path without "data/" and without ".rpf")`, and 2,045 of its 2,049 entries match a probed path. The Ganado's archive (nested `0x0e0300ff2423460c`) is `data/levels/americas/vehicles/vehicles_cars_pickup.rpf`. The others: `_muscle` = `0x02cfaa745d57428e`, `_sedan` = `0x53d561442fb2f882`, `_suv` = `0x2b265ea9ca3170d7`, `vehicles_vans` = `0x1e29914d5535f94c`.
- Downloaded it (1,475,341,072 bytes) from `levels_concat.rpf` at offset 193,735,701,456, with the game at the menu and the emulator off, in 32 MB FTP pieces. One long `RETR` while the emulator was running stalled at 443 MB. It hung ftpsrv and then the whole console (a power-button restart was needed).
- Patched with `rpf9 import <orig> --from game/ampr/serve/from --out game/ampr/patched --exe game/eboot.self.bin`. `--out` must be outside the archive's folder, and the key snapshot needs `eboot.self.bin`. One chunk changed (7,731,888 bytes).
- Served it as a ShadowMount+ backport at `/data/homebrew/backports/PPSA38500/data/levels/americas/vehicles/vehicles_cars_pickup.rpf`, with `ampr_emu.index` extended by `tools/console/add_ampr_index_entry.py` (183 entries).
- Result: in that launch the emulator logged 2,492 misses instead of 2,493. The pickup archive was resolved, and the game ran without a crash. Whether the changed model shows is not confirmed yet: the screenshot showed a muscle car, not a Ganado.
- Model variants (`game/ampr/serve/from/...`): roof +0.25 m, +1.5 m, and now flattened (z > 0.70 m scaled to 10%, roof top 0.971 -> 0.727 m), all on the same 6,045 vertices.

### First changed car model seen in game on PS5 (2026-12-07 23:08)

- **It works.** A Declasse Tulip with a chopped roof showed in game, on a retail-firmware-13.60 jailbroken PS5 running GTA VI 01.002.001.
- Before: [img/tulip_stock.png](img/tulip_stock.png). After: [img/tulip_flat_roof_ingame.png](img/tulip_flat_roof_ingame.png).
- Archive: `data/levels/americas/vehicles/vehicles_cars_muscle.rpf` (nested `0x02cfaa745d57428e` in `levels_concat.rpf` at offset 192,625,288,592, 825,162,848 bytes). The Tulip's models are `tulip` (low LOD) and `tulip_hi` = `hash_c414b4a1b312090f`.
- Edit: every vertex above z 0.68 m scaled toward 0.68 m to 10% (`tulip_hi` 8,599 vertices, `tulip` 298), roof top 0.989 -> 0.711 m. `rpf9 import` fit both rows in place (one chunk of 8,021,536 bytes for `_hi`).
- Chain: ampr_emu 0.4.2.1 (our build, critical log flush off) as the ShadowMount+ global fakelib; `ampr_emu.index` extended with the archive's `/app0` path and size; the patched archive as a ShadowMount+ backport under `/data/homebrew/backports/PPSA38500/data/levels/americas/vehicles/`. The game's loose-file probe finds it, and the game reads it in place of the nested copy.
- Not changed: collision, which still has the stock roof, so the player can't sit lower. Textures and UVs are kept as they are, so the stretched textures squash.
- Local files: `game/ampr/muscle/` (original), `game/ampr/muscle_from/` (edited glTF), `game/ampr/muscle_patched/` (served copy). All are git-ignored.
- Next: the Suzuki. The open limits from openrage still apply: vertex moves only, with the same vertex and triangle counts (see "Edited car model goes back into the archive"), unless the new-triangle writer from commit 0a1efe6 covers the body.

## Why the redirect crashes (reverse engineering, 2026-12-02)

- eboot load base is `0x400000` (crash addresses only fit at that base: the caller `0x45eba9a`
  is right after `call 0x6f56e80` in file VA terms `0x41eba95`).
- Both crashes are deliberate traps (`int 0x41`, RAGE's fatal assert) in the startup function at
  file VA `0x6f56e80`, which sets up the `/app0/` device:
  - plain redirect: `call 0x618bfc0` returns false; it walks a list of name hashes and looks each
    up (likely "every expected archive is mounted");
  - with the AMPR emulator: a status check after `call 0x847b890` fails instead.
- The eboot imports the kernel APR file API directly (NIDs found in the import strings):
  `sceKernelAprResolveFilepathsWithPrefixToIdsAndFileSizes`, `sceKernelAprSubmitCommandBuffer`,
  `sceKernelAprSubmitCommandBufferAndGetResult`, `sceKernelAprWaitCommandBuffer`,
  `sceKernelAprGetFileStat`, plus AMPR (`sceAmprAprCommandBufferReadFile`, ...).
- APR resolves paths to file IDs on the app's PFS. A file redirected from `/data` (UFS) most
  likely gets no ID, so the archive is not mounted and the startup check traps. The AMPR
  emulator replaces libSceAmpr only, not the kernel APR calls, which fits it not helping.
- NID = base64(bswap64(sha1(name + salt)[:8])), charset `+-` (see `third_party/ps5-payload-sdk/crt/nid.c`).
- PFS-sourced backport via ShadowMount+ is not possible as is (source read 1.7beta12):
  images mount only when their own game launches (`persistent_images` keeps discovered games
  mounted), and backport files must be regular files (`lstat` + `S_ISREG`), so symlinks to a
  PFS copy are skipped. Redirects use `/dev/nsfsctl` ioctl `0xC0406E00` with a 0x40-byte
  descriptor (`src/sm_pkg_backport.c`); an own payload could call it, but must run between
  sandbox ready and process spawn.

## Memory edit in the running game: works (2026-12-03)

- Changing handling in the running game's memory avoids the archive and APR problem entirely:
  the game starts from its own untouched files, then a payload edits the loaded values.
- `payload/carmass` (send with `python tools/console/ps5.py send payload/carmass/ganado.elf`; build
  with `OUT=ganado sh payload/build.sh carmass`, `-DRESTORE` for the undo build):
  - finds the game process (`eboot.bin`; the console's `kinfo_proc` is larger than the SDK's,
    so step by `ki_structsize`), walks its vm map (entries: next +0x08, left +0x10, start +0x20,
    end +0x28, prot +0x64), scans CPU read/write regions (~6.7 GB, ~370 regions);
  - matches byte patterns copied from `data/vehiclehandling`: the game keeps handling in memory
    in the PSO layout, so offsets inside a block are the same as in the file;
  - checks every value before writing; reads go through `mdbg_copyout`, writes need
    `kernel_proc_copyin` (`mdbg_copyin` was refused).
- Car: Vapid Ganado (Jason's pickup), handling name `ganado` (`hash_CB84DF29`).
  - Block `hash_B4E0F8B0`: fMass 1490 (unique), followed by drag 0.00061, 0, 1, 1, 0.2.
    1 copy in memory.
  - Block `hash_EDF48412`: fSteeringLock 0.7925 at +0, fSteeringLockInv at +4 (0 in the file,
    1/lock in memory), fBrakeForce 0.425 at +0xAC. 2 copies in memory; both edited.
- Result: fMass 5000 was not noticeable to the player; fSteeringLock 0.12 plus fBrakeForce 0.02
  was clearly visible in game ("steering barely turns"). The change applies to a Ganado entered
  after the edit; restarting the game undoes it.
- `tools/console/ps5.py`: send / klog / get / ports, standard-library Python (Git Bash has no `nc`),
  adapted from the EVO Player tools.

## Car models (2026-12-03)

- The game's files are reachable over FTP only while the game runs (`/mnt/sandbox/PPSA38500_000/`).
- Big archives can be listed from their first 32 MB (`curl -r`), and nested archives from their
  first 512 KB (16 MB for 55 with large tables). Offsets come from `rpf9 list --json`
  (`start`, `stored`). Heads are kept in `game/heads/` (git-ignored).
- Entry names are a 64-bit hash: the low half of MurmurHash3 x64-128, seed 0, lower-cased
  (`tools/gta6hash.py`, from openrage `or-io/src/gta6/hash.rs`). Car models are named by the
  model name (`sultan`) and `<name>_hi`.
- `packs_concat.rpf`: peds (clothing, ped models), no cars.
- `levels_concat.rpf` holds the car fragments. Main vehicle archive: nested `0x0e0300ff2423460c`
  (1.48 GB, 7,413 fragments), which holds `ganado` and `ganado_hi` (`hash_2dddc8f3a6c671ec`).
  Others: `0x53d561442fb2f882` (sultan, stanier, buffalo), `0x02cfaa745d57428e` (dominator,
  vamos, tulip, chino, phoenix, ruiner, stallion), `0x1e29914d5535f94c` (speedo, minivan,
  burrito, boxville), `0x2b265ea9ca3170d7` (granger, baller2).
- `pack/story000/story000_concat.rpf` (437 nested archives) has no car models.
- Sultan extracted to `game/extract/models/` (`sultan` 1.2 MB, `sultan_hi` 10 MB) via a sparse
  copy of the nested archive (head + the entry's bytes at their offsets) and `rpf9 extract`.
- (Superseded by the next section: our openrage patch converts them.) Before the patch, openrage
  could not convert car models: `rpf9 export --as open` writes fragments as stored
  (only plain drawables become glTF); `rpf scan-export` and `model replace` (which do take GTA VI
  fragments) need a loose resource, and refuse the extracted body ("nothing a scan without the
  table recognises starts at 0x0"). Wrapping a table row's body as a loose resource
  (`write_rpf9_resource`) would need code in openrage.
- Custom cars still need a way to load the changed archive (the APR blocker above).

## Car models convert to glTF (2026-12-03)

- Patch `tools/patches/openrage/0001-export-stored-fragments.patch` (applied by
  `tools/build-openrage.sh`): `rpf9 export --as open` now converts resources an archive stores as
  they are (car fragments). Their bytes state no end, so the scan refused them; the nested row
  states both sections (`virtual_size & ~0xF`, `flags & ~0xF`, checked against `stored_pages`),
  and the export builds the resource description from those.
- Ganado exported (sparse copy of nested `0x0e0300ff2423460c`: head + the two entries):
  `rpf9 export game/heads/veh_main.sparse.rpf --out <dir> --kind fragment --under
  veh_main.sparse.rpf/ganado` (and `.../hash_2dddc8f3a6c671ec.fragment` for `ganado_hi`).
  - `ganado`: 1 mesh, 4 primitives, 3,283 vertices.
  - `ganado_hi`: 3 meshes, 33 primitives, 118,807 vertices, 1.98 x 5.27 x 1.26 m, 319 nodes
    (chassis, bodyshell, bonnet, boot, doors, lights, wheels, mod attach points).
  - Files: `game/extract/models/ganado/` (git-ignored).
- Next: the way back (`rpf9 import`, glTF through the geometry replace) for an edited mesh.

## Edited car model goes back into the archive (2026-12-03)

- Round trip proven offline: Ganado `_hi` exported, edited (every vertex above z 0.7 m raised
  0.25 m: 6,045 vertices), imported with `rpf9 import --from <dir> --out <dir2>`, exported again
  from the patched copy: same 118,807 vertices, roof top 0.971 -> 1.221 m. Patched copy keeps
  every table byte-identical (same size, 1 chunk of 7,731,888 bytes changed).
- openrage changes (all in `tools/patches/openrage/0001-export-stored-fragments.patch`):
  - export and import read raw-stored fragments through their nested row's section sizes;
  - import writes a raw-stored row back raw (virtual then physical section, padded to the row's
    sizes) instead of as zlib blocks;
  - patch planner treats a raw-stored 20-byte row as one raw chunk (patched byte for byte);
  - glTF reader takes glTF's default metallic/roughness factors (Blender leaves them out);
  - per-geometry texture-density word: where it is no power of 4 of the UV/area ratio, it is
    scaled by the ratio's change instead of refused (texture streaming hint only).
- Limits:
  - Only vertex moves: the triangles are kept, because the meshlet index data holds words whose
    meaning is unknown. A new shape needs the same vertex count and triangles.
  - Blender's glTF export splits vertices at seams (22 of 33 primitives grew), so a Blender edit
    does not import as is; edits must keep the exported vertex order (e.g. a script that writes
    positions back into the exported `.bin`, or a Blender add-on that does).
  - Not tested in game: loading the changed archive is still blocked (APR).

## Model swap in memory: models are not visible (2026-12-03)

- Idea: like the handling edit, write the edited Ganado model over the loaded one in memory.
  `payload/modelswap` (with `tools/research/make_model_patch.py`: 17,607 changed 64-byte windows of the
  `ganado_hi` body, old and new bytes) scans the game's memory for each window's old bytes.
- Result: no window found. Diagnostics (`-DPROBE`, unchanged samples of `ganado` and `ganado_hi`;
  `-DFINDTEXT`, text search), with the player sitting in Jason's Ganado:
  - The game's map: 10.5 GB in ~900 regions (prot 0xF3 6.4 GB, 0x30 GPU-only 3.7 GB, rest small).
    All of it read without refusal, through the debugger (`mdbg_copyout`) and through the page
    tables (`kernel_proc_copyout`, `-DPAGETABLE`).
  - Model samples: only 130 of 3,027 found, scattered at unrelated addresses (common patterns).
  - Text: `ganado_hi` 0 times; `bonnet_catch_l_pos1_attach` 0; `chassis_dummy` (a bone name in
    every car model) 0, with cars around. `ganado` 165 times, but only in text tables, speech
    labels and the mod-part catalogue (`VEHICLEMOD_GANADO_*`, "JASON'S '70 GANADO").
- So the loaded car models are not in any memory this process maps in a readable form: they may
  live in memory only the GPU maps, or be converted on load. Swapping a model in memory does not
  work as is.
- Jason's Ganado is assembled from mod parts: the vehicle archive has `ganado_bonnet_01`,
  `ganado_bumf_*`, `ganado_spoiler_mu_*`, `ganado_exhaust_mu_*`, `ganado_roof_att_*` ...,
  each with `_hi` (all in nested `0x0e0300ff2423460c`).

## Patching the installed package in place: encrypted (2026-12-03)

- `/user/app/PPSA38500/`: `app.pkg` (220,640,968,704 bytes), `app.pbm` + `app.pbm.backup`
  (421,128 bytes), `app.crc` (13,466,856 bytes: 4 bytes per 64 KB block of the package, i.e. a
  checksum per block), `app.json`, `app.xml`.
- `app.pkg` starts with `\x7fFIH` (PS5 package): 64 KB blocks; `0x3355DF0000` and `0x334E9F0000`
  near the start (body sizes). A `keystone` block at 0x10000; from 0x20000 the data has an
  entropy of 7.96 bits/byte, and no PFS magic, `9FPR` or file names appear in the first MB.
- So the file system inside is encrypted. Writing a changed model into the package needs the
  PFS keys (from the keystone; fake packages use known keys, the PS5 derivation is not worked
  out here), re-encrypting the blocks, new `app.crc` entries, and no signature checks on top.
  Not attempted.

## A downloaded car made game-ready in Blender (2026-12-03)

- `tools/blender/make_game_ready.py` (headless Blender, `--disable-autoexec`, so a file's embedded
  scripts never run; it also drops them from the output) turns a car `.blend` into GTA's layout:
  subdivision removed, transforms applied, facing +Y with Z up, origin between the axles at axle
  height, wheels split into `wheel_lf/rf/lr/rr` (left = -X) with their origin at the hub, the rest
  merged by material into `bodyshell`, `glass`, `headlight_l/r`, `taillight_l/r`, `plate_f/r`,
  parented to `<name> > chassis`, triangulated, thinned to a budget (8k triangles per wheel, the
  rest to the body), exported as `.blend` and `.glb`.
- Suzuki e Vitara 2025 (`C:\Users\sains\Downloads\Suzuki_e_Vitara_2025_*.blend`, 1.43M triangles
  with subdivision, 108 parts, front at -Y, embedded script `Badge_Lumen_F8.py` not run):
  `game/custom/suzuki/evitara.{blend,glb}` (git-ignored: a third-party asset): 150k triangles,
  86k vertices (Ganado `_hi`: 119k), 4.31 x 2.02 x 1.63 m, wheelbase 2.69 m, wheel radius 0.364 m.
- Not in the game: GTA VI cars also need collision, a skeleton with door/bonnet/boot bones, LODs,
  GTA's shaders and textures, and vehicle metadata; and the archive loading and meshlet blockers
  above still apply.
- `tools/blender/add_vehicle_rig.py` (template: the Ganado `_hi` glTF) then gave the Suzuki:
  - the Ganado's full skeleton, 314 bones with the same names and parents (chassis, bodyshell,
    door_dside_f/door_pside_f and their droop bones, bonnet, boot, wheel_* with their _drive and
    suspension bones, seats, steering wheel, lights, plates, windows, mod attach points ...),
    each placed by section (between the axles by wheelbase, overhangs by their own lengths, width
    and height by the body), the wheel bones exactly on the hubs. Checked visually
    (`tools/blender/render_rig.py`): doors hinge at the front door edge, steering wheel on the driver's
    side (-X), lights and plates at the ends;
  - rigid skinning of each part to its bone;
  - LODs of 40,000 / 10,000 / 2,500 triangles (`evitara_lod1..3`);
  - a collision hull of 300 triangles (`col_evitara`).
  Files: `game/custom/suzuki/evitara_rigged.{blend,glb}`.
- Still missing for a real GTA VI car: the doors, bonnet and boot are not cut out of the body
  (the source model has them merged), so they cannot open; GTA's shaders and texture packs; the
  vehicle metadata (handling, vehicles meta, carcols); and the two blockers (writing new
  triangles, loading a changed archive).
- Collision check (`tools/blender/check_collision.py`): body vertices outside the hull 5.8%, by at most
  9 mm; hull surface to body median 4 mm, 90% within 7.6 cm, 8% of the surface more than 10 cm
  off the body (wheel arches, which the hull spans over the wheels, and the panoramic roof glass,
  which is in `glass`, not `bodyshell`). The dark patches in the render are the hull lying on the
  paint, not clipping. A real GTA collision is a composite (separate pieces per detachable part,
  materials per piece); this is one convex piece.

## GPU memory read, models still not there (2026-12-03)

- GPU-only memory (prot 0x30, 3.7 GB) is not in the CPU page tables (`kernel_proc_getpaddr`
  fails), and the debugger route returns blank pages for it. It is direct memory: the map entry's
  object is the direct-memory object, the entry's offset is at +0x58, and physical = 0x1_0000_0000
  + offset (measured on CPU-readable regions of the same object, start and middle). Read through
  the kernel's direct map (`KERNEL_ADDRESS_DMAP_BASE + physical`): 80% of its 4 KB pages hold data
  (it looks like block-compressed textures). `payload/vmprobe` dumps the entries.
- With all 10.5 GB read (CPU through the debugger, GPU through physical addresses) and the player
  in Jason's Ganado: `chassis_dummy` 0 times, `ganado_hi` 0, and the vertex-data samples of
  `ganado`/`ganado_hi` still only the same ~130 common patterns at unrelated addresses.
- So the game does not keep a loaded model in the form the archive stores it: names are dropped
  and the geometry is converted on load. Writing an edited model into memory cannot work this way.

## Writing new triangles: the last unknowns decoded (2026-12-03)

- Per-meshlet words (index data bit 30, one u16 per meshlet after the vertex list, two a word,
  0 in the last high half, zeros to 4 words): **the bone the meshlet is wholly bound to**, or
  0xFFFF where its vertices name more than one. Measured on `ganado_hi` (9 index buffers, 696
  meshlets): 558 of 567 one-bone meshlets state exactly their bone; 108 of 129 0xFFFF meshlets are
  mixed. The meshlet record's +0x0C keeps bit 31 = "words follow" (the writer used to clear it).
  For a vehicle the blend indices are bones of its own skeleton (own palette).
- openrage now writes them (`meshlet_bones`, `single_bone` in `write_geometry.rs`), so a geometry
  can take new triangles and a new vertex count.
- Channel 33 (vehicle damage lattice: lane 0 a cell, lanes 1-3 trilinear parameters; or bit 15
  with a reference position): a new vertex with no kept neighbour takes the cell form; outside
  every cell it is clamped onto the nearest cell; where no rule derives it at all it copies the
  nearest kept vertex's lanes (`nearest_rows`, 5 cm grid).
- 0x8C blend indices (only Ganado geometry 10, 234 vertices): bits 12-31 of a new vertex copy the
  nearest kept vertex's; the index comes from the edit.
- glTF reader takes three colour sets (`COLOR_0..2`, channels 24-26).
- Test (`tools/research/plus_one_vertex.py`: one extra vertex in every geometry): all 33 geometries of
  `ganado_hi` encode. The result does not fit in place (physical 7.36 MB -> 15.4 MB) because a
  buffer that grows is appended at the end; one that fits is written in its old slot. So a new car
  must keep each geometry's buffers within the old ones (the Suzuki: 86k vertices vs 119k).

## Public state of GTA VI vehicle modding (checked 2026-12-04)

Nobody has published a way to put a custom (or edited) vehicle model into GTA VI, on PS5 or anywhere else.

- **PS5 mod menus** (Americas menu v0.1.272, Leonida menu) spawn and tune the game's own vehicles and swap character models. None replaces a vehicle model with a new one.
- **VI-Patch** "Mandy/Vicky replaces Lucia" is a model swap between two models already in the game (code patch), not new assets.
- **forge9** ([nineforge0/forge9](https://github.com/nineforge0/forge9)) repacks RPF9 archives with a re-encrypted TOC, but fragment resources (vehicles) are on its to-do list, and its own mod repo says "nobody has shown yet that the game loads a repacked archive". Its static read of the Xbox executable found no RPF9 signature check on the load path (not a live test).
- The reverse-engineering list [awesome-gta6-reverse-engineering](https://github.com/Ahmet-Dedeler/awesome-gta6-reverse-engineering) has many exporters (SixNG, OpenVI, vice-lens, rpf9-explorer, ttpf-studio, 6to5m GTA VI to FiveM) and texture replacement (ttpf-studio), but no model importer and no console loading route.
- So our two pieces are ahead of what is public: writing a changed fragment back (openrage patch) and the Suzuki made game-ready. The open problem is the same for everyone: getting the PS5 build to read a changed file (APR reads only the game's own PFS files, see "The blockers").

Update later on 2026-12-04:

- **vicerpf** ([0x000NULL/vicerpf](https://github.com/0x000NULL/vicerpf)) is the first tool that claims the game loads a rebuilt RPF9 archive. This is on Xbox 1.0.2.1 under the VIctory mod loader, which turns the signature check off. Its README logs, dated 2026-12-01/02: a rebuilt common.rpf changed the build string in memory, and a rebuilt pause-menu texture dictionary showed new icons (the map icons did not change). This is self-reported, with no video. Models are export only, vehicle metadata does not convert yet, and the README says the PS5 build is not supported. For us this means a signature check exists on Xbox (forge9's static read missed it), so expect one on PS5 too.
- **OpenSix** ([cyberpulse2077/OpenSix](https://github.com/cyberpulse2077/OpenSix)) can write unsigned RPF9 archives, but does not show the game loading them. It covers Xbox only and has no model import.
- Also in the news: the ps5-mvfg frame gen and 60 fps patches, an "unofficial PC port" with its first mods, and DLSS via PS5 Remote Play on a PC. The videocardz articles on the last two could not be read (403).

Check on 2026-12-05: still nothing public for vehicle or model import. Releases since yesterday:

- VI-Patch v1.9.3 (custom radio folders) and v1.9.4 (gore and dismemberment). The console has 1.9.2.
- ViceTuner v2.0.0 (was ps5-fpsunlocker-gta6): web UI on port 6160, ReShade, camera/FOV, and its own frame gen. Do not run it alongside ps5-mvfg.
- ps5-mvfg v0.9 final: one ELF for PS5 and Pro. Test builds since then add VI-Patch's weather fix.
- vicerpf now links gta6mods.sh, a list of the Xbox mods that use it.
- forge9 has had no change since 2026-11-28.

Check on 2026-12-07: still no tool that imports a vehicle model, on any platform. New since the last check:

- **scripthook-vi** ([modpapi/scripthook-vi](https://github.com/modpapi/scripthook-vi)) is a ScriptHookV-style SDK with a working PS5 runtime for 01.002.001, our version. `shvi_run.elf` starts it in the game, and mods are built with ps5-payload-sdk as `<mod>.elf` plus `shvi_loader.elf`. It provides a native invoker, async vehicle spawning, a pool walk, and a trainer whose vehicle page has 34 features (handling included). On PS5, 177 of 182 trainer features worked. This gives us a script route for handling and spawn mods without any file changes. It does not cover new models.
- **ViceViewerVI** ([rpfexplorer/ViceViewerVI](https://github.com/rpfexplorer/ViceViewerVI)) is a read-only PS5 RPF9 explorer that uses keys from your own eboot. openrage already does this.
- The awesome list now has vicehook and gta6master (Xbox/PC script loaders), plus PC runtimes (larp CNF, ReVIctory at about 47 fps). None of these are PS5 file-loading routes.
- SixNG had many releases (0.39–0.40.1), all for ped/clothing export.

## Suzuki body on the Tulip (2026-12-07)

- Target: Declasse Tulip `tulip_hi` (`hash_c414b4a1b312090f`, 3 models, 27 geometries). Its wheels are not in this model: they come from the wheel bones (`wheel_lf` (-0.832, 1.470, -0.063), `wheel_lr` (-0.812, -1.476, -0.042); wheelbase 2.946 m, front +Y). So a new body goes over the Tulip's own wheels.
- Geometries by role (lod0): m1 g0 body paint (bodyshell, wings, bumpers), m1 g1 trim and grille, m0 g0/g1 doors, m0 g3 lamps, m0 g8/g9 tail- and headlight glass, m0 g10 windows, m0 g4/g5 door cards, seats and steering wheel, m2 g1 underside, engine and axles, m2 g3 dashboard and interior, m2 g4 floor.
- `tools/research/suzuki_groups.py` (headless Blender) cuts `evitara.blend` into paint, trim, glass and lights. It stretches the length by 1.0952 to match the wheelbase (2.69 -> 2.946 m), moves the body to the axle height (-0.0525), and decimates each group to vertex and triangle budgets.
- `tools/import/transplant_groups.py` writes the groups into geometries (every vertex bound to `bodyshell`, tangents from the normals, the old most common colour, UVs wrapped into -4..4) and empties the parts that would show through (one 1 mm triangle).
- Fit in place: counts below the old ones are not enough, because the meshlet data of the new triangles packs worse. The first try (paint 23.9k triangles, trim 19.8k) gave 8.13 MB against the row's 7.59 MB. Final: paint 10.5k vertices / 19.4k triangles, trim 10.1k / 14.5k, glass 667 / 1.2k, lights 1.4k / 2.5k. That fits in place: one chunk of 8,021,536 bytes.
- Re-exported from the patched archive and rendered: the e Vitara body is intact ([img/tulip_suzuki_render_side.png](img/tulip_suzuki_render_side.png)).
- Known limits: collision, physics and the low LOD `tulip` are still the Tulip's; the doors do not open (body bound to `bodyshell`); textures and shaders are the Tulip's (paint colour applies, the Suzuki's UVs only place the Tulip's maps); the interior is the Tulip's.
- **In game (2026-12-07 23:19): the Suzuki e Vitara body shows on PS5** in place of the Tulip ([img/suzuki_ingame.png](img/suzuki_ingame.png)). It has the Tulip's light blue paint on the body, the Suzuki badge and headlights, and the Tulip's wheels in its arches. The trim group came out chrome (m1 g1 is the Tulip's chrome and grille shader), and a jagged flap shows under the front-left bumper (decimation).

## Car colour: the Tulip's paint palette (2026-12-08)

- Car colours come from `common.rpf` entry `hash_247939e0c7e03c72` (14 MB XML, `CPaletteIndexedRecipeTintsArray`). Each item lists the vehicle's style recipes (`recipeCombinations`: e.g. `tulip` + `TULIP_AMBIENT_STYLE_MUSCLE`) and `tints`: a `sharedPalette` of 15-bit RGB colours (R = bits 10-14, G = 5-9, B = 0-4; the Tulip has 130, greys and blues) and 4 entries of 400 packed indices.
- File route: a same-size edit (every Tulip colour 0) patched into `common.rpf` (fits in place, 569 bytes differ). Served as a ShadowMount+ backport with ampr_emu, the console froze at game start and needed a restart. So replacing a top-level archive that the game always opens is not like the probed nested archives. The file is parked on the console as `common.rpf.off`.
- Memory route works: `payload/paint` finds the palette in the running game (one copy, a u16 array in file order, found in 7.1 GB of read/write memory) and writes black over all 130 colours. `paint-restore.elf` writes them back from the address the black run logged in `/data/vimod/paint_hits.txt`. It is undone on restart.
- Each tint entry's packed indices (8 or 9 bits, LSB first) address the entry's own palette and the shared palette together (largest index 351 = 222 + 130 - 1). The payload now blackens all 5 palettes (bit 15, a flag, is kept); every palette has one copy in memory.
- `paint-watch.elf` (`-DWATCH`) is sent before the game starts. It waits for `eboot.bin` and rescans until the palettes are in memory: all 5 were there on its third scan, before the world loaded. All were made black.
- Result: the player's own Tulip stays blue, both when the palettes are blackened after it loaded and before it loaded. Either the saved car keeps a colour stored in the save, or these recipe tints are not the body paint. Not tested yet: a Tulip spawned fresh in traffic. scripthook-vi's author found no native that sets vehicle colours (docs/TRAINER.md: "no colour or mod setter found").

## BMW i8 on the Tulip (2026-12-08)

- Source: a GTA V add-on car (`dac1ea-2015_BMW_I8.rar`, YCA-MODS, 2016). Its readme says the model comes from turbosquid.com, so this copy is very likely not licensed. Fine for a private test; check the licence before publishing it.
- It is an RPF7 `dlc.rpf` with OPEN encryption, so openrage reads it without GTA V keys: `rpf extract dlc.rpf <dir>`, then `rpf extract x64/vehicles.rpf <dir>` gives `i8.yft`, `i8_hi.yft`, `i8.ytd`. `mesh export i8_hi.yft i8_hi.glb`: 277k vertices, 352k triangles, 37 materials, one skinned mesh on a 63-bone GTA V vehicle rig (doors, windows, boot, every lamp, steering wheel, seats).
- Positions are in the GTA frame (X right, Y forward, Z up). Wheel bones come from the skin's inverse bind matrices: wheelbase 2.786 m (Tulip 2.946), track 0.788 (Tulip 0.832). One uniform scale of 1.0574 fits both, so the body sits over the Tulip's wheels without stretching.
- Shader names are joaat hashes (`openrage-cli hash`): E029BF8E vehicle_paint3, F9FB7331 vehicle_paint1, D963B58B vehicle_mesh, 1FA3ECEE vehicle_detail2, E515A6E7 vehicle_lightsemissive, 7C98D207 vehicle_vehglass, FFE6FBEA vehicle_badges, 1D5F09CE vehicle_tire, 2A92AEE4 vehicle_interior2, 0F8BD089 vehicle_dash_emissive, 8A7A2BEF vehicle_licenseplate.
- Vertex colours are ambient occlusion only. The colour of trim parts comes from `clr`, a 256x256 swatch atlas (greys, white, red, dark red, black, blue): a face's colour is the swatch its UVs sit on. `openrage-cli deflate` gives the raw `.ytd`; the texture headers (name pointer at +0x28, size at +0x50, format at +0x58, data at +0x70) give `clr` as A8R8G8B8, written out as a PNG.
- **More room than the Suzuki used.** Each Tulip geometry keeps its own buffers, so a slot that is emptied is room lost. The i8 fills every big slot by shader: paint 1.0 (body) and 0.0 (doors); trim 2.1, 1.1 and 0.1 (the underside slot alone held 36k vertices); glass 0.10; lamps 0.3; lamp lenses 0.8 (rear) and 0.9 (front); interior 2.3 and 0.5. About 98k triangles in all (Suzuki: about 38k), and it fits in place (one chunk of 8,021,536 bytes).
- `tools/import/gta5_car_groups.py` (headless Blender) reads the .glb itself and gives each triangle a group, a finish and a Tulip bone:
  - group from the shader and the source bone: paint on door bones goes to the door paint slot; lamp faces that look out of the car go to the lamp slot, and their housings go to trim on the same bone; glass on a lamp bone goes to the lens slots; interior bones and textures inside a cabin box (seats to steering wheel) go to the interior;
  - finish of `clr` trim from its swatch: white -> chrome, blue or red -> accent, the rest black;
  - bone: the source bone's Tulip namesake (`door_dside_f`, `window_lf`, `handle_*`, `boot`, `steeringwheel`, `headlight_l`, `indicator_lf`, `taillight_*`, `brakelight_*`, `reversinglight_*`, lens `*_glass`), else `bodyshell`. Tags are `<finish>@b.<bone>`.
  - Wheels, tyres and the plate are dropped (the Tulip's wheels stay).
- `tools/import/transplant_groups.py` now binds a tag's `b.<bone>` part to that bone. `bonestyle=<finish>:<m.p>` gives it the look of the Tulip vertices on the same bone (each lamp gets its own lamp's look). Styles are read from the car as it was, so a slot can be styled from one that this run has already replaced.
- Commands:
  ```
  VIMOD_TULIP_GLTF=<tulip export>/hash_c414b4a1b312090f.gltf blender -b --factory-startup --disable-autoexec \
    --python tools/import/gta5_car_groups.py -- game/custom/i8/i8_hi.glb game/custom/i8/clr.png game/custom/i8/groups \
    paint=12500:19000 paintdoor=2400:3900 trim_a=23000:24000 trim_b=12500:14500 trimdoor=8400:9400 glass=950:1100 \
    lamps=2300:2300 lens_r=1250:1500 lens_f=400:490 int_a=5000:6000 int_b=5200:7400
  python tools/import/transplant_groups.py $SRC hash_c414b4a1b312090f game/custom/i8/groups $OUT bodyshell \
    put=1.0:paint 'style=1.0:1.0:>0.95' put=0.0:paintdoor 'style=0.0:1.0:>0.95' \
    put=2.1:trim_a 'style=2.1:2.1:<-0.15' put=1.1:trim_b 'style=1.1:2.1:<-0.15' put=0.1:trimdoor 'style=0.1:2.1:<-0.15' \
    'tag=chrome:1.1:bone:grill' 'tag=accent:1.1:bone:grill' put=0.10:glass 'style=0.10:0.10:>-5' bonestyle=glass:0.10 \
    put=0.3:lamps 'style=0.3:0.3:>-5' bonestyle=lamp:0.3 put=0.8:lens_r 'style=0.8:0.8:>-5' put=0.9:lens_f 'style=0.9:0.9:>-5' \
    bonestyle=lens:0.8 put=2.3:int_a 'style=2.3:2.3:>-5' put=0.5:int_b 'style=0.5:0.5:>-5' \
    empty=0.2,0.4,0.6,0.7,0.11,1.2,1.3,2.0,2.2,2.4,2.5,2.6,2.7,2.8,2.9,2.10
  ```
  ($OUT = `game/ampr/i8_from/vehicles_cars_muscle.rpf/hash_c414b4a1b312090f.fragment`), then `rpf9 import ... --from game/ampr/i8_from --out game/ampr/i8_patched`.
- Render: [img/tulip_i8_render_side.png](img/tulip_i8_render_side.png), [img/tulip_i8_render_rear34.png](img/tulip_i8_render_rear34.png). Not yet in game (console offline).
- Still thin: paint 58k -> 16k triangles, lamps 27k -> 1.3k. Most of the trim budget goes on the underside and engine bay, which could be dropped to give the visible parts more.
- **In game (2026-12-08 19:52): the i8 shows on PS5** ([img/i8_ingame_first.jpg](img/i8_ingame_first.jpg)): body, grille, angel-eye headlights lit, and the Tulip's paint on the body. On top sat the saved car's mod-shop parts: a raised Tulip bonnet and a rear wing.
- Mod-shop parts are separate fragments in the same archive. openrage keeps their real names in the node names (`tulip_bonnet_mu_01_hi.#ft`), so they can be found without the hash list: 337 `tulip_*` parts (spoilers, bonnets, intakes, blowers, bumpers, wings, exhausts, roof racks, and their `dmg_` versions; the `tulip2_*` parts are another car). `tools/import/blank_parts.py` leaves each with one 1 mm triangle. All 338 rows fit in place (49 MB written).

## scripthook-vi and the emulator's 10 s timeout (2026-12-08)

- scripthook-vi (CI build, run 47892008260; `shvi_run.elf` built locally) injects into the running
  game. Mods go in `/data/shvi/mods/` (one `.elf`). Send `shvi_run.elf` only once per game session.
- **First try crashed the game.** klog: ampr_emu aborted on a counter wait after 10 s
  (`kNativeCompletionTimeoutNs`). The injection pauses the game, so streaming work did not finish
  in time. Raised to 120 s (`tools/patches/ampr_emu/0001-longer-native-completion-timeout.patch`,
  built by `tools/build-ampr-emu.sh`). The game then stayed up with scripthook in it.
- ShadowMount+ keeps the fakelib unwrapped on the console (692,440 bytes for our 636,080-byte
  SELF), so a size check after upload does not tell builds apart; the build date in klog does.
- The trainer takes input (L1+R3) but its menu is not drawn on a 2560x1440 HDR output. Next test:
  2160p or 1080p with HDR off.
- The trainer's command file (`/data/shvi/trainer_cmd.txt`, `spawn.vehicle <name>`) is not read:
  code in the game's process cannot open it (sandbox).

## Repo cleanup and the import command (2026-12-09)

- Tools sorted into `tools/import/`, `tools/console/`, `tools/blender/`, `tools/research/`; patches
  into `tools/patches/<project>/`. Console address and ports come from `vimod.env` (git-ignored).
- `tools/import/import_car.py`: `fetch` (executable with `SITE SELF`, then the Tulip's archive cut
  out of `levels_concat.rpf` in 32 MB FTP pieces, sha256 checked), `setup` (index and emulator),
  `build`, `install` (backport upload, index entry), `restore`. The donor is
  `tools/import/profiles/tulip.json`.
- `tools/import/ytd_texture.py` replaces the one-off swatch dump; its `clr.png` for the i8 is byte
  for byte the earlier one.
- Check: `build game/custom/i8/dlc.rpf` gave an archive with the same sha256 as the one tested in
  game (`d21ab30b...`). `fetch`, `install` and `restore` were tested against a local FTP server
  only; the console was off.


## BMW M3 G80: black spikes, and the bone-list rule (2026-12-09)

- Second add-on car through `import_car.py`: an M3 G80 download (`.zip` holding the car three times: Add-On `dlc.rpf`, FiveM, and a "Replace" copy named `sentinel`). New: body paint in `vehicle_paint4`, an inside copy of each window (`vehicle_vehglass_inner`, now dropped), `vehicle_emissive_opaque`. The shader table in `gta5_car_groups.py` is now built from GTA V shader names (joaat), all paint, glass and lamp variants.
- In game the M3 showed its body and paint, but in a few frames of a 10 s recording huge black triangles fanned out from the rear of the car to the camera, pointing another way each frame (`game/screenshots/20261209_215104_m3.webm`, frames 125-126, 196-199, 303-304).
- Cause (likely, not yet confirmed): vertices bound to bones their model did not have. The game skins a model's blend indices through that model's bone palette; `rpf9 import` adds a missing bone to the palette (`write_palette`), and openrage reads the result back consistently, but a vertex that reaches a zero matrix in game lands at the camera (rendering is camera-relative), which is what the frames show. The M3 was the first car to add a bone to model 0 (`bodyshell`, its glass) and `boot` to model 1's paint slot.
- **Did not fix it** (tested in game the same evening): the spikes stayed. The bone-list rule is kept as an option (`modelbones` argument to `transplant_groups.py`), off by default.
- Second guess, now on the console: **glass on a non-window bone.** 823 of the M3's glass vertices were on the body (`bodyshell`), since the M3 skins its windows to the chassis; the i8's glass was all on window bones. The spikes are dark and start at the rear window. `gta5_car_groups.py` now gives glass without a window bone of its own the Tulip window bone by the face's direction and place (`window_for`). The i8 is unchanged (same sha256). Waiting on a test in game.
- Earlier attempt: `transplant_groups.py` bound each new vertex only to a bone its model's original vertices already use: `<bone>_mesh` (`boot` -> `boot_mesh`), then `bodyshell`, then `chassis`. No palette grows. For the M3: model 0 `bodyshell` -> `chassis`; model 1 `boot` -> `boot_mesh`, lamp bones -> `bodyshell`; model 2 `dials` -> `bodyshell`. Rebuilt and installed; waiting on a test in game.
- The i8 builds differently from now on (its model 1 and 2 lamp-trim and interior vertices move to bones those models have).

## Other donors, and glass on window bones (2026-12-09, evening)

- New donor profiles: `asterope2.json` (Karin Asterope GZ, `asterope2_hi`) and `bogan.json` (Bravado Bogan, `bogan_hi`), both in `data/levels/americas/vehicles/vehicles_cars_sedan.rpf` (nested `0x53d561442fb2f882` at 195,211,042,528, 879,892,080 bytes, sha256 `17ec41e7...`). Vehicle archives found in `levels_concat.rpf` by `hash64("levels/americas/vehicles/vehicles_cars_<kind>")`: sedan, sport, compact, coupe, suv, muscle, pickup, super, luxury; `vehicles_vans`, `_trucks`, `_utility`, `_industrial`. A model is found in an archive's 16 MB head by `hash64("<name>_hi")`. Bravado models: buffalo, buffalo6, bogan (sedan), banshee (sport), gauntlet4/5 (muscle), bison (pickup), youga2, rumpo (vans).
- Profiles now carry `axles` (front y, rear y, height, from the wheel bones' inverse bind matrices), passed to `gta5_car_groups.py` as `VIMOD_DONOR_AXLES`; the Tulip keeps its built-in values. A bone name the donor spells otherwise (`interior` / `Interior`) is matched without case.
- The Bogan has no door slots: door paint and trim fall back into the body groups (`FALLBACK` in `gta5_car_groups.py`), still on the door bones. Its paint slot was found by the roof's look: `COLOR_1.w` 0.22, as on the Tulip's roof paint (trim 0.25).
- **M3 on the Bogan, in game (23:00):** paint, grille, glass, wheels and interior right; spikes fewer, but black strips hung straight down from the mirrors ([screenshot](../game/screenshots/20261209_230000_bogan.jpg), git-ignored). Cause: the M3's mirror glass and lamp covers are on `misc_*` bones, and `window_for` had put them on side-window and windscreen bones. Side windows roll down in game, so the mirror glass slid down with them. Now `other_glass` sends glass outside the side-window line to chrome trim on the body, and glass below the windscreens to the lens slots (front or rear, that side's lamp-glass bone); only the rest goes to window bones. The window slot now holds only windows (decimation ratio 0.74, was 0.09). Installed; waiting on a test in game.
- **Doors (23:05):** opening the M3-on-Bogan's front door swung only its black inner trim; the red outer panel stayed on the car, and dark glass triangles stretched from the body to the open door ([screenshot](../game/screenshots/20261209_230528_doors.jpg), git-ignored). The Bogan has no door slots, so door paint shares a slot with the body paint, and its meshlets mixed door and body vertices.
- Reading (unconfirmed): a geometry with per-meshlet bone words (bit 30 of the index header) moves a one-bone meshlet by its bone, and our mixed meshlets (bone word 0xFFFF) are not skinned per vertex the way the triangles say. The i8 and the Suzuki had their door paint in a slot of its own, so their door meshlets were all door. This may also explain the earlier spikes.
- Fix: `transplant_groups.py` sorts each slot's triangles by bone, and a second openrage patch (`tools/patches/openrage/0002-cut-meshlets-by-bone.patch`, `meshlets_by`) closes a meshlet where the bone changes, when the geometry has per-meshlet bone words. Every meshlet of new geometry is then wholly one bone's. Round trip unchanged; a clean openrage checkout plus 0001 and 0002 gives the built tree. Installed; waiting on a test in game. The openrage build before this patch is kept as `bin/openrage-cli.before-meshlet-cut`.
- **That made it worse (23:15, [recording](../game/screenshots/20261209_231459_doors.webm), git-ignored):** glass looked shattered with the doors shut, and opening the boot threw long red streaks off the back. Cause: the bone sort scrambled the vertex order. Every stock GTA VI geometry (all slots of the Tulip and the Bogan) stores its vertices in the order its triangles first use them, and so did every group out of Blender (the i8's slots too). Stock meshlets do share vertices and reach back thousands of vertices, so the buffer is not simply the meshlet lists end to end; first-use order is the rule they all keep.
- Now: `first_use_order` in `transplant_groups.py` groups triangles by tag (part and bone) and renumbers vertices by first use; every slot checks 1.00. Kept the 0002 meshlet cut. Installed; the door problem from 23:05 (outer panel left behind, glass stretched) is what this round tests.

## How a vehicle is built, measured on 12 stock cars (2026-12-09, night)

Research pass before more import code. Spec: [vehicle-format.md](vehicle-format.md).

**Method.** Our openrage build now writes each fragment's raw sections next to its glTF when
`VIMOD_RAW=1` is set (`tools/patches/openrage/0003-raw-sections-for-research.patch`: `<stem>.virtual`,
`.physical`, and `.debug.txt` with the fragment and skeleton as openrage reads them). The build before
this patch is `bin/openrage-cli.before-research`.
```
VIMOD_RAW=1 openrage-cli rpf9 export <archive> --out game/research/raw/<car> --kind fragment \
  --under <archive name>/hash_<hash64("<car>_hi")>.fragment --exe game/eboot.self.bin
```
Cars: tulip, dominator, vamos, chino, phoenix, ruiner, stallion (`_muscle`); bogan, asterope2, buffalo,
sultan, stanier (`_sedan`). Scripts in `tools/research/`: `vehfmt.py` (reader), `skin_census.py`,
`meshlet_words.py`, `ch33_census.py`, `bounds_check.py`, `fragdebug.py`, `exp_tulip_parts.py`. Output of
the census: `game/research/out/skin_census.txt`.

**Skinning (Q1).** `python tools/research/skin_census.py`
- A blend index is a **skeleton bone index**, the same number the meshlet bone word uses: 10,630 meshlets
  name exactly their vertices' one bone.
- The model "palette" is a bone mask that equals the bones of the model's **geometry 0** (+`chassis`)
  on all 36 models. Vertices use many bones outside it (on the Tulip model 0: windows, lamps, seats,
  steering wheel). So it is not a palette. Earlier reading "a vertex reaching a zero bone matrix
  through the palette" (BMW M3 section) does not hold in this form.
- Bone words: 10,630 one bone; 1,617 0xFFFF and mixed; 935 0xFFFF with one bone; 827 set but not the
  vertices' only bone. 105 of 371 geometries have no blend indices at all and are bound by the word.
- Stock 0xFFFF meshlets mix doors with other bones (Tulip `door_dside_f` + `door_dside_r`, Chino
  `chassis` + `door_pside_f`, Stanier `chassis` + `door_dside_f`), and those doors open. So 0xFFFF means
  "skin each vertex by its own index", and our meshlet words were not why the doors failed.

**Doors and moving parts (Q2).** The door panels are in model 0 geometry 0 (door paint) and 1 (door
trim and glass frames) on the Tulip, Vamos, Chino, Stanier and Sultan. The Bogan and Dominator put the
door paint in model 1's body paint geometry. Each door is one bone (`door_dside_f`, ...) and one
fragment group. Paint goes on `bonnet_mesh` and `boot_mesh`, not on `bonnet` and `boot`.

**Channel 33 decides more than damage (Q3).** `python tools/research/ch33_census.py`
- Cell form (bit 15 clear: cell, then trilinear parameters): **cells belong to parts**. On the Tulip,
  `door_dside_f` uses only cells 179–182, `door_pside_f` 196–199, `door_dside_r` 188–191,
  `bonnet_mesh` 150–165, `boot_mesh` 166–174, and the body and chassis 0–~60. The Bogan has the same
  pattern (`door_dside_f` 150–153).
- Bone form (bit 15 set): lane 0 is a bone index (97% the vertex's own bone), lanes 1–3 its model
  position. Used by lamps, side windows, wipers, steering wheel, mirrors and suspension.
- No car has a lattice record. The cell corners are not in the fragment.
- **Our M3-on-Bogan build breaks the rule** (export of `game/custom/m3g80/out/vehicles_cars_sedan.rpf`
  into `game/research/raw_built/m3_bogan`): of the front door vertices, 1,120 and 1,384 are in their own
  door's cells, but 341 + 857 are in chassis cells and the rest in rear-door and interior cells. 9,146
  `bodyshell` vertices are in door cells. `boot` vertices: 561 in chassis cells, 205 in `boot_mesh`
  cells. openrage takes a new vertex's cell from the nearest kept vertex of the same geometry, whatever
  its bone.
- This matches what was seen: the outer door panel stayed on the body (door vertices in body cells), the
  glass stretched to the open door (body vertices in door cells), and opening the boot threw streaks.
  Not yet proven; test A below checks it on a stock car.
- The game positions vertices by channel 0, not by the cell parameters. The flat-roof Tulip kept
  channel 33 at the same vertex count and showed its new roof.

**Glass (Q3).** Root +0xF0 (`HWGV`) has one window per glass piece, each tied to a child on a window
bone. The first 64 bytes of a window are a matrix that maps that window's glass into its shattermap
grid (u in 0..width) and onto its plane (stock d within ±0.06). The M3 glass on the Bogan is outside
the maps: `window_lf` u 8..50 on a 34-wide map, `windscreen_r` v −34..40 on 37 rows, plane distance up
to 0.44. The windows' headers are unchanged from stock. What the game draws for glass outside its map
is not known. The newest screenshot (`game/screenshots/20261209_232208_doors.jpg`, the build with
first-use order) shows all glass as shards and the near door's red outer panel left on the body.

**Lamps (Q4).** The colour channels hold the same values on every lamp bone, so a lamp lights by its
bone. The archive's registry resource (`hash_286d205ba75accb8`, `rpf9 export --kind resource` gives
XML) has the coronas: `tulip_hi` has 19 `coronaPositions` at the Tulip's lamps and a `coronaLUT` from
bone hash to corona index. A new body keeps the Tulip's glow points unless this is edited.

**Bounds and LODs (Q5).** `python tools/research/bounds_check.py <raw folders>`: the drawable and
geometry boxes hold their vertices in stock and in our builds. Meshlet spheres in stock hold their
vertices to within the 1/16 m centre grid; ours hold them exactly. Word 3 bits 12–31 of a meshlet
record are a normal cone (0 = none on 750 of 1,136 stock meshlets); openrage writes 0, which is safe.
The registry lists each car's three LODs: `tulip_hi` (to 15 m), **`tulip_mid`**
(`0x4d1922da7a173f69`, to 30 m) and `tulip`. Our pipeline changes only `_hi`, so past about 15 m the
stock Tulip shows. Not yet checked in game.

**Spawning (Q6).** scripthook-vi has no commits since 2026-12-07; its menu still draws on a virtual
2560×1440 screen. **Vice Suite** (voidgrain/vice-suite v1.4.1, 2026-12-01) draws its own menu into the
game's 4K HDR10 or SDR buffers and spawns any of 254 vehicles (a Tulip spawn shows our body). It and the
Web Trainer (deFIATer, v1.2.1) both need **etaHEN with ps5debug-NG on port 744**. etaHEN is installed
(`/data/etaHEN`) but was not running (port 744 closed). Not tried yet.

**Adding a car (Q6).** The vehicle archive itself registers its cars (`CVehicleResourceData`: name,
wheels; `CVehicleModResourceData` per renderable: LODs, box, coronas). There is no `vehicles.meta` by
that name in `data.rpf` or `common.rpf`. A new car needs new rows in the archive and its registry, which
the signed table blocks (see "The blockers"). For now, replacing is the route.

**Prior art (Q7).** The awesome list (refreshed 2026-12-09) still has no vehicle or model importer. 6to5m
converts GTA VI vehicles to FiveM (export only), and PercyStar reads "vehicle configurations". GTA V's
vehicle glass windows (CodeWalker) have the same matrix-plus-shattermap layout (from memory, not checked).

### Test A on the console: door cells only (2026-12-09)

- `python tools/research/exp_tulip_parts.py door-cell <out>`: a copy of the **stock** muscle archive in
  which only lane 0 of channel 33 changes. All 2,766 cell-form vertices of `door_dside_f` (model 0
  geometries 0 and 1) go into body cell 16. Blend indices, meshlet words and positions are unchanged
  (2,766 bytes; `verify-patch` passes).
- Uploaded to the backport path (checked: the same sha1 over the row and over the patched range). The
  previous file there was our `mgt` build, which is still at `game/custom/mgt/out/`.
- **What to look at:** a stock Tulip (the car is the stock Tulip, nothing else changed). Open the
  **driver's door** (get in, get out). If its outer panel stays on the body while the inner trim and frame
  swing, cells decide which part a vertex follows. If the door opens normally, cells only carry damage,
  and the door problem is elsewhere. A wrong draw can also show while driving (cells deforming in a
  crash).
- **Result (2026-12-10 00:08, `game/screenshots/20261210_000820_testA.webm`, frames in
  `game/screenshots/testA/`):** the driver's door opened normally. Its blue outer panel and stripe swing
  with the door, and nothing stretches. The car was a stock Tulip (not the `mgt` body that was there
  before), so the test archive loaded. **So a vertex's damage cell does not decide which part it
  follows.** The cell theory for the door bug is wrong, and fix 1 below is not supported. Cells still
  belong to parts in stock data; what they do (damage only?) is open.
- Also checked: in our M3-on-Bogan build most vertices in the driver-door area are on `door_dside_f`
  (paint slot: 416 door, 107 body), so a wrong bone on the outer skin does not explain the bug either.
  Our build writes one constant value in colour channels 24 and 25 on every vertex, where stock door
  paint varies (ch24.w about 60 on doors, 0 on the body); what these channels mean is unknown.
- Next, test B′ (`exp_tulip_parts.py door-word`, built in `game/research/exp/door-word/`): only the
  27 meshlet words that name `door_dside_f` (model 0, geometries 0 and 1) are set to `bodyshell`.
  If the driver's door panel then stays on the body, a set word overrides the vertices' own bone.
- Test B, ready but not uploaded: `boot-index` moves only the boot's blend indices to `bodyshell` and its
  meshlet words to 0xFFFF, and leaves channel 33 alone. If the boot lid still opens, blend indices do not
  decide either.

### Test B′ and the real door cause (2026-12-10)

- **Test B′** (`exp_tulip_parts.py door-word`: only the 27 meshlet words naming `door_dside_f` set to
  `bodyshell`; `game/screenshots/20261210_001505_testB2.webm`, frames in `game/screenshots/testB2/`):
  the driver's door opened normally, outer panel included. So the meshlet word does not override the
  vertices' own bone either. Together with test A: a vertex follows its blend index (channel 20), and
  neither its damage cell nor its meshlet's word changes that.
- **So what stayed behind on the M3 is other geometry.** Drawing the M3-on-Bogan build from the driver's
  side (`python tools/research/side_by_bone.py <png> <raw>:1:0,1`, output in `game/research/out/`)
  shows the front door skin is on `door_dside_f`. But body-bone triangles fill most of the front door
  opening and all of the rear doors, where the stock Bogan's body has holes
  (`game/research/out/body_only_side.png`). In the front door area 546 body-bone triangles sit at the
  same depth as the door skin (x −0.83..−0.69 m): a second skin that stays when the door opens.
- **They come from the source car.** `python tools/research/source_bones.py game/custom/m3g80/m3g80_hi.glb`
  counts triangles per GTA V bone. In the driver-door area most are on **`mod_w`** (1,995) and
  `misc_x` (304). Over the whole car: **30,674 triangles on `mod_*` bones** (`mod_w` 16,364, `mod_h`
  11,540, `mod_g`, `mod_d`, `mod_c`, `mod_m`) and about 27,000 on `misc_*` bones. In GTA V these are
  mod-kit parts, hidden until that mod is fitted. `gta5_car_groups.py` has no rule for them, so they
  became `bodyshell` geometry drawn on top of the car. The i8 has no `mod_*` bones (only `misc_g`, 19k
  triangles), which fits it looking right.
- **Rear doors:** the M3's `door_dside_r` and `door_pside_r` (17,281 triangles) and `handle_*_r` are not
  in the `DOORS` map, so they became body. The Bogan has rear door bones (`door_dside_r`, `door_pside_r`).
- The mod-kit overlays may also explain the stretched glass and boot streaks; that is not checked.

### Next fixes, ranked again (2026-12-10)

1. **Drop `mod_*` triangles** in `gta5_car_groups.py` (GTA V hides them by default). Check `misc_*` part by
   part: the M3 has mirror glass and lamp covers on some of them, and the i8's `misc_g` is 19k
   triangles of real body.
2. **Map rear doors:** `door_dside_r` -> `door_dside_r`, `door_pside_r` -> `door_pside_r`, `handle_*_r`
   and `window_lr/rr/lm/rm` onto them, where the donor has rear doors (the Bogan and Asterope GZ do; the
   Tulip's are `door_dside_r` and `door_pside_r` too).
3. Glass inside its windows (window matrices), as before.
4. Write `_mid` and the low LOD.
5. Registry coronas and box.
6. Channel 33 cells and meshlet words: no longer suspected for the doors.

### Next fixes, ranked by the evidence (2026-12-09, superseded by the list above)

1. ~~**Channel 33 by bone**~~ (test A: cells do not decide which part a vertex follows; keep for damage only, low priority): give each new vertex a cell its own bone
   owns in stock (door vertices -> that door's cells, `boot_mesh` -> 166–174, ...), with parameters from
   that cell's fitted corners. Use the bone form (bit 15 + bone + position) for bones stock uses it for
   (lamps, side windows, mirrors, wipers, steering wheel). Map source bones to the donor's cell-owning
   bones (`boot` -> `boot_mesh`, `bonnet` -> `bonnet_mesh`), and source rear doors to `door_*_r` (the M3's
   rear door paint is now on `bodyshell`).
2. **Glass inside its windows:** write each window header's matrix so the new glass maps into its
   existing grid (same size), or keep the new glass on the donor's window planes. Measured mismatch; the
   in-game effect is not tested.
3. **Write `_mid` and the low LOD** too, from the same groups, decimated further. Today only `_hi` is
   changed (drawn to 15 m).
4. **Registry:** move `coronaPositions` to the new lamps, and set `boundingBox` to the new body
   (registry XML, through `rpf9 import`).
5. Meshlet words: write the one bone where a meshlet has one, as stock does; 0xFFFF elsewhere. The
   current builds are equivalent to stock in meaning, so this is low priority. The model "palette"
   mask: leave it as openrage writes it (it is not a palette).
6. Spawning: start etaHEN + ps5debug-NG and try Vice Suite's spawner (needs the user: it changes what
   runs on the console).

### M3 on the Bogan, rebuilt without mod-kit parts (2026-12-10)

- `gta5_car_groups.py`: triangles on `mod_*` bones are dropped (`VIMOD_KEEP_MOD=1` keeps them); the rear
  doors and rear handles (`door_dside_r`, `door_pside_r`, `handle_*_r`) map to the donor's bones of the same
  name, and a handle the donor lacks goes with its door.
- Rebuilt with `import_car.py build <zip> --name m3g80 --donor bogan` (`game/custom/m3g80/out/bogan/`; the
  build before is kept as `out/vehicles_cars_sedan.before-modfix.rpf`). Drawn from the driver's side
  (`game/research/out/door_bones_side2.png`, `body_only_side2.png`): the rear door is now on its own bone,
  and the body has open door holes like the stock Bogan.
- Installed on the console while the game was running (checked over the changed range, 69.1–77.8 MB into
  the archive). Not yet seen in game.
- **In game (2026-12-10 00:22, `game/screenshots/20261210_002218_m3fix.webm`, frames in
  `game/screenshots/m3fix/`):** the front door's outer skin now opens with the door; no body panel is left
  in the opening. The car looked clean until Jason broke into it (a locked parked car: he smashes a
  window). Then black shards spread over the windscreen and bonnet, and long thin streaks ran from the
  car to the ground. No triangle of the build straddles two bones (0 of 56,765, as in stock), so the
  streaks are not stretched mixed triangles. They start with the break-in, which points at the glass
  breaking system.
- **Window matrices refitted:** `tools/import/fit_glass_windows.py <archive> <row start> <raw export>`
  rewrites each window's matrix from the new glass on its bone: the plane through the glass, the stock
  axes projected onto it, the stock cells per metre shrunk where the glass would not fit, centred on the
  map; map size and contents kept. For the M3 on the Bogan: windscreen v −17.6..28 -> 0.5..39.5 (map 40
  rows), `window_lf` u 8..50 -> 0.5..33.5 (map 34 wide), plane distance 0.44 -> 0.18 m at most. openrage
  still reads the glass block (it checks the block re-encodes byte for byte). 6 matrices = 384 bytes in
  the archive. Before: `out/bogan/vehicles_cars_sedan.before-glassfit.rpf`. Uploaded live and checked.
  Not yet seen in game.
- **Still broken after the window refit (2026-12-10 00:26, `game/screenshots/20261210_002622_glassfit.webm`,
  frames in `game/screenshots/glassfit/`):** the side glass was already gone before the door moved, red
  streaks crossed the cabin, and as the driver's door opened a large dark, glass-coloured sheet grew from
  the windscreen's lower corner to the front wheel and the ground. Later, black jagged patches covered the
  bonnet and roof.
- Checked offline: no triangle mixes bones by channel 20 (0 of 56,765), and only 9 vertices have a
  channel-33 bone form that names another bone (tiny empty slots). Neither explains a moving sheet.
- **Test C (live on the console):** the M3 build with only the glass geometry (model 0 geometry 9,
  `vehicle_vehglass`, 1,200 vertices) collapsed to one point (channel 0 only), so the glass cannot be
  seen. If the sheet and the patches go, they are the glass mesh; if they stay, another slot draws them.
  `game/research/exp/m3-noglass/`.
- **Test C result (2026-12-10 00:29, `game/screenshots/20261210_noglass.webm`, frames in
  `game/screenshots/noglass/`):** with the glass collapsed, the dark sheets were mostly gone, so they were
  the glass mesh. Still seen: a fan of thin red lines on the rear seat, and at one point the whole body
  vanished, leaving the wheels and the driver.
- **The vanishing body:** every donor profile blanked `<car>_mid` together with the mod-shop parts
  (`blank_parts` regex `^bogan_`, except only `_hi` and the low model). `bogan_mid` is the model drawn
  from about 15 to 30 m, so the car turned invisible there. The profiles now also except `<car>_mid`
  (tulip, bogan, asterope2): the stock mid model shows instead, until we write our own.
- **Slivers from thinning:** our groups had 178 triangles with an edge over 0.8 m (up to 2.2 m); the M3
  source has 26, none of them thin (the source's thin strips, such as chrome trim, are all shorter than
  0.8 m). Blender's decimation makes them. `gta5_car_groups.py` now drops triangles longer than 0.8 m that
  are thin (height < length / 15): 56 in paint, 60 in trim_b. Likely the red fan and some streaks.
- The BMW roundel does not show because the car's own textures are not used yet: badges take a Bogan
  material (known limit, README "Next steps").
- Rebuilt and uploaded (glass kept, windows refitted, `bogan_mid` stock again, slivers dropped).

### Live skeletons in memory (2026-12-10)

- `payload/bonescan` (read only; `sh payload/build.sh bonescan`) searches the game's read/write memory
  (7.1 GB, 1–2 min) for the local translations of four Bogan bones (boot, bonnet, `wing_lf`, `bumper_r`)
  and saves 40 KB around each boot match to `/data/vimod/bonescan/`. The game kept running.
- Found: the Bogan skeleton's live local transforms, **0x30 bytes per bone, in bone order**:
  translation xyz (+4 bytes of other data), scale xyz (+pad), quaternion xyzw. Three copies near the
  M3 (0x117e2c4460, 0x117e2c86c0, 0x117efb6540): two cars or double buffers.
  `python tools/research/bonescan_read.py game/research/bonescan/base game/research/raw/bogan` lists
  each bone against the rest pose. Baseline (car parked, no mods fitted): **no bone has a scale other
  than 1**. Many quaternions differ from the bone records' (the records' rotation is not the live
  local rotation in the same convention), so rotations are compared between scans, not with the file.
- The payload now saves each match the moment it is found: in the shop the game moves and reloads the
  car, and memory read a minute later (after the whole scan) no longer held the skeleton.
- **In the mod shop, spoiler removed** (`game/research/bonescan/shop2`, `game/research/out/bonescan_shop2.txt`):
  again **no bone with a scale other than 1**. Compared with the baseline, the first shop skeleton differs
  only by animated bones (brake discs and wheels turned, fan, wipers, mirror glass); at the baseline
  `window_lf_mover` was 0.385 m down (the broken-in window). The second array in the shop is offset (it
  matches the translations' pattern shifted), probably the global matrices, and is not comparable as is.
- So this game does **not hide mod-shop parts by scaling bones to zero**, and the earlier theory that the
  black triangles are vertices on a zero-scaled bone ("BMW M3 G80" section) is unlikely. How a fitted mod
  hides the stock part is open; per-meshlet bone words (which name the one bone a meshlet belongs to)
  would let the GPU skip a hidden bone's meshlets, which may be what they are for. Not tested.
- Live swaps: according to the user (2026-12-10), after a backport archive is replaced while the game runs,
  walking away from the car and coming back brings it back from the new archive; no restart needed.
- M3 in the mod shop (2026-12-10 00:44, `game/screenshots/20261210_004420_v4.webm`, frames in
  `game/screenshots/v4/`): the car looked whole (body, rear, grille, lamps); still black wedges across the
  front door and red bars in the rear cabin, likely more thinning damage. `gta5_car_groups.py` now welds
  vertices only within each part before decimating (welding across parts let the decimator collapse
  edges over part borders). Thin triangles over 0.3 m after that: paint 149, trim_a 138, trim_b 490.
  The user judged the M3 download too poor and switched to the i8.
- **i8 on the Bogan (2026-12-10):** `import_car.py build game/custom/i8/dlc.rpf --name i8 --donor bogan`
  with all fixes so far (mod-kit parts dropped, rear doors mapped, slivers dropped, per-part welding,
  `bogan_mid` kept), then `fit_glass_windows.py` (6 windows; side glass u −6..53 -> 0.5..33.5, plane
  distance 0.10 -> 0.01 m). Installed live in place of the M3 and checked on the console.
- **i8 on the Bogan in game (2026-12-10 00:50, `game/screenshots/20261210_005004_i8bogan.webm`):** the user
  found the body much better than the M3; inside the cabin, bands meet at one point. Offline the interior
  groups look normal (`game/research/out/i8_interior.png`), and no fan of more than 6 slivers meets at one
  point in any group, so the bands are made in game. Interior geometry: model 2 geometry 3 (u8x1,
  `interior` bone 133, 17,207 vertices), plus `interior` vertices in the two weighted trim slots (model 1
  geometry 1, model 2 geometry 1).
- **Test D (live):** `tools/research/collapse_slot.py` hides model 2 geometry 3 only (positions collapsed;
  `game/research/exp/i8-noint/`). If the bands go, they are in that slot.
- **Test D result (00:52, `game/screenshots/20261210_005229_testD.webm`):** with model 2 geometry 3 hidden
  the seats were gone, and the bands were still there, meeting near the top of the windscreen. Not that
  slot. Weights of the two weighted slots are clean (every vertex sums to 255, as in stock).
- **Test E (live):** the normal i8 build with only channel 33 of the glass (model 0 geometry 9, 1,007
  vertices) rewritten in the stock bone form: lane 0 = 0x8000 | own bone, lanes 1–3 = position × 8192 +
  32768 (`tools/research/glass_boneform.py`, `game/research/exp/i8-glassbone/`). Our glass had cell-form
  lanes copied from the nearest old vertex, so many vertices share a few cells and parameters; if the
  glass shader places vertices from channel 33, they would gather on a few points, which is what a fan
  of bands looks like.
- **Test E result:** interior back, bands still meeting at one point: not the glass's channel 33. (The M3
  with all glass hidden, test C, also still had its red fan.)
- **Test F (live):** both weighted trim slots hidden (model 1 geometry 1 and model 2 geometry 1,
  `game/research/exp/i8-notrim/`).
- **Test F result (00:56, `game/screenshots/20261210_005622_testF.webm`):** with both weighted trim slots
  hidden, the fan was still there and clearer: grey bars and red paint strips about a metre long crossing
  the cabin, meeting over the roof. Not the trim slots; these triangles are not in the geometry offline.
- A skeleton scan with the car broken into (`game/research/bonescan/broken`) shows **no bone with a scale
  other than 1** in any real skeleton (the copies with odd scales are misaligned reads, not skeletons), so
  smashed windows are not hidden by collapsing their bones.
- **Test G (live):** channel 33 of every geometry rewritten in bone form (own bone, own position), nothing
  else (`tools/research/glass_boneform.py ... all`, `game/research/exp/i8-allbone/`). If the bars go, the
  cell-form lanes our new vertices copy from old ones are what misplaces them.
- **Test G result:** "still there, slightly better": channel 33 is not the main cause.
- **Test H (live):** the i8 rebuilt with `bin/openrage-cli.before-meshlet-cut` (openrage without patch 0002,
  which cuts meshlets where the bone changes), everything else the same, windows refitted
  (`game/research/exp/i8-nocut/`). The shards and bars were first reported with the 23:15 build, the
  first with 0002. `game/custom/i8/out/bogan/` now holds this build too; the build with the cut is made again by `import_car.py build` with the current `bin/openrage-cli`.
- **Test H result (01:03, `game/screenshots/20261210_010327_testH.webm`, frames in `game/screenshots/testH/`):**
  in daylight the i8 looks right from outside (body, lamps, roof); still: thin bars over the roof; grey
  boxes at the front and rear (the Bogan's plate mounts); Jason's head through the roof (the i8's roof is
  0.458 m high, the Bogan's 0.590 m, and the seat bones are the Bogan's); and **opening the driver's door
  smears the door into long flat slabs reaching back along the car**, so some of the door's vertices
  follow the door and others do not, although by channel 20 every triangle is on one bone.
- **Test I (live, `game/research/exp/i8-combo/`):** test H's build (no meshlet cut) + channel 33 in bone
  form for every geometry (test G) + seat bones lowered 0.13 m (`tools/import/move_bones.py`: local z of
  `seat_dside_f`, `seat_pside_f`, `seat_dside_r`, `seat_pside_r`; no geometry is on them).
- **Test I result:** door still smeared; the user reports **the boot opens and closes correctly**, the
  bonnet does not. The i8 source has no bonnet bone (its bonnet is on `bodyshell`/`chassis`;
  `tools/research/source_bones.py game/custom/i8/i8_hi.glb`), so it cannot open without cutting it out of
  the body by shape. `gta5_car_groups.py` now maps a source `bonnet` bone to the donor's `bonnet`, as it
  does the boot, for cars that have one.
- The M3 build of 00:22 (with the meshlet cut, so meshlet words name each meshlet's bone) opened its front
  door cleanly; tests H and I (no cut, every word 0xFFFF) smear the door. **Test J (live,
  `game/research/exp/i8-cut-combo/`):** the i8 built with the current openrage (cut), windows refitted,
  channel 33 in bone form, seat bones lowered 0.13 m.
- **Test J result (01:10, `game/screenshots/20261210_011019_testJ.webm`):** worse: clean until the door
  opens or the glass breaks, then black shards spread over the bonnet and long slabs stand off the car.
  So with the meshlet cut (J) the broken glass goes wrong; without it (H, I) the door smears. Too many
  variables changed per test since the last good state.
- **Back to the known-good build (live):** the original i8-on-Tulip archive of 2026-12-08
  (`game/ampr/i8_patched/vehicles_cars_muscle.rpf`, sha256 d21ab30b..., the one seen looking right in game)
  is back on the console as the muscle archive, to check its doors, glass and cabin; then the changes made
  since are added back one at a time. The sedan archive still holds test J.
- **Original i8 on the Tulip (01:12, `game/screenshots/20261210_011226_i8orig.webm`, frames in
  `game/screenshots/i8orig/`):** the best so far: body, cabin, boot and door opening clean. One fault: after
  getting out, a tall sheet with the cracked-glass texture rose from the rear window into the sky. With
  the M3, hiding the glass removed most sheets, and the bad frames start after a door opens or a window
  breaks. So the remaining fault is the breakable-glass system acting on our new window glass. (That
  build also writes 0xFFFF for every meshlet word.)
- **Fixed glass (live):** `tools/import/glass_to_body.py` binds every vehicle_vehglass vertex to `bodyshell`
  in place (model 0 geometry 10, 717 vertices; nothing else changed), on the original i8 Tulip archive:
  `game/custom/i8/out/tulip-fixedglass/vehicles_cars_muscle.rpf`. The windows then neither break nor roll
  down. Uploaded and checked.
- **01:15 recording (`game/screenshots/20261210_011559_fixedglass.webm`):** two cars. The Tulip (fixed-glass
  i8): Jason opened the **bonnet**, which works (the i8's bonnet lifts on the Tulip's bonnet bone, the
  Tulip's engine below); no glass sheets were seen. "Jason's Bogan" (still test J): door smears.
- The Bogan's backport was removed (`import_car.py restore --donor bogan`) so only the Tulip carries the
  i8; the game needs a restart for that.

### Webapp update and a correction (2026-12-10)

- **Correction:** patch 0002 (cut meshlets by bone) does not apply to our openrage tree, and
  `build-openrage.sh` skips a patch that does not apply without a word. No build in use cut meshlets:
  `i8_nocut` and `i8_cut` have the same meshlets in every geometry. What `bin/openrage-cli.before-meshlet-cut`
  (tests H, I) and `bin/openrage-cli` (test J, the original i8) differ in is the meshlet words of the two
  weighted trim slots: the older binary wrote each meshlet's bone (174 of 183, 217 of 226), the current one
  0xFFFF everywhere. The "cut / no cut" reading of tests H–J above is wrong; read it as "words set / 0xFFFF".
  0002 moved to `tools/patches/openrage/parked/`.
- **Webapp and pipeline:** `import_car.py build` now ends with `finish_car.py` (fixed glass via
  `glass_to_body.py`; seat bones lowered by the roof difference via `move_bones.py`), with
  `--breakable-glass` and `--keep-seats` to turn them off; the web page has both as boxes, and a
  Recordings panel (`tools/console/pull_recording.py`: list the console's latest recordings, copy one to
  `~/Videos/GTA6 mods`). Tested: a full i8-on-Tulip build (1.5 min; 717 glass vertices to `bodyshell`,
  roof 0.957 vs 0.989 m, seats down 3.2 cm), and the web server's recordings list.

## i8 from a detailed model: source and part map (2026-12-10)

- Source: "BMW i8 XS 2015" by vecarz (Sketchfab, CC BY: credit "vecarz"), unpacked to
  `game/custom/i8glb/src/` (one .glb, 15 PNGs). Opened headless with `--disable-autoexec`.
- 783 meshes, 218k triangles (190k LOD A + 27k wheels). It is split **by material, not by part**:
  body paint is one mesh (22.9k tris), trim "Coloured" one (38.9k), interior one (63.6k), engine bay one
  (41.4k), lamps one (8.4k), glass "Window" (2k) plus `red_glass` (taillight lenses), `WindowInside`
  (inner copies of the glass). Units are 1/100 m, front is −Y. Wheels are separate (4 hub empties):
  wheelbase 2.800 m, half track 0.823, hub z 0.348 above ground. Fit to the Tulip: turn 180°, ×100,
  scale 2.946/2.800 = **1.0521**, hubs to z −0.0525.
- Inside each material mesh the panels are **separate loose pieces** (1,729 in the interior alone), so
  parts are cut by piece, never through a piece. Rules (scratch script, to become an import tool):
  door = a piece wholly inside that side's door box (|x| 0.58–1.0, y −0.78..0.99, z 0.3–1.3, and
  |x| ≥ 0.66 or longer than 0.8 m; seat belts excluded); mirror = past the body side at the A-pillar;
  bonnet = wide paint/trim pieces on top of the nose (y ≥ 0.95); boot = pieces in the rear hatch box
  that lie within 8 cm of the hatch's top surface (ray cast down; this drops the luggage tub under the
  glass hatch); engine bay = the `Engine` mesh (front bay with tanks, battery, wiring).
- Result (triangles): door 11.0k + 10.8k, mirrors 2.0k + 2.0k, bonnet 6.5k, boot 8.9k, engine 41.4k,
  body 107.9k, wheels 27.4k (dropped). Renders: `game/custom/i8glb/render/` (`src_*` source,
  `parts_*` parts coloured, `only_*` one part alone).
- Part map: `tools/import/profiles/tulip.json` `part_map`.
- Hinges do not match: the Tulip's front-door hinge is at y 0.631, the i8 door's front edge at y ≈1.0;
  the Tulip's boot hinge at y −1.868, the i8 hatch's front edge at y ≈−1.09. Opened about the Tulip's
  bones, the door's front 0.37 m swings into the wing and the hatch's front 0.78 m into the cabin. The
  bonnet's hinge (y 0.686, behind its rear edge at 1.04) is fine.
- **Built and installed (2026-12-10, 02:10):** `import_car.py build <glb> --map tools/import/models/bmw_i8_vecarz.json
  --name i8glb --keep-hinges` -> `game/custom/i8glb/out/tulip/` (fits in place; door glass on the door bones,
  hatch glass on `boot_mesh`, other glass on `bodyshell`; seats 4.2 cm down). Uploaded live; the car row on the
  console matches. Offline check (`tools/research/open_parts_check.py`): every triangle on one bone; 47 triangles
  in 2.1 (underside/engine) and 11 in 2.3 with an edge over 0.8 m (up to 1.86 m), wide, not thin: probably the
  model's own floor panels, not yet looked at. Not seen in game yet.
- **Hinge move parked:** `tools/import/move_hinges.py` moves the door and boot bones to the i8's hinge lines
  (children and inverse bind kept), but the fragment's physics children store their transform relative to their
  group's bone, so openrage then refuses the fragment ("a composite's matrix is not the bind world of its child's
  bone times the child's own transform"). Next: shift those children's translations (fragment root +0x28, 0x50
  each, t at +0x10) and the bone bounds at root +0x38 back by the move. That build is kept as
  `game/custom/i8glb/out/tulip-hingemoved-broken/` (do not install). Until then the doors and hatch turn about
  the Tulip's hinges: expect the door's front to swing into the wing and the hatch's front into the cabin.
- **That build crashed the game at start (user, 2026-12-10).** The fixed-glass i8
  (`game/custom/i8/out/tulip-fixedglass/`) is back on the console (car row checked). Differences from the
  fixed-glass build worth testing one at a time: slot 2.4 filled (`int_c`, empty in every earlier build); glass
  on non-window bones in the glass slot (door bones, `boot_mesh`); budgets moved from 2.1 to 2.3/0.5; trim on
  `mirror_l/r` in model 0; much denser meshes per piece (no glTF-level merging). Not yet known which.
- **Crash, second boot:** the game also crashed with the fixed-glass i8 back in place. The console's Tulip
  archive was compared in full with `game/custom/i8/out/tulip-fixedglass/` (825 MB, every byte equal), and
  `ampr_emu.index` matches the local copy. So the second crash is not the car file; the first may not have
  been either. Suggested: full PS5 restart, then ShadowMount+, then the game.
- **Hinge move fixed offline:** `move_hinges.py` now also moves back the fragment children of groups on the
  hinge bone (root +0x20 groups, 0x70 each, bone at +0x10, children +0x1A..+0x1E; root +0x28 children,
  0x50 each, translation at +0x10) and the bounds listed by bone (root +0x38; 0x40 each, translation +0x10,
  bone hash +0x38). The stock door bounds' offsets run 0..−1 m behind the hinge, so they are bone-relative.
  openrage converts the fragment again. Bonnet hinge moved too (to the bonnet's rear edge, y 1.042, z 0.518).
- Wide long triangles (underbody panel at z −0.28, floor and sills) are now halved at the longest edge until
  no edge is over 0.8 m (120 + 19 added); 2% of each budget is kept for that. A Python error in Blender now
  fails the build (`--python-exit-code 1`; an empty part had silently emptied most slots).
- **Build `game/custom/i8glb/out/tulip/` passes the offline check** (every triangle on one bone, no edge over
  0.8 m), with doors, bonnet and boot hinged at the i8's own hinge lines: `render/open_*.png`,
  `render/closed_*.png`. Not on the console. The crashing build is kept as `out/tulip-crash1/`.
- **Third crash, after a full PS5 restart (fixed-glass i8 installed):** klog backlog: SIGBUS (signo 0xa) at 56 s,
  frame 2734, still loading (no peds or vehicles; version `930.048.020-vb_sub_story`). Coredump written to
  `devlog/system/sce_coredumps.0/PPSA38500_1796873085/`. Next test: the Tulip archive renamed on the console to
  `vehicles_cars_muscle.rpf.off` (pickup backport, index and emulator unchanged).
- **Cause of the crashes found (full klog of the next start):** the emulator failed to open
  `/app0/data/levels/americas/vehicles/vehicles_cars_sedan.rpf` (`indexed-path-missing`), and the game died
  right after (SIGBUS, general protection fault, rip `0x87fb390`, 56 s, frame 2733). The Bogan's backport had been
  deleted by `import_car.py restore`, but its entry stayed in `ampr_emu.index`; the game reads the car archives
  at about 56 s. Every /app0 file the index lists must exist. Same crash with the Tulip archive renamed to `.off`.
  The i8 builds were not the cause. Fixed: the sedan entry removed (`add_ampr_index_entry.py` takes
  `-/app0/<path>` now; the old index is `game/ampr_emu.index.with-sedan`), and `restore` drops the entry before
  it deletes the file.
- **New i8 (hinges moved) in game (2026-12-10 09:27, `~/Videos/GTA6 mods/20261210_092719_00183575.webm`):**
  doors swing from the front, bonnet works; but opening a door or the hatch throws dark (black and
  interior-coloured) slabs fanned like pages between shut and open, which stay. Test with the glass slot (0.10)
  hidden (`game/research/exp/i8glb-noglass/`): slabs still there, so not the glass. Offline every door-trim
  vertex (0.1) is on its door bone with lane-0 weight only; door cells only (front/rear door cells, as the
  door paint in 0.0, which opens cleanly); meshlet words 0xFFFF as in the old clean i8. Next test on the console:
  the same build with `--keep-hinges` (`out/tulip-keephinges/`; the hinge build stays `out/tulip/`).
- An FTP readback right after STOR can return the old bytes; wait a few seconds before checking.

## Handling, the vanishing car, and the mid model (2026-12-15)

- **Handling names cracked:** `data/vehiclehandling` field names are joaat *without* lower-casing
  (`fMass` = `0x23762435`); car names are the usual lower-case joaat. Trying GTA V's handling names and
  camel-case word pairs named 74 of 1,325 fields: mass, drag, `fGearRatios` (reverse first),
  `fGearboxMaxSpeed` (m/s), `fDriveBiasFront`, `fTorqueCurve` (rpm, 0..1 points), `fEngineInertia`, brakes,
  steering, traction, suspension per axle, fuel, damage multipliers. Unnamed but plain from their values:
  `17C18A65` (max rpm, likely; Tulip 5,650) and `81B322E1` (torque, likely; Tulip 563, Bogan 240).
  `tools/import/handling.py <car>` prints a car's handling; the web page has a Handling panel (the donor's,
  which an imported car drives with, or any car by model name). The XML has two invalid tag names
  (`Fn5:`, `5jj@`) that the reader repairs.
- **Why the car "despawns":** the build on the console (`i8/out/tulip-fixedglass`, made from the 2026-12-08
  archive) had `tulip_mid` blanked by `blank_parts` (row compared with the stock archive: changed), so the car
  was invisible from 15 m on. Later builds kept `tulip_mid` stock, which shows the stock Tulip from 15 m instead.
- **The mid model has two levels:** `tulip_mid` level 0 is drawn to 30 m (same 12/4/11 slot layout and shaders
  as `tulip_hi`, about 60% of the size), and level 1 (11/4/10 geometries, 27k vertices) from 30 m on.
  openrage exports and imports level 0 only. `tulip` (the low fragment, 1 MB) is not exported at all.
- **Fix, first half:** `import_car.py build` now writes the car into the mid model's level 0 too: a second
  Blender cut with the hi budgets scaled per slot by mid/hi stock size (×0.95), the same transplant rules, and
  fixed glass on it (`finish_car.py` runs on both fragments). Profiles carry `"mid": {"fragment": ...}`;
  `--no-mid` turns it off. The i8 rebuilt this way fits in place (3.5 min); render of the mid model looks
  right. Installed on the console 2026-12-15 (previous build kept as `i8/out/tulip-before-mid`).
  Expected in game: the i8 to 30 m, then the stock Tulip's level 1. Not yet seen in game.
- **Second half, open:** level 1 of the mid model (past 30 m). openrage pairs glTF meshes by
  `<drawable>_lod<N>_model<M>` names on import, so exporting level 1 and adding `lod1` meshes may be enough;
  not tried.
- **Banding:** offline, the build on the console had 13 meshlets with triangles over 1 m (underside and
  interior trim slots; the newer pipeline drops thin ones). No triangle fan meets at one point in any build's
  geometry, so the cabin bands are still made in game (tests D–I). Stock and built meshlets agree on every
  rule checked: record counts, local indices, list entries in range, no 16-bit wrap, at most 128 vertices and
  triangles (`game/research/` census, 2026-12-15).

## Public state of GTA VI vehicle modding (checked 2026-12-16)

Still nobody imports a new vehicle model on PS5 (or anywhere). New or changed since 2026-12-07:

- **vice-mod-menu-ps5** (github.com/Kuroosh/vice-mod-menu-ps5): an ELF payload menu for PPSA38500
  01.002.001, tested on firmware 12.20 and 13.60 (ours). It spawns 254 stock vehicles; GOT hooks, a code
  cave and a GPU overlay draw the menu. A spawner for our version, so a Tulip (our car) can be spawned on
  demand. GrandTheftMenu builds on it.
- **Save Garage** (savegarage.dev, NotHGM/save-garage, 1.63.1, 2026-12-11): a PS5 save editor that writes
  stock cars and mod-shop parts into the garage. Stock models only.
- **Blender-Tools-VI** (github.com/Nazzgy/Blender-Tools-VI, 0.9.0): read-only Blender importer for car
  fragments with LOD previews, aimed at the PC release. "Prepare Stock Copy" repackages a car's three
  fragments under a new identity and checks a temporary class registry in memory: the first public work
  toward a car under a new name, though nothing is installed or spawned.
- **vicerpf**: still Xbox 1.0.2.1 only, models export only; rebuilt archives load only with its loader,
  which turns the signature check off.
- **scripthook-vi** is listed on the awesome list as deleted in 2026-12. Keep our local copy
  (`game/shvi_ci`).

### Vice Mod Menu next to VI-Patch: no room (2026-12-16)

- Built Kuroosh's vice-mod-menu-ps5 (`third_party/`, commit ae6d9e1, in the usual payload container with
  `make -o include/natives.hpp`; its `natives/natives.json` is not in the repo). Its in-game stub is 6,112
  bytes, written at eboot +0x08F6A800, in the padding after the text segment (0x08F692DC..0x08F6C000, the
  only gap: the text has no other run of 4 KB of 0x00 or 0xCC).
- With VI-Patch running it refused ("Code-Cave belegt") and wrote nothing. `payload/cavescan` (read-only)
  shows VI-Patch's code spread over that padding: used 0x08F69380..580, 0x08F6A270..3A0, 0x08F6A400..600,
  0x08F6B880..9A0, 0x08F6BE00..EF0, 0x08F6BFA0..C000. Largest free gap: 0x08F6A600..0x08F6B880, 4,736 bytes.
  So the menu and this VI-Patch cannot run together. The menu applies VI-Patch's 60 FPS, close-game and
  weather fixes itself, so start the game without VI-Patch to use it.

## Adding a car: signature test on a loose-served archive (2026-12-16)

- The i8 shows when the Tulip is spawned with Vice Mod Menu (the user, 2026-12-16).
- A new car (next to the Tulip) needs new rows in the vehicle archive's table. openrage says the game checks a
  signature over each table when it mounts an archive, but that is not tested on PS5 for a nested archive the
  game reads as a loose file through ampr_emu.
- Test archive: `game/research/exp/sigtest/vehicles_cars_muscle.rpf` = the current i8 build with one blanked
  mod part renamed (`rpf9 rename --entry 0xea763b8a2a2d253c` (`tulip_spoiler_mu_01_hi`) `--name vimod_probe_hi`):
  same size, only the table (0x10600, 160,832 bytes) differs, so its signature is stale. `rpf9 add` refused
  this archive ("no chunk-record column"). Uploaded and checked over the table range.
- To read after a full game restart: the game starts and the Tulip shows the i8 -> stale tables are accepted on
  this route, and new rows (a new car) are possible. A crash or hang at about 56 s (when the car archives load)
  -> the signature is checked. Undo: `import_car.py install i8`.
- **Result (2026-12-16): the game crashed at start** with the stale-table archive. So the table signature is
  checked on this route too: no new rows, no new car, without turning the check off. The i8 build
  (`i8/out/tulip`) is back on the console. Next: a payload sent before the game starts (as `paint-watch`
  waits for `eboot.bin`) that patches the check out before the car archives mount at about 56 s; the check has
  to be found in the eboot first. Meanwhile a rarely seen car (`tulip2`, same archive) can be the donor.

## The i8 on the Tulip 2, the Tulip stock again (2026-12-16)

- New donor profile `tools/import/profiles/tulip2.json`: `tulip2_hi` (`hash_56828ec300a50e3e`), a two-door
  Tulip in the same archive. Slots mapped from the stock model by shader and bones: paint 1.0, door paint 0.0,
  door trim 0.1, lamps 0.2, seats and steering wheel 0.4, front lenses 0.8, rear lenses 0.9, glass 0.10, trim
  1.1 and 2.1, interior 2.2. Axles from the wheel bones (front 1.389, rear −1.357, z −0.169; wheelbase 2.746).
  Its mid model (`hash_6036e302a09fa734`) lacks slots 2.9 and 2.10; `write_mid` now leaves out an `empty=` slot
  the mid model does not have.
- Tulip 2 lamp lenses are `taillight_glass_l`, not `taillight_l_glass`: `gta5_car_groups.py` tries both.
- Bug fixed: `finish()` kept the donor's raw export per archive, so the Tulip 2 build compared the i8's roof
  with the Tulip's (seats 22 cm down instead of 10). Now one folder per fragment (`raw_<fragment>`).
- Build `game/custom/i8/out/tulip2/`: every Tulip row stock (only `tulip2_hi`, `tulip2_mid` and 297 `tulip2_*`
  mod parts changed), table unchanged. Installed 2026-12-16. Spawn `tulip2` in Vice Mod Menu (Muscle) for the
  i8; the Tulip is stock.
- **In game (2026-12-16): the i8 on the Tulip 2 shows no banding at all** (user, spawned as `tulip2` with Vice
  Mod Menu). The i8 on the Tulip built the same day with the same pipeline (`i8/out/tulip/`, own mid model,
  slivers dropped) did show banding. So the bands depend on the donor's slots, not on the import pipeline's
  thinning: the same source car is clean in the Tulip 2's slots and banded in the Tulip's (and the Bogan's).
  Not yet known which slot or property of the Tulip does it; a slot-by-slot comparison of the two builds
  (shaders, channel layouts, the slot's look values) is the next step. Use the Tulip 2 as the donor meanwhile.

## VI-Patch: 60 FPS off (2026-12-17)

- Set `60 FPS=0` in `/data/vi-patch/vipatch.txt` on the console (40 FPS stays 0, so the game runs at its stock
  cap). VI-Patch reads the file again each time GTA VI starts; a game already running keeps the patch until
  it is restarted. Undo: set the line back to `60 FPS=1`. Vice Mod Menu turns on its own 60 FPS when it
  attaches, so this does not cover sessions that use the menu.

## The i8 on a sports car: the Coquette (2026-12-17)

- Downloaded `vehicles_cars_super.rpf` (92 MB) and `vehicles_cars_sport.rpf` (370 MB) in 8 MB pieces with the
  game paused (a download during play on 2026-12-16 broke the session). 13 of the menu's sports/super cars are in
  them. Measured from their `_hi` exports against the i8 (wheelbase 2.786 m, track 1.576, length 4.59):
  Coquette 2.753 / 1.525 / 4.55, two doors, the closest; then Coquette4, Carbonizzare. Profile
  `tools/import/profiles/coquette.json` (budgets 65% / 68% of each slot, the Tulip's ratios).
- The Coquette's mid model has one slot fewer in model 0 (lenses and glass sit elsewhere), so a profile's
  `mid` can now carry its own `transplant`; mid budgets match groups to slots through both put maps.
- Its main lamp slot (0.3) stores bones in one byte and its taillight bones are 295/297, which openrage
  refused ("an index passes the 255 a byte holds"; it then wrote neither model, only the mod parts). Profile
  `bone_alias` puts taillights on the brake-light bones; the taillights then light only when braking.
  `import_car.py` now shows openrage's reason when an import fails.
- Plate bones moved 12 cm back and 9 cm up to the i8's plate; roof 0.995 vs the Coquette's 0.922, seats kept.
  Installed 2026-12-17 as `data/levels/americas/vehicles/vehicles_cars_sport.rpf` (new index entry: needs a
  game restart). The Tulip 2 i8 (`vehicles_cars_muscle.rpf`) is still installed too.
- Later the same day: `60 FPS=1` again. The user's display is 120 Hz (120 Hz output had been turned off in the
  PS5 settings, now back on); `120 Hz=1` stays on, so VI-Patch shows each 60 FPS frame on 2 refreshes.
  VI-Patch has no 120 FPS option.
- **In game (2026-12-17 00:24, `game/screenshots/coquette/`): the i8 on the Coquette looks right when shut**
  (paint, glass, lamps, roundel shape, no bands, plate in place). Opening the boot raised fans of dark slabs;
  opening the bonnet lifted the front of the body although no i8 vertex is on a bonnet bone.
- **Cause: damage cells.** The build gave each new vertex the channel-33 lanes of the nearest stock vertex,
  so 842 paint vertices sat in the Coquette's `bonnet_mesh` and `boot` cells (and glass, trim, lamps). A body
  vertex in an opening part's cell is dragged along when that part opens. (Test A showed the other direction
  is harmless: a part's vertex in a body cell still follows its own bone.)
- Fix: `tools/import/fix_cells.py`, run by `finish_car.py` on level 0 of the hi and mid models: every vertex
  in a cell owned (in the stock donor) by an opening part it is not on (bonnet, boot, doors, windows,
  bumpers, wings) gets the stock bone form (0x8000 | own bone, position). i8 on the Coquette: 12,069
  vertices freed in the hi model, 7,826 in the mid. Installed live; not yet seen in game.
- Likely also behind the old "slabs fanned like pages" on open doors and hatches (2026-12-10).
- **Bone form was the wrong fix (00:34 screenshots):** a crashed Coquette's front tore into shards (bone-form
  vertices do not crumple with the cells around them), and a second car still showed bonnet and boot slabs. The
  upload finished at 00:32 and both cars may have been loaded before it, so the slabs are not proven either way.
- `fix_cells.py` now keeps every vertex in cell form: a vertex in a cell of an opening part it is not on
  (bonnet, boot, doors, windows; not bumpers or wings, which only break off) takes the lanes of the nearest
  stock vertex in a body cell. i8 on the Coquette: 3,881 vertices in the hi model (842 paint), 1,614 in the mid.
  Installed 00:42. To read it: no Coquette left in the world before spawning, then open bonnet and boot
  before any crash.
- **00:46 screenshot, body-cell build:** the driver's door opens cleanly (no slabs). The boot still raised black
  panels: the i8 add-on has its hatch paint on the body and only the hatch's black trim on `boot`, so the trim
  alone swung up about the Coquette's boot hinge (a lid hinge, not the i8's roof-line hatch hinge). Profile
  alias `boot -> bodyshell`: the hatch stays shut as one piece. Installed 00:49.

### Online check: other projects and opening parts (2026-12-17)

- Nobody public writes GTA VI vehicle fragments into the running game; no source mentions the damage channel
  (33) or cells. Useful pointers: GTA6-Asset-Info's model notes (a separate `drawskinnedrigidmeshlets`
  technique exists; vehicles have CPU-written per-part GPU buffers), 6to5m `src/model/decode.rs` (16-bit bone
  palettes; its exported doors stay shut), rpf9-explorer (fragment child drawables). GTA V counterpart of
  channel 33: the `vehicle_damage_locals` shaders read a per-vertex damage mask (IgnoreDamageLimits mod).
- Checked against our build: blend indices are skeleton indices (measured on 12 cars, 2026-12-09); only 6
  vertices of the i8-on-Coquette have a bone-form channel 33 naming another bone (shock and indicator slots);
  every meshlet word is 0xFFFF where stock names the bone. Still open: whether the rigid-meshlet path needs the
  per-meshlet bone words for opening parts.

## The detailed i8 (vecarz) on the Coquette (2026-12-17)

- `model_car_groups.py` now maps its Tulip bone names onto the donor's (profile `model_bone_alias`, case,
  a missing `_mesh` child, lens-bone spelling): on the Coquette `boot_mesh -> boot`, `Interior -> interior`,
  taillights -> brake lights. `build_model` passes the donor glTF and alias; the mid model takes the profile's
  `mid.model_transplant`.
- Coquette profile: `model_budgets` (65% / 68% of each slot), `model_transplant` (int_c in 2.3), hinge bones.
  Build `game/custom/i8glb/out/coquette/`: fits in place; doors, bonnet and hatch hinges moved to the i8's
  (doors y 0.946, hatch y -0.980 z 0.874, bonnet y 0.984 z 0.585); damage cells fixed (2,933 + 1,712
  vertices); `open_parts_check.py`: every triangle on one bone, no slivers. Installed 01:01; not yet seen.

## The BMW roundel: the donor's badge texture (2026-12-17)

- Car textures are not in the car archives. Materials name each texture by a 64-bit key
  (`hash64(lower-case name)`), streamed from texture packs: vehicles use `data/ttdb/vehicles/ttdb_vehicles.ttpf`
  (554 MB, 776 textures; read with `openrage-cli ttpf info/export/replace`) and two "loose" packs of 6.5 and
  6.9 GB. Fetched in 8 MB pieces with the game paused (40 s).
- The Coquette's badges (slot 1.3, front and rear on the centre line; 2.4 on the steering wheel) read
  `texture_slot_0` = `hash_FCBEC225D863C67D`, index 759 of `ttdb_vehicles.ttpf`: a 512x256 BC1 emblem sheet
  (two crossed-flag emblems, the COQUETTE script), opaque. TEXCOORD_0 addresses it directly (glTF frame).
- vecarz badges: material `BadgeB`, one mesh of 494 triangles (roundels front, rear and steering wheel, i/8,
  eDrive, wheel caps). **The image embedded in the .glb is upside down compared with the loose PNGs that came
  with it**; UVs match the embedded one (roundel = disc at (0.25, 0.75)).
- Pipeline: map role `badge`; `model_car_groups.py` keeps badge triangles with their UVs (roundels only,
  no wheel caps; front on `bonnet_mesh`, steering wheel on `steeringwheel`); `transplant_groups.py ownuv=1.3:
  0.5,1,0,0` puts them in the left half; `tools/import/badge_texture.py` makes the 512x256 image from the
  embedded atlas; `ttpf replace '#759'` writes a pack of the same size (554,217,472 bytes, so the ampr index
  entry stays). Both uploaded 01:21: the car archive and the pack as a backport at
  `data/ttdb/vehicles/ttdb_vehicles.ttpf`. Untested: whether the game takes a changed texture pack.
  Undo: delete that backport file.
- **In game 01:27 (`game/screenshots/coquette/20261217_0127*`):** the BMW roundel shows (front, steering
  wheel): the game takes a changed `ttdb_vehicles.ttpf` (same size) served as a backport, with no crash and no
  other car affected that was seen. Doors and bonnet open as whole panels. The remaining fault, which the user
  calls the banding: the rear hatch, opened, raises fans of black sheets above the roof.
- Profile `model_bone_alias` now also `boot -> bodyshell`, `boot_mesh -> bodyshell`: the hatch stays shut,
  as on the add-on build. Installed 01:30. Why the hatch fans while the doors and bonnet do not is still open:
  the hatch is long (1.2 m) and mostly black glass, and the Coquette's lid opens far, but a rigid part would
  not fan; partial weights, the damage cells of the boot, and the boot's physics child are the suspects.

## The GPU hang on firmware 12.70: read from the code (2026-12-22)

Nothing in this section has been run on a console yet. Reports from a 12.70 console with a backported game:
stock cars from a patched archive draw; any rebuilt geometry hangs the GPU, the Tulip's own paint included
(first 60% of its triangles); moved vertices with the stock triangles were not tried there.

- **Suspect 1, stale ray tracing data (fixed).** The game ships ray tracing structures for its models and finds
  one by a key: a fold of the geometries' words at +0x30 (openrage `gta6/accel/select.rs`). openrage's writer
  leaves that word as read, so a rebuilt model still finds the stock car's structure. The structure's checksum
  covers the triangle and vertex counts, which no longer fit. An edit that only moves vertices keeps the counts,
  which fits the flat-roof Tulip working. That vehicles ship such structures, and that 12.70 handles the mismatch
  worse than 13.60, is **inferred**: no game files were at hand. Patch 0004 clears bit 0x20 (the ray tracer's
  phase) in the render mask of every model of a drawable whose counts change. Cost: a rebuilt car is
  missing from ray traced reflections and light.
- **Suspect 2, meshlets culled whole (test build only).** The PS5's GPU is of AMD's GFX10 generation, where a
  primitive shader that culls every triangle can hang the GPU (Mesa: `has_ngg_fully_culled_bug`, "HW workaround
  for a GPU hang with 100% culling on GFX10"). Stock meshlets carry normal cones that let the game skip them
  first; openrage writes none. Against it: two thirds of stock meshlets have no cone either. `--anchor` gives each
  meshlet its largest triangle once more, facing the other way.
- **Checked, no fault found:** meshlet limits, index and vertex offsets, stream layout, bounding spheres, buffer
  placement, the per-geometry table's ranges.
- **Emulator:** the build with the debug log imports `gmtime_r` and `strftime`; the build without it does not.
  That fits the `PRX_NOT_RESOLVED_FUNCTION` crash in `ampr_log_writer`. Which of the log build's extra imports
  12.70 lacks was not established. `build-ampr-emu.sh` now builds without the log.
- `tools/research/control_build.py` makes four versions of the Tulip's own paint that differ in one thing each.

### Console log and a byte comparison (2026-12-22, evening)

- **Suspect 1 is out:** the control build `off` (the Tulip's own paint, taken from the ray tracer) hangs the GPU
  on 12.70 all the same: spawned 22:21:29, `GC_IOCTL_DUMP` 22:21:35, DB, CB, GE, SPI, PA and SX busy. A Phoenix from the
  same archive drew.
- **Found: the writer cleared the bone bits of the index data's first word** (bits 16 to 29). On all 79 geometries of
  the stock Tulip's hi and mid fragments: bit 29 clear, bit 17 is set exactly where channel 20 holds one u16 per
  vertex (code 0x39) and clear for bytes (0x3E) and for weighted vertices; bit 29 set exactly where there is no
  channel 20, and bits 17 to 28 are then the one bone of the whole geometry. **measured**
- So the game was told to read u16 bone numbers as bytes (Tulip 1.0, 0.1, 0.10; the mid's 1.1 too), and blend
  indices the geometry does not have (the emptied slots, whose meshlet words also said 0xFFFF). It fits the parts
  left behind and stretched triangles of 2026-12-09 and 12-10, which were in the u16 slots, while the door paint in
  0.0 (bytes) opened cleanly. **inferred**
- Fix: openrage patch 0005 keeps the bits as read and gives each meshlet of a one-bone geometry that bone.
  `check_build.py` now refuses a build without it. The control build with and without the fix differs in **one
  byte** (0 to 2 in that word). Not yet run on a console; that this causes the hang is **inferred**.

### 2026-12-22, second round: patch 0005 still hangs; normal cones are next

- In game: an M340i built with patch 0005 hung the GPU 2 s after the spawn, same signature as before.
- Stock Tulip hi: 389 of 1139 meshlets state a normal cone (record word 3, bits 14-30). They are the ones whose
  triangles can all face away from one view, with 1 to 2 exceptions. openrage wrote none: in the rebuilt control 111
  of 128 meshlets can face away whole and state no cone.
- Encoding: octahedral axis, 6 bits each at bits 14 and 20 (`31 + 31x`); bits 26-30 are `31 - (c >> 2)` with
  `c = ceil(127 sin) + 1`; 0 is no cone. Our encoder agrees with stock on which meshlets have one in 387 of 389 cases
  (2 missed, 1 extra), 152 of them bit for bit.
- **Inferred, not proven:** a meshlet that is culled whole after it was launched may hang this GPU generation, and the
  cone is what lets the game skip it earlier. Mesa carries a workaround for a hang on fully culled NGG subgroups.
- Fix: openrage patch 0006. `VIMOD_CONES=off` leaves the cones out. `check_build.py` rejects a build without them.
- Ruled out: the counts next to the index buffer pointer and in the vertex declaration match the data in stock and in
  the rebuilt control.

### 2026-12-23, third round: cones do not fix it; the bone lists were wrong

- In game (firmware 12.70, archive on the console checked by SHA-256): the M340i with patch 0006 hung the GPU 2 s
  after the spawn. Note that rebuilt cars without 0005 to 0007 drew on 13.60, so the console or the backported
  graphics libraries tolerate less here. **Inferred.**
- **One bone mask per geometry.** A model's +0x28 points at one 144-byte bit mask for each geometry (where the byte at
  +0x31 has bits 0x30), not one for the model. In stock each holds exactly the bones the geometry's vertices use, and
  bone 0: Tulip hi 27 of 27, mid 51 of 52, Phoenix hi 31 of 31, Dominator hi 27 of 29, none lacking a bone.
  This corrects docs/vehicle-format.md. In our M340i 9 of 27 geometries used bones their mask lacked.
- **Per-meshlet bone words follow the vertex list with no gap**, also where its entry count is odd: 340 of 340 meshlets
  agree with their vertices read so, 244 of 340 from the next whole word. openrage wrote them from the next whole word,
  which shifts them by one. The buffer is still sized as if both lists were padded.
- Rigid geometries (one bone a vertex, no weights) got 0xFFFF in every rebuilt meshlet; they now name the bone.
- **The key word (+0x30):** the low 9 bits are 0 on 26 of 27 Tulip geometries and 256 on the other, so they look like
  flags; `newkey` overwrote them. It now keeps them. Vehicle Forge gives every rebuilt geometry a new word there; all
  our console tests so far kept the stock one.
- Fix: openrage patch 0007, `tools/import/fix_bone_masks.py` (last step of `finish_car.py`), checks in `check_build.py`,
  which now also fails when openrage did not take the model back.
- Not explained: the first control build's mask had extra bones but lacked none, and its entry count was even. Its known
  faults were the u16 bone form (0005), the cones and the key word.

### 2026-12-23, fourth round: the vertex reuse window

- In game (12.70), one archive, spawned in this order: a Phoenix with its roof flattened (vertices moved, stock
  meshlets) **drew**, so the game reads the served file; a Dominator whose paint slot held the same vertices and the same
  30,297 triangles, only cut into meshlets again by openrage, **hung the GPU** 4 s after the spawn.
- **Measured:** with the vertices of a meshlet numbered in the order its triangles place them, no triangle of 4,244 stock
  meshlets (Tulip hi and mid, Phoenix hi, Dominator hi) names a vertex more than **31** places before the last one placed.
  Where an older vertex is needed the list holds it a second time (148 of the Dominator slot's 239 meshlets do so).
  That is a 32-entry first-in first-out vertex reuse buffer.
- openrage reused any of a meshlet's 128 vertices: up to 100 back in that Dominator, 125 in the M340i, 107 in the first
  control build, whose only faulty geometry is the rebuilt one (80 meshlets). Every build that hung breaks the rule.
- **Inferred:** the GPU makes a new vertex for one it no longer keeps, so the subgroup gets more vertices than its
  meshlet record says, and the geometry engine stalls. Why such builds drew on 13.60 is not known.
- Fix: openrage patch 0008 places a vertex again when it is out of reach, and orders a meshlet's triangles so that this is
  rare (7 repeats in the Dominator slot). `check_build.py` rejects builds that break the rule. The `--anchor` experiment is
  removed.
- **In game (12.70, 2026-12-23): fixed.** The M340i on the Tulip, built with patches 0004 to 0008 and `--rt newkey`,
  draws and drives; the log has no GPU hang. Left to do: parts missing or on the wrong bone, plate, wheels.

## 2026-12-23: M340i, second build (`m340i_v6`): own wheels, plate, far model

Seen in game with v5: the Tulip's wheels, holes in doors and sills, the plate floating behind the car, and the
Tulip coming back past about 30 m. Causes and fixes (steps in `tools/import/visible_cut/README.md`):

- Hidden engine parts used the donor's budget: cut again from the visible triangles only.
- The plate had no anchor (this car's plate panel is on bone `extra_1`). Moving `plate_r` alone made the fragment
  unreadable to openrage: the bone is a physics group. `move_bones.py` now moves the inverse bind and the
  physics children with it.
- The far model is a fragment of its own (`tulip`) and was still stock. It now holds the BMW, wheels included.
- The hi and mid models have no wheels; the game draws the donor's at the wheel bones with the sizes in the
  archive's registry. The BMW's are geometry on `wheel_*`, and `registry_patch.py` makes the donor's 6 cm wide.
  That the registry's width scales the drawn wheel is read from the data, not yet seen in game.
- A part must fit its old index data as well as its counts: triangle order decides it (`reord.py`).

**In game (12.70):** draws and drives, no GPU hang. The BMW's wheels turn and steer and the Tulip's do not show.

## 2026-12-23: M340i, third build (`m340i_v7`): lamps, second mid level, doors, boot

Seen in game with v6: every lamp dead, trim like chrome, the driver's door 15 cm off its opening, the plate and pieces
of lamp left behind when the boot opens, clear tail lamps close by, light blue cabin, and the striped Tulip past about
30 m with broken parts in between. **Measured** in the files; what each one does in game is **inferred**:

- **The mid model's level 1 was still stock.** `tulip_mid` has two levels and only level 0 was replaced. The game
  changes level per model (0, 1, 2), so at about 30 m the car was part BMW and part Tulip. openrage exported only the
  first level; patch 0010 (`VIMOD_EVERY_LOD=1`) exports all of them.
- **Lamps.** Slot 0.3 holds bulbs (COLOR_1 about 0, 0, 0) and housings (0, .5, .5, .25). v6 gave nearly every lamp
  the housing's look. Its headlights also had damage lanes of the rear lamps' cells, the indicator bones had no
  geometry, and the lamp bones were still at the Tulip's places.
- **Channel 33, bone form, decoded:** lane 0 = 0x8000 | the vertex's bone, lanes 1 to 3 = position * 8192 + 32768.
  Every stock headlight, indicator and headlight glass vertex of the Tulip's mid model fits exactly. `lamp_lanes.py`.
- **The skeleton holds each bone's local transform twice:** in the bone records and at skeleton +0x38 (0x40 bytes a
  bone: three rows of rotation, then the translation, whose w is the bone's hash). In stock the two agree on all 306
  bones. `move_hinges.py` wrote only the first, so an opened door shut at the donor's hinge. It and `move_bones.py`
  now write both.
- **Plate:** `plate_r` is a child of `bumper_r`. `swap_bones.py` lets it trade names with `boot_breakin`, a child of
  `boot`. A physics group must name its bone by both index (+0x10) and hash (+0x08), or openrage refuses the file.
- **Materials** come from the last lane of COLOR_0 (a material number) and of COLOR_1 (about .6 is chrome or painted
  metal, .25 is not metal). The window frame v6 took its trim from is chrome; v7 takes it from the wiper arm.

**In game:** it stays a BMW at every distance and the driver's door shuts flush. Lamps still dead (other cars' lit),
trim still chrome, and after a knock a second wheel in the front wheels, black shards at the open door and a painted
boot lid that stays shut while its lamps and plate lift.

## 2026-12-23: M340i, fourth build (`m340i_v8`): materials, damage lanes, places

**Measured** in the files, **inferred** for what it does in game:

- **COLOR_0's last lane is a material number** shared by all 16 cars of the archive (table in vehicle-format.md
  section 4). v7's lamps had 7, black plastic. The registry's glow points of every car lie on material 23. v7's "black"
  trim had 8, the wiper's metal, which is chrome on the Tulip. The bronze rims of v5 to v7 had 15, exhaust steel.
- **Damage lanes again:** `fix_cells.py` had left up to a quarter of some doors' vertices in other parts' cells, and
  the wheels, lamps and far model's wheels in cells where stock uses the bone form. It is rewritten: a slot, bone or
  part takes the form stock gives it, and cell vertices go to the nearest stock vertex of the same part.
  `lamp_lanes.py` is no longer needed.
- **Places nobody had moved:** exhaust smoke (19 cm out from the tips), door handles, boot latch, and the glow points,
  which were up to 9 cm off the lamps. `place_bones.py` with `visible_cut/places.json`.
- **Far model:** its body is one closed skin on `chassis` but its side glass was on the doors. The glass is on `chassis` too.
- **`check_build.py`** now tests lanes, both bone tables, hinges, handles, exhausts, lamp and trim materials, and glow
  points. It reports 57, 116 and 13 problems on v7's three models and none on v8's.

Known limits: the bonnet does not open; the lamps on the boot lid stay unlit, since no lamp bone hangs on the boot; the
wipers do not move.

## The stock cars measured, and other tools' Enhanced add-ons (2026-12-23)

- `copy_cars.py` copied 12 car archives from the console (3.9 GB) and `measure_cars.py` measured their 101 cars.
  Archive names found by hash since: `vehicles_cars_off-road`, `vehicles_cars_hyper`, `_classic`, `_convertible`,
  `_electric`, `_custom`, and `vehicles_flyers`, `_farm`, `_fire`, `_coastguard`, `_construction`, `_bus`. One
  between sport and super (`0x6416085843bfe849`, 177,652,752 bytes) has no name yet.
- Near models hold 102,000 to 207,000 triangles. The '72 Tulip (134,725) is among the smaller; the four-door cars with
  most room and door slots of their own are impaler6, aleutian, intruder, allander, baller8, gresleyxt and vstr.
- Four of six downloaded add-ons (all for GTA V Enhanced) were refused: "GrcInstanceDataG9.params: the block is
  not the one its buffers ... lay out". Patch 0011 reads them; it matters only for writing them back, which we
  never do.
- A tuning add-on can keep body panels in its mod archive (`*_mods.rpf`): one M5 has its front fenders and rear
  quarter panels only there. They have to be added to the body before it is cut.
**In game:** loads and drives, headlights and indicators work. A small bump opens a gap behind the front doors and
shifts the boot lid; the right wheels show the Tulip's and cut through them when steering; the rear lamps are one small
dot; the car looks rough.

## 2026-12-23: M340i, fifth build (`m340i_v9`): the damage grid, wheels, lamp sections

- **The gap was the moved hinges.** Cells hang on a part's bone at the donor's place, so front doors (15 cm), boot
  (10 cm) and rear doors (4 cm) jumped by what `move_hinges.py` had moved them. Now the front doors keep the BMW's
  hinge and use the bone form (they don't dent); the rear doors and the boot keep the Tulip's hinge and dent.
- **The rough dents were our lanes.** v8 gave each vertex the lanes of the nearest stock vertex, up to 59 cm away. The
  grid can be solved from the stock vertices (vehicle-format.md section 6), so every vertex now gets its own place.
- **Right wheels** faced right in the file; the game turns them itself.
- **Rear lamps** were each on one section. The tail lamp is now on the middle one, the brake lamps on both of theirs,
  with their own glass, and the glow points sit on the fender lamps instead of the lid's dark ones.
- **Rough paint:** the thinning kept the shape and let the normals go (visible_cut/README.md). The cabin gets the
  trim slots' spare room: 5.7 mm off before, 2.0 mm now.
- **`check_build.py`** tests jumps, dents, wheel facing and lamp sections, and finds all four faults on v8.
  Displacing the solved grid by a made-up dent draws v8's door gap and boot as in the photos, and leaves v9 whole.

Known limits: as v8's, and the front doors do not dent.

**In game:** loads and drives; doors, boot and paint hold together and dent well. The wheels flash between silver and
black as they turn, the right ones show the Tulip's rims, and from behind only two red dots light.

## 2026-12-23: M340i, sixth build (`m340i_v10`): wheel tangents, rear lamps

- **The flashing wheels.** Every vertex of a finish has the same texcoords, so the normal map gives the whole wheel one
  leaning normal, in a tangent frame that was built from a fixed axis: as the wheel turns, all of it swings from facing
  the light to facing away. **inferred** Stock parts without artwork of their own sit on one plain spot of the
  texture (0.0025, 0.9935 on the trim texture and 0.0005, 0.9996 on the paint's: tens of thousands of cm2 in every
  material), **measured**; ours sat on other parts' edges. Now they use that spot, and the wheels' tangents run round
  the axle in channel 4 and, after the import, in channel 9 (`wheel_tangents.py`).
- **The Tulip's rims on the right** were our own doing: `flip.py` had turned 15 to 17 of the 24 triangles of the dark
  disc behind the spokes, since the right wheels lie facing the car in the file. **measured**
- **The game draws the donor's wheel at full width** whatever `registry_patch.py --wheel-width` wrote. Its sidewall hid
  the BMW's rim lip and cut the spokes short. **in game** (photos) The build now has no tyre of its own and a rim that
  stands clear of the donor's.
- **The red dots were the reversing lights**: they are at the registry's glow points 3 and 4, seen through the red lens.
  Standing still, the brake button reverses. Their bones had no geometry, and `check_build.py` had only noted it.
- **Lamps on the boot lid.** All of the Tulip's rear lamps hang on `bumper_r`. `swap_bones.py` now gives `taillight_l`
  and `brakelight_l` to free bones of the lid and `taillight_r`, `brakelight_r` and both indicators to free bones of the
  chassis, so the lid's lamps are real lamps and none hangs on a bumper that is no longer there. The bumper's reflectors
  became the reversing lamps. Each brake lamp has faces on both of its sections, each tail lamp on the middle one.
- **`check_build.py`** tests second tangents, which way each material of a wheel faces, and that every rear lamp glows.
  It finds 12 and 24 problems on v9's two near models and none on v10's.

Known limits: as v9's. If the game uses the tail lamps as turn signals, the lid's follow the left one and the fenders'
the right one.

**In game:** the wheels keep their color at every angle and both sides show the BMW's rims; the plate stays on the lid;
headlights and reversing lamps light over their whole surface. Tail, brake and turn lamps are dots again, the wheels look
solid behind the spokes, and the plate light is a hard spot.

## 2026-12-23: M340i, seventh build (`m340i_v11`): lamps back on their bones, open wheels (not tested in game yet)

- **Swapped lamps go dark.** The lamps that were dots are exactly those whose names `swap_bones.py` had moved; every lamp
  on its own bone glows, in v10 and in the photos of v8 and v9. **in game** The light goes by the bone's index
  (**inferred**). All lamps are back on the donor's bones, the lid's strips included, so with the lid open they stay
  where the closed lid was. `check_build.py` now fails a build with a moved lamp bone.
- That only the middle section of a lamp lights, as v9's and v10's notes assumed, was wrong.
- **Open wheels.** Behind the spokes there was only a dark disc. In front of it now sit a brake disc on the wheel's bone
  and the car's own caliper on `caliper_*`, which does not turn with the wheel.
- **Plate light.** Its glow point lay 7 cm above the plate's middle, on the plate's very edge. The donor's is 9 cm above
  and a little away from the plate; it now sits 10 cm above and 4 cm out.

## 2026-12-23: wheels that hide the donor's (`rims.py`, `m340i_v12`; not tested in game yet)

- **In game (`m340i_intruder`):** the donor's five spokes came through the flat dark disc behind the BMW's, up to the hub, where
  the two cut into each other. The Tulip's steel wheel did the same on v10 and was taken for a solid look.
- The far models carry the donor's wheel, which gives its depth: the Tulip's and the Dominator Classic's hub stands .11 m out of
  the bone and their trim ring .121 to .124 at radius .20 to .24; on the Intruder, V-STR and Dorado only the rim edge (.11 to .128)
  can be read, since their far wheels have a flat dark middle. **measured** Of the Intruder's spokes the photos say that they lie
  between the BMW spokes' backs and fronts, so more than .09 and less than .13 at the hub.
- `rims.py` puts a dark dish outside all of that and the BMW's rim outside the dish; the spokes move out 2 cm at the hub, and a
  smooth ring of 64 steps covers the rim's edge, which has 40 in the source and looked cornered in the photos. Normals of the dish and
  the brake disc lean in, so they shade like a hollow at every turn of the wheel.
- **The wheels themselves are in `data/levels/americas/vehicles/vehicles_wheels.rpf`**: nested `0xa82304007614c489`, 797,232,656 bytes
  at 201,012,267,184 of `levels_concat.rpf`. The name was found by hash, as were `_trailers`, `_trains`, `_police` and `_quads` beside it.
  `copy_cars.py wheels` copies it. Not read yet; if a wheel can be replaced there like a car, nothing has to be hidden any more.

## Can an import carry its own textures? (2026-12-23, read from files, not run on 12.70)

- **No signed table is involved.** The texture packs are loose files under `data/ttdb`, not entries of an archive. On the
  PS5 a pack is a bare `ETPF` file: a directory and the tiled pixels, no row table and no checksum that openrage's
  reader knows of. `ttpf replace` writes a 2D texture over its own bytes, so the size stays and ampr_emu's index, which
  already lists `/app0/data/ttdb/vehicles/ttdb_vehicles.ttpf`, stays as well. It is the backport route of the car
  archives, and the Coquette's roundel (2026-12-17) came through it. Still to be seen on a 12.70 console.
- **A PS5 pack takes only the same size, format and mips.** openrage refuses anything else there.
- **What a car has to itself.** Over the muscle archive's models (1,158 names, 144 textures), most textures are shared
  by many cars, but the '72 Tulip has a pair no other model of the archive names: `hash_FF02811CDB0B9317`
  (`texture_slot_0` and `_8`, color) and `hash_C03C89519A1EE1BF` (`texture_slot_13` and `_21`, by its place the normal
  map). They are on its badge material, shader `4AA38282`, geometries 0.2 and 1.2 of the hi and mid models. Pixels put
  there show on that car alone, as far as this archive goes; the other car archives were not searched.
- So the plan: pack the import's badges, grille and trim detail into that pair, with geometry on the badge material
  keeping its own UVs (`ownuv=`). How much fits depends on the pair's size, which only the pack tells.
- Not known: whether the paint's normal map, which is shared, can be pointed at the private one by changing the key in
  the model's material. Never write over a shared texture: it changes every car that uses it.

## Which textures are a car's own (2026-12-23, read from files; the patched pack is not tested in game yet)

- **measured** `ttdb_vehicles.ttpf` holds 776 textures. The models of the 14 car archives name 393 of them; the other 383 may belong to
  trucks and vans, which were not searched, so they are not free. `ttpf replace '#703'` changed one block of 0.35 MB and nothing else.
- Textures that only one of the cars we replace names (number in the pack, key, size, format):

| Car | Color | Normal map | Badge geometry, hi model |
|---|---|---|---|
| Intruder | none (shared `791610A0630895EB`) | 703 `E9FA232CB9475BF9` 512x512 BC5 | 1.5, 2.3 |
| Intruder, key logo, cut out by alpha | 367 `81550270D680B0EB` 256x128 BC7 | 47 `0F951109D41AB117` 256x128 BC5 | 2.10 (8 vertices) |
| V-STR | 649 `D835D0C9840C3DF4` 512x256 BC1 | 433 `95361FF96F943A5A` 512x256 BC5 | 1.3, 2.2 (1.5 and 2.6 without the color) |
| FR36 | 666 `DBCFA8D3296EA021` 512x512 BC7 | 127 `2B412DD462C25CAB` 512x512 BC5 | 1.2, 2.2 |
| Dorado | 173 `3BDAF42AB0F62775` 512x512 BC1 | 66 `163910EDF2DE41AB` 512x512 BC5 | 1.5, 2.5 (0.2, 1.2 and 2.2 without the color) |
| '72 Tulip | 769 `FF02811CDB0B9317` 1024x512 BC7 | 578 `C03C89519A1EE1BF` 1024x512 BC5 | 0.2, 1.2 |

  The Dominator Classic shares its badges with the Dominator Buggy; only sheets for dirt and the cabin are its own.
- **measured** The badge material is the body's (`4AA38282`) with another normal map in slots 13 and, on some, 21. The map is read with
  TEXCOORD_0; the tangent runs along u, and its sign makes the bitangent run along v, down the image. x is right and y down, 0.5 flat:
  raised letters have low green on their upper edges and low red on their left ones. `transplant_groups.py ownuv=` now makes such tangents.
- **A badge slot takes no wheels.** Its bone numbers are bytes, and the front wheels' bones are past 255 on the Intruder, V-STR and Dorado
  (`channel 20 is not written`). So the emblem goes there, and brake discs keep a plain finish.
- `atlas.py` draws the textures `donor.json` lists, `texture_pack.py` installs the pack and takes it off again.

## What the cut loses is pictures, not shape (2026-12-23, previews and a test import; not tested in game yet)

- **measured** On the M340i for the Intruder the hi model keeps the shape within 0.6 mm outside and 1.5 mm in the cabin, the mid model within
  1.4 and 4.7 mm at 15 to 30 m. A normal map baked from the full model would show nothing more. What did get lost are the download's own
  textures: every part had become one plain finish.
- **Screens** (hi model): the Intruder's key logo is a cut-out decal with a color texture of its own (367, normal 47), 8 vertices and 4 triangles,
  so two rectangles. They now carry the speedometer and the middle screen, 256x64 pixels each (`atlas.py`). They are lit like any
  part and do not glow by themselves, as far as is known.
- **Grille mesh** (hi and mid): the game's grille material (`4D2B05E7` with `674EDD878E06F8BE`, number 291) is a honeycomb cut out by alpha that
  repeats 34 times a metre on the Intruder. The BMW's lower grilles, flat black panels until now, use it at 18 a metre, with the old panel
  12 mm behind as the dark back. This needs no change to the texture pack. `transplant_groups.py tileuv=` keeps UVs that repeat.
- Texture numbers are finest near 0, so a repeating part's UVs are moved by whole tiles to lie round it.
- **The other cars**, test imports of all these slots fit in place (V-STR, FR36, Dorado):

| Slot | Shows now |
|---|---|
| V-STR 1.3, texture 649 and 433 | BMW emblems front, rear and wheel, M5 and competition badges, head rests, speedometer, middle screen |
| FR36 1.2, texture 666 and 127 | the crest on the bonnet (the color texture is a packed mask there, so no colors); "M8 competition" is cut as chrome and gloss parts |
| Dorado 1.5, texture 173 and 66 | dials, display between them, radio, clock, climate |
| Dominator Classic | no texture of its own; the grille mesh only |

- **measured** Number 120 in COLOR_0's third lane (of 255) draws a badge slot with its color texture, 121 as chrome.
- **measured** The honeycomb grille is also the FR36's 1.7 and the Dominator Classic's 1.7.
- **measured** One pack with all nine textures differs from the stock pack in nine places and nowhere else, 1.7 MB in all.
- `PLAIN=1 cut.py` leaves out the emblem and screen slots, for a build that does not need the changed pack.
- The material's `texture_slot_0` is a color where the texture is sRGB (badges, decals) and a packed mask where it is not (grille).

## 2026-12-23: four more cars (not tested in game yet)

| Archive | Stock car | Import | Build |
|---|---|---|---|
| sedan | Intruder, V-STR | BMW M340i, BMW M5 2021 | `sedan_bmws` |
| coupe | FR36 | BMW M8 Mansory | `m8_fr36` |
| suv | Dorado | Toyota Land Cruiser 200 | `toyota_dorado` |
| muscle | Dominator Classic | BMW M4 G82 | `m4_dominator` |

- The console uses one patched copy per archive, so the two sedans are in one file, and the '72 Tulip is stock again in the M4's.
- On the V-STR and the Dominator Classic the lamps on the boot lid are red glass without light: the donor has no lamp that opens with the lid.
- **A false pointer.** openrage refused to write the FR36 because "another object's pointer aims into the buffer's bytes". The eight bytes were a
  name's hash followed by zeros. Real pointers are multiples of 8, so patch 0012 counts only those.
- **Check results.** Every row fits in place, `check_build.py` reports no problems at hi, mid and far for all five, and the table's signature still matches.
- **Texture coordinates have a range.** Slots with 16-bit coordinates hold only about -4 to 4. The Toyota's tiled trim went to 5.12 and the row was
  refused, so `transplant_groups.py` now moves such pieces back by whole tiles.
- **Moved hinges.** Where an import's door or lid starts more than 12 cm from the donor's, the bone moves with it (`hinges` in donor.json). The part opens
  in the right place but no longer dents: front doors and boot of the M4, boot of the M8 and of the Toyota.
- **LED tail lamps.** The Dorado and the Dominator Classic use material number 23 for the tail lamps, not 11. With the wrong one they stay dark (`led` in donor.json).
- **Glow points sit on lamps both near models have.** A point placed on a detail only the hi model has floats in the mid model.
- **The M5's cabin is in a mod part.** `arch_1a` holds its dashboard, carpet, floor and underbody; without it the driver looks through to the road.

## 2026-12-23: the five cars with badges and screens (not tested in game yet)

Same archives, own names: `sedan_bmws_pics`, `m8_fr36_pics`, `toyota_dorado_pics`, `m4_dominator_pics`. They need the shared texture pack
(`texture_pack.py install bmw_textures`); without it badges and screens show scraps of the donor's lettering. `check_build.py` finds no problems.

- **Boot lids dent again.** The lids of the M8, M4 and Land Cruiser stay on the donor's hinge (31, 15 and 23 cm in front of the lid), so they use the
  boot's damage cells. Drawn open at 60 to 80 degrees they stand higher than they should, but nothing cuts through. The plain builds have the moved hinge.
- **A moved hinge can't be made to dent by other lanes.** The jump is the hinge's own shift and doesn't depend on the place in the cell.
- **The lid lamps of the V-STR and the Dominator Classic stay dark.** Their lamps hang on the body. A lamp glows by its bone's stock number, so it would
  need a new parent with the same number. Subtrees are stored as ranges (+0x4C, +0x4E of the bone record): the V-STR's lamps come before its boot, and on the
  Dominator Classic the range would take `boot_lock` along. Only the console could tell whether the game accepts that. **not tried**
- **Texture coordinates again:** the first fix missed looks that differ per vertex; `transplant_groups.py` now wraps every coordinate past 3.9 as it is written.
- **M5:** `ONE_FINISH` takes its trim error from 1.58 to 1.03 mm in the mid model.

## 2026-12-23: `sedan_bmws` in game, and what its faults were

Tested on the console: both cars load, drive, dent, open and lose their bumpers. What was wrong, with causes read from the files and the photos:

- **The driver's head came through the roof.** The base (far) fragment holds every bone's rest place a second time: fragment +0xA0 points to the rig,
  whose +0x20 is a table (count: u16 at +0x28) of 0x30 bytes per bone: links (u16 at +2 is the parent), position (vec4 at +0x10), quaternion (+0x20).
  In four stock cars it equals the skeleton. The builds had moved the seats in the skeleton only, and a photo measured against the car puts the
  driver at the stock seat. (Writing that table alone was a mistake, see 2026-12-24, "the third builds in game".)
- **Wheels looked like a flat picture.** The spokes lay on a dark dish in front of the donor's wheel. They now stand in a deep barrel with a tyre of
  their own, disc and caliper.
- **Turn signals looked dead.** The lamps lay behind glass coloured red. They now have clear glass (`lensclear`), as the reversing lamps do.
- **M5: brake lights dark, reversing light in the wrong place.** Its lamps used the reflector look, which does not glow by itself; they now use the LED look, and the
  reversing lamp is a clear strip in the wing's tail lamp.
- **Black rectangles after a crash** were flat plates behind the bumpers. `backing()` now makes a curved wall, a crash beam and a radiator.

Fixed in all five cars: `sedan_bmws2`, `m8_fr36_2`, `toyota_dorado2`, `m4_dominator2`, and the same names with `_pics` (texture pack `bmw_textures`, unchanged).
`check_build.py` finds no problems in any of them. **Not tested in game yet.** The M340i's wheel bones are 4.5 cm further in, the M5's are the donor's: a comparison.

## 2026-12-24: the third builds (not tested in game yet)

`sedan_bmws3`, `m8_fr36_3`, `toyota_dorado3`, `m4_dominator3` and the trial `m4_dominator3_dent`. `check_build.py` finds no problems.

- **The game's wheels are in `vehicles_wheels.rpf`:** 1941 drawables, 647 models at three levels, with a registry (`hash_a95e3468b8ac9fca`); names such as
  `rim_uni_10_alloy_016`, `tyre_*`, `brakedisc_*`, `caliper_*`. Rims are shared by many cars, and which car wears which one is not in the archives we have.
- **How far a stock rim stands out.** A rim model is .5 wide and 1 across, drawn at twice the car's `rimWidth` along the axle and `rimRadius` across, so its lip
  is half a `rimWidth` outside the wheel bone, and spokes reach .27 to .29 of the model: up to about .13 on a rim .25 wide. `rims.py`'s default cover (.112 to .127)
  was too low for the V-STR (.265): in a photo its thin paired spokes show through the M5's. donor.json `rims.cover` is now set for the V-STR, FR36 and Dorado.
- **Calipers** lay in front of the M8's spokes; `rims.py` now keeps them 1 cm behind.
- **Lid lamps of the V-STR hang on `platelight` and `platelight1`**, which are children of its boot and wear the tail lamps' material. They should light with the
  headlights, not for braking. **not tried in game** The Dominator Classic has no lamp under its boot.
- **Swapping lamp names cannot help:** `swap_bones.py` changed the skeleton's hash map too, and the lamps still went by their old index. Where the game keeps that index is unknown.
- **Do parts with a moved hinge have to stay undented?** The cells' corners are stored in the car's frame. Every place that holds a hinge was searched for in the
  fragment: bone record, local table, inverse bind, collision and the rig. On `m340i_v8`, whose doors jumped, only the rig was left at the donor's place, and
  the third builds moved it (wrongly alone, see below). `build_cars.py` `"dent_moved": true` keeps the cells on such parts; `m4_dominator3_dent` tries it. **not tried in game**
- **Faults found in previews:** the M4's shelf below the rear window wore body paint, and the M5's rear panes had the download's solid black tint sheet behind them.

## 2026-12-24: the third builds in game, and the final ones

`sedan_bmws3` was tested on the console. Both cars load and drive. Faults, and what was found in the files:

- **Plate 30 cm behind the lid, brake lamps and rear turn signals dead, gaps after a crash.** All of this worked in `sedan_bmws`. What had changed: `rig_table.py` moved the
  damage lattice's bone table (fragment +0xA0, +0x20) while the collision matrices (composite +0x78) stayed the donor's. The plate hung off by exactly
  their difference, so the game shifts a part by it. That the lamps died of the same thing is **likely, not proven**. `rig_table.py` is gone: the two now change
  together (`carry_parts.py`) or not at all. Lamps, handles and plate go the old way, bones only. In the finished sedans lamp bones, lamp geometry and plate match
  `sedan_bmws`. The one stock exception is `chassis_dummy`, 19 to 46 cm apart in all five donors.
- **The driver's head and hand came through.** Every build had left the driver at the donor's seat. `carry_parts.py` moves the whole chain (`seat_base_*_mover`, `steer_parent`)
  in every place the fragment states it, with its collision. Lids and front doors get their hinge moved the same way and keep their dents.
- **Wheels.** Add-on wheels stay well below the game's own. The near models have none any more: stock near models hold no wheel, caliper or disc
  either, the game draws them at the bones, and those can be changed in a mod shop. `track` in donor.json takes the suspension out to the arches of the wide cars (M8, M4, Land
  Cruiser). Only the far model keeps simple wheels.
- **Windows did not break.** The glass had been moved to the body. It is on the window bones again, and `fit_glass_windows.py` fits each window's matrix and outline map (HWGV
  block) to the new pane, in all three models. Packing the stock maps again gives the stock sizes to within a few bytes. The M4's rear window stays solid: the Dominator
  Classic has no breakable one. The M340i's side panes had to go from the doors to the window bones first.
- **Dark, blocky cabins.** One dark plastic lay on everything. COLOR_0's last lane is a material number that means the same in every car: 44/45 dash, 205 lower plastic, 46/47 seats, 49
  carpet, 184 headlining, 57 metal, 40/41 inlay, 42 wheel rim. TEXCOORD_1 is the fine grain, .15 a metre on all stock parts. `CABIN` in `cars/*.py` says which texture is what.
  The cabin has about twice the triangles, taken from the wheels.
- **Empty engine bays.** The car scripts dropped the engines, and what is seen with the bonnet open was never counted. Both changed.
- **Holes in the shelf below the rear window** (M4, M5): the download has heating wires or a tint film in front of the glass, so the shelf counted as hidden. `cut.py` now also looks in
  through both windscreens without them.
- **Wipers** are found by shape and hang on the donor's wiper bones. **not tried in game**
- **Bullets go through the body.** No difference from stock was found in our files: the collision is the donor's, shapes and flags alike. **Open.** Shooting an unchanged car the same
  way would tell whether the game always does this.

Final builds: `final_sedans`, `final_m8`, `final_toyota`, `final_m4`, and `final_sedans_pics`, `final_m8_pics`, `final_toyota_pics` with badges and screens (texture pack `bmw_textures`, unchanged;
the M4 has none). `check_build.py` finds no problems in any of them. **Not tested in game yet.**

## 2026-12-24: the final builds in game, and the full ones

`final_*` were tested on the console, then `final_sedans_pics` with the texture pack `bmw_textures`. **FW 12.70 takes the changed texture pack** (same size, served as a
backport). Lamps, wheels, wipers and windscreens work on all five cars. Faults, and what was found in the files:

- **The driver still sat too high and too far forward** (M340i, M8). The game sets the local places of the seats' and the steering wheel's mover bones from the donor's data all
  the time, so moving those does nothing. Their parent `interior` is moved now, by the driver seat's offset (`build_cars.py`). The grey panel across the first-person view was the
  headlining, with the camera above it. In the files there is as much room over the seat bone as in the stock cars. **Not tested in game yet.**
- **Bullets went through the body; side windows did not break.** The collision hulls had the donor's shape and place. `fit_shapes.py` scales them to the new car, each part to its own
  mesh, and takes a window's hull along with its glass. The three models' window blocks differ: for a door window without a frame (`fit_glass_windows.py`) the row's
  own stock model has to say where the lower edge was. With the near model's number, the far model's windows, whose hulls count, were 9 cm (FR36) and 32 cm (Dominator Classic) too high.
  A donor's quarter light that the new car lacks goes down into the door.
- **Boxes and bags outside the boot lid.** The fragment has a table of named places (root +0x38: 0x40 a row, quaternion, place at +0x10, bone hash at +0x38). `boot`'s and `bumper_r`'s
  lay at the donor's tail. `fit_shapes.py` moves them as well.
- **The M4 spawned deformed, two times of three.** The archive has 24 dented spare panels of the Dominator Classic, `dominatorclassic_dmg_mod_<part>_00<1-3>`, for bonnet, boot, both
  bumpers in two layers and front wings. The game puts some on at random and hides the car's own part. `visible_cut/fill_parts.py` gives them the new car's panels, `part_cells.py`
  their damage cells: they name cells of the whole car's lattice, at panel place plus bone. None of the other four donors has any.
- **Red glare at the tail** (M8, M5): the registry's glow points lay 6 to 23 in one spot. They now keep the donor's spacing (`glow_spacing` in donor.json).
- **Black cabins low down**: carpets are material 178 or 48 in stock cars, lower door cards 204 or 207, not 49 and 205.
- **M4**: a light grey engine and cowl came out as chrome (`BAY`), and the tail lamps' chrome housing glittered through clear glass. COLOR_0's red, green and blue are dirt, rust and wear, not
  a colour, so its roundels are black and white, drawn as outlines like its dials.
- **The M340i's pale centre screen** is sunlight on black glass: its texture is black. Nothing was changed.

(`fit_shapes.py` is gone since the next round, see below; `fit_places.py` moves the named places.)

Builds: `full_sedans`, `full_m8`, `full_toyota` (need `bmw_textures`) and `full_m4`. `check_build.py` finds no problems, and lamps, lamp bones and wheel bones are the same as in the `final_*`
builds but for the M4's tail lamp glass and the M5's plate, 1.8 cm lower. **Not tested in game yet.**

## 2026-12-24, later: the full builds in game, and three new donors

`full_*` were tested. The M8's lamps, driver and steering wheel are right, and are the measure for the others. Faults, and what was found in the files:

- **All glass broke and doors shifted at the slightest bump.** Main suspect: the collision hulls scaled to the new car (`fit_shapes.py`) no longer lay in the damage lattice, which kept the
  donor's shape. The hulls are the donor's own again; `fit_places.py` moves only the named places. **Not proven**, and bullets may pass at the edges where car and hull differ.
- **Side windows never broke.** A pane is layers, numbered in the last lane of vertex channel 25; the import had given every layer the same number. `glass_layers.py` restores them.
- **The M340i was the worst fit**: the Intruder's tail is 28 cm longer, its seat 17 cm further forward and 11 cm higher. New donors: M340i on `jugular` (tail 8 cm longer), M4 on `drafter` (breakable
  rear window, lamps on the lid), Land Cruiser on `montagne`. Its roof stands 16 cm above the Montagne's.
- **Rear turn signals not visible.** All but the M8 used the reflector's material (11) for them, now the bulb's (23). In the M4 the signal also lay under red glass: `indicator_*r_glass` is clear.
- **LED sections**: a glow only lights a section the stock lamp has geometry in. `transplant_donor.py` moves ours to the nearest such section (`own_sections` exempts a lamp that was seen working).
- **Chrome tail lamps** (Land Cruiser): the outer glass was clear. Red now, except over the turn signal.
- **A lamp could be thinned away** as hardly visible: the M5's third brake lamp was. `cut.py` keeps the last piece of every lamp.
- **A bone survives an import only while its slot still names it.** `transplant_groups.py` leaves one tiny triangle per bone that would be lost, also in emptied slots.
- **See-through spots**: floors, sunroof and grille were modelled from one side only. `backs.py` turns round what shows only its back and gives the rest a second side, as far as the slots have room.
- **The far model had no roof** (Land Cruiser): `cutlow.py` stopped at 1.05 m above the car's middle. It goes by the car's own height now.

Textures nobody else uses: Jugular 405, 69, 186; Montagne 701, 276; V-STR 649, 433; FR36 666, 127. The Drafter has none.

Builds: `full5_m340i`, `full5_coupes` (M8 and M4), `full5_toyota`, `full5_sedan` (M5; the Intruder is stock) with the texture pack `bmw_textures2`. `check_build.py` finds no problems.
Tested in game, see the next section.

## 2026-12-24, 7 AM: the `full5_*` builds in game, and `full6_*`

Good in game: glass (side windows too) breaks like stock, doors stay aligned, big crashes, bullets, the driver, boot and first-person view of the M340i, mod-shop wheels, the M4's spawn, the
changed texture pack. So `glass_layers.py`, the donor's own hulls and `fit_places.py` are right. The faults, and what the files showed:

- **M340i looked like two cars in one, M4 had two fronts on top of each other.** Any car can spawn with parts of the mod shop: `<car>_bonnet_01`, `_bonnet_02`, `_spoiler_01`. For a bonnet the
  game hides only the bone `bonnet_mesh`. All five donors have their bonnet's paint there, at every level; ours was on `bonnet`, so the donor's bonnet came on top of ours. Our paint is on
  `bonnet_mesh` now (`to_donor.py`), the mod bonnets carry our own bonnet (`fill_parts.py`) and the spoilers are empty.
- **M340i's panels in different shades**: to save room, part of its paint had been put in the trim slots (`paint_share`). All paint is in the paint slots again.
- **Turn signals glaring at night** (M8, M340i): every stock corona lies at its lamp's surface, behind the lamp's own glass; ours hung 3 cm in front. `glow_out` sets that.
- **Turn signals not to be seen by day** (M5, M340i): coronas hardly show in sunlight, the size of the lit surface does. The M5's rear strip had 16 cm2, the V-STR's has 197. `lamp_shape.py` makes the
  M5's larger, rear 38 cm2 and front about 60; `lamp_uv` gives both cars' signals the stock lamp's place in the lamp texture. Texture 597 holds only dirt and scratches, not brightness.
- **M4's front bumper came off at curbs**: the Drafter's splitter has a hit shape of its own, 11 cm off the ground where the others' lowest is at 12 to 15. The M4 has nothing there. It sits 5 cm higher now
  (`raise`), collision and damage lattice together.
- **Land Cruiser without an emblem**: black on black in the download. Ring and strokes are chrome now, in front and on the hatch.
- Found while looking the cars over: the M4's silencer showed as silver spikes from behind (only its visible triangles are kept); black now. More of the Land Cruiser's bumper has a second side.

Compared with `full5_*`, near models: hit shapes are the same but for the Drafter's splitter, lamps the same but for the M5's turn signals.
Known limits: a few one-sided pieces are left in the Land Cruiser's grille ends and sills.

Builds: `full6_m340i`, `full6_coupes` (M8 and M4), `full6_toyota`, `full6_sedan` (M5), texture pack `bmw_textures2` as before. `check_build.py` finds no problems. Tested in game, see the next section.

## 2026-12-24, 7 PM: the `full6_*` builds in game, and `full7_*`

With `full6_*` the game shimmered and stuttered everywhere, not only near the cars; back on `full5_*` it was fine. The log has no graphics errors and the same memory use, the texture pack was the
same, and a 60 FPS patch in the mod menu made no difference.

- **Main suspect, not proven: the rebuilt mod-shop parts.** Row by row, the only rows `full6_*` changes that `full5_*` does not are `<car>_bonnet_01`, `_bonnet_02` and `_spoiler_0x`. The "empty" ones were
  one flat triangle of 1 mm, in a box of no thickness, still handed to the ray tracer with a new key. The car bodies have the same slots, sizes, boxes and render masks in both. The Montagne's archive was
  dropped at the same time, so it is not ruled out by the test alone.
- **Headlights looked wrong on the M4, M5 and M340i**: those bonnets had been thinned to the part's room (6 mm off), and their torn edges stood over the headlights.
- So the bonnet paint is on `bonnet` again, where the game never hides it, and `hide_parts.py` shrinks the parts' own stock mesh 64 times at the bone, clears render mask 0x20, and changes no triangle or
  count. The M8's bonnet hinge lies in the open, so its parts go 8 cm down.
- **Turn signals still glared at night** (M340i behind, M8) with the point behind the glass. Both have one glow point per lamp; lamps with several (M4: 5, M5: 98) do not glare. The point is put away inside
  the car, the lit surface stays.
- The M5's front turn signal is `full5_*`'s again (no `ledf` in `lamp_shape`), so it may be hard to see by day.
- The Land Cruiser is dropped; the Montagne is stock. Its folder in `donors/` stays as an example.

Builds: `full7_m340i`, `full7_coupes`, `full7_sedan`, texture pack `bmw_textures2`. They were made from the `full6_*` archives by patching, not cut anew. `check_build.py` finds no problems. Tested in game, see the next section.

## 2026-12-24, 9 PM: the `full7_*` builds in game, and `full8_*`

Good in game: the stutter and shimmer are gone, the M5 and its headlights. So the rebuilt mod-shop parts were the likely cause. The faults, and what the files showed when all four cars were compared with
the game's own, bone by bone:

- **Bumpers came off whole at a hard hit, nothing crumpled.** Which damage cell belongs to which panel was solved from the vertices, and the solver missed most. The M340i's and M4's whole body lay in
  cells 0 to 2, at the back; the M5's front and the M4's rear bumper lay in the body's cells; half of the wings' cells were missing. The cells are stored, in the far model's fragment
  (docs/vehicle-format.md, section 6), and `fix_cells.py --lattice` reads them. `check_build.py` had passed it because it used the same solver; it reads them now as well.
- How firmly a bumper holds on is the same in our files as in stock: that strength is in the game's global data, which is not touched.
- **Paint numbers**: every stock panel has its own, ours were all "body". **Mirrors** hung on the door instead of their own bone. **Pieces of lamps and engine bay** hung on the bumper or wing in front of
  them. All three: `like_stock.py`.
- **M340i's headlights as dots, rear signals dark; M4's yellow and white at once**: wrong kind of light and reflector material on LED strips (`relamp.py`). The strips are on the headlight bones now, like the
  M8's. The M4's yellow lamp is at the headlight's outer rear corner.
- **M8's signals behind the lamp, tail lamps lit only outside**: the single point put away in the cabin was a mistake; the signals have 4 to 8 points each, the tail lamps 13 more on the lid.
  `registry_patch.py --lamps` gives a lamp its range of points.
- **M340i's badge**: 256 pixels of which a quarter was used. Drawn anew (`roundel.py`), 512 pixels, texture pack `bmw_textures3`.

Not like stock, still: the far model is one piece, so from a distance a lost bumper or an open door looks whole; scratches and dirt lie evenly on the paint; there are no separate bones for engine, exhaust or
seats; the M8's lid lamps' glow points stay when the lid opens; the M4 has no front turn-signal lamp of its own.

Compared with `full7_*`: only the 12 rows of the four cars and their registry entries differ, and in the near models no position, triangle or count. The windows lie in the same damage cells as stock's now (`full7_*` had the
windscreens on their bone); `check_build.py` compares every bone's cells with the stock car's, which found the quarter lights of the M340i and M5 in the body's cells instead of the rear door's. Builds: `full8_m340i`, `full8_coupes`,
`full8_sedan`, patched from `full7_*`, not cut anew. `check_build.py` finds no problems. **Not tested in game yet.**

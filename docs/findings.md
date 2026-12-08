# Findings (2026-12-02, updated 2026-12-03)

## Summary

- **Works in game:** handling edits in the running game's memory (`payload/carmass`). The Ganado's
  steering and brakes changed visibly. See "Memory edit in the running game".
- **Works offline:** car models out of the archives as glTF, and an edited model (vertices moved)
  back into a patched archive copy with every table byte-identical. Needs our openrage patch
  (`tools/openrage-patches/`). See "Car models" and the two sections after it.
- **Blocked:** the game reads its archives through kernel APR, which takes files only from its own
  pkg. Every attempt to swap in an archive from outside crashed at startup, even with an unchanged
  copy. See "Why the redirect crashes".
- **Not possible yet:** models with new triangles (unknown meshlet words), and brand-new cars.
- Step-by-step commands: [workflow.md](workflow.md).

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

- Setup: our ampr_emu 0.4.2.1 build in `/data/shadowmount/fakelib/libSceAmpr.sprx`, plus `ampr_emu.index` (AMPRIDX3 format, 182 files, built over FTP by `tools/build_ampr_index_ftp.py`) as a ShadowMount+ backport in `/data/homebrew/backports/PPSA38500/`. ShadowMount+ 1.7beta12 is running, with no frame gen. VI-Patch was running.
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
- Served it as a ShadowMount+ backport at `/data/homebrew/backports/PPSA38500/data/levels/americas/vehicles/vehicles_cars_pickup.rpf`, with `ampr_emu.index` extended by `tools/add_ampr_index_entry.py` (183 entries).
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
- `payload/carmass` (send with `python tools/ps5.py send payload/carmass/ganado.elf`; build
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
- `tools/ps5.py`: send / klog / get / ports, standard-library Python (Git Bash has no `nc`),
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

- Patch `tools/openrage-patches/0001-export-stored-fragments.patch` (applied by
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
- openrage changes (all in `tools/openrage-patches/0001-export-stored-fragments.patch`):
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
  `payload/modelswap` (with `tools/make_model_patch.py`: 17,607 changed 64-byte windows of the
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

- `tools/make_game_ready.py` (headless Blender, `--disable-autoexec`, so a file's embedded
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
- `tools/add_vehicle_rig.py` (template: the Ganado `_hi` glTF) then gave the Suzuki:
  - the Ganado's full skeleton, 314 bones with the same names and parents (chassis, bodyshell,
    door_dside_f/door_pside_f and their droop bones, bonnet, boot, wheel_* with their _drive and
    suspension bones, seats, steering wheel, lights, plates, windows, mod attach points ...),
    each placed by section (between the axles by wheelbase, overhangs by their own lengths, width
    and height by the body), the wheel bones exactly on the hubs. Checked visually
    (`tools/render_rig.py`): doors hinge at the front door edge, steering wheel on the driver's
    side (-X), lights and plates at the ends;
  - rigid skinning of each part to its bone;
  - LODs of 40,000 / 10,000 / 2,500 triangles (`evitara_lod1..3`);
  - a collision hull of 300 triangles (`col_evitara`).
  Files: `game/custom/suzuki/evitara_rigged.{blend,glb}`.
- Still missing for a real GTA VI car: the doors, bonnet and boot are not cut out of the body
  (the source model has them merged), so they cannot open; GTA's shaders and texture packs; the
  vehicle metadata (handling, vehicles meta, carcols); and the two blockers (writing new
  triangles, loading a changed archive).
- Collision check (`tools/check_collision.py`): body vertices outside the hull 5.8%, by at most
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
- Test (`tools/plus_one_vertex.py`: one extra vertex in every geometry): all 33 geometries of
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
- `tools/suzuki_groups.py` (headless Blender) cuts `evitara.blend` into paint, trim, glass and lights. It stretches the length by 1.0952 to match the wheelbase (2.69 -> 2.946 m), moves the body to the axle height (-0.0525), and decimates each group to vertex and triangle budgets.
- `tools/transplant_groups.py` writes the groups into geometries (every vertex bound to `bodyshell`, tangents from the normals, the old most common colour, UVs wrapped into -4..4) and empties the parts that would show through (one 1 mm triangle).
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
- `tools/gta5_car_groups.py` (headless Blender) reads the .glb itself and gives each triangle a group, a finish and a Tulip bone:
  - group from the shader and the source bone: paint on door bones goes to the door paint slot; lamp faces that look out of the car go to the lamp slot, and their housings go to trim on the same bone; glass on a lamp bone goes to the lens slots; interior bones and textures inside a cabin box (seats to steering wheel) go to the interior;
  - finish of `clr` trim from its swatch: white -> chrome, blue or red -> accent, the rest black;
  - bone: the source bone's Tulip namesake (`door_dside_f`, `window_lf`, `handle_*`, `boot`, `steeringwheel`, `headlight_l`, `indicator_lf`, `taillight_*`, `brakelight_*`, `reversinglight_*`, lens `*_glass`), else `bodyshell`. Tags are `<finish>@b.<bone>`.
  - Wheels, tyres and the plate are dropped (the Tulip's wheels stay).
- `tools/transplant_groups.py` now binds a tag's `b.<bone>` part to that bone. `bonestyle=<finish>:<m.p>` gives it the look of the Tulip vertices on the same bone (each lamp gets its own lamp's look). Styles are read from the car as it was, so a slot can be styled from one that this run has already replaced.
- Commands:
  ```
  VIMOD_TULIP_GLTF=<tulip export>/hash_c414b4a1b312090f.gltf blender -b --factory-startup --disable-autoexec \
    --python tools/gta5_car_groups.py -- game/custom/i8/i8_hi.glb game/custom/i8/clr.png game/custom/i8/groups \
    paint=12500:19000 paintdoor=2400:3900 trim_a=23000:24000 trim_b=12500:14500 trimdoor=8400:9400 glass=950:1100 \
    lamps=2300:2300 lens_r=1250:1500 lens_f=400:490 int_a=5000:6000 int_b=5200:7400
  python tools/transplant_groups.py $SRC hash_c414b4a1b312090f game/custom/i8/groups $OUT bodyshell \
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
- Mod-shop parts are separate fragments in the same archive. openrage keeps their real names in the node names (`tulip_bonnet_mu_01_hi.#ft`), so they can be found without the hash list: 337 `tulip_*` parts (spoilers, bonnets, intakes, blowers, bumpers, wings, exhausts, roof racks, and their `dmg_` versions; the `tulip2_*` parts are another car). `tools/blank_parts.py` leaves each with one 1 mm triangle. All 338 rows fit in place (49 MB written).

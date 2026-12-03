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

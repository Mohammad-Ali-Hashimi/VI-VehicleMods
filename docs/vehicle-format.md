# GTA VI vehicle format (PS5 01.002.001), as far as it is known

Status: 2026-12-09. Each statement has a label:

- **measured**: read from stock data by a script in `tools/research/`.
- **in game**: seen in the running game.
- **inferred**: follows from the measurements but was not tested.
- **unknown**: not worked out yet.

The commands and numbers behind each statement are in [findings.md](findings.md), in the section
"How a vehicle is built, measured on 12 stock cars (2026-12-09)".

Layouts follow openrage's readers (`third_party/openrage/crates/io/or-io/src/gta6/headerless/`:
`drawable.rs`, `skeleton.rs`, `streams.rs`, `fragment_records.rs`). `tools/research/vehfmt.py` reads the
same structures in Python from a raw export.

## 1. Where a car lives

- A vehicle archive is nested in `levels_concat.rpf`. Its path is
  `data/levels/americas/vehicles/vehicles_cars_<class>.rpf` (also `vehicles_vans`, `_trucks`, ...).
  **measured**
- Each car has three LOD fragments in that archive: `<car>_hi`, `<car>_mid` and `<car>`. For example
  `tulip_hi` (`0xc414b4a1b312090f`), `tulip_mid` (`0x4d1922da7a173f69`) and `tulip`. `tulip_hi`'s level 0
  is drawn to 15 m and `tulip_mid`'s to 30 m. **measured**
- The archive also holds about 17 small metadata entries and one registry resource (`hash_286d205ba75accb8`,
  type `hash_70A06C31`, which converts to XML). The registry has:
  - `CVehicleResourceData`, one per car (15 in `_muscle`): the car's name hash, `wheelData` (wheel bone,
    width, radius, rim width and three unnamed values) and `modelIndices`. **measured**
  - `CVehicleModResourceData`, one per renderable (1,159): `isFragment`, `renderable.lods` (the three
    LOD model hashes), `boundingBox`, `coronaPositions` (lamp corona points, `w` a phase or size),
    `coronaLUT` (bone hash -> packed corona index and count), `emergencyLods`, `hasAnimUV`. **measured**
- The fragment rows are stored raw (not compressed): the row's start + 0x10 is the virtual section,
  then the physical section. A same-size edit is a byte patch, and `rpf9 verify-patch` accepts it.
  **measured**
- No `vehicles.meta`, `carcols` or `carvariations` file is named in `data.rpf` or `common.rpf`. Their
  role seems to be split between this registry, `data/vehiclehandling` (PSO), `data/ai/vehiclemodelsets_*`
  and `data/damage/vehicle_damage_info`. **inferred**

## 2. The fragment's drawable

- The root's +0x18 points at the drawable. Drawable fields: +0x10 shader group, +0x18 skeleton,
  +0x30/+0x40 box, +0x50..+0x68 four level pointers, +0x70 four LOD distances, +0xA8 name. **measured**
- `_hi` has one level with three models (0, 1, 2), all with render mask 0xFF and matrix index 0
  (chassis). Models split by role rather than by part: model 0 holds doors, lamps, glass and the cabin's
  moving parts; model 1 the body paint and trim; model 2 the underside, engine and interior. **measured**
- Model record (0x38 bytes): +0x08 geometries, +0x10 and +0x36 the geometry count, +0x18 boxes (a union
  box first when there are two or more geometries), +0x20 shader indices, +0x28 "palette" pointer,
  +0x30 palette count low byte, +0x33 matrix index, +0x34 render mask. **measured**
- Geometry record (0x50 bytes): +0x08 vertex buffer, +0x2C the bone count again, +0x30 a 64-bit key word,
  +0x40 meshlet record. It holds no bone list. **measured**

## 3. Skeleton

- The skeleton is at drawable +0x18: the count at +0x6C (and again at +0x6E), 0x50-byte bone records at
  +0x28, inverse binds at +0x30. Cars have 280 to 386 bones. **measured**
- Bone record: rotation at +0x00, translation at +0x10, scale at +0x20, name hash at +0x1C, name pointer at
  +0x30, flags u32 at +0x40, next sibling at +0x44, parent at +0x46, index at +0x48, tag at +0x4A.
  **measured**
- Bones of moving parts: `door_dside_f/r`, `door_pside_f/r`, `bonnet` (child `bonnet_mesh`), `boot` (child
  `boot_mesh`), `window_*`, `windscreen`, `windscreen_r`, `wheel_*`, `steeringwheel`, `wiper_*`, `seat_*`,
  lamps (`headlight_l`, `indicator_lf`, `taillight_l`, `brakelight_l`, `reversinglight_l`, and a `_glass`
  bone for each lamp lens). Paint vertices go on the `_mesh` child (`bonnet_mesh`, `boot_mesh`), not on
  the hinge bone. **measured**

## 4. Vertices

Structure-of-arrays streams, as declared by the vertex declaration (vertex buffer +0x40; 52 channel
slots). Channels seen on cars: **measured**

| Ch | Form | Meaning |
|---|---|---|
| 0 | 8-byte quantised (24/24/16 bits), block at vertex data 0x60 | position, model space |
| 4 | frame word: octahedral normal (bits 0-9 and 10-19, 0..1023 for -1..1), then the tangent's angle | normal and tangent |
| 9 | 10:10:10 (0..1023 for -1..1), two bits of sign | texcoord 1 tangent; not in glTF, openrage makes it from the normal |
| 16 | 4 bytes | weights (only with 4-lane indices) |
| 20 | `u8x1` (0x3E), `u16x1` (0x39), `u16x4` (0x0C), `8C` (0x03, 16 bytes) | blend indices |
| 24, 25, 26 | 4 bytes each | colours. 24: rgb is wear and dirt, the last lane is a **material number** (below); 26: on lamps the last lane is the **kind of light** (section 9); the rest not decoded |
| 28..31 | s16 pairs /8192, or float pairs | texcoords |
| 33 | 4 x u16 | damage: cell form or bone form (section 6) |

Some geometries have **no channel 20** (105 of 371 stock geometries). They are bound to one bone through
their meshlet words (section 5). **measured**

**Material numbers** (channel 24, last lane, as a byte) in shaders `4AA38282`, `476AC73A` and `03B27476`. The number
means the same on all 16 cars of `vehicles_cars_muscle`: **measured** (by the parts that carry it)

| Number | Material | Number | Material |
|---|---|---|---|
| 0 to 5, 59 to 64 | paint, by panel | 17 | exhaust tip |
| 7 | black plastic | 23 | **the lit filament of a lamp** (lamp shader) |
| 8 | wiper metal (chrome on the Tulip) | 30 | rubber seal |
| 11 | lamp reflector | 31 | plain steel |
| 12 | chrome trim | 34 | mirror glass |
| 15 | exhaust steel (looks bronze) | 40 to 57, 172 to 206 | cabin |

**Paint by panel**: 1 bonnet, 2 and 3 bumpers, 4 body, 5 boot, 59 and 60 front doors, 61 and 62 wings, 63 and 64 rear doors. **measured** What the game does with it is not known
(`like_stock.py` writes it).

Some finishes differ per car. Other shaders hold 255 or something else there.

## 5. Skinning

- **A blend index is a skeleton bone index.** It is not an index into a palette. Measured on 12 cars:
  door meshlets name their door bone in the meshlet word, and their vertices hold the same number.
  **measured**
- The model's "palette" (+0x28, count = bone count) is a bit mask, **one of 144 bytes for each geometry** where the
  model's byte at +0x31 has bits 0x30. Each equals the set of bones its geometry's vertices use, plus bone 0 (`chassis`).
  **measured** (2026-12-23; read as one mask for the model before)
- Rigid forms (`u8x1`, `u16x1`) are by far the most common. Four-lane weighted indices appear only on the
  big trim and underside slots and on the shock absorbers. **measured**
- Per-meshlet bone word (index data, header bit 30; one u16 per meshlet after the vertex list): **measured**
  - 10,630 meshlets: the word is the one bone all their vertices use;
  - 1,617 meshlets: 0xFFFF, and their vertices use several bones;
  - 935 meshlets: 0xFFFF, although their vertices use one bone;
  - 827 meshlets: the word is set, but it is not the vertices' only bone (681 of them name one of the
    bones the vertices use);
  - geometries with no channel 20: the word is the bone of the whole meshlet.
- Stock meshlets with word 0xFFFF mix moving parts. Examples: Tulip `door_dside_f` with `door_dside_r`,
  and Chino `chassis` with `door_pside_f`. Those doors open correctly in game. So 0xFFFF means "use each
  vertex's own index". **inferred**
- What a set word does when the vertices disagree with it is unknown. It may be used for meshlet
  culling (the meshlet's sphere moves with that bone). **unknown**

## 6. Channel 33: damage

There are two forms, chosen by bit 15 of lane 0. **measured**

- **Cell form** (bit 15 clear): lane 0 is a damage cell number (0..~250 on the Tulip), and lanes 1..3
  are trilinear parameters ×65535 inside that cell. **Cells belong to parts.** On the Tulip:
  `door_dside_f` uses only cells 179–182, `door_pside_f` 196–199, `bonnet_mesh` 150–165, `boot_mesh`
  166–174, and the body and chassis use cells 0–~60. Every stock car follows this rule.
- **Bone form** (bit 15 set): lane 0's low 15 bits are a bone index (in 97% of vertices the vertex's own
  bone), and lanes 1..3 are the vertex's model-space position (/8192 m about 32768). Used by small rigid
  parts: lamps and their lenses, side windows, winders, wipers, steering wheel and column, mirrors,
  suspension, exhaust.
- **The cells' corners are stored in the far model's fragment**, at +0xA0: +0x30 the blocks (22 bytes: bone, kind, count and first of nodes, count and first of cells, ...), +0x40 the nodes
  (three floats, model space), +0x60 the cells (32 bytes, the first eight u16 are its corners). `fix_cells.py --lattice` reads them. **measured** They agree to 0.03 mm with the corners solved from
  the vertices, but the solver misses cells few vertices use and the cells of parts like bumpers: with it the M340i's whole body lay in three cells at the back, and a front hit could not bend it.
- Solving: a vertex's position is the trilinear
  mix of eight corners at lanes 1..3, to 0.01 mm over a cell's stock vertices (least squares, `fix_cells.py`). On the
  Tulip cells 0 to 29 are one grid of 3 x 5 x 2 boxes round the whole car (x ±1.05, y -2.75 to 2.51, z -0.33 to 1.02),
  and each door has a copy of the boxes it lies in. All levels of detail share the cells. **measured**
- **A dented vertex moves by what its cell's corners moved, and a part's corners hang on its bone at the donor's
  place.** Where a build had moved a hinge, the part jumped by just that much at the first bump: on `m340i_v8` the door
  handles were 1.107 m apart in a photo of the dented car, 1.003 m undented, and 1.119 m by this rule. **in game**
  Bone form follows the bone as it is, so a part with a moved hinge has to use it, and can't dent.
- The game places a vertex by its position channel, not by its cell parameters. The flat-roof Tulip moved
  vertices but kept channel 33, and its new roof showed in game. **in game**
- **An undented car goes by the blend index, a dented one by channel 33.** On `m340i_v7`, door and boot vertices in
  other parts' cells, and wheels in cells, stayed behind their part in the photos of a dented car: shards at the open
  door, a painted lid that stayed shut, a second wheel. **inferred** from the photos; `fix_cells.py` gives each part its own cells and `check_build.py` tests it.
- **Bumpers, wings, bonnet and boot have cells of their own as well.** On the Intruder a bumper cut as body trim, in the body's cells, took no
  damage and never came off, and lamps on the lid stayed on the body when it opened. **in game** (`m340i_intruder`) With the panel's own bone and
  cells it follows the panel's rule offline; not tested in game yet.
- A vertex in another part's cell still follows its own bone on an undented car: test A moved the stock Tulip's driver-door vertices into a body cell and the door opened normally. **in game** Our builds' mixed cells (40% of
  M3 door vertices in body cells) are not why the M3's doors failed. **inferred**

## 6b. Wheels

- All four wheels of the Tulip's far model face left (-x). A build with mirrored right wheels showed their backs, 5 cm
  out of the arches (`m340i_v8`, **in game**), so the game turns the right ones 180° about their bone. **inferred**
- The near and mid models hold no wheels; the game draws the donor's at the wheel bones, also when a build brings its own,
  and a smaller `wheelWidth` in the registry does not change it (`m340i_v9`, **in game**).
- A wheel's tangents must run round the axle, in channels 4 and 9, when a finish lies on one point of the texture
  (`wheel_tangents.py`).

## 7. Meshlets (index data)

- Header: word 0 = bit 31 | bit 30 (bone words follow) | meshlet count; word 1 = triangle count;
  word 2 = vertex-list length. Then four words per meshlet, one word per triangle (3 × 7-bit local
  indices + meshlet tag), the vertex list (u16 pairs), and the bone words. **measured** (openrage)
- Meshlet record word 0: (vertices−1) | (triangles−1)<<7 | f16 radius<<16. Word 1: the first entry and
  first triangle. Words 2 and 3: the sphere centre on a 1/16 m grid (12 bits per axis, exponent in bits
  28–31 of word 2). **measured**
- Word 3 bits 12–31: a normal cone. Bits 12–27 are an octahedral axis and bits 28–31 a cutoff; the
  cutoff tracks how widely the meshlet's normals spread (r = 0.74). 750 of 1,136 stock meshlets leave
  it 0, which means no cone. openrage writes 0, which is safe. **measured / inferred**
- Stock spheres hold their vertices to within the centre's quantisation (≤5 cm). openrage's spheres
  hold them exactly. **measured**
- Every stock geometry stores its vertices in the order its triangles first use them. **measured**
  (findings 2026-12-09)

## 8. Glass

- Fragment root +0xF0 holds a `HWGV` block with one window per breakable glass piece (8 on the Tulip,
  Bogan and Buffalo). Each window names a fragment child, whose group is on a window bone. **measured**
- Window header (0x70 bytes): the first 64 bytes are a 4×4 matrix (row vector). It maps a model-space
  point of that window's glass to (u, v, d): u and v are cells of the window's shattermap (about 40
  cells per metre), and d is the distance from the window's plane. Stock glass has d within ±0.06, and
  u inside 0..width. At +0x44 is the child, at +0x48 the map width, at +0x4A its rows. The shattermap
  (health per cell) follows the header. **measured**
- GTA V has the same record (CodeWalker's vehicle glass windows: a projection matrix and a shattermap).
  This is from memory and was not checked this session.
- The glass shader is `vehicle_vehglass` (`FA9CC069`). Window glass is in bone form on side windows, and
  in cell form on windscreens. **measured**
- New glass outside a window's plane or map is not covered by the window's damage map. What the game
  draws for such glass is not known; the shattered look in our builds may be this. **unknown**

- **A windscreen's look changes over the pane.** The black edge and the clear middle differ in vertex colour and texture coordinates. One look for
  the whole pane drew it solid grey from the front. **in game** (`m340i_intruder`) `glaze.py` copies the look per vertex from the nearest stock spot.
- The driver sits by the `seat_*` bones and holds the `steeringwheel` bone. Moving only the wheel put a hand through the roof. **in game**

## 9. Lamps

- A lamp lights by its bone (`headlight_l`, `indicator_lf`, ...) **and its material**: in all 16 cars of the archive the
  registry's glow points lie on vertices of material 23. **measured** Lamps with material 7 (`m340i_v7`) stayed dark
  while other cars' lit, and with 23 (`m340i_v8`) headlights and indicators lit. **in game**
- **A lamp has sections.** The last texcoord (channel 31) of a lamp vertex holds the middle of its section in u: 0.17,
  0.5 and 0.83 on the Tulip's tail lamps, 0.25 and 0.75 on its brake lamps, 0.5 on single lamps. A corona's w holds the
  same number. **measured** Every section lights: tail lamps on 0.83 (`m340i_v8`) and 0.5 and brake lamps on
  0.25 and 0.75 (`m340i_v9`) all glow in the photos. **in game**
- Lamp shader `03B27476` (housings and emitters) and lens shader `389206D1` (lamp glass); each lamp has
  its own `<lamp>` and `<lamp>_glass` bones. **measured**
- Coronas (the glow sprites) come from the registry's `coronaPositions`, mapped to lamp bones by
  `coronaLUT`, at the stock car's lamp positions. **measured**; that a new body keeps the old glow points
  is **inferred**. A lamp bone with a glow point and no geometry shows as a dot: `m340i_v9`'s reversing lights. **in game**
- A lamp's entry in `coronaLUT` is: low 16 bits the first corona, next 16 the count, and bit 34 set where a lamp has more than about 20 sections
  (the V-STR's tail lamps have 141, its rear indicators 98). **measured**
- The V-STR and the Dominator Classic have no lamp bone that opens with the boot; the FR36 and the Dorado have `brakelight_m` there. **measured**
- **Channel 26's last lane is the kind of light**: 1 on headlights, 2 on daylights, brake lamps and turn signals, 3 on some tail lamps. **measured** On the M340i's daylights and rear signals, copied from a tail
  lamp, it was 3: the daylights showed as dots and the signals not at all. **in game**; that the number is the cause is **inferred**
- **A lamp whose light comes from few points** pulses or glares; the stock LED lamps have 7 to 141 points over their surface. A single point put away in the cabin lights the cabin. **in game** (`full7_*`, M8)
- **A lamp must stay on the donor's own lamp bone.** On `m340i_v10` `swap_bones.py` had given the tail, brake and indicator
  names to other bones: all of those went dark but for their coronas, while the headlights and reversing lamps, on their own
  bones, lit over their whole surface. **in game** So the material's light goes by the bone's index, not its name
  (**inferred**), and a lamp on the boot lid of a car whose donor has none there can't open with the lid.

## 10. Bounds and LOD

- Geometry boxes and the drawable box hold their vertices exactly. openrage rewrites them, and our builds
  are consistent. **measured**
- The registry's `boundingBox` is larger than the drawable box (it includes the wheels). openrage does
  not change it. **measured**
- The `_hi` model is drawn to 15 m, and the separate `_mid` fragment to 30 m. Past that the game draws the
  low `<car>` fragment. **measured** (LOD distances); which model is drawn at what distance in game is
  **inferred**.

## 11. Adding a car rather than replacing one

What a new car needs, as far as known: three fragments in a vehicle archive, `CVehicleResourceData` and
`CVehicleModResourceData` records in the archive's registry, a handling entry in `data/vehiclehandling`,
model-set and layout entries, damage data (`vehicle_damage_info`), and a name the spawners know. No new
rows can be added to an archive the game accepts yet: rebuilt tables are signed. So adding a car is
blocked on the archive signature. **inferred**

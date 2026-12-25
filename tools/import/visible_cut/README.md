# Cutting a car down to what you can see

A second route next to `gta5_car_groups.py`, written for the BMW M340i (2026-12-23). That car's hidden
engine parts used up the donor's budget and the panels came out full of holes. These scripts find out which
triangles can be seen (from outside, with the doors or the boot open, and from the cabin) and thin only
those, with the error spread evenly. They still hold this car's names (bones `misc_*`, texture names, budgets,
wheel places): read `cut.py` before using them on another car.

Work in an empty folder that holds the converted car: `m340i.glb`, `wheel.glb`, `tex/*.png`
(`openrage-cli mesh export`; the wheel is a physics child, `--entry N` with patch 0009). Nothing of a car
belongs in this repository.

    pip install numpy scipy trimesh embreex meshoptimizer scikit-image pillow shapely mapbox_earcut
    rustc --edition 2021 -O <here>/meshlet_count.rs -o meshlet_count
    python <here>/vis.py                 # vis.npz: how much of each triangle is seen
    python <here>/cut.py hi g_hi         # near model
    python <here>/flip.py g_hi           # turns round what is only ever seen from behind
    python <here>/cut.py mid g_mid
    python <here>/flip.py g_mid
    python <here>/cutl1.py               # g_l1: the mid model's second level (from about 30 m)
    python <here>/cutlow.py              # g_low: far model, one closed skin round the car
    python <here>/mirror.py g_hi g_mid g_l1   # the mirrors' glass, as a finish of its own
    python <here>/reord.py               # triangle order; stops if a part would not fit its slot
    python <here>/view.py g_hi g_hi.jpg  # look before building

Then, as for any car:

- `transplant.sh <stock export> <stock mid export with every level>`: all groups into the three models. The second
  export is made with `VIMOD_EVERY_LOD=1` (patch 0010), and so is the import below, or level 1 is left stock.
- `rpf9 import` with `VIMOD_RT=newkey VIMOD_EVERY_LOD=1`; every model must be taken back.
- On all three models, with a fresh raw export (`VIMOD_RAW=1`) before each step:
  `finish_car.py --anchors g_hi/anchors.json` (glass, plate, bone lists); `move_hinges.py` (front doors and steering
  wheel only: a part with a moved hinge can't dent, so the rear doors and the boot keep the donor's, 3 and 10 cm off);
  `place_bones.py ... places.json` (lamps, door handles, exhausts); `swap_bones.py ... plate_r boot_breakin`
  (the plate only: a lamp whose name moves to another bone goes dark); `place_bones.py` with `places_glass.json` (the
  lamps' glass back to where it belongs); `wheel_tangents.py`;
  `fix_cells.py ... <near model's stock export>` (damage lanes, after the hinges); `check_build.py --rt newkey
  --cells <near model's stock export> --glows glows.json`, which must find no problems.
- `registry_patch.py --wheel-width 0.06 --glows glows.json`: moves lamp glows. The width was meant to hide the
  donor's own wheels and does not (`m340i_v9`).

Learned on the way:

- **A slot's room is its triangle data, not only its counts.** The importer writes in place only if each
  part's vertex data and index data fit where the old ones were. With the 32-vertex window (patch 0008) a
  poor triangle order places vertices twice and overflows; `reord.py` measures it with the writer's own code.
- **The far model (past 30 m) is a model of its own** (`tulip`, next to `tulip_hi` and `tulip_mid`). Left
  stock, the car turns back into the donor when you walk away.
- **The hi and mid models hold no wheels.** The game draws the donor's at the wheel bones, sized by the
  archive's registry. The far model holds its wheels as geometry on those bones, so new wheels go there too.
- **A moved bone has to be moved everywhere**: local translation, inverse bind and physics (`move_bones.py`).

- **The mid model has two detail levels, and the game changes level model by model** (its models 0, 1 and 2 at
  slightly different distances). Both levels of a model must hold the same parts, or parts double up or vanish.
- **A lamp is bulbs and a housing in one slot**, told apart by the material number in COLOR_0's last lane
  (vehicle-format.md section 4). Give the new lamp material 23, the lit filament's.

- **The game turns the right wheels half way round**, so all four face left (-x) in the file and sit alike about
  their bones. Mirrored ones show their backs and stick out.
- **The wheels are the donor's.** The game draws rim, tyre, disc and caliper itself at the wheel bones, and a mod shop can change them. `"stock_wheels": true` in `donor.json`
  leaves ours out of the near and mid model; the far model has to have wheels, and gets plain ones. `"track"` takes the suspension bones out to the arches of a wider car.
  (`rims.py` builds whole wheels over the donor's when `stock_wheels` is not set. In game they looked worse than the donor's.)
- **A part rests in several places of the archive**, the damage lattice and the collision among them. `carry_parts.py` moves them all; with only one of the two moved the game puts the
  part off by the difference. `check_build.py` compares them.
- **Behind the bumpers** `backing()` puts a curved inner wall, a crash beam and radiator fins, kept inside the painted sides and behind the lid.
- **Orders that lose their cone.** `reord.py` tries an order again with positions moved by 0.1 mm. If `check_build.py` still reports a meshlet
  without a normal cone, name the order in `"avoid_order"`.
- **`flip.py` must leave wheels alone**: the right ones lie facing the car, and it turned most of their disc round.
- **A finish is one point of a texture**, so everything that point does to the light happens to the whole part. Stock
  vertices often sit where the normal map leans; `uv=` in `transplant.sh` puts plain finishes on the spot stock uses for
  parts without artwork. On wheels the tangents run round the axle, or the light flashes with every turn.
- **Paint is judged by its reflections.** Thinned by shape alone (0.4 mm off), 16% of the visible paint had normals
  more than 5 degrees off, and reflections broke up at the panel edges. With normals weighed 40 times heavier it is
  0.7 mm off in shape and under 1% in shading.

State: `m340i_v9` drove in game and dents well, but its wheels flashed between silver and black, showed the Tulip's rims on
the right, and only its reversing lights lit, as two dots (docs/findings.md). `m340i_v10`, built by the steps above, passes
the offline checks, which flag all of that on v9. It is not tested in game yet.

## Another donor: `DONOR=donors/<car>`

The steps above are the '72 Tulip's. A folder in `donors/` holds what differs for another stock car (`donors/intruder` is the
first), and the scripts read it when `DONOR` names it: `donor.json` (archive models, slots, wheel places, bone names),
`budget_hi/mid/low.json`, `lampbones.json` (which source lamp goes on which bone, and in how many LEDs), `places.json`
(bones to move) and `glows.json` (registry glow points). Then:

1. Cut as above: `cut.py hi` and `mid`, `flip.py`, `cutl1.py`, `cutlow.py`, `mirror.py`.
2. `donor_lamps.py` puts the lamps on the donor's bones, `to_donor.py` scales and moves the groups into the donor's frame,
   `lamp_shape.py` makes lamps larger that are too small to be seen by day (only with `"lamp_shape"`), `backs.py` closes one-sided spots,
   `donor_glows.py` works out the glow points from the stock registry, `reord.py` checks the room.
3. `transplant_donor.py <stock near> <stock mid, every level> <stock far>` in place of `transplant.sh`; import as above.
4. `../build_cars.py <spec.json>` does the rest: import, `carry_parts.py` (seats, steering, hinges, track), `finish_car.py`, `place_bones.py`,
   `wheel_tangents.py`, `fix_cells.py`, `fit_glass_windows.py`, `check_build.py`, `registry_patch.py --glows` and `rpf9 verify-patch`. No `swap_bones.py`, because the
   lamps are on the donor's own lamp bones already. `"fixed_glass": true` in the spec puts the windows on the body, unbreakable, should broken glass look wrong.
5. `import_car.py install` finds the archive through `profiles/<car>.json` and the car's `donor.txt`.

**A lamp made of LEDs** lights section by section: TEXCOORD_3.u is (k+.5)/N, and the registry's glow points carry the same
number in `w`. The `section=` rule of `transplant_groups.py` writes it.

More keys of `donor.json` for lamps and hit shapes: `"glow_out"`: metres that a lamp's glow points stand in front of its surface (stock: -0.003, just behind its
glass). A signal whose stock lamp has a single glow point glares at night wherever that sits: give the lamp several points with a `lamps.json` ({lamp: [first, count]}, see `registry_patch.py`), 4 to 45 of them over its surface. Never park a point in the cabin: its light shows there, and the lamp no longer blinks to the eye. `relamp.json`: lamps that take another bone, material or kind of light (`relamp.py`). `"lamp_uv"`: the place in the shared lamp texture a lamp is drawn from. `"lamp_shape"`: see `lamp_shape.py`.
The M340i's badge picture is drawn: `roundel.py <texture folder>`.
`"raise"`: metres a part's bone and hit shape go up, for a donor part the new car does not have.

**Pictures: badges, dials and screens.** The cut turns every part into one plain finish; what the source car shows on a texture comes back on the
donor's own badge or decal slot, whose textures no other car uses (docs/findings.md, "Which textures are a car's own"). `donor.json` lists them:

- `"atlas"`: per slot group (`badge`, `screen`) the size of its textures, their numbers in the pack (`color`, `normal`) and the `material` number
  the slot is drawn with (120 shows the color texture). `../atlas.py <donor> <source textures> <out>` draws them.
- `"pictures"`: which part of a source texture (`from`) goes where in the atlas (`to`), and how the part is made (`as`): `own` keeps its triangles,
  `flat` makes one rectangle of them, `placed` puts a disc or rectangle at a given spot, for an emblem the source only has as geometry, and
  `outline` cuts lettering out of the picture as flat parts in a plain finish. The other keys are explained in `cut.py` and `atlas.py`.
- `"picture_covers"`: textures of parts that lie in front of the dials and are left out.

`"badge"` and `"screen"` in `budget_hi/mid.json` give each group its slot and room. `cut.py` writes the group with its UVs, `cutl1.py` copies the
badges, `transplant_donor.py` puts them in `slots`. The textures of all cars go in one pack, `../texture_pack.py`. Without that pack these slots
show scraps of the stock lettering, nothing worse.

`ytd_pictures.py` saves an add-on's textures as PNG, `preview.py` draws the cut groups with their pictures before anything is built.

`pictures.py <folder>` lists every part of a source car that carries a picture, and saves the pictures: look there first for what to keep.

**Grille mesh**: `"mesh"` in the budget files puts the grilles whose textures it lists on the donor's own cut-out grille material, a honeycomb.
It needs no changed texture.

`PLAIN=1` before `cut.py` leaves out everything that needs the changed pack; lettering cut as `outline` and the grille mesh stay. Build that one
too and test it first.

## Another car: `CAR=<car>`

`cut.py` holds the steps that every car shares; `cars/<car>.py` says which part of the source car is what. It is run inside `cut.py`, so it sees
the triangles as arrays (`T`, `cs` their middles in metres, `BN` bone, `PT` moving part, `tx` texture, `sh` shader, `area`) and fills in
`grp` (slot group), `fin` (finish), `bone` and `keep`. `cars/m5.py` is a good one to start from. It may also set:

- `PANELS(ax,y,z)`: which triangles are bonnet, bumpers and wings. Every panel gets the damage cells of the stock panel, so it dents and falls
  off as that one does. A bumper left on the body never falls off.
- `WHEEL` (parts of the wheel file and their finish) and `WHEEL_R` (its radius), for `rims.py`.
- `PLATE`: the number plates. They are left out, because the game hangs its own there.
- `SOFT`: parts so finely modelled that hard edges alone fill a slot, such as a honeycomb grille. They are welded before they are simplified.
- `ROUGH`: a factor on the allowed error, for parts nobody sees up close (insides of lamps).
- `CABIN`: the cabin's materials by texture: `iseat`, `iseatb` (second seat colour), `icarpet`, `iroof`, `ilow` (lower plastic), `imetal`, `itrim` (inlay), `iglass` (screens); the
  rest is dash. `transplant_donor.py` gives each the donor's own material number and grain.
- `WIPER_NEAR`: how close to the windscreen a long thin part has to lie to be a wiper. `HINGES`: a part's pivot, where the download's bone is somewhere else.
- `ONE_FINISH=True`: one finish per small piece. Trim is gloss outside and black behind it, and every change of finish is a seam that can't be
  simplified away. It took the M5's trim from 10.4 to 1.4 mm in the mid model, and the Land Cruiser's from 4.7 to 0.5 mm in the near one.

A downloaded car that comes in several fragments (body, wide arches, grille) is put into one file first: `merge_parts.py`.
`vis.py` works out what can be seen; `PLATES=<bones>` tells it what to look through.

`make_donor.py` writes most of a donor folder from the stock exports: slots, budgets, bones, lamp bones, and `most`, the vertices and triangles each slot
holds. `--sizes` adds only `most` to a folder made by hand. Look at the result: lamp rules and hinges still need an eye.

`backs.py <groups> <hi|mid|l1>` runs after `to_donor.py` and before `reord.py`. It closes what can be seen from behind, in the slots that have room; slot `under` in `donor.json` is an unused
stock slot of the underbody for that. Run it on fresh groups only, not twice.

More keys in `donor.json`: `own_sections` (lamps whose LED sections stay as they are), `material=` in a slot's rule (`<finishes>:<number>`, such as bulbs on 23).

For a new donor, `donors/<car>/bones.json` lists the slots that number their bones in one byte and the bones past 255, which must stay out of
them. The importer also refuses a bone that no stock part of the same model uses, so door parts go in the slots where the donor has doors.

`glaze.py` gives the windscreens the stock look vertex by vertex: the pane's black edge has a texture spot of its own, and one look for the whole
pane turns it solid grey. `donor_places.py` moves the seats together with the steering wheel, because the driver is posed by both.

`../build_cars.py <spec.json>` imports every car of one archive into one file, finishes it and checks it. State of each build: `docs/findings.md`.

## Spare panels

Every donor has bonnets and spoilers of the mod shop in its archive (`<car>_bonnet_01`, `<car>_spoiler_01`) that it can spawn with; the game then hides only the bone `bonnet_mesh`.
Our bonnet stays on `bonnet`, and `../hide_parts.py` makes those parts 64 times smaller, inside the car, and takes them out of the ray tracer: mark them `"hide": true` in `parts.json`
(`"shift"` moves one that would lie in the open). Don't rebuild them: that was `full6_*`, with torn bonnet edges and, probably, stutter everywhere.
Some have dented spare panels as well that the game puts on at random (`<car>_dmg_mod_bonnet_001`). Left alone, they show the donor's bonnet on the new
car. Look the names up in the archive's registry (CVehicleModResourceData), list them in `donors/<car>/parts.json`, export their stock models raw, and run

    DONOR=donors/<car> CAR=<car> python fill_parts.py out <stock exports> <new folder>

in the source car's folder after the cut. Give the new folder as `parts` and the stock exports as `stock_parts` in the spec of `build_cars.py`, which imports them
with the car and gives them their damage cells (`part_cells.py`). For few vertices a bumper needs two bones: painted skin on `bumper_f`, trim on `bumper_f2` (see `cars/m4.py`).

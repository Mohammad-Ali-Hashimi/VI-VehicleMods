# Cutting a car down to what you can see

A second route next to `gta5_car_groups.py`, written for the BMW M340i (2026-12-23). That car's hidden
engine parts used up the donor's budget and the panels came out full of holes. These scripts find out which
triangles can be seen (from outside, with the doors or the boot open, and from the cabin) and thin only
those, with the error spread evenly. They still hold this car's names (bones `misc_*`, texture names, budgets,
wheel places): read `cut.py` before using them on another car.

Work in an empty folder that holds the converted car: `m340i.glb`, `wheel.glb`, `tex/*.png`
(`openrage-cli mesh export`; the wheel is a physics child, `--entry N` with patch 0009). Nothing of a car
belongs in this repository.

    pip install numpy scipy trimesh embreex meshoptimizer scikit-image pillow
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
- **The donor's tyre is the tyre.** The game goes on drawing the donor's wheel, so `cut.py` leaves the car's own tyre out
  and `rims.py` puts the rim outside the donor's: a smooth lip, the spokes, a brake disc and caliper, and a dark dish that
  hides the donor's rim. How far the donor's wheel stands out differs from car to car: `"rims"` in `donor.json`. Its far
  model holds the wheel, but may have a flat dark middle instead of spokes; leave 1 cm more there.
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
   `donor_glows.py` works out the glow points from the stock registry, `reord.py` checks the room.
3. `transplant_donor.py <stock near> <stock mid, every level> <stock far>` in place of `transplant.sh`; import as above.
4. `finish_car.py`, `move_hinges.py` (steering wheel only), `place_bones.py`, `wheel_tangents.py` (far model too),
   `fix_cells.py`, `check_build.py`; no `swap_bones.py`, because the lamps are on the donor's own lamp bones already.
   Then `registry_patch.py --glows`, and `rpf9 verify-patch`.
5. `import_car.py install` finds the archive through `profiles/<car>.json` and the car's `donor.txt`.

**A lamp made of LEDs** lights section by section: TEXCOORD_3.u is (k+.5)/N, and the registry's glow points carry the same
number in `w`. The `section=` rule of `transplant_groups.py` writes it.

**Emblems with the donor's own normal map**: `"badge"` in `budget_hi/mid.json` names the slot's group, its room and the box of the map the
emblem fills (`"texture"`: the emblem's texture in the source, `bmwlogonew` if left out). `cut.py` writes that group with its UVs, `cutl1.py`
copies it, `transplant_donor.py` puts it in `slots`' `badge`. The map comes from `../badge_atlas.py` and reaches the console in one pack for all
cars, `../texture_pack.py`. Without that pack the emblems show scraps of the stock lettering, nothing worse.

`pictures.py <folder>` lists every part of a source car that carries a picture, and saves the pictures: look there first for what to keep.

**Screens and grille mesh** work the same way: `"screen"` (the cabin's displays on a cut-out decal slot, pictures from `../screen_atlas.py`) and
`"mesh"` (grilles on the donor's own cut-out grille material, which needs no changed texture). `PLAIN=1` before `cut.py` leaves out everything that
needs the changed pack; build that one too, as a fallback.

State: `m340i_intruder` passes the offline checks and is not tested in game yet.

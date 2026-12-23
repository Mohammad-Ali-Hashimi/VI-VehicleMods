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
  `finish_car.py --anchors g_hi/anchors.json` (glass, damage lanes, plate, bone lists); `move_hinges.py` (doors, boot,
  steering wheel); `place_bones.py ... places.json` (lamps, door handles, exhausts); `swap_bones.py ... plate_r
  boot_breakin`; `check_build.py --rt newkey --glows glows.json`, which must find no problems.
- `registry_patch.py --wheel-width 0.06 --glows glows.json`: hides the donor's own wheels, moves lamp glows.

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

State: `m340i_v7` drew and drove in game with dead lamps, chrome trim and parts that left the car once it was dented
(docs/findings.md). `m340i_v8`, built by the steps above, passes the offline checks and is not tested in game yet.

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
    python <here>/cutlow.py              # g_low: far model, one closed skin round the car
    python <here>/reord.py               # triangle order; stops if a part would not fit its slot
    python <here>/view.py g_hi g_hi.jpg  # look before building

Then, as for any car:

- `transplant_groups.py` for each of the three models. The Tulip's profile rules, plus
  `tag=gloss:0.1:bone:window_lr_frame tag=chrome:1.1:bone:grill tag=steel:1.1:bone:exhaust_pipe_lr`. The far
  model takes its looks by place (`@x,y,z,nx,ny,nz`), since its one texture is unwrapped over the whole car.
- `rpf9 import` with `VIMOD_RT=newkey`; every model must be taken back.
- `finish_car.py --anchors g_hi/anchors.json` (plate), `move_hinges.py` (doors, boot, steering wheel),
  then `check_build.py`, on all three.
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

State: `m340i_v6` was built this way and passes `check_build.py`. Not tested in game yet.

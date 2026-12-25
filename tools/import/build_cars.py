#!/usr/bin/env python3
"""Build one or more prepared cars into ONE patched copy of an archive, finish them and check them.

The PS5 can use only one patched copy of an archive, so every car that lives in the same archive goes into the same
build. For each car the visible_cut steps leave a folder `out/` with one folder per model (hi, mid, far) and
anchors.json; its numbers sit in visible_cut/donors/<car>/ (donor.json, places.json, glows.json).

    python tools/import/build_cars.py <spec.json>

<spec.json>:
  {"cli": "bin/openrage-cli", "exe": "game/eboot.self.bin", "archive": "<stock>.rpf", "work": "<empty folder>",
   "cars": [{"donor": "intruder", "from": "<that car's out/>", "registry": "<stock registry>.xml",
             "stock": {"hi": "<raw export of the stock model>", "mid": "...", "far": "..."},
             "parts": "<folder from visible_cut/fill_parts.py>", "stock_parts": "<raw exports of the donor's own>"}]}

  "fixed_glass": true   windows that never break: the way back if broken glass goes wrong (glass_to_body.py)

The build is <work>/out/<archive>.rpf; a line per finding is printed, and the steps' own output is in <work>/<car>_<model>.log."""
import concurrent.futures
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "research")]
import finish_car  # noqa: E402
import vehfmt  # noqa: E402


def run(args, log, **env):
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True, env={**os.environ, **env})
    log.write(f"$ {' '.join(os.path.basename(str(a)) for a in args[:3])}\n{r.stdout}{r.stderr}\n")
    log.flush()
    if r.returncode and "finding" not in r.stdout + r.stderr:
        log.write(f"exit {r.returncode}\n")
    return r


def carried_parts(J, places, stock):
    """(what carry_parts.py moves, the bones that go with it, the places left for place_bones.py)"""
    car = vehfmt.load(stock)
    at = lambda n: finish_car.world_pos(car, car.bone_by_name[n])
    text = lambda p: ",".join(f"{x:.4f}" for x in p)
    parts, bones = [], []

    def carry(kind, bone, spec):
        if bone in car.bone_by_name:
            parts.append(f"{kind}:{bone}={spec}")
            bones.append(bone)
    # The front seats, with the driver and everything on them; the steering column with its wheel. The game sets how far these
    # stand along each axis in `interior` anew every moment (their bones have the bits 0x70), to the donor's numbers: with only
    # them moved the driver stayed where the donor's sits. So `interior` itself goes back, down and to the driver's place, and they keep their place in it.
    if "seat_dside_f" in places and "interior" in car.bone_by_name:
        d = [b - a for a, b in zip(at("seat_dside_f"), places["seat_dside_f"])]
        carry("hinge", "interior", f"~{d[0]:.4f},~{d[1]:.4f},~{d[2]:.4f}")
    for root, held in (("seat_base_lf_mover", "seat_dside_f"), ("seat_base_rf_mover", "seat_pside_f"), ("steer_parent", "steeringwheel")):
        if held in places:
            carry("part", root, f"@{held}:{text(places[held])}")
            bones.append(held)
    for n in ("seat_dside_r", "seat_pside_r"):
        if n in places:
            carry("part", n, text(places[n]))
    # what lies in the boot goes with the boot's end, or it sticks out through the lid
    back = places["plate_r"][1] - at("plate_r")[1]
    for n in ("cargo_volume", "body_storage"):
        carry("part", n, f"-,~{back:.4f},-")
    for n, d in J.get("hinges", {}).items():        # these turn at the new edge: along the car, or [along, up]
        carry("hinge", n, f"-,~{d},-" if not isinstance(d, list) else f"-,~{d[0]},~{d[1]}")
    for n, d in J.get("track", {}).items():         # the wheels further out, for a wider body
        carry("part", n, f"~{d},-,-")
    for n, d in J.get("raise", {}).items():         # a hit shape of a part this car lacks, further off the ground: the Drafter's splitter
        carry("part", n, f"-,-,~{d}")               # hangs 11 cm above it and, unseen on the M4, tore the front bumper off at every curb
    left = {n: p for n, p in places.items() if n not in bones and not n.startswith("wheel_")}
    return parts, bones, left


def main():
    spec = json.load(open(sys.argv[1]))
    cli, exe, stock, work = (os.path.abspath(os.path.expanduser(spec[k])) for k in ("cli", "exe", "archive", "work"))
    name = os.path.basename(stock)
    built = os.path.join(work, "out", name)
    src = os.path.join(work, "from", name)
    os.makedirs(src, exist_ok=True)
    cars = []
    for car in spec["cars"]:
        d = os.path.join(HERE, "visible_cut", "donors", car["donor"])
        cars.append({**car, "dir": d, "J": json.load(open(os.path.join(d, "donor.json")))})
        for model in cars[-1]["J"]["models"].values():
            to = os.path.join(src, model)
            shutil.rmtree(to, ignore_errors=True)
            shutil.copytree(os.path.join(car["from"], model), to)
        for part in os.listdir(car["parts"]) if car.get("parts") else ():
            shutil.copytree(os.path.join(car["parts"], part), os.path.join(src, part), dirs_exist_ok=True)
    main_log = open(os.path.join(work, "build.log"), "w")
    r = run([cli, "rpf9", "import", stock, "--from", os.path.join(work, "from"), "--out", os.path.join(work, "out"),
             "--exe", exe], main_log, VIMOD_RT="newkey", VIMOD_EVERY_LOD="1")
    print("\n".join(x for x in (r.stdout + r.stderr).splitlines() if "fragment" in x or "row(s)" in x or "rror" in x or "not taken" in x)[-3000:], flush=True)
    if r.returncode or not os.path.exists(built):
        sys.exit("the import failed, see build.log")
    rows = json.loads(run([cli, "rpf9", "list", stock, "--json", "--exe", exe], main_log).stdout)

    def start_of(model):
        """Where a model's row starts: its folder is named by hash, or by name for the models openrage has a name for."""
        stem = model.split(".")[0]
        hit = [q["start"] for q in rows if q["kind"] == "fragment" and
               (stem == "hash_" + q["hash"][2:] or (q["name"] or "").split("/")[-1].split(".")[0] == stem)]
        if len(set(hit)) != 1:
            raise SystemExit(f"{model}: {len(hit)} rows")
        return hit[0]

    def finish(car, which):
        J, model = car["J"], car["J"]["models"][which]
        start, stockdir, near = start_of(model), car["stock"][which], car["stock"]["hi"]
        log = open(os.path.join(work, f"{car['donor']}_{which}.log"), "w")
        parts, carried, rest = carried_parts(J, json.load(open(os.path.join(car["dir"], "places.json"))), stockdir)
        places = os.path.join(work, f"{car['donor']}_{which}_places.json")
        json.dump(rest, open(places, "w"))
        raw = os.path.join(work, "x", f"{car['donor']}_{which}")

        def export():
            shutil.rmtree(raw, ignore_errors=True)
            run([cli, "rpf9", "export", built, "--out", raw, "--kind", "fragment", "--under", f"{name}/{model}", "--exe", exe],
                log, VIMOD_EVERY_LOD="1", VIMOD_RAW="1")
            return os.path.join(raw, name, model)

        def step(tool, *args):
            return run([sys.executable, os.path.join(HERE, tool), *args], log)
        glass = [] if spec.get("fixed_glass") else ["--breakable-glass"]
        step("carry_parts.py", built, start, export(), *parts)      # first: it needs the bones as the donor has them
        step("finish_car.py", built, start, export(), stockdir, near, "--keep-seats", *glass,
             "--anchors", os.path.join(car["from"], "anchors.json"), "--carried", ",".join(carried))
        step("place_bones.py", built, start, export(), places)
        step("wheel_tangents.py", built, start, export())       # the far model's wheels; the near ones are the game's own
        far, relamp = car["stock"]["far"], os.path.join(car["dir"], "relamp.json")
        if which != "far":
            step("like_stock.py", built, start, export(), stockdir, far, near)
            if os.path.exists(relamp):
                step("relamp.py", built, start, export(), relamp)
        step("fix_cells.py", built, start, export(), stockdir, near, "--dent-moved", "--lattice", far)
        step("fix_bone_masks.py", built, start, export(), stockdir)
        if glass:
            step("fit_glass_windows.py", built, start, export(), car["near"], near, stockdir)
        step("glass_layers.py", built, start, export())
        step("fit_places.py", built, start, export(), stockdir, near, car["near"])
        r = step("check_build.py", export(), stockdir, "--rt", "newkey", "--cells", near,
                 "--glows", os.path.join(car["dir"], "glows.json"), "--dent-moved", "--lattice", far)
        return f"=== {car['donor']} {which} (row at {start})\n" + (r.stdout + r.stderr)[-2500:]

    for car in cars:        # every level's windows are fitted to the near model's panes
        model = car["J"]["models"]["hi"]
        car["near"] = os.path.join(work, "near", name, model)
        shutil.rmtree(car["near"], ignore_errors=True)
        run([cli, "rpf9", "export", built, "--out", os.path.join(work, "near"), "--kind", "fragment", "--under", f"{name}/{model}",
             "--exe", exe], main_log, VIMOD_EVERY_LOD="1", VIMOD_RAW="1")

    with concurrent.futures.ThreadPoolExecutor(max_workers=os.cpu_count() or 2) as pool:
        for text in pool.map(lambda a: finish(*a), [(c, w) for c in cars for w in c["J"]["models"]]):
            print(text, flush=True)
    def finish_part(car, listed, part):
        """A spare panel (a dented bonnet the game puts on at random): one bone, so only its damage cells follow the new shape"""
        raw, stem = os.path.join(work, "x", part), part.split(".")[0]
        log = open(os.path.join(work, f"part_{stem}.log"), "w")

        def export():
            shutil.rmtree(raw, ignore_errors=True)
            run([cli, "rpf9", "export", built, "--out", raw, "--kind", "fragment", "--under", f"{name}/{part}", "--exe", exe], log, VIMOD_EVERY_LOD="1", VIMOD_RAW="1")
            return os.path.join(raw, name, part)
        old = os.path.join(car["stock_parts"], part)
        spare = next(p for p in listed if part[5:21] in (p["hi"], p["mid"], p["far"]))
        bone = spare["bone"]
        cells = [sys.executable, os.path.join(HERE, "part_cells.py"), built, start_of(part)]
        rest = [bone, old, car["stock"]["hi"], car["stock_parts"]]
        r, c = run([*cells, export(), *rest], log), run([*cells, export(), *rest, "--check"], log)
        shutil.rmtree(raw, ignore_errors=True)
        return part, r.returncode, (c.stdout + c.stderr).strip()

    for car in cars:
        if car.get("parts"):
            with open(os.path.join(HERE, "visible_cut", "donors", car["donor"], "parts.json")) as f:
                listed = json.load(f)
            with concurrent.futures.ThreadPoolExecutor(max_workers=os.cpu_count() or 2) as pool:
                done = list(pool.map(lambda p: finish_part(car, listed, p), sorted(os.listdir(car["parts"]))))
            bad = [d for d in done if d[1] or "no problems found" not in d[2]]
            print(f"parts {car['donor']}: {len(done)}, {len(bad)} with problems", *(f"\n  {p} exit {code}: {text[-400:]}" for p, code, text in bad[:4]))
    for car in cars:
        lamps = os.path.join(car["dir"], "lamps.json")
        r = run([sys.executable, os.path.join(HERE, "registry_patch.py"), built, car["registry"], car["J"]["name"],
                 "--glows", os.path.join(car["dir"], "glows.json"), *(["--lamps", lamps] if os.path.exists(lamps) else [])], main_log)
        print(f"registry {car['donor']}:", (r.stdout + r.stderr).strip()[-300:])
    lists = [p for p in (os.path.join(car["dir"], "parts.json") for car in cars) if os.path.exists(p)]
    if lists:       # the mod shop's bonnets and spoilers, out of sight
        r = run([sys.executable, os.path.join(HERE, "hide_parts.py"), built, cli, exe, *lists], main_log)
        print("mod-shop parts:", len(r.stdout.splitlines()), "hidden" if not r.returncode else r.stderr[-400:])
    r = run([cli, "rpf9", "verify-patch", stock, built, "--exe", exe], main_log)
    print((r.stdout + r.stderr).strip()[-600:])


if __name__ == "__main__":
    main()

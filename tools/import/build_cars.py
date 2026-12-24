#!/usr/bin/env python3
"""Build one or more prepared cars into ONE patched copy of an archive, finish them and check them.

The PS5 can use only one patched copy of an archive, so every car that lives in the same archive goes into the same
build. For each car the visible_cut steps leave a folder `out/` with one folder per model (hi, mid, far) and
anchors.json; its numbers sit in visible_cut/donors/<car>/ (donor.json, places.json, glows.json).

    python tools/import/build_cars.py <spec.json>

<spec.json>:
  {"cli": "bin/openrage-cli", "exe": "game/eboot.self.bin", "archive": "<stock>.rpf", "work": "<empty folder>",
   "cars": [{"donor": "intruder", "from": "<that car's out/>", "registry": "<stock registry>.xml",
             "stock": {"hi": "<raw export of the stock model>", "mid": "...", "far": "..."}}]}

  "dent_moved": true   parts whose hinge moves (donor.json "hinges") keep the damage cells, so that they dent; a trial, see fix_cells.py

The build is <work>/out/<archive>.rpf; a line per finding is printed, and the steps' own output is in <work>/<car>_<model>.log."""
import concurrent.futures
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def run(args, log, **env):
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True, env={**os.environ, **env})
    log.write(f"$ {' '.join(os.path.basename(str(a)) for a in args[:3])}\n{r.stdout}{r.stderr}\n")
    log.flush()
    if r.returncode and "finding" not in r.stdout + r.stderr:
        log.write(f"exit {r.returncode}\n")
    return r


def main():
    spec = json.load(open(sys.argv[1]))
    cli, exe, stock, work = (os.path.abspath(os.path.expanduser(spec[k])) for k in ("cli", "exe", "archive", "work"))
    name = os.path.basename(stock)
    built = os.path.join(work, "out", name)
    src = os.path.join(work, "from", name)
    os.makedirs(src, exist_ok=True)
    dent = ["--dent-moved"] if spec.get("dent_moved") else []
    cars = []
    for car in spec["cars"]:
        d = os.path.join(HERE, "visible_cut", "donors", car["donor"])
        cars.append({**car, "dir": d, "J": json.load(open(os.path.join(d, "donor.json")))})
        for model in cars[-1]["J"]["models"].values():
            to = os.path.join(src, model)
            shutil.rmtree(to, ignore_errors=True)
            shutil.copytree(os.path.join(car["from"], model), to)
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
        places = os.path.join(car["dir"], "places.json")
        wheel = ",".join(f"{v:.3f}" for v in json.load(open(places))["steeringwheel"])
        moved = [f"{n}=-,~{d},-" for n, d in J.get("hinges", {}).items()]      # these turn at the new edge
        raw = os.path.join(work, "x", f"{car['donor']}_{which}")

        def export():
            shutil.rmtree(raw, ignore_errors=True)
            run([cli, "rpf9", "export", built, "--out", raw, "--kind", "fragment", "--under", f"{name}/{model}", "--exe", exe],
                log, VIMOD_EVERY_LOD="1", VIMOD_RAW="1")
            return os.path.join(raw, name, model)

        def step(tool, *args):
            return run([sys.executable, os.path.join(HERE, tool), *args], log)
        step("finish_car.py", built, start, export(), stockdir, near, "--anchors", os.path.join(car["from"], "anchors.json"))
        step("move_hinges.py", built, start, export(), f"steeringwheel={wheel}", *moved)
        step("place_bones.py", built, start, export(), places)
        step("rig_table.py", built, start, export())
        step("wheel_tangents.py", built, start, export())
        step("fix_cells.py", built, start, export(), stockdir, near, *dent)
        r = step("check_build.py", export(), stockdir, "--rt", "newkey", "--cells", near,
                 "--glows", os.path.join(car["dir"], "glows.json"), *dent)
        return f"=== {car['donor']} {which} (row at {start})\n" + (r.stdout + r.stderr)[-2500:]

    with concurrent.futures.ThreadPoolExecutor(max_workers=os.cpu_count() or 2) as pool:
        for text in pool.map(lambda a: finish(*a), [(c, w) for c in cars for w in c["J"]["models"]]):
            print(text, flush=True)
    for car in cars:
        r = run([sys.executable, os.path.join(HERE, "registry_patch.py"), built, car["registry"], car["J"]["name"],
                 "--glows", os.path.join(car["dir"], "glows.json")], main_log)
        print(f"registry {car['donor']}:", (r.stdout + r.stderr).strip()[-300:])
    r = run([cli, "rpf9", "verify-patch", stock, built, "--exe", exe], main_log)
    print((r.stdout + r.stderr).strip()[-600:])


if __name__ == "__main__":
    main()

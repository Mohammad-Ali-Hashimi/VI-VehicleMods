#!/usr/bin/env python3
"""Measure the stock cars, to pick one for an import: room, doors, wheelbase and size.

  python tools/research/measure_cars.py                        every archive in game/donor/
  python tools/research/measure_cars.py vehicles_cars_suv ...  only these
  python tools/research/measure_cars.py --show                 the table again, measuring nothing

Get the archives with tools/import/copy_cars.py. A car's near model (`<car>_hi`) and mid model are exported
raw (openrage patch 0003), measured and not kept. Results go to game/research/cars.json, archive by archive.

Room is what the writer can use in place: each geometry's vertices, triangles and bytes. The numbers are the
stock model's own, not a profile's budgets, which keep some of it free.
"""
import argparse
import json
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / "import")]
import import_car  # noqa: E402
import vehfmt  # noqa: E402

ROOT = import_car.ROOT
OUT = ROOT / "game" / "research" / "cars.json"
SMALLEST = 2_000_000    # bytes: cars' near and mid models are 4 to 12 MB, mod parts far less
DOORS = {"door_dside_f": "lf", "door_pside_f": "rf", "door_dside_r": "lr", "door_pside_r": "rr"}


def rows(archive):
    """The archive's fragments big enough to be a car: [(size, hash)]; a row's size is the gap to the next."""
    out = "\n".join(import_car.openrage("rpf9", "list", import_car.rel(archive), "--json", "--exe",
                                        import_car.rel(import_car.EXE), quiet=True))
    table = sorted(json.loads(out[out.index("["):out.rindex("]") + 1]), key=lambda r: r["start"])
    ends = [r["start"] for r in table[1:]] + [archive.stat().st_size]
    return [(end - r["start"], r["hash"][2:]) for r, end in zip(table, ends)
            if r["kind"] == "fragment" and end - r["start"] >= SMALLEST]


def places(car):
    """Every bone's place in the car's frame."""
    done = []
    for b in car.bones:
        x, y, z, w = b.rotation
        turn = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                         [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                         [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
        move = np.array(b.translation)
        if b.parent >= 0:
            pt, pm = done[b.parent]
            turn, move = pt @ turn, pt @ move + pm
        done.append((turn, move))
    return {b.name: m for b, (_, m) in zip(car.bones, done)}


def under(car):
    """{bone index: which opening part it belongs to}, through its parents."""
    part = {}
    for b in car.bones:
        own = DOORS.get(b.name) or (b.name if b.name in ("bonnet", "boot") else None)
        part[b.index] = own or part.get(b.parent)
    return part


def main_bone(car, model, g):
    """Each vertex's strongest bone; None where the geometry stores none (it is on the model's own bone)."""
    j = g.joints(20)
    if j is None:
        return None
    w = g.weights(16)
    lane = np.zeros(g.count, int) if w is None else w[:, :4].argmax(1)
    name = car.palette_map(model)
    numbers = j[np.arange(g.count), lane] & 0xFFF
    look = {int(i): name(int(i)) for i in np.unique(numbers)}
    return np.array([look[int(i)] if isinstance(look[int(i)], int) else -1 for i in numbers])


def measure(car):
    at, part = places(car), under(car)
    parts, slots = {}, []
    for m in car.models:
        if m.level:
            continue
        for g in m.geometries:
            bones = main_bone(car, m, g)
            share = 0.0
            if bones is not None and len(g.triangles):
                of = np.array([part.get(int(b)) or "" for b in bones])[g.triangles[:, 0]]
                for name, n in zip(*np.unique(of, return_counts=True)):
                    if name:
                        parts[str(name)] = parts.get(str(name), 0) + int(n)
                share = float(np.isin(of, list(DOORS.values())).mean())
            slots.append({"slot": f"{m.index}.{g.index}", "shader": f"{g.shader_hash:08x}", "vertices": g.count,
                          "triangles": len(g.triangles), "vertex_bytes": len(g.data),
                          "index_bytes": len(g.index_data), "on_doors": round(share, 2)})
    wheels = [at.get(f"wheel_{w}") for w in ("lf", "rf", "lr", "rr")]
    lo, hi = (np.array(v) for v in car.box)
    out = {"vertices": sum(s["vertices"] for s in slots), "triangles": sum(s["triangles"] for s in slots),
           "bytes": sum(s["vertex_bytes"] + s["index_bytes"] for s in slots),
           "size": [round(float(v), 3) for v in (hi - lo)[[1, 0, 2]]],
           "parts": parts, "slots": slots,
           # a slot of their own for the doors: without one, imported doors tore (findings.md, the Bogan)
           "door_slots": [s["slot"] for s in slots if s["on_doors"] > 0.8 and s["triangles"] > 500],
           "seats": sum(b.name.startswith("seat_") and b.name.split("_")[1] in ("dside", "pside")
                        for b in car.bones)}
    if all(w is not None for w in wheels):
        lf, rf, lr, rr = wheels
        out["wheelbase"] = round(float((lf[1] + rf[1] - lr[1] - rr[1]) / 2), 3)
        out["track"] = round(float(rf[0] - lf[0]), 3)
        out["axles"] = [round(float(v), 4) for v in ((lf[1] + rf[1]) / 2, (lr[1] + rr[1]) / 2,
                                                     (lf[2] + rf[2] + lr[2] + rr[2]) / 4)]
    return out


def archive_cars(archive):
    cars = {}
    todo = rows(archive)
    for i, (size, h) in enumerate(todo):
        with tempfile.TemporaryDirectory(dir=OUT.parent, prefix="raw-", ignore_cleanup_errors=True) as tmp:
            import_car.raw_export(archive, f"hash_{h}", Path(tmp) / "x")
            try:
                car = vehfmt.load(str(Path(tmp) / "x"))
                name = car.drawable_name.split(".")[0]
                print(f"  {i + 1}/{len(todo)} {name}", flush=True)
                stem, _, kind = name.rpartition("_")
                if kind not in ("hi", "mid"):
                    continue
                m = measure(car)
            except Exception as e:  # noqa: BLE001  (one odd model must not stop the rest)
                print(f"  {i + 1}/{len(todo)} hash_{h}: not measured ({e!r})", flush=True)
                continue
        c = cars.setdefault(stem, {})
        c[kind] = dict(m, fragment=f"hash_{h}", row_bytes=size) if kind == "hi" else \
            {"fragment": f"hash_{h}", "row_bytes": size, "vertices": m["vertices"], "triangles": m["triangles"],
             "bytes": m["bytes"]}
    return cars


def show(data):
    print(f"\n{'car':20}{'archive':10}{'triangles':>10}{'vertices':>10}{'MB':>6}{'doors':>7}{'own slot':>9}"
          f"{'wheelbase':>10}{'length':>8}{'width':>7}{'height':>7}")
    every = [(a, n, c["hi"]) for a, cars in data.items() for n, c in cars.items() if "hi" in c]
    for a, n, c in sorted(every, key=lambda x: -x[2]["triangles"]):
        doors = sum(c["parts"].get(d, 0) > 50 for d in DOORS.values())
        print(f"{n:20}{a.replace('vehicles_cars_', ''):10}{c['triangles']:>10,}{c['vertices']:>10,}"
              f"{c['bytes'] / 1e6:>6.1f}{doors:>7}{'yes' if c['door_slots'] else 'no':>9}"
              f"{c.get('wheelbase', 0):>10.2f}{c['size'][0]:>8.2f}{c['size'][1]:>7.2f}{c['size'][2]:>7.2f}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("archives", nargs="*")
    p.add_argument("--show", action="store_true")
    a = p.parse_args()
    data = json.loads(OUT.read_text()) if OUT.exists() else {}
    if not a.show:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        donor = ROOT / "game" / "donor"
        for stem in a.archives or sorted(d.name for d in donor.glob("vehicles_*")):
            archive = donor / stem / f"{stem}.rpf"
            if not archive.exists():
                sys.exit(f"{archive} is missing: run tools/import/copy_cars.py")
            print(f"== {stem}", flush=True)
            data[stem] = archive_cars(archive)
            OUT.write_text(json.dumps(data, indent=1) + "\n")
    show(data)


if __name__ == "__main__":
    main()

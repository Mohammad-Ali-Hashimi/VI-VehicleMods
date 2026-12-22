#!/usr/bin/env python3
"""Control tests for the GPU hang on firmware 12.70: the '72 Tulip's OWN body paint, rebuilt.

    python tools/research/control_build.py <variant>
    python tools/import/import_car.py install tulipself_<variant>

Nothing of a new car is in it: the first 60 % of the stock paint's triangles go through the same steps as a
new car, so part of the Tulip's body is missing in game. The variants differ in one thing each:
    keep     as before the fix: the ray tracer is pointed at the stock shape's data (hung on 12.70)
    off      the model is not handed to the ray tracer (what a normal build does now)
    newkey   ray traced under a new key, so the stock shape's data is not found
    anchor   off, and no meshlet can be culled whole by facing away (VIMOD_ANCHOR)
Output: game/custom/tulipself_<variant>/out/tulip/. Only this PC is touched.
"""
import json
import shutil
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools"
sys.path[:0] = [str(TOOLS / "import"), str(TOOLS / "console")]
import import_car as ic  # noqa: E402

VARIANTS = {"keep": ("keep", False), "off": ("off", False), "newkey": ("newkey", False), "anchor": ("off", True)}
DT = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32, 5120: np.int8, 5122: np.int16}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def own_paint(folder, stem, out, mesh=1, prim=0, share=0.6):
    """groups/self.npz: the stock slot's own vertices and the first `share` of its triangles."""
    g = json.loads((folder / f"{stem}.gltf").read_text(encoding="utf-8"))
    buf = np.frombuffer((folder / f"{stem}.bin").read_bytes(), np.uint8)

    def read(i):
        a = g["accessors"][i]
        v = g["bufferViews"][a["bufferView"]]
        dt, nc = DT[a["componentType"]], NC[a["type"]]
        size = np.dtype(dt).itemsize * nc
        at = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        rows = at + np.arange(a["count"])[:, None] * (v.get("byteStride") or size) + np.arange(size)[None, :]
        return np.frombuffer(buf[rows].tobytes(), dt).reshape(a["count"], nc)

    p = g["meshes"][mesh]["primitives"][prim]
    at = p["attributes"]
    idx = read(p["indices"]).reshape(-1, 3).astype(np.int64)
    total = len(idx)
    idx = idx[:int(total * share)]
    used, flat = np.unique(idx, return_inverse=True)
    uv = read(at["TEXCOORD_0"])[used].astype(np.float32)
    bones = read(at["JOINTS_0"])[used, 0].astype(int)
    names = [g["nodes"][j].get("name") for j in g["skins"][0]["joints"]]
    kinds, tag = np.unique(bones, return_inverse=True)
    out.mkdir(parents=True, exist_ok=True)
    np.savez(out / "self.npz", pos=read(at["POSITION"])[used], nrm=read(at["NORMAL"])[used],
             uv=np.column_stack([uv[:, 0], 1.0 - uv[:, 1]]), idx=flat.reshape(-1, 3).astype(np.uint32),
             tag=tag.reshape(-1), tags=np.array([f"paint@b.{names[k]}" for k in kinds]))
    print(f"the Tulip's own paint: {len(used)} vertices, {len(idx)} of {total} triangles, {len(kinds)} bones")


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in VARIANTS:
        sys.exit(__doc__)
    variant = sys.argv[1]
    rt, anchor = VARIANTS[variant]
    ic.OPTIONS.update(rt=rt, anchor=anchor)
    prof = ic.load_profile("tulip")
    arc, _ = ic.donor_paths(prof)
    export = ic.ensure_export(prof)
    name, frag = prof["archive"]["name"], prof["fragment"]
    folder = export / name / f"{frag}.fragment"
    work = ROOT / "game" / "custom" / f"tulipself_{variant}"
    for d in ("groups", "from", "out"):
        shutil.rmtree(work / d, ignore_errors=True)
    own_paint(folder, frag, work / "groups")
    ic.run([sys.executable, TOOLS / "import" / "transplant_groups.py", folder, frag, work / "groups",
            work / "from" / name / f"{frag}.fragment", prof["bone"], "put=1.0:self"])
    (work / "donor.txt").write_text("tulip")
    out = work / "out" / "tulip"
    ic.openrage("rpf9", "import", ic.rel(arc), "--from", ic.rel(work / "from"), "--out", ic.rel(out),
                "--exe", ic.rel(ic.EXE), tool_env=ic.writer_env())
    if (out / name).stat().st_size != prof["archive"]["size"]:
        sys.exit("the archive changed size")
    ic.check(prof, work, out / name, arc, [(frag, "raw")])
    print(f"\ndone: {ic.rel(out / name)}\nnext: python tools/import/import_car.py install tulipself_{variant}")


if __name__ == "__main__":
    main()

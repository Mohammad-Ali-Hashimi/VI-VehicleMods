#!/usr/bin/env python3
"""In-game experiments on the stock Tulip: change one vertex field of one part, nothing else.

    python tools/research/exp_tulip_parts.py <test> <out.rpf>

Tests (each patches bytes in place in a copy of the stock vehicles_cars_muscle.rpf; same size):
  door-cell   every door_dside_f vertex in cell form gets lane 0 of channel 33 set to the body
              cell nearest the door (parameters kept). Blend indices and meshlet words untouched.
  boot-index  every vertex bound only to boot_mesh gets its blend index set to bodyshell, and
              every meshlet naming boot_mesh gets word 0xFFFF. Channel 33 untouched.
  door-word   every meshlet whose bone word is door_dside_f gets the word of bodyshell. Vertices
              (blend indices, channel 33) untouched.
  none        a byte-identical copy (control).
Reads the stock raw export in game/research/raw/tulip (VIMOD_RAW=1 rpf9 export).
"""
import shutil
import struct
import sys
from collections import Counter, defaultdict

import numpy as np

sys.path.insert(0, "tools/research")
import vehfmt  # noqa: E402
from skin_census import vertex_bones  # noqa: E402

STOCK = "game/donor/vehicles_cars_muscle/vehicles_cars_muscle.rpf"
ROW_START = 727449600          # rpf9 list --json "start" of hash_c414b4a1b312090f (tulip_hi)
BODY_AT = ROW_START + 0x10     # the raw-stored body starts after the row's 16-byte slot


def cell_owners(car):
    owners = defaultdict(Counter)
    centres = defaultdict(list)
    for m in car.models:
        for g in m.geometries:
            c, vb = g.ch33(), vertex_bones(car, m, g)
            if c is None or vb is None:
                continue
            P = g.positions()
            for i in range(g.count):
                if c[i, 0] & 0x8000:
                    continue
                for b in vb[i]:
                    owners[int(c[i, 0])][car.bone_name(b)] += 1
                centres[int(c[i, 0])].append(P[i])
    return ({k: v.most_common(1)[0][0] for k, v in owners.items()},
            {k: np.mean(v, axis=0) for k, v in centres.items()})


def main():
    test, out = sys.argv[1], sys.argv[2]
    car = vehfmt.load("game/research/raw/tulip")
    phys_at = BODY_AT + len(car.v)
    with open(STOCK, "rb") as f:
        f.seek(BODY_AT)
        assert f.read(len(car.v)) == car.v, "stock archive and export differ"
    patches = []   # (file offset, bytes)
    bone = car.bone_by_name
    if test == "door-cell":
        owner, centre = cell_owners(car)
        door = bone["door_dside_f"].index
        body_cells = [k for k, o in owner.items() if o in ("bodyshell", "chassis")]
        moved = Counter()
        for m in car.models:
            for g in m.geometries:
                c, vb = g.ch33(), vertex_bones(car, m, g)
                if c is None or vb is None:
                    continue
                P = g.positions()
                idx = [i for i in range(g.count) if vb[i] == frozenset([door]) and not c[i, 0] & 0x8000]
                if not idx:
                    continue
                mid = P[idx].mean(axis=0)
                target = min(body_cells, key=lambda k: np.linalg.norm(centre[k] - mid))
                ch = g.channels[33]
                for i in idx:
                    at = g.data_at + ch.offset + ch.size * i
                    patches.append((phys_at + at, struct.pack("<H", target)))
                moved[(m.index, g.index, target, owner[target])] += len(idx)
        print("door_dside_f cell-form vertices moved to a body cell:", dict(moved))
    elif test == "boot-index":
        boot, body = bone["boot_mesh"].index, bone["bodyshell"].index
        done = Counter()
        for m in car.models:
            for g in m.geometries:
                j = g.joints(20)
                if j is None:
                    continue
                ch = g.channels[20]
                w = g.weights(16)
                for i in range(g.count):
                    lanes = [k for k in range(4) if (j[i, k] & 0xFFF) == boot and (w is None and k == 0 or w is not None and w[i, k] > 0)]
                    if not lanes:
                        continue
                    if w is not None and any(w[i, k] > 0 and (j[i, k] & 0xFFF) != boot for k in range(4)):
                        continue   # blended with another bone: leave it
                    at = g.data_at + ch.offset + ch.size * i
                    if (ch.code, ch.size) == (0x3E, 1):
                        patches.append((phys_at + at, bytes([body])))
                    elif (ch.code, ch.size) == (0x39, 2):
                        patches.append((phys_at + at, struct.pack("<H", body)))
                    elif (ch.code, ch.size) == (0x0C, 8):
                        for k in lanes:
                            patches.append((phys_at + at + 2 * k, struct.pack("<H", body)))
                    else:
                        raise SystemExit(f"form {ch.code:#x} not handled")
                    done[(m.index, g.index)] += 1
                if g.has_bone_words:
                    m_ = len(g.meshlets)
                    t = len(g.triangles)
                    lst = sum(ml.nv for ml in g.meshlets)
                    words_at = 4 * (3 + 4 * m_ + t + (lst + 1) // 2)
                    for k, ml in enumerate(g.meshlets):
                        if ml.bone_word == boot:
                            patches.append((phys_at + g.index_at + words_at + 2 * k, b"\xff\xff"))
                            done[(m.index, g.index, "word")] += 1
        print("boot_mesh vertices moved to bodyshell (model, geometry): ", dict(done))
    elif test == "door-word":
        door, body = bone["door_dside_f"].index, bone["bodyshell"].index
        done = Counter()
        for m in car.models:
            for g in m.geometries:
                if not g.has_bone_words:
                    continue
                lst = sum(ml.nv for ml in g.meshlets)
                words_at = 4 * (3 + 4 * len(g.meshlets) + len(g.triangles) + (lst + 1) // 2)
                for k, ml in enumerate(g.meshlets):
                    if ml.bone_word == door:
                        patches.append((phys_at + g.index_at + words_at + 2 * k, struct.pack("<H", body)))
                        done[(m.index, g.index)] += 1
        print("door_dside_f meshlet words set to bodyshell (model, geometry): meshlets", dict(done))
    elif test != "none":
        raise SystemExit(f"unknown test {test}")
    shutil.copyfile(STOCK, out)
    with open(out, "r+b") as f:
        for at, b in patches:
            f.seek(at)
            f.write(b)
    print(f"{len(patches)} patches written to {out}")


if __name__ == "__main__":
    main()

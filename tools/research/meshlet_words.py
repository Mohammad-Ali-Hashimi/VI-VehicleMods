#!/usr/bin/env python3
"""Explain each stock meshlet's bone word: list the exceptions to "word = its one bone".

    python tools/research/meshlet_words.py [car ...]
"""
import sys
from collections import Counter
sys.path.insert(0, "tools/research")
import vehfmt
from skin_census import vertex_bones


def ancestors(car, b):
    out = []
    while b is not None and b >= 0:
        out.append(b)
        p = car.bones[b].parent
        b = p if p >= 0 else None
    return out


def main():
    names = sys.argv[1:]
    cases = Counter()
    for car in vehfmt.cars():
        if names and car.name not in names:
            continue
        for m in car.models:
            for g in m.geometries:
                vb = vertex_bones(car, m, g)
                if vb is None:
                    continue
                for k, ml in enumerate(g.meshlets):
                    if ml.bone_word is None:
                        continue
                    bones = set()
                    for v in ml.vertices:
                        bones |= vb[v]
                    word = ml.bone_word
                    names_ = sorted(car.bone_name(b) for b in bones)
                    if word == 0xFFFF and len(bones) == 1:
                        b = next(iter(bones))
                        key = f"FFFF single: {car.bone_name(b)}"
                    elif word != 0xFFFF and (len(bones) > 1 or word not in bones):
                        anc = [set(ancestors(car, b)) for b in bones]
                        common = set.intersection(*anc) if anc else set()
                        is_anc = word in common
                        key = (f"word {car.bone_name(word)} over {names_[:5]}"
                               f" ({'ancestor of all' if is_anc else 'among' if word in bones else 'other'})")
                    else:
                        continue
                    cases[(car.name, key)] += 1
    for (c, k), n in sorted(cases.items()):
        print(f"{c:10s} x{n:3d} {k}")


if __name__ == "__main__":
    main()

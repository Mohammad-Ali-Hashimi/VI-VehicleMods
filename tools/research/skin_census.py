#!/usr/bin/env python3
"""Skinning census of stock vehicles: blend-index forms, palettes and per-meshlet bone words.

    python tools/research/skin_census.py [game/research/raw] [--detail <car>]

For every geometry of every model: the blend-index form, the palette, and for every meshlet the
bone word (index header bit 30) against the bones its vertices name (through the palette).
"""
import sys
from collections import Counter, defaultdict

sys.path.insert(0, __file__.rsplit("/", 1)[0] if "/" in __file__ else ".")
import vehfmt  # noqa: E402

FORMS = {(0x3E, 1): "u8x1", (0x39, 2): "u16x1", (0x1E, 4): "u8x4", (0x0C, 8): "u16x4", (0x03, 16): "8Cx4"}


def vertex_bones(car, model, g):
    """Per vertex: frozenset of skeleton bones with weight > 0; None when no blend indices."""
    j = g.joints(20)
    if j is None:
        return None
    w = g.weights(16)
    pm = car.palette_map(model)
    out = []
    for i in range(g.count):
        if w is None:
            out.append(frozenset([pm(int(j[i, 0]) & 0xFFF)]))
        else:
            out.append(frozenset(pm(int(j[i, k]) & 0xFFF) for k in range(4) if w[i, k] > 0))
    return out


def mask_bones(model):
    if model.palette_form != "mask":
        return None
    s = set()
    for k, word in enumerate(model.palette_words):
        for b in range(32):
            if word >> b & 1:
                s.add(32 * k + b)
    return s


def main():
    root = "game/research/raw"
    detail = None
    args = sys.argv[1:]
    if "--detail" in args:
        detail = args[args.index("--detail") + 1]
    if args and not args[0].startswith("--"):
        root = args[0]
    totals = Counter()
    for car in vehfmt.cars(root):
        print(f"== {car.name} ({car.drawable_name}): {len(car.bones)} bones, LOD distances {car.lod_distances}")
        for m in car.models:
            mb = mask_bones(m)
            used = set()
            print(f"  L{m.level} M{m.index}: palette {m.palette_form} count {m.palette_count} "
                  f"mask bones {sorted(car.bone_name(b) for b in mb) if mb is not None else m.palette_words[:6]} "
                  f"matrix_index {m.matrix_index} ({car.bone_name(m.matrix_index)}) render_mask {m.render_mask:#x}")
            for g in m.geometries:
                c = g.channels.get(20)
                form = FORMS.get((c.code, c.size), f"{c.code:#x}/{c.size}") if c else "none"
                vb = vertex_bones(car, m, g)
                stats = Counter()
                words = Counter()
                for ml in g.meshlets:
                    words[ml.bone_word] += 1
                    if vb is None:
                        stats["no-idx word=FFFF" if ml.bone_word == 0xFFFF else "no-idx word=bone"] += 1
                        continue
                    bones = set()
                    multi = False
                    for v in ml.vertices:
                        bones |= vb[v]
                        multi |= len(vb[v]) > 1
                    used |= bones
                    one = next(iter(bones)) if len(bones) == 1 and not multi else None
                    if ml.bone_word is None:
                        stats["no word"] += 1
                    elif ml.bone_word == 0xFFFF:
                        stats["FFFF mixed" if one is None else "FFFF single"] += 1
                    elif one is not None and ml.bone_word == one:
                        stats["word=its bone"] += 1
                    elif one is not None:
                        stats["word!=its bone"] += 1
                    else:
                        stats["word but mixed"] += 1
                        if ml.bone_word in bones:
                            stats["  (word among its bones)"] += 1
                totals.update(stats)
                totals[f"form {form}"] += 1
                wn = ", ".join(f"{'FFFF' if k == 0xFFFF else car.bone_name(k)}x{n}" for k, n in words.most_common(6))
                print(f"    g{g.index} {g.shader_hash:08X} n={g.count} tris={len(g.triangles)} meshlets={len(g.meshlets)} "
                      f"idx={form} w={'16' if 16 in g.channels else '-'} bw={g.has_bone_words} | {dict(stats)} | words: {wn}")
                if detail == car.name and vb is not None:
                    vbc = Counter(b for s in vb for b in s)
                    print("       vertex bones:", {car.bone_name(b): n for b, n in vbc.most_common(12)})
            if mb is not None:
                extra = mb - used
                missing = used - mb
                print(f"    mask vs used: mask-only {sorted(car.bone_name(b) for b in extra)[:20]} "
                      f"used-not-in-mask {sorted(car.bone_name(b) for b in missing)}")
    print("== totals")
    for k, n in sorted(totals.items()):
        print(f"  {k}: {n}")


if __name__ == "__main__":
    main()

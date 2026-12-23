#!/usr/bin/env python3
"""Check a built model against the donor's stock one, before it goes to the console.

    python tools/import/check_build.py <raw export of the built car> <raw export of the donor> [--rt off|newkey|keep]

Raw exports: `VIMOD_RAW=1 openrage-cli rpf9 export ...` (our patch 0003). Exits 1 when something is wrong:
- ray tracing: a geometry whose vertex or triangle count changed still points the game at the stock car's
  shipped acceleration structure, which was built for other counts (openrage patch 0004);
- meshlets: a count past 128, a corner, vertex or bone past its end, a wrong tag, a sphere that does not
  hold its vertices;
- bones: an index data header that tells the game to read the vertices' bones in another form than they are
  stored in, or that leaves a geometry without blend indices no bone (openrage patch 0005);
- vertex reuse: a triangle that names a vertex more than 31 places before the last one placed in its meshlet. The
  GPU keeps only 32; no stock meshlet does this, and builds that did hung the console (openrage patch 0008);
- normal cones: a meshlet whose triangles can all face away from one view, without the cone every such stock
  meshlet has, or with one its normals do not fit in (openrage patch 0006);
- the bone mask of a geometry (one 144-byte mask each, model +0x28) lacks a bone its vertices use, or names one
  they do not (openrage patch 0007);
- a meshlet's bone word names another bone than its vertices do (patch 0007: no gap before the words);
- the low 9 bits of a geometry's key word (+0x30) changed: they are flags, not part of the key (patch 0007);
- buffers: vertex or index data past the section's end, or over another buffer.
It also lists index-data bits the stock car uses and the built one always leaves 0, for research.
"""
import struct
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "research"))
import vehfmt  # noqa: E402

TRACED = 0x20    # render mask: the ray tracer's phase
WHOLE_BONE = 1 << 29    # index data's first word: bits 17 to 28 are the one bone of the whole geometry
U16_BONES = 1 << 17     # bit 29 clear: channel 20 holds one u16 a vertex (code 0x39), not bytes or weights


def half(h):
    return float(np.frombuffer(struct.pack("<H", h), np.float16)[0])


def sphere(words):
    """The centre and radius a meshlet record states."""
    w0, _, w2, w3 = words
    step = 2.0 ** (((w2 >> 28) & 0xF) - 4)
    fields = (w2 & 0xFFF, (w2 >> 12) & 0xFFF, w3 & 0xFFF)
    return np.array([(x - 2048) * step for x in fields]), half(w0 >> 16)


def geometry_problems(car, g):
    bad = []
    w = np.frombuffer(g.index_data, "<u4")
    m, t, entries = int(w[0]) & 0xFFFF, int(w[1]), int(w[2])
    tw = w[3 + 4 * m:3 + 4 * m + t].astype(np.int64)
    pos = g.positions()
    if not np.isfinite(pos).all():
        bad.append("a position is not finite")
    if sum(k.nt for k in g.meshlets) != t or sum(k.nv for k in g.meshlets) != entries:
        bad.append("the meshlets' counts do not add up to the header's")
    for i, k in enumerate(g.meshlets):
        x = tw[k.first_triangle:k.first_triangle + k.nt]
        local = np.stack([(x >> (7 * c)) & 0x7F for c in range(3)], 1)
        if k.nv > 128 or k.nt > 128:
            bad.append(f"meshlet {i}: {k.nv} vertices, {k.nt} triangles")
        if len(local) != k.nt or local.max(initial=0) >= k.nv:
            bad.append(f"meshlet {i}: a corner past its vertices")
        if ((x >> 21) != (i & 0x7FF)).any():
            bad.append(f"meshlet {i}: a triangle tagged for another meshlet")
        if len(k.vertices) != k.nv or max(k.vertices, default=0) >= g.count:
            bad.append(f"meshlet {i}: a vertex past the geometry's {g.count}")
            continue
        if k.bone_word not in (None, 0xFFFF) and k.bone_word >= len(car.bones):
            bad.append(f"meshlet {i}: bone {k.bone_word} of {len(car.bones)}")
        centre, radius = sphere(k.words)
        far = np.linalg.norm(pos[k.vertices] - centre, axis=1).max()
        if not far <= radius * 1.001 + 0.13:    # stock centres are rounded to a 1/16 m grid
            bad.append(f"meshlet {i}: a vertex {far:.2f} m from the centre of a {radius:.2f} m sphere")
    for c in g.channels.values():
        if c.offset + c.size * g.count > len(g.data):
            bad.append(f"channel {c.index} runs past the vertex data")
    return bad


REUSE = 32


def reuse_problems(g):
    words = np.frombuffer(g.index_data, "<u4")
    at = 3 + 4 * len(g.meshlets)
    far = unplaced = 0
    for k in g.meshlets:
        w = words[at + k.first_triangle:at + k.first_triangle + k.nt]
        t = np.stack([w & 127, w >> 7 & 127, w >> 14 & 127], 1).astype(int)
        last = np.maximum.accumulate(t.max(1))
        far += bool((last[:, None] - t >= REUSE).any())
        flat = t.ravel()
        before = np.concatenate([[-1], np.maximum.accumulate(flat)[:-1]])
        unplaced += bool((flat > before + 1).any()) or int(last[-1]) + 1 != k.nv
    out = [f"{far} meshlets reach back past the {REUSE} vertices the GPU keeps"] if far else []
    return out + ([f"{unplaced} meshlets do not place their vertices in order"] if unplaced else [])


def cone_problems(g):
    pos, tris, bare, wrong = g.positions(), np.asarray(g.triangles).reshape(-1, 3), 0, 0
    for k in g.meshlets:
        t = tris[k.first_triangle:k.first_triangle + k.nt]
        n = np.cross(pos[t[:, 1]] - pos[t[:, 0]], pos[t[:, 2]] - pos[t[:, 0]])
        size = np.linalg.norm(n, axis=1)
        n = n[size > 1e-12] / size[size > 1e-12][:, None]
        if not len(n):
            continue
        w = k.words[3]
        if w >> 14 == 0:
            mean = n.sum(0)
            bare += np.linalg.norm(mean) > 1e-6 and (n @ (mean / np.linalg.norm(mean))).min() > 0.25
            continue
        x, y = ((w >> 14) & 63) / 31 - 1, ((w >> 20) & 63) / 31 - 1
        z = 1 - abs(x) - abs(y)
        if z < 0:
            x, y = (1 - abs(y)) * np.copysign(1, x), (1 - abs(x)) * np.copysign(1, y)
        axis = np.array([x, y, z]) / np.linalg.norm([x, y, z])
        sine = np.sqrt(max(0.0, 1 - min((n @ axis).min(), 1.0) ** 2))
        wrong += (n @ axis).min() <= 0 or sine > (4 * (31 - (w >> 26 & 31)) + 3) / 127 + 0.02
    out = [f"{bare} meshlets can face away whole and state no normal cone"] if bare else []
    return out + ([f"{wrong} meshlets have normals outside their cone"] if wrong else [])


def bone_form_problems(stock, g):
    """The header's bone bits against the vertex data (every stock geometry measured holds to this)."""
    head = struct.unpack_from("<I", g.index_data, 0)[0]
    was = struct.unpack_from("<I", stock.index_data, 0)[0]
    bad = []
    if (head ^ was) & 0x3FFF0000:
        bad.append(f"the index header's bone bits are {head >> 16 & 0x3FFF:#x}, stock has {was >> 16 & 0x3FFF:#x}")
    c = g.channels.get(20)
    if c is None:
        if not head & WHOLE_BONE:
            bad.append("no blend indices, and the index header names no bone")
        if any(k.bone_word == 0xFFFF for k in g.meshlets):
            bad.append("no blend indices, and a meshlet sends the game to them")
    elif not head & WHOLE_BONE and bool(head & U16_BONES) != ((c.code, c.size) == (0x39, 2)):
        bad.append(f"blend indices of form {c.code:#x} would be read as another")
    return bad


def bone_mask_problems(car, m, g):
    if m.palette_form != "mask" or not m.raw[0x31] & 0x30 == 0x30:
        return []
    at = m.palette_ptr + 144 * g.index
    named = set(np.flatnonzero(np.unpackbits(np.frombuffer(car.v[at:at + 144], np.uint8), bitorder="little")).tolist())
    head, joints = struct.unpack_from("<I", g.index_data, 0)[0], g.joints()
    if head & WHOLE_BONE:
        used = {head >> 17 & 0xFFF}
    elif joints is None:
        return []
    else:
        used = set(np.unique(joints[:, 0]).tolist())
    bad = [f"its vertices use bones {sorted(used - named)[:8]}, which its bone mask lacks"] if used - named else []
    rigid = joints is None or g.channels[20].code in (0x39, 0x3E)
    if rigid and named - used - {0}:
        bad.append(f"its bone mask names bones {sorted(named - used - {0})[:8]}, which no vertex uses")
    return bad


def bone_word_problems(g):
    joints = g.joints()
    if not g.has_bone_words or joints is None or g.channels[20].code not in (0x39, 0x3E):
        return []
    wrong = sum(k.bone_word != 0xFFFF and set(joints[k.vertices, 0].tolist()) != {k.bone_word} for k in g.meshlets)
    return [f"{wrong} meshlets state a bone that is not their vertices' one bone"] if wrong else []


def overlaps(car):
    """Buffers that lie over one another or past the section's end."""
    spans = {}
    for m in car.models:
        for g in m.geometries:
            for what, at, size in (("vertices", g.data_at, len(g.data)), ("triangles", g.index_at, len(g.index_data))):
                spans.setdefault((at, size), f"{m.level}/{m.index}.{g.index} {what}")
    bad, end, last = [], 0, ""
    for (at, size), name in sorted(spans.items()):
        if at < end:
            bad.append(f"{name} lie over {last}")
        if at + size > len(car.p):
            bad.append(f"{name} run past the section's end")
        if at + size > end:
            end, last = at + size, name
    return bad


def unread_bits(car):
    """Which index-data bits no reader here gives a meaning are set anywhere in the car."""
    head = rec0 = rec2 = 0
    for m in car.models:
        for g in m.geometries:
            head |= struct.unpack_from("<I", g.index_data, 0)[0] & 0x3FFF0000
            for k in g.meshlets:
                rec0 |= k.words[0] & 0xC000
                rec2 |= k.words[2] & 0x0F000000
    return {"header": head, "record word 0": rec0, "record word 2": rec2}


def compare(stock, built, rt="off"):
    """(problems, notes) of the built car."""
    bad, notes = [], []
    old = {(m.level, m.index): m for m in stock.models}
    changed, traced = 0, []
    for m in built.models:
        s = old.get((m.level, m.index))
        if s is None or len(s.geometries) != len(m.geometries):
            bad.append(f"model {m.level}/{m.index}: another number of geometries than stock")
            continue
        if m.render_mask & TRACED:
            traced.append(m)
        for a, b in zip(s.geometries, m.geometries):
            here = f"{m.level}/{m.index}.{b.index}"
            same_key = a.raw[0x30:0x38] == b.raw[0x30:0x38]
            if a.index_data == b.index_data and a.count == b.count:
                continue
            changed += 1
            bad += [f"{here}: {p}" for p in geometry_problems(built, b) + bone_form_problems(a, b)
                    + reuse_problems(b) + cone_problems(b) + bone_mask_problems(built, m, b)
                    + (bone_word_problems(b) if len(a.triangles) != len(b.triangles) else [])]
            if a.raw[0x30] != b.raw[0x30] or (a.raw[0x31] ^ b.raw[0x31]) & 1:
                bad.append(f"{here}: the flags in its key word changed")
            counts_same = a.count == b.count and len(a.triangles) == len(b.triangles)
            if rt != "keep" and m.render_mask & TRACED and same_key and not counts_same:
                bad.append(f"{here}: rebuilt, but the game would trace rays through the stock shape's data")
    if not changed:
        bad.append("nothing differs from the donor: openrage did not take the model back (see its 'not taken back' lines)")
    if rt == "off" and changed and traced:
        bad.append(f"{len(traced)} models are still handed to the ray tracer")
    known = overlaps(stock)
    bad += [o for o in overlaps(built) if o not in known]
    notes.append(f"{changed} rebuilt geometries, {len(traced)} of {len(built.models)} models ray traced")
    ours = unread_bits(built) if changed else {}
    for what, bits in unread_bits(stock).items():
        if bits & ~ours.get(what, bits):
            notes.append(f"stock sets bits {bits:#x} in the {what}, the build only {ours[what]:#x}")
    return bad, notes


def main():
    args = sys.argv[1:]
    rt = "off"
    if "--rt" in args:
        i = args.index("--rt")
        rt = args[i + 1]
        del args[i:i + 2]
    if len(args) != 2 or rt not in ("off", "newkey", "keep"):
        sys.exit(__doc__)
    bad, notes = compare(vehfmt.load(args[1]), vehfmt.load(args[0]), rt)
    for n in notes:
        print(f"check: {n}")
    for b in bad[:20]:
        print(f"check: WRONG {b}")
    if bad:
        sys.exit(f"check: {len(bad)} problems, do not install this build")
    print("check: no problems found")


if __name__ == "__main__":
    main()

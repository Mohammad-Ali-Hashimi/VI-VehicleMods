#!/usr/bin/env python3
"""Check a built model against the donor's stock one, before it goes to the console.

    python tools/import/check_build.py <raw export of the built car> <raw export of the donor> [--rt off|newkey|keep] [--glows <glows.json>]
        [--cells <raw export>]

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
- buffers: vertex or index data past the section's end, or over another buffer;
- damage lanes: a vertex that would leave its part on a dented car or dent like
  another place, and a part that jumps at the first bump because its hinge moved (fix_cells.py);
  --dent-moved lets such parts keep their cells: the trial builds of build_cars.py "dent_moved";
- wheels on the right that face right (the game turns them itself), as a whole or in some of their triangles, and wheels
  whose second tangents do not run round the axle, so they flash as they turn (wheel_tangents.py);
- bones: the second table of places (skeleton +0x38) differs from the bones' own (move_hinges.py), or a part
  that opens turns about a line far from its edge, or a handle, an exhaust or the plate stands clear of the car;
- lamps: a lamp bone with nothing in the glowing material, where the donor's has it, or one that
  swap_bones.py gave another bone (its light is then a dot);
- trim: more chrome than the donor has (the last lane of the first colour is the material).
--cells names the donor's near model for a coarser level of detail (fix_cells.py's last argument).
--lattice names the donor's far model, which holds the damage cells themselves (fix_cells.py's --lattice). Without it a
build whose body lies in the wrong cells passes, as the M340i and the M4 did up to full7.
With --glows <glows.json> also that every glow point sits on a lamp.
It also lists index-data bits the stock car uses and the built one always leaves 0, for research.
"""
import collections
import json
import re
import struct
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent / "research")]
import fix_cells  # noqa: E402
from glass_layers import layers  # noqa: E402
import carry_parts  # noqa: E402
import vehfmt  # noqa: E402
import wheel_tangents  # noqa: E402
from fix_cells import places  # noqa: E402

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


MATERIAL_SHADERS = {0x4AA38282: "trim", 0x476AC73A: "trim", 0x03B27476: "lamps"}   # those whose colour names a material
GLOW_ONLY = 0x29648098          # lamps of a middle model that are nothing but light, without a material number
GLOW_REST = [0.0, -1.3, 0.0]
GLOW = 23                       # the material of a lit bulb
CHROME = (8, 11, 12, 94, 95)    # on the '72 Tulip: wipers, reflectors, trim, grille
TOUCH = ("exhaust", "exhaust_2", "handle_dside_f", "handle_pside_f", "handle_dside_r", "handle_pside_r", "boot_latch",
         "plate_r")          # places the game puts something at: smoke, a hand, the plate
FINE = 10000                # vertices of a model whose surface can be measured against
UNLIT = ("platelight", "platelight1", "interiorlight")
LAMPS = ("headlight_", "taillight_", "brakelight_", "indicator_", "reversinglight_")


def materials(g):
    """The material number of each vertex, or None."""
    c = g.colours(24) if g.shader_hash in MATERIAL_SHADERS else None
    return None if c is None or g.count < 10 else c[:, 3]


def lane_problems(stock, built, changed, near, dent_moved=False, far=None):
    """What a dented car would do that a whole one doesn't (fix_cells.py)."""
    corners, cells, part_of = fix_cells.all_cells(near, far)
    tied, free, moved = fix_cells.tied_bones(stock), fix_cells.cell_free(stock), fix_cells.moved_parts(built, stock)
    if dent_moved:
        moved = {}
    bad, jumps = [], {}
    for m in built.models:
        for g in m.geometries:
            names = fix_cells.one_bone(built, m, g)
            if names is None or (m.level, m.index, g.index) not in changed:
                continue
            c, pos, slot = g.ch33(), g.positions(), f"{m.level}/{m.index}.{g.index}"
            for n in sorted(set(names.tolist())):
                on = np.flatnonzero(names == n)
                lane = c[on, 0]
                own = 0x8000 | built.bone_by_name[n].index
                form = fix_cells.wanted_form(n, g.count, (m.level, m.index, g.index) in free, tied, cells, moved, part_of)
                if form == "bone":
                    wrong = int((lane != own).sum())
                    if n in moved and (lane & 0x8000 == 0).any():
                        jumps[n] = moved[n]
                        continue
                else:
                    inside = np.isin(lane, cells[form])
                    wrong = int((~inside).sum())
                    want, _ = fix_cells.cell_lanes(corners, cells[form], pos[on[inside]])
                    apart = np.linalg.norm(fix_cells.cell_places(corners, c[on[inside]])
                                           - fix_cells.cell_places(corners, want), axis=1)
                    if (apart > 0.005).any():
                        bad.append(f"{slot}: {int((apart > 0.005).sum())} of {len(on)} vertices on {n} dent like a place "
                                   f"up to {100 * apart.max():.0f} cm away")
                if wrong:
                    bad.append(f"{slot}: {wrong} of {len(on)} vertices on {n} would leave it on a dented car")
    return [f"{n} jumps {100 * d:.0f} cm at the first bump: its hinge moved and it is in damage cells"
            for n, d in jumps.items()] + bad


def home_problems(built, near, far):
    """Bones whose vertices lie in another part's damage cells than the stock car's. Counts the stock vertices and asks
    fix_cells.py's rules nothing: lane_problems() shares them, and twice passed what they had wrong."""
    _, cells, _ = fix_cells.all_cells(near, far)
    owner = {cell: name or "the body" for name, own in cells.items() for cell in own}

    def homes(car):
        out = {}
        for m in car.models:
            for g in m.geometries:
                names = fix_cells.one_bone(car, m, g)
                if names is None or g.count < 10:
                    continue
                for n in np.unique(names):
                    count = out.setdefault(str(n), collections.Counter())
                    count.update("its bone" if c & 0x8000 else owner.get(c, "?") for c in g.ch33()[names == n, 0].tolist())
        return out
    stock, bad = homes(near), []
    for n, ours in homes(built).items():
        if n in stock:
            home = stock[n].most_common(1)[0][0]
            off = ours.total() - ours[home]
            if off > 0.1 * ours.total():
                bad.append(f"{off} of {ours.total()} vertices on {n} are not in the cells of {home}, as the donor's are")
    return bad


def wheel_problems(built):
    """The game turns the wheels on the right half way round, so in the file all four face left."""
    at, bad = places(built), []
    for level in sorted({m.level for m in built.models}):
        pts = {}
        for m in built.models:
            for g in m.geometries if m.level == level else ():
                names = fix_cells.one_bone(built, m, g)
                if names is None or g.count < 10:
                    continue
                for n in set(names.tolist()):
                    if re.fullmatch(r"wheel_[lr][fmr]\d?", n):
                        pts.setdefault(n, []).append(g.positions()[names == n] - at[built.bone_by_name[n].index])
        for n, p in pts.items():
            left = "wheel_l" + n[7:]
            if n == left or left not in pts:
                continue
            a, b = np.concatenate(p), np.concatenate(pts[left])
            same = abs(a[:, 0].min() - b[:, 0].min()) + abs(a[:, 0].max() - b[:, 0].max())
            mirrored = abs(a[:, 0].min() + b[:, 0].max()) + abs(a[:, 0].max() + b[:, 0].min())
            if same > mirrored + 0.01:
                bad.append(f"level {level}: {n} faces right in the file, so its back shows in the game")
    return bad + wheel_look_problems(built)


def wheel_look_problems(built):
    """Triangles of a right wheel turned the other way than the left one's, and a look that changes as a wheel turns."""
    faces, bad = {}, []
    for m, g, n, on, d in wheel_tangents.wheels(built):
        mine = np.zeros(g.count, bool)
        mine[on] = True
        t = np.asarray(g.triangles).reshape(-1, 3)
        p, ids = g.positions(), materials(g)
        t = t[mine[t].all(1)]
        x = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])[:, 0] / 2
        for k in (np.unique(ids[t[:, 0]]) if ids is not None else [None]):
            of = x if k is None else x[ids[t[:, 0]] == k]
            have = faces.setdefault((m.level, k, n), np.zeros(2))
            have += [-of[of < 0].sum(), of[of > 0].sum()]
        if 9 in g.channels:
            off = (wheel_tangents.second_tangents(g)[on]
                   * wheel_tangents.round_the_axle(wheel_tangents.normals(g)[on], d)).sum(1) < 0.9
            if off.mean() > 0.05:
                bad.append(f"{m.level}/{m.index}.{g.index}: {n} changes its look as it turns "
                           f"({100 * off.mean():.0f}% of its second tangents do not run round the axle)")
    for (level, k, n), (left, right) in sorted(faces.items(), key=str):
        twin = faces.get((level, k, "wheel_l" + n[7:]))
        if n[6] == "r" and twin is not None and twin.sum() > 0.01 and left + right > 0:
            share, want = left / (left + right), twin[0] / twin.sum()
            if abs(share - want) > 0.1:
                bad.append(f"level {level}: {n}, material {k}: {100 * share:.0f}% of it faces out, of the left one {100 * want:.0f}%")
    return bad


def edge_to_hinge(car):
    """{opening part: its bone's y less its foremost vertex's} of the most detailed level."""
    at, front = places(car), {}
    for m in car.models:
        for g in m.geometries:
            names = fix_cells.one_bone(car, m, g) if m.level == 0 and g.count >= 10 else None
            if names is None:
                continue
            y = g.positions()[:, 1]
            for n in set(names.tolist()):
                p = fix_cells.part(n)
                if p and p.startswith(("door_", "boot", "bonnet")) and p in car.bone_by_name:
                    front[p] = max(front.get(p, -99), float(np.percentile(y[names == n], 99.5)))
    return {p: at[car.bone_by_name[p].index][1] - y for p, y in front.items()}


def to_triangles(p, tri):
    """Distance from a point to the closest of the triangles (n x 3 x 3)."""
    a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
    best = np.inf
    for u, v in ((a, b), (b, c), (c, a)):       # the edges
        d = v - u
        t = np.clip(((p - u) * d).sum(1) / np.maximum((d * d).sum(1), 1e-12), 0, 1)
        best = min(best, np.linalg.norm(u + t[:, None] * d - p, axis=1).min())
    n = np.cross(b - a, c - a)                  # and the faces the point stands over
    n = n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
    h = ((p - a) * n).sum(1)
    q = p - h[:, None] * n
    over = np.ones(len(tri), bool)
    for u, v in ((a, b), (b, c), (c, a)):
        over &= (np.cross(v - u, q - u) * n).sum(1) >= 0
    return float(min(best, np.abs(h[over]).min(initial=np.inf)))


def nearest(car, names):
    """{bone: metres to the closest face of the most detailed level}"""
    at = places(car)
    tri = np.concatenate([g.positions()[np.asarray(g.triangles).reshape(-1, 3)]
                          for m in car.models if m.level == 0 for g in m.geometries if g.count >= 10]).astype(float)
    return {n: to_triangles(at[car.bone_by_name[n].index], tri) for n in names if n in car.bone_by_name}


def bone_problems(stock, built):
    bad, v = [], built.v
    table = vehfmt.ptr(v, vehfmt.ptr(v, built.drawable + 0x18) + 0x38)
    off = [b.name for b in built.bones if np.abs(
        np.frombuffer(v, "<f4", 3, table + 0x40 * b.index + 0x30) - b.translation).max() > 1e-4]
    if off:
        bad.append(f"the second bone table has {len(off)} bones elsewhere: {', '.join(off[:5])}")
    left = sorted({t.split()[0] for t in carry_parts.apart(built)} - {t.split()[0] for t in carry_parts.apart(stock)})     # chassis_dummy is, in every stock car
    if left:
        bad.append(f"the damage lattice and the collision disagree about {len(left)} bones, the game shifts such parts "
                   f"(carry_parts.py): {', '.join(left[:5])}")
    was = nearest(stock, TOUCH)
    fine = sum(g.count for m in built.models if m.level == 0 for g in m.geometries) > FINE
    for n, d in nearest(built, TOUCH).items() if fine else ():
        if d > was.get(n, 9) + 0.05:
            bad.append(f"{n} hangs {100 * d:.0f} cm off the car, {100 * was[n]:.0f} on the donor (place_bones.py)")
    was = edge_to_hinge(stock)
    for p, d in edge_to_hinge(built).items():
        if p in was and not p.startswith("bootlight") and abs(d - was[p]) > (0.35 if p in ("bonnet", "boot") else 0.12):     # a lid on the donor's hinge opens higher, but it dents
            bad.append(f"{p} turns {100 * (d - was[p]):+.0f} cm from where the donor's hinge sits on the part")
    return bad


def sections(car):
    """{lamp bone: the sections of the lamp its glowing vertices are on}: the last texcoord's u is the middle of one,
    (0.17, 0.5, 0.83) for a lamp of three."""
    out = {}
    for m in car.models:
        for g in m.geometries:
            ids, names = materials(g), fix_cells.one_bone(car, m, g)
            if m.level or ids is None or names is None or MATERIAL_SHADERS[g.shader_hash] != "lamps":
                continue
            u = np.frombuffer(g.stream(31), "<i2").reshape(g.count, -1)[:, 0] / 8192
            for n in set(names[ids == GLOW].tolist()):
                out.setdefault(n, set()).update(np.round(u[(names == n) & (ids == GLOW)], 2).tolist())
    return out


def look_problems(stock, built, glows=None):
    """(problems, notes) of lamps and trim."""
    def survey(car):
        glow, trim, points = {}, {}, [np.zeros((0, 3, 3))]
        for m in car.models:
            for g in m.geometries:
                ids, names = materials(g), fix_cells.one_bone(car, m, g)
                if g.shader_hash == GLOW_ONLY and m.level == 0:
                    points.append(g.positions()[np.asarray(g.triangles).reshape(-1, 3)])
                if ids is None or names is None:
                    continue
                if MATERIAL_SHADERS[g.shader_hash] == "trim":
                    out_of_doors = names != "interior"      # the outlines of dials and buttons are bright too, in a car without pictures
                    have = trim.setdefault(m.level, [0, 0])
                    have[0] += int((np.isin(ids, CHROME) & out_of_doors).sum())
                    have[1] += int(out_of_doors.sum())
                    continue                                # a projector's rings are trim, of the number a lit bulb has among lamps
                if m.level == 0:
                    points.append(g.positions()[np.asarray(g.triangles).reshape(-1, 3)])
                for n in set(names.tolist()):
                    if n.startswith(LAMPS) and not n.endswith("_glass"):
                        lit = (names == n) & (ids == GLOW)
                        have = glow.setdefault((m.level, n), [0, 0])
                        have[0] += int(lit.sum())
                        have[1] += int((names == n).sum())
        return glow, trim, np.concatenate(points)
    (g0, t0, _), (g1, t1, lamps) = survey(stock), survey(built)
    bad = [f"level {level}: {n} has {total} vertices and none that glows" for (level, n), (lit, total) in sorted(g1.items())
           if not lit and g0.get((0, n), [0])[0]]
    for level, (chrome, total) in t1.items():
        if level in t0 and chrome / total > t0[level][0] / t0[level][1] + 0.02:
            bad.append(f"level {level}: {100 * chrome / total:.0f}% of the trim is chrome, "
                       f"the donor has {100 * t0[level][0] / t0[level][1]:.0f}%")
    of, has = sections(stock), sections(built)
    for n in sorted(has):
        strange = [u for u in has[n] if n in of and u not in of[n]]
        if strange:
            bad.append(f"{n} has vertices on section {', '.join(map(str, sorted(strange)))}, which the donor's lamp lacks")
    for n in sorted(n for n in stock.bone_by_name if n.startswith(LAMPS) and n in built.bone_by_name):
        old, new = stock.bone_by_name[n].index, built.bone_by_name[n].index
        if old != new:          # the light goes by the bone's index: swap_bones.py on a lamp leaves only its glow point
            bad.append(f"{n} is bone {new}, the donor's is {old}: it stays dark")
    at = places(built)
    for i, p in enumerate(glows or []):
        if p == GLOW_REST:
            continue            # left over, put away inside the car (visible_cut/donor_glows.py)
        near = [np.linalg.norm(at[built.bone_by_name[n].index] - p) for n in UNLIT if p is not None and n in built.bone_by_name]
        if near and min(near) < 0.15:
            continue            # the plate's and the cabin's light shine from no lamp of the body's
        d = to_triangles(np.array(p, float), lamps) if p is not None and len(lamps) else 0      # a light bar can be a few long triangles
        if d > 0.05:
            bad.append(f"glow point {i} is {100 * d:.0f} cm from any lamp")
    dark = sorted({n for level, n in g0 if level == 0 and g0[0, n][0]} - {n for level, n in g1 if level == 0})
    bad += [f"{n} has no lamp: its light shows as a dot" for n in dark if n not in UNLIT and not n.startswith("bootlight")]
    return bad, []


def glass_problems(stock, built):
    """A window all of whose vertices lie in a layer that never breaks (glass_layers.py)"""
    bad = []
    for m, g, lanes in layers(built):
        if m.level == 0 and any(np.array_equal(g.index_data, h.index_data) for _, h, _ in layers(stock)):
            continue
        n = int((lanes[:, 3] != 0).sum())
        if n:
            bad.append(f"{m.level}/{m.index}.{g.index}: {n} of {g.count} glass vertices are not on the pane that breaks")
    return bad


def compare(stock, built, rt="off", glows=None, near=None, dent_moved=False, far=None):
    """(problems, notes) of the built car."""
    bad, notes = [], []
    old = {(m.level, m.index): m for m in stock.models}
    changed, traced, rebuilt = 0, [], set()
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
            rebuilt.add((m.level, m.index, b.index))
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
    bad += glass_problems(stock, built) + wheel_problems(built) + lane_problems(stock, built, rebuilt, near or stock, dent_moved, far) + bone_problems(stock, built)
    if far:
        bad += home_problems(built, near or stock, far)
    wrong, said = look_problems(stock, built, glows)
    bad += wrong
    notes += said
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
    dent_moved = "--dent-moved" in args
    if dent_moved:
        args.remove("--dent-moved")
    near = None
    if "--cells" in args:
        i = args.index("--cells")
        near = vehfmt.load(args[i + 1])
        del args[i:i + 2]
    far = None
    if "--lattice" in args:
        i = args.index("--lattice")
        far = vehfmt.load(args[i + 1])
        del args[i:i + 2]
    glows = None
    if "--glows" in args:
        i = args.index("--glows")
        glows = [p and p[:3] for p in json.load(open(args[i + 1]))]
        del args[i:i + 2]
    if len(args) != 2 or rt not in ("off", "newkey", "keep"):
        sys.exit(__doc__)
    bad, notes = compare(vehfmt.load(args[1]), vehfmt.load(args[0]), rt, glows, near, dent_moved, far)
    for n in notes:
        print(f"check: {n}")
    for b in bad[:40]:
        print(f"check: WRONG {b}")
    if bad:
        sys.exit(f"check: {len(bad)} problems, do not install this build")
    print("check: no problems found")


if __name__ == "__main__":
    main()

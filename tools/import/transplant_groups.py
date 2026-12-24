#!/usr/bin/env python3
"""Put new geometry into an openrage glTF export of a GTA VI car, for `rpf9 import`.

  python tools/import/transplant_groups.py <src_dir> <stem> <groups_dir> <out_dir> <bone> \
      put=<mesh>.<prim>:<group> ... empty=<mesh>.<prim>[,<mesh>.<prim>...]

put:   the primitive's vertices and triangles become the group's (groups_dir/<group>.npz from
       tools/research/suzuki_groups.py: pos, nrm, uv, idx), every vertex bound wholly to <bone>. Each
       attribute keeps its accessor's format; tangents are made from the normals, every UV set
       takes the group's UVs, and each colour set takes the primitive's most common colour.
style: style=<mesh>.<prim>:<src_mesh>.<src_prim>:<z> (z as "<0.5" or ">0.95") gives a put primitive's every vertex
       the UVs and colours most common among the source primitive's vertices below zmax.
tag:   tag=<tag>:<src_mesh>.<src_prim>:<selector>[:<bone>] gives the vertices of one finish tag
       (tools/research/suzuki_groups.py writes one per vertex) the UVs and colours of the selected source
       vertices, and optionally binds them to another bone. Selectors: "<z", ">z", "bone:NAME",
       "@x,y,z,nx,ny,nz" (the one vertex nearest that point facing that way: the far model's looks
       come from a texture unwrapped over the car, so a part of it is picked by place).
bonestyle: bonestyle=<finish>:<src_mesh>.<src_prim>[:<condition>] gives vertices tagged "<finish>@b.<bone>" the look of
       the source vertices bound to that same bone (a lamp gets that lamp's look), when there are any.
       A tag's part "b.<bone>" (tools/import/gta5_car_groups.py) binds its vertices to that bone.
       A condition ("COLOR_1.1<0.1", more joined by &) keeps only some of them: a stock lamp is bulbs
       that glow and a housing that does not, and they differ in COLOR_1. It also works after any
       selector of style= and tag= ("bone:NAME&COLOR_0.2<0.1").
look:  look=<finish>:<src_mesh>.<src_prim>:<selector>:<attribute>[,<attribute>...] then takes only the named
       attributes from other source vertices, over the finish's tag= or bonestyle=. For a lamp whose own bone
       has no glowing vertex in this level of detail: its bone's look, but the glowing material.
uv:    uv=<finish>[,<finish>...]:<u>,<v> puts these finishes' TEXCOORD_0 at one place of the texture, last of all. A finish
       lies on a single point of the texture, and a stock vertex's own point is often on the painted edge of a part, where
       the normal map leans: the whole finish then shines from the wrong side, and on a wheel it flashes as it turns
       (m340i_v9). Stock parts without artwork of their own all sit on one plain spot, on the Tulip near 0.0025,0.9935.
section: section=<finish>[,<finish>...]:<u> puts these finishes on one section of their lamp: TEXCOORD_3's u is its middle,
       (k + 0.5) / N for lamp k of N, and the game lights and breaks each section on its own.
material: material=<finish>[,<finish>...]:<n> gives these finishes this material number and leaves the rest of their look.
partbone: partbone=<part>:<bone> binds the vertices tagged "<finish>@<part>" (an opening panel
       cut by tools/research/suzuki_groups.py: door_df, door_pf, door_dr, door_pr, bonnet, boot) to a bone.
ownuv: ownuv=<mesh>.<prim>:<su>,<sv>,<ou>,<ov> keeps the group's own UV (wrapped into 0..1) in TEXCOORD_0,
       scaled and offset into a box of the slot's texture, after any style.
tileuv: tileuv=<mesh>.<prim> keeps the group's own UV as it is, for a texture that repeats (a grille's mesh).
slotuv: slotuv=<mesh>.<prim>:<finish>[,<finish>...]:<u>,<v> is uv= for one slot only, whose texture has its plain spot elsewhere.
grain: grain=<finish>[,<finish>...]:<d> lays TEXCOORD_1, which carries the fine grain of leather and plastic, flat along the axis
       a vertex's faces lie nearest to, d of the texture a metre, as on stock parts (all of them have the same d).
empty: the primitive keeps only one tiny triangle (its first three vertices, 1 mm apart at the
       bone's origin), so the part disappears.
The geometry must stay within the old vertex and triangle counts to be patched in place.
"""
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from wheel_tangents import round_the_axle  # noqa: E402

src_dir, stem, groups_dir, out_dir, bone = sys.argv[1:6]
puts, empties, styles, tag_rules, part_bones, bone_styles, own_uv, looks, plain, numbers = {}, set(), {}, {}, {}, {}, {}, {}, {}, {}
tiled, grains, spots = set(), {}, {}
for a in sys.argv[6:]:
    if a.startswith("put="):
        where, grp = a[4:].split(":")
        m, p = map(int, where.split("."))
        puts[(m, p)] = grp
    elif a.startswith("style="):
        where, src, selector = a[6:].split(":", 2)
        m, p = map(int, where.split("."))
        sm, sp = map(int, src.split("."))
        styles[(m, p)] = (sm, sp, selector)
    elif a.startswith("tag="):
        # tag=<tag>:<src_mesh>.<src_prim>:<selector>[:<bone>] for vertices of that finish tag
        parts = a[4:].split(":")
        sm, sp = map(int, parts[1].split("."))
        selector = parts[2] if parts[2] != "bone" else parts[2] + ":" + parts[3]
        rest = parts[4:] if parts[2] == "bone" else parts[3:]
        tag_rules[parts[0]] = (sm, sp, selector, rest[0] if rest else None)
    elif a.startswith("bonestyle="):
        finish, src, *only = a[10:].split(":", 2)
        bone_styles[finish] = (*map(int, src.split(".")), only[0] if only else "")
    elif a.startswith("look="):
        finish, src, rest = a[5:].split(":", 2)
        selector, names = rest.rsplit(":", 1)
        looks[finish] = (*map(int, src.split(".")), selector, names.split(","))
    elif a.startswith("uv="):
        names, where = a[3:].split(":")
        for finish in names.split(","):
            plain.setdefault(finish, {})["TEXCOORD_0"] = np.array([float(x) for x in where.split(",")])
    elif a.startswith("slotuv="):
        where, names, spot = a[7:].split(":")
        spots.update({(*map(int, where.split(".")), f): np.array([float(x) for x in spot.split(",")]) for f in names.split(",")})
    elif a.startswith("grain="):
        names, d = a[6:].split(":")
        grains.update({finish: float(d) for finish in names.split(",")})
    elif a.startswith("material="):
        names, number = a[9:].split(":")
        numbers.update({finish: int(number) for finish in names.split(",")})
    elif a.startswith("section="):
        names, u = a[8:].split(":")
        for finish in names.split(","):
            plain.setdefault(finish, {})["TEXCOORD_3"] = np.array([float(u), 1.0])
    elif a.startswith("partbone="):
        # partbone=<part>:<bone> binds every vertex tagged "<finish>@<part>" to that bone
        part, b = a[9:].split(":")
        part_bones[part] = b
    elif a.startswith("ownuv="):
        # ownuv=<mesh>.<prim>:<scale u>,<scale v>,<offset u>,<offset v>: TEXCOORD_0 is the group's own UV
        # (glTF frame) times scale plus offset, after any style: a badge keeps its place in its own atlas,
        # pasted into a box of the donor's badge texture (2026-12-17)
        where, xf = a[6:].split(":")
        m, p = map(int, where.split("."))
        own_uv[(m, p)] = tuple(float(x) for x in xf.split(","))
    elif a.startswith("tileuv="):
        m, p = map(int, a[7:].split("."))
        own_uv[(m, p)] = (1.0, 1.0, 0.0, 0.0)
        tiled.add((m, p))
    elif a.startswith("empty="):
        for w in a[6:].split(","):
            m, p = map(int, w.split("."))
            empties.add((m, p))

g = json.load(open(f"{src_dir}/{stem}.gltf"))
buf = bytearray(open(f"{src_dir}/{stem}.bin", "rb").read())
DT = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32, 5120: np.int8, 5122: np.int16}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}

joints = [g["nodes"][j].get("name") for j in g["skins"][0]["joints"]]
# styles are read from the car as it was, not from slots this run has already replaced
orig_meshes = json.loads(json.dumps(g["meshes"]))
bone_index = joints.index(bone)


def model_bones():
    """The bones each model's original vertices are bound to. With the `modelbones` argument,
    every new vertex is bound to a bone its model already has, so no model's palette grows."""
    out = {}
    for mi, mesh in enumerate(orig_meshes):
        have = set()
        for prim in mesh["primitives"]:
            a = prim["attributes"]
            jo, wt = read(a["JOINTS_0"]), read(a["WEIGHTS_0"])
            for k in range(jo.shape[1]):
                have |= set(jo[wt[:, k] > 0, k].astype(int).tolist())
        out[mi] = have
    return out


def in_model(mi, bones):
    """Each bone in `bones` (joint indices), or the nearest bone model `mi` already has:
    <bone>_mesh (boot -> boot_mesh), then bodyshell, then chassis, then the model's commonest."""
    have = MODEL_BONES[mi]
    out = np.array(bones, dtype=np.int64).copy()
    for b in set(out.tolist()):
        if b in have:
            continue
        name = joints[b]
        for alt in (name + "_mesh", "bodyshell", "chassis"):
            if alt in joints and joints.index(alt) in have:
                out[out == b] = joints.index(alt)
                MOVED[(mi, name)] = alt
                break
        else:
            out[out == b] = sorted(have)[0]
            MOVED[(mi, name)] = joints[sorted(have)[0]]
    return out


MOVED = {}
# Off by default: tried against the M3's flickering triangles (2026-12-09) and it did not fix them.
MODEL_BONES_ONLY = "modelbones" in sys.argv[6:]


def read(ai):
    a = g["accessors"][ai]
    v = g["bufferViews"][a["bufferView"]]
    dt, nc = DT[a["componentType"]], NC[a["type"]]
    esz = np.dtype(dt).itemsize * nc
    start = v.get("byteOffset", 0) + a.get("byteOffset", 0)
    stride = v.get("byteStride") or esz
    idx = start + np.arange(a["count"])[:, None] * stride + np.arange(esz)[None, :]
    return np.frombuffer(bytes(np.frombuffer(buf, np.uint8)[idx].reshape(-1)), dt).reshape(a["count"], nc)


def as_float(ai):
    """read(), with a normalized integer accessor as 0..1 (or -1..1)."""
    v = read(ai)
    if g["accessors"][ai].get("normalized"):
        return v / float(np.iinfo(v.dtype).max)
    return v


MODEL_BONES = None  # set below, once read() exists


def first_use_order(grp):
    """The group with its triangles grouped by tag (part and bone) and its vertices renumbered in
    the order the triangles first use them. Every stock GTA VI geometry stores its vertices in
    first-use order (all slots of the Tulip and the Bogan); new geometry in any other order had
    vertices take the wrong bone in game (parts left behind, triangles stretched, 2026-12-09)."""
    idx = grp["idx"].astype(np.int64)
    if "tag" in grp:
        idx = idx[np.argsort(grp["tag"][idx[:, 0]], kind="stable")]
    flat = idx.reshape(-1)
    _, first = np.unique(flat, return_index=True)
    order = np.unique(flat)[np.argsort(first)]  # used vertices, by first use
    unused = np.setdiff1d(np.arange(len(grp["pos"])), order)
    order = np.concatenate([order, unused])
    new_of = np.empty(len(order), np.int64)
    new_of[order] = np.arange(len(order))
    out = dict(grp)
    for k in ("pos", "nrm", "uv", "tag"):
        if k in out:
            out[k] = out[k][order]
    out["idx"] = new_of[idx].astype(grp["idx"].dtype)
    return out


def write(ai_template, arr, target="ARRAY_BUFFER"):
    a = dict(g["accessors"][ai_template])
    dt = DT[a["componentType"]]
    data = np.ascontiguousarray(arr.astype(dt)).tobytes()
    while len(buf) % 4:
        buf.append(0)
    g["bufferViews"].append({"buffer": 0, "byteOffset": len(buf), "byteLength": len(data)})
    buf.extend(data)
    a.pop("byteOffset", None)
    a.pop("sparse", None)
    a["bufferView"] = len(g["bufferViews"]) - 1
    a["count"] = int(arr.shape[0])
    if a["type"] == "VEC3" and a["componentType"] == 5126:
        a["min"] = arr.min(0).astype(float).tolist()
        a["max"] = arr.max(0).astype(float).tolist()
    else:
        a.pop("min", None)
        a.pop("max", None)
    g["accessors"].append(a)
    return len(g["accessors"]) - 1


def select(src, selector):
    """Vertices of a source primitive: "<z" below a height, ">z" above it, "bone:NAME" bound
    mostly to that bone. "&COLOR_1.1<0.1" after any of them keeps only the vertices whose attribute
    (here the second value of COLOR_1) is below, or with > above, a number."""
    if "&" in selector:
        selector, *only = selector.split("&")
        keep = select(src, selector)
        for rule in only:
            sign = "<" if "<" in rule else ">"
            where, value = rule.split(sign)
            attribute, lane = where.split(".")
            got = as_float(src[attribute])[:, int(lane)]
            keep = keep & (got < float(value) if sign == "<" else got > float(value))
        return keep
    if selector.startswith("bone:"):
        j = joints.index(selector[5:])
        return read(src["JOINTS_0"])[:, 0] == j
    if selector.startswith("@"):
        at = np.array([float(x) for x in selector[1:].split(",")])
        pos, nrm = read(src["POSITION"]), read(src["NORMAL"])
        d = np.linalg.norm(pos - at[:3], axis=1) + 0.3 * (1 - nrm @ at[3:])
        return np.arange(len(pos)) == int(d.argmin())
    z = read(src["POSITION"])[:, 2]
    return z < float(selector[1:]) if selector[0] == "<" else z > float(selector[1:])


def style_values(sm, sp, selector):
    """Every TEXCOORD_n and COLOR_n of the most common such tuple among the selected vertices of a
    source primitive: a part of that look (e.g. the matte underbody of a shader that is chrome
    elsewhere)."""
    src = orig_meshes[sm]["primitives"][sp]["attributes"]
    keys = sorted(k for k in src if k.startswith(("TEXCOORD_", "COLOR_")))
    sel = select(src, selector)
    if not sel.any():
        sys.exit(f"style {sm}.{sp} {selector}: no vertex selected")
    cols = [read(src[k])[sel] for k in keys]
    rows = Counter(tuple(np.round(np.concatenate([c[i] for c in cols]), 4)) for i in range(int(sel.sum())))
    best = np.array(rows.most_common(1)[0][0])
    out, at = {}, 0
    for k, c in zip(keys, cols):
        out[k] = best[at:at + c.shape[1]]
        at += c.shape[1]
    return out


def bone_places():
    """{joint number: its place in the car's frame}, from the inverse bind matrices"""
    inverse = read(g["skins"][0]["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1)
    return {k: np.linalg.inv(m)[:3, 3] for k, m in enumerate(inverse)}


def tangents(n, pos, bones):
    up = np.where(np.abs(n[:, 2:3]) < 0.9, [[0, 0, 1]], [[1, 0, 0]])
    t = np.cross(up, n)
    # On a wheel they run round the axle, the same for every spoke: with a fixed direction for the whole wheel the light
    # on it changes as it turns (m340i_v9 went from silver to black). Only where that is the normal's own direction
    # (the flanks of a spoke) they run along the axle.
    for k in np.unique(bones):
        if not joints[k].startswith("wheel_"):
            continue
        on = np.flatnonzero(bones == k)
        t[on] = round_the_axle(n[on], pos[on] - PLACES[k])
    t /= np.linalg.norm(t, axis=1, keepdims=True) + 1e-9
    return np.hstack([t, np.ones((len(n), 1))])


def tangents_of_uv(n, pos, idx, uv, other):
    """Along u, with the sign that makes the bitangent run along v, as on stock badges. `other` where a UV has no area."""
    t = idx.reshape(-1, 3)
    e1, e2 = pos[t[:, 1]] - pos[t[:, 0]], pos[t[:, 2]] - pos[t[:, 0]]
    d1, d2 = uv[t[:, 1]] - uv[t[:, 0]], uv[t[:, 2]] - uv[t[:, 0]]
    area = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
    sign = np.sign(area)[:, None]
    along_u, along_v = (e1 * d2[:, 1:] - e2 * d1[:, 1:]) * sign, (e2 * d1[:, :1] - e1 * d2[:, :1]) * sign
    u, v = np.zeros_like(n, dtype=float), np.zeros_like(n, dtype=float)
    for k in range(3):
        np.add.at(u, t[:, k], along_u)
        np.add.at(v, t[:, k], along_v)
    u -= (u * n).sum(1, keepdims=True) * n
    long = np.linalg.norm(u, axis=1, keepdims=True)
    w = np.where((np.cross(n, u) * v).sum(1) < 0, -1.0, 1.0)
    return np.where(long > 1e-12, np.column_stack([u / (long + 1e-30), w]), other)


def joints_weights(a_j, a_w, n, bones=None, mi=None):
    jt = np.zeros((n, NC[g["accessors"][a_j]["type"]]))
    jt[:, 0] = bone_index if bones is None else bones
    if mi is not None and MODEL_BONES_ONLY:
        jt[:, 0] = in_model(mi, jt[:, 0].astype(np.int64))
    w = np.zeros((n, NC[g["accessors"][a_w]["type"]]))
    w[:, 0] = 255 if g["accessors"][a_w]["componentType"] == 5121 else (65535 if g["accessors"][a_w]["componentType"] == 5123 else 1.0)
    return jt, w


# a group the car has nothing for (no lamp lenses, say) leaves its slot empty
MODEL_BONES = model_bones()
PLACES = bone_places()
for key, grp_name in list(puts.items()):
    if not (Path(groups_dir) / f"{grp_name}.npz").exists():
        print(f"no group {grp_name}: slot {key[0]}.{key[1]} left empty")
        del puts[key]
        empties.add(key)

def bone_of(tname):
    """The bone a tag's vertices go on, or None for the default one"""
    finish, _, part = str(tname).partition("@")
    rule = tag_rules.get(str(tname)) or tag_rules.get(finish)
    return (rule[3] if rule and rule[3] else None) or part_bones.get(part) or (part[2:] if part.startswith("b.") else None)


def carriers():
    """Bones that a model's new groups use, but no longer in the slot that had them: openrage takes a bone only while some slot of the
    model still has it, and forgets one whose slot was filled first (2026-12-24, the lid lamps' glass). {slot: bones it keeps a speck on}"""
    out = {}
    for mi, mesh in enumerate(orig_meshes):
        old, new = {}, {}
        for pi, prim in enumerate(mesh["primitives"]):
            j = read(prim["attributes"]["JOINTS_0"])[:, 0].astype(int)
            old[pi] = {joints[k] for k in np.unique(j)}
            if (mi, pi) in puts:
                z = np.load(Path(groups_dir) / f"{puts[mi, pi]}.npz")
                new[pi] = {bone_of(z["tags"][t]) or bone for t in np.unique(z["tag"])} if "tag" in z else {bone}
            elif (mi, pi) not in empties:
                new[pi] = old[pi]
        for b in sorted(set().union(*new.values())) if new else ():
            had = [pi for pi in old if b in old[pi]]
            if had and any(b in v and b not in old[pi] for pi, v in new.items()) and not any(b in new.get(pi, ()) for pi in had):
                full = [pi for pi in had if (mi, pi) in puts] or [pi for pi in had if (mi, pi) in empties]
                if full:
                    out.setdefault((mi, full[0]), []).append(b)
    return out


def with_specks(grp, names):
    """The group with a triangle of a third of a millimetre on each of these bones"""
    n, tags = len(grp["pos"]), [str(t) for t in grp["tags"]]
    finish = tags[int(grp["tag"][grp["idx"][0, 0]])].partition("@")[0]
    out = dict(grp)
    v = np.repeat(grp["idx"][0, 0], 3 * len(names))
    for k in ("pos", "nrm", "uv"):
        out[k] = np.concatenate([grp[k], grp[k][v]])
    out["pos"][n:] += np.tile([[0, 0, 0], [3e-4, 0, 0], [0, 3e-4, 0]], (len(names), 1)).astype(out["pos"].dtype)
    out["idx"] = np.concatenate([grp["idx"], np.arange(n, n + 3 * len(names)).reshape(-1, 3).astype(grp["idx"].dtype)])
    out["tag"] = np.concatenate([grp["tag"], np.repeat(np.arange(len(tags), len(tags) + len(names)), 3).astype(grp["tag"].dtype)])
    out["tags"] = np.array(tags + [f"{finish}@b.{b}" for b in names])
    return out


SPECKS = carriers()
if SPECKS:
    print("specks:", {f"{m}.{p}": b for (m, p), b in SPECKS.items()})
for mi, mesh in enumerate(g["meshes"]):
    for pi, prim in enumerate(mesh["primitives"]):
        key = (mi, pi)
        attrs = prim["attributes"]
        old_n = g["accessors"][attrs["POSITION"]]["count"]
        old_t = g["accessors"][prim["indices"]]["count"] // 3
        if key in puts:
            grp = dict(np.load(Path(groups_dir) / f"{puts[key]}.npz"))
            grp = first_use_order(with_specks(grp, SPECKS[key]) if key in SPECKS else grp)
            pos, nrm, uv, idx = grp["pos"], grp["nrm"], grp["uv"], grp["idx"]
            n = len(pos)
            if n > old_n or len(idx) > old_t:
                sys.exit(f"{mi}.{pi} {puts[key]}: {n} verts / {len(idx)} tris > {old_n} / {old_t}")
            new = {}
            style = style_values(*styles[key]) if key in styles else {}
            # per-finish overrides: (vertex mask, style values, bone index)
            overrides, bones = [], np.full(n, bone_index)
            if "tag" in grp:
                for ti, tname in enumerate(grp["tags"]):
                    tname = str(tname)
                    finish, _, part = tname.partition("@")
                    rule = tag_rules.get(tname) or tag_rules.get(finish)
                    bone_name = ((rule[3] if rule and rule[3] else None) or part_bones.get(part)
                                 or (part[2:] if part.startswith("b.") else None))
                    mask = grp["tag"] == ti
                    if rule:
                        overrides.append((mask, style_values(*rule[:3])))
                    elif finish in bone_styles and bone_name:
                        sm, sp, only = bone_styles[finish]
                        src = orig_meshes[sm]["primitives"][sp]["attributes"]
                        look = "bone:" + bone_name + ("&" + only if only else "")
                        if select(src, look).any():
                            overrides.append((mask, style_values(sm, sp, look)))
                            rule = (sm, sp, look, None)
                    if finish in looks:
                        sm, sp, selector, names = looks[finish]
                        values = style_values(sm, sp, selector)
                        overrides.append((mask, {k: values[k] for k in names}))
                    if finish in plain:
                        overrides.append((mask, plain[finish]))
                    if finish in numbers:
                        c = next((v["COLOR_0"] for _, v in reversed(overrides) if "COLOR_0" in v), style.get("COLOR_0"))
                        overrides.append((mask, {"COLOR_0": np.r_[c[:3], numbers[finish] / 255]}))
                    if (*key, finish) in spots:
                        overrides.append((mask, {"TEXCOORD_0": spots[(*key, finish)]}))
                    if finish in grains:
                        flat = np.abs(np.cross(pos[idx[:, 1]] - pos[idx[:, 0]], pos[idx[:, 2]] - pos[idx[:, 0]])).argmax(1)
                        axis = np.zeros(n, int)
                        axis[idx.reshape(-1)] = np.repeat(flat, 3)
                        laid = np.where(axis[:, None] == 0, pos[:, [1, 2]], np.where(axis[:, None] == 1, pos[:, [0, 2]], pos[:, [0, 1]]))
                        overrides.append((mask, {"TEXCOORD_1": laid[mask] * grains[finish]}))
                    if bone_name:
                        bones[mask] = joints.index(bone_name)
                    if rule or bone_name:
                        print(f"      {tname}: {int(mask.sum())} verts"
                              + (f" <- {rule[0]}.{rule[1]} {rule[2]}" if rule else "")
                              + (f", bone {bone_name}" if bone_name else ""))
            for name, ai in attrs.items():
                if name in style:
                    arr = np.tile(style[name], (n, 1))
                elif name == "POSITION":
                    arr = pos
                elif name == "NORMAL":
                    arr = nrm / (np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-9)
                elif name == "TANGENT":
                    arr = tangents(nrm / (np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-9), pos, bones)
                elif name.startswith("TEXCOORD_"):
                    arr = np.column_stack([uv[:, 0], 1.0 - uv[:, 1]])  # Blender UV origin is bottom-left
                    arr = np.where(np.abs(arr) > 3.9, arr - np.floor(arr), arr)  # the game stores -4..4
                elif name.startswith("COLOR_"):
                    old = read(ai)
                    common = Counter(map(tuple, old.tolist())).most_common(1)[0][0]
                    arr = np.tile(np.array(common), (n, 1))
                elif name == "JOINTS_0":
                    arr = joints_weights(ai, attrs["WEIGHTS_0"], n, bones, mi=mi)[0]
                elif name == "WEIGHTS_0":
                    arr = joints_weights(attrs["JOINTS_0"], ai, n)[1]
                else:
                    sys.exit(f"{mi}.{pi}: no rule for attribute {name}")
                arr = np.array(arr, dtype=np.float64)
                for mask, values in overrides:
                    if name in values:
                        arr[mask] = np.asarray(values[name], float)
                if name.startswith("TEXCOORD_"):      # a look from a slot with wider numbers: whole tiles off
                    arr = np.where(np.abs(arr) > 3.9, arr - np.floor(arr), arr)
                if name == "TANGENT" and key in own_uv:
                    arr = tangents_of_uv(nrm / (np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-9), pos, idx,
                                         np.column_stack([uv[:, 0], 1.0 - uv[:, 1]]) * own_uv[key][:2], arr)
                if name == "TEXCOORD_0" and key in own_uv:
                    su, sv, ou, ov = own_uv[key]
                    u, v = uv[:, 0], 1.0 - uv[:, 1]
                    if key not in tiled:
                        u, v = u - np.floor(u), v - np.floor(v)
                    arr = np.column_stack([u * su + ou, v * sv + ov])
                new[name] = write(ai, arr)
            prim["attributes"] = new
            prim["indices"] = write(prim["indices"], idx.reshape(-1, 1))
            print(f"put   {mi}.{pi:<2} {puts[key]:<6} {n:6d} verts {len(idx):6d} tris (was {old_n} / {old_t})")
        elif key in empties:
            new, on = {}, [joints.index(b) for b in SPECKS.get(key, [])] or [bone_index]       # one tiny triangle per bone
            for name, ai in attrs.items():
                arr = np.tile(read(ai)[:3].astype(np.float64), (len(on), 1))
                if name == "POSITION":
                    arr = np.tile(np.array([[0, 0, 0], [0.001, 0, 0], [0, 0.001, 0]], np.float64), (len(on), 1))
                elif name in ("JOINTS_0", "WEIGHTS_0"):
                    jt, w = joints_weights(attrs["JOINTS_0"], attrs["WEIGHTS_0"], 3 * len(on), np.repeat(on, 3), mi=mi)
                    arr = jt if name == "JOINTS_0" else w
                new[name] = write(ai, arr)
            prim["attributes"] = new
            prim["indices"] = write(prim["indices"], np.arange(3 * len(on)).reshape(-1, 1))
            print(f"empty {mi}.{pi:<2} (was {old_n} / {old_t})")

for (mi, name), alt in sorted(MOVED.items()):
    print(f"model {mi}: {name} is not one of its bones, bound to {alt} instead")
g["buffers"][0]["byteLength"] = len(buf)
Path(out_dir).mkdir(parents=True, exist_ok=True)
g["buffers"][0]["uri"] = f"{stem}.bin"
open(f"{out_dir}/{stem}.bin", "wb").write(bytes(buf))
json.dump(g, open(f"{out_dir}/{stem}.gltf", "w"))
print("written", f"{out_dir}/{stem}.gltf")

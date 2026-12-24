"""The donor's spare panels in the new car's shape. Usage: DONOR=<folder> fill_parts.py <out/ with the new car> <stock exports> <new folder>

Some stock cars come with panels as models of their own, that the game puts on at random when the car is spawned: the '65
Dominator has three dented versions each of its bonnet, boot, bumpers and front wings. The game hides the car's own panel (its
bone) and draws the spare one in the bone's place, so an import came out with chrome bumpers on every other spawn (2026-12-24).

Any car can also spawn with parts of the mod shop: `<car>_bonnet_01`, `_bonnet_02`, `_spoiler_01`. For a bonnet the game hides only the
bone `bonnet_mesh` (to_donor.py puts our paint there), so that is all such a part takes over; trim and badges on `bonnet` stay.

Here every such model gets the new car's own panel: the triangles on that bone, thinned to the vertices the spare one has room
for, in the bone's frame, with the look (every attribute) of the panel's own vertices. A model that has nothing to show keeps
one tiny triangle, as does one marked "empty" (a spoiler for a car that has none), and the far one of a car whose far model is
one piece ("far_empty").

parts.json, beside donor.json: [{"name": "<model>", "bone": "bonnet", "hi": "<hash>", "mid": "<hash>", "far": "<hash>"}, ...], from the archive's registry
(CVehicleModResourceData, by name) and donor.json's "hinges" for lids that were moved.
<stock exports>/hash_<hash>.fragment/ holds each spare panel's export (gltf and bin, every level)."""
import json
import multiprocessing
import os
import sys

import meshoptimizer as mo
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import donor  # noqa: E402
from order import fifo, vc  # noqa: E402

TYPES = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
FILL = .93      # of the spare panel's vertices: the archive's own order of them needs a little more than it has corners

PAINT = "hash_791610A0630895EB"      # the first texture of the paint slot, the same on every car

COARSE = .006      # metres: paint that would get coarser than this in its own slots takes the trim's as well
ROUGH = .02       # metres: a coarser panel than this is simplified by a grid


class Model:
    def __init__(self, folder):
        stem = next(f[:-5] for f in os.listdir(folder) if f.endswith(".gltf"))
        self.stem, self.g = stem, json.load(open(f"{folder}/{stem}.gltf"))
        self.b = bytearray(open(f"{folder}/{stem}.bin", "rb").read())
        self.joints = [self.g["nodes"][j].get("name") for j in self.g["skins"][0]["joints"]]

    def read(self, i):
        a = self.g["accessors"][i]
        v, t, w = self.g["bufferViews"][a["bufferView"]], TYPES[a["componentType"]], WIDTH[a["type"]]
        size = np.dtype(t).itemsize * w
        at, step = v.get("byteOffset", 0) + a.get("byteOffset", 0), v.get("byteStride") or size
        rows = np.lib.stride_tricks.as_strided(np.frombuffer(self.b, np.uint8, offset=at), (a["count"], size), (step, 1))
        return np.frombuffer(rows.tobytes(), t).reshape(a["count"], w)

    def write(self, i, rows):
        """a new accessor like accessor i, with these rows"""
        a = dict(self.g["accessors"][i])
        rows = np.asarray(rows)
        t = TYPES[a["componentType"]]
        if t is not np.float32:
            rows = np.clip(np.round(rows), np.iinfo(t).min, np.iinfo(t).max)
        while len(self.b) % 4:
            self.b.append(0)
        data = np.ascontiguousarray(rows, t).tobytes()
        self.g["bufferViews"].append({"buffer": 0, "byteOffset": len(self.b), "byteLength": len(data)})
        self.b += data
        a.update(bufferView=len(self.g["bufferViews"]) - 1, byteOffset=0, count=len(rows))
        if "min" in a:
            a.update(min=rows.min(0).astype(float).tolist(), max=rows.max(0).astype(float).tolist())
        self.g["accessors"].append(a)
        return len(self.g["accessors"]) - 1

    def look(self, prim):
        """what a primitive is drawn with: its shader and its first texture (paint and trim differ in that)"""
        r = self.g["materials"][prim["material"]]["extras"]["rage"]
        return r["shader"], next((t["texture"] for t in r["textures"] if t["parameter"] in ("texture_slot_0", "DiffuseTex")), "")

    def save(self, folder):
        os.makedirs(folder, exist_ok=True)
        self.g["buffers"][0]["byteLength"] = len(self.b)
        json.dump(self.g, open(f"{folder}/{self.stem}.gltf", "w"))
        open(f"{folder}/{self.stem}.bin", "wb").write(self.b)


def seen(car, meshes, rays=1500000):
    """{(mesh, primitive): which of its triangles light from around and above the car falls on}"""
    from trimesh import Trimesh
    from trimesh.ray.ray_pyembree import RayMeshIntersector
    pos, tri, who, n = [], [], [], 0
    for m in meshes:
        for i, prim in enumerate(car.g["meshes"][m]["primitives"]):
            p, t = car.read(prim["attributes"]["POSITION"]), car.read(prim["indices"]).reshape(-1, 3).astype(int)
            pos.append(p)
            tri.append(t + n)
            who.append((m, i, len(t)))
            n += len(p)
    pos, tri, rng = np.concatenate(pos).astype(float), np.concatenate(tri), np.random.default_rng(1)
    ray, hit = RayMeshIntersector(Trimesh(pos, tri, process=False)), np.zeros(len(tri), int)
    low, high = pos.min(0), pos.max(0)
    for _ in range(rays // 100000):
        v = rng.normal(size=(100000, 3)) * [1, 1, .6]
        v[:, 2] = np.abs(v[:, 2]) - .15
        v /= np.linalg.norm(v, axis=1)[:, None]
        h = ray.intersects_first(rng.uniform(low, high, (100000, 3)) + 6 * v, -v)
        np.add.at(hit, h[h >= 0], 1)
    out, at = {}, 0
    for m, i, k in who:
        out[m, i], at = hit[at:at + k] > 0, at + k
    return out


def panel(car, meshes, bones):
    """{look: its triangles as {attribute: (n, 3 corners, lanes)}} of what hangs on these bones and is seen"""
    out = {}
    on = [k for k, n in enumerate(car.joints) if n in bones]
    for m in meshes:
        for i, prim in enumerate(car.g["meshes"][m]["primitives"]):
            at = prim["attributes"]
            t = car.read(prim["indices"]).reshape(-1, 3).astype(int)[car.seen[m, i]]
            t = t[np.isin(car.read(at["JOINTS_0"])[:, 0], on)[t].all(1)]
            if len(t):
                got = {k: car.read(i)[t].astype(float) for k, i in at.items() if not k.startswith(("JOINTS", "WEIGHTS"))}
                e = got["POSITION"]
                big = np.linalg.norm(np.cross(e[:, 1] - e[:, 0], e[:, 2] - e[:, 0]), axis=1) > 1e-7
                out.setdefault(car.look(prim), []).append({k: v[big] for k, v in got.items()})
    return {k: {a: np.concatenate([x[a] for x in v if a in x]) for a in v[0]} for k, v in out.items()}


class Thinner:
    """A panel's triangles at any error: welded, simplified, then hard edges and finishes found again."""

    def __init__(self, tris):
        self.tris, pos = tris, tris["POSITION"]
        looks = np.concatenate([np.round(tris[k][:, 0], 3) for k in sorted(tris) if k.startswith("COLOR") or k in ("TEXCOORD_0", "TEXCOORD_3")], axis=1)
        self.kind = np.unique(looks, axis=0, return_inverse=True)[1].reshape(-1)
        self.centre, face = cKDTree(pos.mean(1)), np.cross(pos[:, 1] - pos[:, 0], pos[:, 2] - pos[:, 0])
        self.face = face / (np.linalg.norm(face, axis=1)[:, None] + 1e-15)
        corners = pos.reshape(-1, 3)
        _, first, inv = np.unique(np.round(corners, 4), axis=0, return_index=True, return_inverse=True)
        self.p, ix = corners[first].astype(np.float32), inv.reshape(-1, 3)
        self.ix = ix[(ix[:, 0] != ix[:, 1]) & (ix[:, 1] != ix[:, 2]) & (ix[:, 0] != ix[:, 2])].reshape(-1).astype(np.uint32)
        a = np.sort(self.ix.reshape(-1, 3), axis=1)
        edges = np.concatenate([a[:, :2], a[:, 1:], a[:, ::2]])
        self.piece = connected_components(coo_matrix((np.ones(len(edges)), edges.T), shape=(len(self.p),) * 2), False)[1]
        n = self.piece.max() + 1
        low, high = np.full((n, 3), 9.), np.full((n, 3), -9.)
        np.minimum.at(low, self.piece, self.p)
        np.maximum.at(high, self.piece, self.p)
        self.size = np.linalg.norm(high - low, axis=1)

    def at(self, error):
        """(rows of attributes, triangles) or None; small loose pieces go"""
        ix, p, pos = self.ix, self.p, self.tris["POSITION"]
        ix = ix[np.repeat(self.size[self.piece[ix[::3]]] > min(10 * error, .15), 3)]
        if not len(ix):
            return None
        d = np.zeros_like(ix)
        if error < ROUGH:
            n = mo.simplify(d, ix, p, target_index_count=0, target_error=float(error), options=mo.SIMPLIFY_ERROR_ABSOLUTE | mo.SIMPLIFY_PRUNE)
        else:       # many small pieces: by a grid, which joins them
            n = mo.simplify_sloppy(d, ix, p, target_index_count=0, target_error=float(error / np.ptp(p, 0).max()))
        t = d[:n].reshape(-1, 3).astype(int)
        q = p[t].astype(float)
        f = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])
        area = np.linalg.norm(f, axis=1)
        ok = area > 1e-8
        t, q, f, area = t[ok], q[ok], f[ok] / area[ok, None], area[ok]
        if not len(t):
            return None
        near, who = self.centre.query(q.mean(1), k=min(12, len(pos)))      # each triangle's model: the nearest one facing its way
        src = who[np.arange(len(t)), (near + .02 * (1 - (self.face[who] * f[:, None]).sum(2))).argmin(1)]
        # corner normals: the mean of the faces round a corner within 45 degrees
        rows, new, idx, round_ = {}, [], np.empty_like(t), [[] for _ in range(len(p))]
        for i, tri in enumerate(t):
            for v in tri:
                round_[v].append(i)
        for i, tri in enumerate(t):
            for c, v in enumerate(tri):
                by = np.array(round_[v])
                by = by[f[by] @ f[i] > .7]
                m = (f[by] * area[by, None]).sum(0)
                m /= np.linalg.norm(m) + 1e-15
                key = (v, self.kind[src[i]], *np.round(m, 1))
                if key not in rows:
                    rows[key] = len(new)
                    new.append((v, src[i], m))
                idx[i, c] = rows[key]
        v, s, m = (np.array(x) for x in zip(*new))
        out = {"POSITION": p[v].astype(float), "NORMAL": m}
        corner = np.linalg.norm(pos[s] - out["POSITION"][:, None], axis=2).argmin(1)      # the look: of the model's nearest corner
        out.update({k: a[s, corner] for k, a in self.tris.items() if k not in out})
        x = out["TANGENT"][:, :3]
        x = x - (x * m).sum(1)[:, None] * m
        out["TANGENT"] = np.c_[x / (np.linalg.norm(x, axis=1)[:, None] + 1e-9), out["TANGENT"][:, 3]]
        return out, idx


def share(piles, room):
    """Triangles dealt out to slots, [(vertices, triangles) each has room for]: {slot: (rows, triangles)}, or None if they don't fit"""
    piles = [x for x in piles if x]
    if not piles:
        return {}
    keys, base = piles[0][0], np.cumsum([0] + [len(x[0]["POSITION"]) for x in piles])
    rows = {k: np.concatenate([x[0][k] for x in piles]) for k in keys}
    t = np.concatenate([x[1] + b for x, b in zip(piles, base)])
    todo, out = np.arange(len(t)), {}
    for slot in sorted(range(len(room)), key=lambda k: -room[k][0]):
        n, m = room[slot]
        if not len(todo) or n < 40:
            continue
        got, low, high = None, 0, min(len(todo), m)
        while low < high:
            k = (low + high + 1) // 2
            low, high = (k, high) if len(np.unique(t[todo[:k]])) <= n else (low, k - 1)
        use, got = np.unique(t[todo[:low]], return_inverse=True)
        out[slot] = ({k: x[use] for k, x in rows.items()}, got.reshape(-1, 3))
        todo = todo[low:]
    return None if len(todo) else out


def in_order(t, n):
    """triangles in an order that names no vertex more than 31 places back, vertices by first use"""
    best = min((fifo(vc(t, n), n, c) for c in (18, 22, 26, 30)), key=lambda x: len(np.unique(x)))
    flat = best.reshape(-1)
    _, first = np.unique(flat, return_index=True)
    use = flat[np.sort(first)]
    new = np.empty(n, int)
    new[use] = np.arange(len(use))
    return new[best], use


def fill(car, meshes, spare, bones, at, to):
    """one level of a spare panel, from these meshes of the car to those of the panel"""
    got, prims = panel(car, meshes, bones) if bones else {}, [p for m in to for p in spare.g["meshes"][m]["primitives"]]
    # Paint and trim are one shader with two textures, and the car's finishes lie on a spot that is plain in both, so they share
    # the slots. What has a shader of its own that the spare panel lacks (the lens of a lamp on a boot lid) is left out.
    give, said = {}, []
    for shader in dict.fromkeys(spare.look(p)[0] for p in prims):
        slots = [p for p in prims if spare.look(p)[0] == shader]
        size = lambda i: spare.g["accessors"][i]["count"]
        room = [(int(size(p["attributes"]["POSITION"]) * FILL), int(size(p["indices"]) // 3 * FILL)) for p in slots]
        piles = [(Thinner(v), 1 if k[1] == PAINT else 2) for k, v in sorted(got.items(), key=lambda x: x[0][1] != PAINT) if k[0] == shader]
        if not piles or max(r[0] for r in room) < 40:
            continue
        errors = np.geomspace(.0003, .4, 60)

        def best(room):
            low, high = 0, 59
            fits = lambda k: share([p.at(errors[k] * f) for p, f in piles], room)
            while low < high:       # the smallest error that fits
                k = (low + high) // 2
                low, high = (low, k) if fits(k) is not None else (k + 1, high)
            return low, fits(low) or {}
        low, dealt = best(room)
        if {k[1] for k in got if k[0] == shader} == {PAINT}:       # paint alone keeps to the paint's own slots: trim is less glossy
            own = [r if spare.look(p)[1] == PAINT else (0, 0) for p, r in zip(slots, room)]
            if max(r[0] for r in own) >= 40 and errors[(alone := best(own))[0]] < COARSE:
                low, dealt = alone
        give.update({id(slots[k]): x for k, x in dealt.items()})
        said.append(f"{sum(len(p.tris['POSITION']) for p, _ in piles)} triangles in {sum(len(x[1]) for x in dealt.values())}, {1000 * errors[low]:.1f} mm")
    for p in prims:
        a = p["attributes"]
        if id(p) in give:
            new, t = give[id(p)]
            t, use = in_order(t, len(new["POSITION"]))
            new = {k: x[use] for k, x in new.items()}
            new["POSITION"] = new["POSITION"] - at
        else:
            t, use = np.array([[0, 1, 2]]), np.arange(3)
            new = {k: spare.read(i)[:3].astype(float) for k, i in a.items()}
            new["POSITION"] = np.array([[0, 0, 0], [.001, 0, 0], [0, .001, 0]], float)
        n = len(use)
        for k, i in list(a.items()):
            if k.startswith(("JOINTS", "WEIGHTS")):
                rows = np.tile(spare.read(i)[:1], (n, 1))
            elif k in new:
                rows = new[k]
            else:       # a lane only the spare panel has
                old = spare.read(i)
                u, c = np.unique(old, axis=0, return_counts=True)
                rows = np.tile(u[c.argmax()], (n, 1))
            a[k] = spare.write(i, rows)
        p["indices"] = spare.write(p["indices"], t.reshape(-1, 1))
    return ", ".join(said) or "nothing"


def moved(J, bone):
    """how far build_cars.py moves a lid's hinge: donor.json has it along the car, or as [along, up]"""
    d = J.get("hinges", {}).get(bone, 0)
    return np.array([0, *d] if isinstance(d, list) else [0, d, 0], float)


def main():
    out, stock, to = sys.argv[1:4]
    J, parts = donor.J, json.load(open(donor.path("parts.json")))
    cars = {w: Model(os.path.join(out, J["models"][w])) for w in ("hi", "mid", "far")}
    cars["hi"].seen, cars["mid"].seen = seen(cars["hi"], (0, 1, 2)), {**seen(cars["mid"], (0, 1, 2)), **seen(cars["mid"], (3, 4, 5))}
    inverse = cars["hi"].read(cars["hi"].g["skins"][0]["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1)
    place = {n: np.linalg.inv(m)[:3, 3] for n, m in zip(cars["hi"].joints, inverse.astype(float))}
    jobs = [(part, w, place[part["bone"]] + moved(J, part["bone"]), stock, to) for part in parts for w in ("hi", "mid", "far")]
    with multiprocessing.get_context("fork").Pool(initializer=CARS.update, initargs=(cars,)) as pool:
        for line in pool.imap(one, jobs):
            print(line, flush=True)


CARS = {}


def one(job):
    part, w, at, stock, to = job
    name = f"hash_{part[w]}.fragment"
    spare = Model(os.path.join(stock, name))
    # the far panel comes from the mid model's coarse level: the far car is one piece
    levels = [((3, 4, 5), (0,))] if w == "far" else [((0, 1, 2), (0,)), ((3, 4, 5), (1,))][:len(spare.g["meshes"])]
    car, bone = CARS["hi" if w == "hi" else "mid"], part["bone"]
    hidden = f"{bone}_mesh" if bone == "bonnet" and "_dmg_mod_" not in part["name"] else None      # what the game hides for it
    bones = set() if part.get("empty") or w == "far" and part.get("far_empty") else {hidden} if hidden else {bone, bone + "_mesh"}
    said = [fill(car, a, spare, bones, at, b) for a, b in levels]
    spare.save(os.path.join(to, name))
    return f"{part['name']} {w} | " + " | ".join(said)


if __name__ == "__main__":
    main()

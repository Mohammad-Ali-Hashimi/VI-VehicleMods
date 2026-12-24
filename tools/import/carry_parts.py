#!/usr/bin/env python3
"""Move parts of a built car as if the donor had been made that way: every place of the fragment that states where a
part rests moves with it, in place (same size).

    python tools/import/carry_parts.py <archive> <row start> <raw export> <what>=x,y,z ...

  part:<bone>=x,y,z    the bone, everything below it and their collision shapes move (a seat with its driver, the
                       steering column with its wheel)
  hinge:<bone>=x,y,z   only the point the part turns about moves: the bones below it stay where they are, and so do its
                       collision shape and its vertices (a boot lid, a door)
x, y, z are the bone's new place in the car's frame, metres; "-" keeps a coordinate, "~d" moves it by d. In a part: spec,
"@<other bone>" in front of the numbers moves the whole part by what takes that other bone to x, y, z.

A fragment states a bone's rest in: the bone record, the skeleton's second table (+0x38), the inverse binds (+0x30), the
composite's matrix of each collision shape on it (fragment +0x10 -> archetype, +0x20 -> composite, +0x78), and, in the base
fragment only, the damage lattice's bone table (fragment +0xA0, +0x20: 0x30 bytes a bone, place at +0x10, rotation at
+0x20). What the console showed (2026-12-23): with the lattice and the composite apart, the game puts the part off by their
difference (`sedan_bmws3` had only the lattice moved, and the rear plate hung 30 cm behind the lid, where the donor's
is). So the two change together here or not at all: move_bones.py leaves both alone, this moves both.
Every shape on the bones of the five donors has a transform of its own of zero, and is a hull (type 4) or a disc
(type 8)."""
import struct
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "research")]
import vehfmt  # noqa: E402
from move_bones import worlds  # noqa: E402

LATTICE, LATTICE_BONE = 0xA0, 0x30
SAME = 1e-6


class Fragment:
    def __init__(self, car):
        self.c = car
        self.v = bytearray(self.c.v)
        v = self.c.v
        sk = vehfmt.ptr(v, self.c.drawable + 0x18)
        self.bones_at, self.inv_at, self.locals_at = (vehfmt.ptr(v, sk + o) for o in (0x28, 0x30, 0x38))
        lattice = vehfmt.ptr(v, LATTICE)
        self.rest_at = None if lattice is None else vehfmt.ptr(v, lattice + 0x20)
        self.composite = vehfmt.ptr(v, vehfmt.ptr(v, 0x10) + 0x20)
        assert v[self.composite + 0x10] == 6, "no composite where the archetype points"
        self.shapes, self.matrices = vehfmt.ptr(v, self.composite + 0x70), vehfmt.ptr(v, self.composite + 0x78)
        self.children = {}      # bone index -> places among the composite's children
        groups, kids = vehfmt.ptr(v, 0x20), vehfmt.ptr(v, 0x28)
        for g in range(vehfmt.u16(v, 0x34)):
            at = groups + 0x70 * g
            for k in range(vehfmt.u16(v, at + 0x1A), vehfmt.u16(v, at + 0x1E)):
                self.children.setdefault(vehfmt.u16(v, at + 0x10), []).append((k, vehfmt.u16(v, kids + 0x50 * k + 0x4A)))

    def vec(self, at):
        return np.array(struct.unpack_from("<3f", self.v, at), float)

    def put(self, at, xyz):
        struct.pack_into("<3f", self.v, at, *map(float, xyz))

    def shift(self, at, d):
        self.put(at, self.vec(at) + d)

    def shape(self, rank):
        return vehfmt.ptr(self.v, self.shapes + 8 * rank)

    def refit(self, ranks):
        """The composite's tree again round the shapes that moved: their leaves, then every node above."""
        at = vehfmt.ptr(self.v, self.composite + 0xA0)
        if at is None or not ranks:
            return
        nodes, n = vehfmt.ptr(self.v, at + 0x50), vehfmt.u32(self.v, at + 0x58)
        centre, scale = self.vec(at + 0x20), self.vec(at + 0x30)
        rec = [list(struct.unpack_from("<6h2H", self.v, nodes + 16 * i)) for i in range(n)]
        for r in rec:
            if r[7] and any(r[6] <= k < r[6] + r[7] for k in ranks):
                lo, hi = np.full(3, np.inf), np.full(3, -np.inf)
                for k in range(r[6], r[6] + r[7]):
                    s, m = self.shape(k), self.matrices + 0x40 * k
                    axes, o = np.array([self.vec(m + 16 * a) for a in range(3)]), self.vec(m + 0x30)
                    a, b = self.vec(s + 0x30), self.vec(s + 0x20)
                    p = np.array([[(a, b)[i >> j & 1][j] for j in range(3)] for i in range(8)]) @ axes + o
                    lo, hi = np.minimum(lo, p.min(0)), np.maximum(hi, p.max(0))
                r[:3] = np.clip(np.floor((lo - centre) * scale), -32768, 32767).astype(int).tolist()
                r[3:6] = np.clip(np.ceil((hi - centre) * scale), -32768, 32767).astype(int).tolist()
        for i in range(n - 1, -1, -1):
            if rec[i][7] == 0:              # a parent: the nodes after it, rec[6] of them with itself
                below = [rec[j] for j in range(i + 1, i + rec[i][6]) if rec[j][7]]
                rec[i][:3] = [min(q[a] for q in below) for a in range(3)]
                rec[i][3:6] = [max(q[a] for q in below) for a in range(3, 6)]
        for i, r in enumerate(rec):
            struct.pack_into("<6h2H", self.v, nodes + 16 * i, *r)


def apart(car):
    """The bones whose collision shape and record in the damage lattice are in two places"""
    f = Fragment(car)
    if f.rest_at is None:
        return []
    return [f"{car.bones[i].name} {100 * d:.0f} cm" for i, kids in f.children.items() for _, rank in kids
            if (d := np.abs(f.vec(f.matrices + 0x40 * rank + 0x30) - f.vec(f.rest_at + LATTICE_BONE * i + 0x10)).max()) > .03]


def target(text, now):
    out = [now[k] if s == "-" else now[k] + float(s[1:]) if s[0] == "~" else float(s) for k, s in enumerate(text.split(","))]
    return np.array(out) - now


def main():
    archive, start, raw = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    f = Fragment(vehfmt.load(raw))
    c, bones = f.c, f.c.bones
    with open(archive, "rb") as a:
        a.seek(start + 0x10)
        assert a.read(len(c.v)) == c.v, "archive and export differ"
    local = [np.array(b.translation, float) for b in bones]
    was = worlds(bones, local)
    for at, w in ((f.inv_at + 0x40 * i + 0x30, w) for i, w in enumerate(was)):
        assert np.abs(f.vec(at) + w[0].T @ w[1]).max() < 1e-3, "an inverse bind is not its bone's: run this before the other moves"
    hinges = {}
    for spec in sys.argv[4:]:
        what, to = spec.split("=")
        kind, name = what.split(":")
        b = c.bone_by_name[name]
        held, to = (to[1:].split(":") if to[0] == "@" else (name, to))
        d = target(to, was[c.bone_by_name[held].index][1])
        above = was[b.parent][0] if b.parent >= 0 else np.eye(3)
        local[b.index] = local[b.index] + above.T @ d
        if kind == "hinge":
            hinges[b.index] = d
            for ch in bones:
                if ch.parent == b.index:
                    local[ch.index] = local[ch.index] - was[b.index][0].T @ d
        else:
            assert kind == "part", spec
        print(f"{kind} {name}: moved by {np.round(d, 3).tolist()}")
    now = worlds(bones, local)
    moved = []
    for i, ((r, p), (_, q)) in enumerate(zip(was, now)):
        if np.abs(local[i] - bones[i].translation).max() > SAME:
            f.put(f.bones_at + 0x50 * i + 0x10, local[i])
            f.put(f.locals_at + 0x40 * i + 0x30, local[i])
        if np.abs(q - p).max() <= SAME:
            continue
        f.put(f.inv_at + 0x40 * i + 0x30, -r.T @ q)
        if f.rest_at is not None:
            f.shift(f.rest_at + LATTICE_BONE * i + 0x10, q - p)
        for child, rank in f.children.get(i, []):
            m = f.matrices + 0x40 * rank
            assert np.abs(f.vec(m + 0x30) - p).max() < .03, f"the shape on {bones[i].name} is not at its bone"
            f.shift(m + 0x30, q - p)
            if i in hinges:                 # the shape goes back by the same way, in its own frame
                s, back = f.shape(rank), -r.T @ (q - p)
                assert f.v[s + 0x10] == 4, f"{bones[i].name}: a hinge's shape has to be a hull"
                for o in (0x20, 0x30, 0x40, 0x50, 0xA0):
                    f.shift(s + o, back)
            else:
                moved.append(rank)
        if i in hinges:                     # the bounds listed by bone
            bb = vehfmt.ptr(f.v, 0x38)
            for k in range(vehfmt.u32(f.v, bb + 0x10) if bb is not None else 0):
                e = vehfmt.ptr(f.v, bb) + 0x40 * k
                if vehfmt.u32(f.v, e + 0x38) == bones[i].hash:
                    f.shift(e + 0x10, -r.T @ (q - p))
    f.refit(moved)
    with open(archive, "r+b") as a:
        a.seek(start + 0x10)
        a.write(bytes(f.v))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Read a GTA VI vehicle fragment from its raw sections, for measuring.

The sections come from our openrage build: `VIMOD_RAW=1 openrage-cli rpf9 export ...` writes
`<stem>.virtual` and `<stem>.physical` next to the glTF (see docs/vehicle-format.md). Layouts follow
openrage's readers (crates/io/or-io/src/gta6/headerless/drawable.rs, skeleton.rs, streams.rs).

    from vehfmt import load
    car = load("game/research/raw/tulip")      # folder holding one *.virtual
    for m in car.models: ...
"""
import glob
import os
import struct
from dataclasses import dataclass, field

import numpy as np


def u8(b, o): return b[o]
def u16(b, o): return struct.unpack_from("<H", b, o)[0]
def i16(b, o): return struct.unpack_from("<h", b, o)[0]
def u32(b, o): return struct.unpack_from("<I", b, o)[0]
def u64(b, o): return struct.unpack_from("<Q", b, o)[0]
def f32(b, o): return struct.unpack_from("<f", b, o)[0]
def vec3(b, o): return struct.unpack_from("<3f", b, o)


def ptr(v, o):
    """A virtual pointer word (0x5xxxxxxx) as an offset; None for 0."""
    w = u64(v, o)
    if w == 0:
        return None
    assert w >> 28 == 5, f"not a virtual pointer at {o:#x}: {w:#x}"
    return w & 0x0FFFFFFF


def phys(v, o):
    w = u64(v, o)
    assert w >> 28 == 6, f"not a physical pointer at {o:#x}: {w:#x}"
    return w & 0x0FFFFFFF


def cstr(v, o):
    return v[o:v.index(b"\0", o)].decode("latin1")


SLOT_CHANNELS = [0, 24, 4, 28, 29, 8, 16, 17, 20, 21, 12, 9, 25, 26, 30, 31, 32, 33, 10, 11]


@dataclass
class Bone:
    index: int
    name: str
    hash: int
    tag: int
    parent: int
    rotation: tuple
    translation: tuple
    flags: int
    raw: bytes


@dataclass
class Channel:
    index: int
    offset: int
    size: int
    code: int


@dataclass
class Meshlet:
    words: tuple            # the 4 record words
    first_vertex: int       # into the vertex list
    first_triangle: int
    nv: int
    nt: int
    vertices: list          # vertex list entries (geometry vertex numbers)
    bone_word: int = None   # per-meshlet u16 where the header's bit 30 is set


@dataclass
class Geometry:
    level: int
    model: int
    index: int
    at: int
    shader: int
    shader_hash: int
    raw: bytes              # 0x50 bytes of the geometry record
    record: bytes           # 0x20 bytes of the meshlet record
    box: tuple
    channels: dict
    count: int
    data: bytes             # vertex data (physical)
    index_data: bytes
    has_bone_words: bool = False
    meshlets: list = field(default_factory=list)
    triangles: np.ndarray = None

    def stream(self, ch):
        c = self.channels[ch]
        return self.data[c.offset:c.offset + c.size * self.count]

    def elements(self, ch):
        c = self.channels[ch]
        return np.frombuffer(self.stream(ch), np.uint8).reshape(self.count, c.size)

    def positions(self):
        c = self.channels[0]
        if c.code == 6:
            return np.frombuffer(self.stream(0), "<f4").reshape(-1, 3).astype(np.float64)
        h = self.data[:0x80]
        origin = struct.unpack_from("<3f", h, 0x60)
        step = struct.unpack_from("<3f", h, 0x70)
        axes = {0: [2, 1, 0], 1: [2, 0, 1], 2: [0, 1, 2]}[u32(h, 0x6C)]
        e = self.elements(0).astype(np.uint64)
        lo = e[:, 0] | e[:, 1] << 8 | e[:, 2] << 16 | e[:, 3] << 24
        hi = e[:, 4] | e[:, 5] << 8 | e[:, 6] << 16 | e[:, 7] << 24
        q = [lo >> 8, ((hi & 0xFFFF) << 8) | (lo & 0xFF), hi >> 16]
        p = np.zeros((self.count, 3))
        for l, a in enumerate(axes):
            p[:, a] = origin[l] + q[l].astype(np.float64) * step[l]
        return p

    def joints(self, ch=20):
        """Blend indices, as raw lanes: (count, 4) ints; 0x8C keeps all 32 bits of each lane."""
        if ch not in self.channels:
            return None
        c = self.channels[ch]
        e = self.elements(ch)
        if (c.code, c.size) == (0x1E, 4):
            return e.astype(np.int64)
        if (c.code, c.size) == (0x0C, 8):
            return e.view("<u2").astype(np.int64)
        if (c.code, c.size) == (0x03, 16):
            return e.view("<u4").astype(np.int64)
        if (c.code, c.size) == (0x3E, 1):
            out = np.zeros((self.count, 4), np.int64); out[:, 0] = e[:, 0]; return out
        if (c.code, c.size) == (0x39, 2):
            out = np.zeros((self.count, 4), np.int64); out[:, 0] = e.view("<u2")[:, 0]; return out
        raise ValueError(f"blend index form {c.code:#x}/{c.size}")

    def weights(self, ch=16):
        if ch not in self.channels:
            return None
        return self.elements(ch).astype(np.int64)

    def colours(self, ch):
        return self.elements(ch).astype(np.int64) if ch in self.channels else None

    def ch33(self):
        if 33 not in self.channels:
            return None
        c = self.channels[33]
        e = self.elements(33)
        if c.size == 8:
            return e.view("<u2").astype(np.int64)
        return e

    def bones_of_vertex(self, palette_map):
        """Per vertex: dict skeleton-bone -> weight (0..255 summed over lanes)."""
        j = self.joints(20)
        w = self.weights(16)
        out = []
        if j is None:
            return None
        for i in range(self.count):
            d = {}
            for k in range(4):
                wt = 255 if w is None and k == 0 else (0 if w is None else w[i, k])
                if wt:
                    b = palette_map(int(j[i, k]) & 0xFFF)
                    d[b] = d.get(b, 0) + int(wt)
            out.append(d)
        return out


@dataclass
class Model:
    level: int
    index: int
    at: int
    raw: bytes
    palette_count: int
    palette_ptr: int
    palette_words: list
    palette_form: str       # "hashes" or "mask" or "none"
    matrix_index: int
    render_mask: int
    geometries: list


class Car:
    def __init__(self, folder, archive=None, start=None):
        vs = glob.glob(os.path.join(folder, "**", "*.virtual"), recursive=True)
        assert len(vs) == 1, vs
        self.path = vs[0][:-len(".virtual")]
        self.name = os.path.basename(folder.rstrip("/\\"))
        self.v = open(self.path + ".virtual", "rb").read()
        self.p = open(self.path + ".physical", "rb").read()
        if archive is not None:     # the same model as it stands in the archive now, after changes in place
            with open(archive, "rb") as f:
                f.seek(start + 0x10)
                self.v, self.p = f.read(len(self.v)), f.read(len(self.p))
        v = self.v
        self.drawable = d = ptr(v, 0x18)
        self.drawable_name = cstr(v, ptr(v, d + 0xA8))
        self.box = (vec3(v, d + 0x30), vec3(v, d + 0x40))
        self.lod_distances = struct.unpack_from("<4f", v, d + 0x70)
        self.bones = self._skeleton(ptr(v, d + 0x18))
        self.bone_by_hash = {b.hash: b for b in self.bones}
        self.bone_by_name = {b.name: b for b in self.bones}
        self.shaders = self._shaders(d)
        self.models = []
        for l in range(4):
            lv = ptr(v, d + 0x50 + 8 * l)
            if lv is None:
                continue
            n = u16(v, lv + 8)
            ms = ptr(v, lv) if n else None
            for i in range(n):
                self.models.append(self._model(l, i, ptr(v, ms + 8 * i)))

    def _skeleton(self, at):
        v = self.v
        if at is None:
            return []
        n = u16(v, at + 0x6C)
        bones_at = ptr(v, at + 0x28)
        out = []
        for i in range(n):
            r = v[bones_at + 0x50 * i: bones_at + 0x50 * (i + 1)]
            out.append(Bone(
                index=u16(r, 0x48), name=cstr(v, ptr(r, 0x30)), hash=u32(r, 0x1C),
                tag=u16(r, 0x4A), parent=i16(r, 0x46),
                rotation=struct.unpack_from("<4f", r, 0), translation=struct.unpack_from("<3f", r, 0x10),
                flags=u32(r, 0x40), raw=r))
        return out

    def _shaders(self, d):
        v = self.v
        g = ptr(v, d + 0x10)
        n = u16(v, g + 0x18)
        sp = ptr(v, g + 0x10)
        return [u32(v, ptr(v, sp + 8 * i)) for i in range(n)]

    def _model(self, level, index, at):
        v = self.v
        raw = v[at:at + 0x38]
        n = u16(v, at + 0x10)
        gl = ptr(v, at + 0x08) if n else None
        boxes = ptr(v, at + 0x18) if n else None
        sidx = ptr(v, at + 0x20) if n else None
        byte = u8(v, at + 0x30)
        count = byte
        if n:
            whole = u16(v, ptr(v, gl) + 0x2C)
            if whole > 0xFF and whole & 0xFF == byte:
                count = whole
        pal = ptr(v, at + 0x28)
        words, form = [], "none"
        if pal is not None and count:
            hashes = [u32(v, pal + 4 * k) for k in range(count)]
            asc = all(a < b for a, b in zip(hashes, hashes[1:]))
            if asc and (count > 1 or hashes[0] > 0xFFFF):
                words, form = hashes, "hashes"
            else:
                words, form = [u32(v, pal + 4 * k) for k in range((count + 31) // 32)], "mask"
        m = Model(level, index, at, raw, count, pal, words, form, u8(v, at + 0x33), u8(v, at + 0x34), [])
        first_box = 1 if n > 1 else 0
        for j in range(n):
            g = ptr(v, gl + 8 * j)
            b = boxes + 32 * (j + first_box)
            sh = u16(v, sidx + 2 * j)
            m.geometries.append(self._geometry(level, index, j, g, sh, (vec3(v, b), vec3(v, b + 16))))
        return m

    def _geometry(self, level, model, j, at, shader, box):
        v, p = self.v, self.p
        vb = ptr(v, at + 0x08)
        data_at = phys(v, vb + 0x18)
        data = p[data_at: data_at + 4 * u32(v, vb + 8)]
        decl = v[ptr(v, vb + 0x40): ptr(v, vb + 0x40) + 0x140]
        packed = u64(decl, 0x138)
        count = packed >> 10
        chans = {k: Channel(k, u32(decl, 4 * k), decl[0xD0 + k], decl[0x104 + k])
                 for k in range(52) if decl[0x104 + k]}
        rec_at = ptr(v, at + 0x40)
        ib = ptr(v, rec_at)
        index_at = phys(v, ib + 0x18)
        idx = p[index_at: index_at + 4 * u32(v, ib + 8)]
        g = Geometry(level, model, j, at, shader, self.shaders[shader], v[at:at + 0x50],
                     v[rec_at:rec_at + 0x20], box, chans, count, data, idx)
        g.data_at, g.index_at = data_at, index_at
        self._meshlets(g)
        return g

    def _meshlets(self, g):
        d = g.index_data
        w = np.frombuffer(d, "<u4")
        head = int(w[0])
        m, flag = head & 0xFFFF, (head >> 30) & 1
        t, lst = int(w[1]), int(w[2])
        g.has_bone_words = bool(flag)
        recs = w[3:3 + 4 * m].reshape(m, 4) if m else np.zeros((0, 4), np.uint32)
        starts, wrap = [], [0, 0]
        for r in recs:
            e, tr = int(r[1]) & 0xFFFF, int(r[1]) >> 16
            if starts:
                if e + wrap[0] < starts[-1][0]: wrap[0] += 1 << 16
                if tr + wrap[1] < starts[-1][1]: wrap[1] += 1 << 16
            starts.append((e + wrap[0], tr + wrap[1]))
        list_at = 4 * (3 + 4 * m + t)
        entries = np.frombuffer(d, "<u2", count=lst, offset=list_at).astype(np.int64)
        tw = w[3 + 4 * m: 3 + 4 * m + t].astype(np.int64)
        bones = None
        if flag:
            bw_at = list_at + 2 * lst  # right after the last entry, also where the count is odd
            bones = np.frombuffer(d, "<u2", count=m, offset=bw_at)
        tris = np.zeros((t, 3), np.int64)
        for k in range(m):
            fv, ft = starts[k]
            nv = (starts[k + 1][0] if k + 1 < m else lst) - fv
            nt = (starts[k + 1][1] if k + 1 < m else t) - ft
            r = recs[k]
            ml = Meshlet(tuple(int(x) for x in r), fv, ft, nv, nt, entries[fv:fv + nv].tolist(),
                         int(bones[k]) if bones is not None else None)
            g.meshlets.append(ml)
            x = tw[ft:ft + nt]
            for c in range(3):
                tris[ft:ft + nt, c] = entries[fv + ((x >> (7 * c)) & 0x7F)]
        g.triangles = tris

    def palette_map(self, model):
        """A function: blend index -> skeleton bone index (or ('hash', h) when not found)."""
        if model.palette_form == "hashes":
            hs = model.palette_words
            def f(i):
                if i >= len(hs):
                    return ("past", i)
                b = self.bone_by_hash.get(hs[i])
                return b.index if b else ("hash", hs[i])
            return f
        return lambda i: i

    def bone_name(self, b):
        return self.bones[b].name if isinstance(b, int) and b < len(self.bones) else str(b)


def load(folder):
    return Car(folder)


def cars(root="game/research/raw"):
    return [load(os.path.join(root, n)) for n in sorted(os.listdir(root))
            if os.path.isdir(os.path.join(root, n))]


SHADER_NAMES = {}


def shader_name(h):
    return SHADER_NAMES.get(h, f"{h:08X}")

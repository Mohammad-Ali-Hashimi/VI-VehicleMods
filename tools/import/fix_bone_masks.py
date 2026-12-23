#!/usr/bin/env python3
"""Last step of a build, in place: each geometry's bone lists written again from its vertices.

A model points at one 144-byte bone mask per geometry (+0x28, one bit a bone). In stock cars each holds
exactly the bones its geometry's vertices use, and bone 0. openrage's import adds the bones a model gained to
the first mask only, and glass_to_body.py moves vertices to another bone after it. The per-meshlet bone words
(one u16 a meshlet where the index header has bit 30) are written again too: a meshlet's one bone, else 0xFFFF.
Only one-bone blend indices (u8 or u16) are handled; a geometry with weights keeps its mask, plus the bones
it uses.
    python tools/import/fix_bone_masks.py <archive> <row start> <raw export> <raw export of the donor>
Geometries whose index data is the donor's keep their words, and where the donor states no bone for any meshlet
(the Tulip's lamp glass) none is stated either."""
import struct
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "research"))
import vehfmt  # noqa: E402

MASK = 144
RIGID = {(0x3E, 1): "<u1", (0x39, 2): "<u2"}


def main():
    archive, start, raw = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    car = vehfmt.load(raw)
    donor = {(m.level, m.index, g.index): g for m in vehfmt.load(sys.argv[4]).models for g in m.geometries}
    stock = {k: g.index_data for k, g in donor.items()}
    wordless = {k for k, g in donor.items() if g.has_bone_words and all(x.bone_word == 0xFFFF for x in g.meshlets)}
    base, phys = start + 0x10, start + 0x10 + len(car.v)
    masks = words = 0
    with open(archive, "r+b") as f:
        def read(at, n):
            f.seek(at)
            return f.read(n)
        for m in car.models:
            if m.palette_form != "mask" or m.raw[0x31] & 0x30 != 0x30:
                continue
            for g in m.geometries:
                head = struct.unpack_from("<I", g.index_data, 0)[0]
                at = base + m.palette_ptr + MASK * g.index
                old = read(at, MASK)
                new = np.zeros(MASK * 8, np.uint8)
                ch = g.channels.get(20)
                if head >> 29 & 1:
                    new[head >> 17 & 0xFFF] = 1
                elif ch is None:
                    continue
                elif (ch.code, ch.size) in RIGID:
                    bones = np.frombuffer(read(phys + g.data_at + ch.offset, ch.size * g.count),
                                          RIGID[ch.code, ch.size])
                    new[np.unique(bones)] = 1
                    if head >> 30 & 1 and g.index_data != stock.get((m.level, m.index, g.index)):
                        n, tris, entries = head & 0xFFFF, *struct.unpack_from("<2I", g.index_data, 4)
                        # the words follow the vertex list's last entry, with no gap where the count is odd
                        words_at = 4 * (3 + 4 * n + tris) + 2 * entries
                        held = np.frombuffer(g.index_data, "<u2", n, words_at)
                        assert held.tolist() == [k.bone_word for k in g.meshlets], "bone words not where expected"
                        plain = (m.level, m.index, g.index) in wordless
                        want = [0xFFFF if plain else
                                int(bones[k.vertices[0]]) if len(set(bones[k.vertices].tolist())) == 1 else 0xFFFF
                                for k in g.meshlets]
                        if want != held.tolist():
                            words += sum(a != b for a, b in zip(want, held.tolist()))
                            f.seek(phys + g.index_at + words_at)
                            f.write(np.array(want, "<u2").tobytes())
                else:
                    new = np.unpackbits(np.frombuffer(old, np.uint8), bitorder="little")
                    new[np.unique(g.joints()[:, 0])] = 1
                new[0] |= old[0] & 1
                new = np.packbits(new, bitorder="little").tobytes()
                if new != old:
                    masks += 1
                    f.seek(at)
                    f.write(new)
    print(f"bone lists: {masks} geometry masks and {words} meshlet words rewritten")


if __name__ == "__main__":
    main()

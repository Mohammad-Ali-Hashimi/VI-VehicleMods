#!/usr/bin/env python3
"""Fit a donor's entries in its archive's vehicle registry to the car built on it, in place (same size).

A vehicle archive ends with a resource (hash_286d205ba75accb8 in the muscle one) that lists, per car, how
large the game draws the wheels and where the lamps' glows sit. The hi and mid models hold no wheels: the
game draws the donor's from another archive at the wheel bones, sized by this list. Making them thin
here (--wheel-width) was meant to hide them inside a build's own wheels, but m340i_v9 still showed them at full width.

    python tools/import/registry_patch.py <archive> <registry xml> <car name value>
        [--wheel-width 0.06] [--glows <json: a list of [x, y, z] or [x, y, z, w], null keeps one>]
        [--lamps <json: {lamp: [first glow, count]}>]

--lamps deals the car's glows out to its lamps anew (coronaLUT); it needs --glows. A lamp's light is shared by its glows: one
alone is a star that lights up the street (the M340i's and the M8's turn signals), forty in a row are a bar. The car's total
can't grow, and two lamps may share a run if they blink together. A count of 21 and more gets the mark stock cars have there.
Give the glows of a new run their w, (k + .5) / count.

<registry xml>: `openrage-cli rpf9 export <archive> --out <dir> --kind resource` of the STOCK archive.
<car name value>: the number in the entry's <name value="...">, the donor's far model (the '72 Tulip's is
4415183390328787506). Radii stay as they are: they may also be the ones the wheels drive on."""
import argparse
import json
import mmap
import re
import struct

MANY = 0x40000 << 32        # on a lamp with more than 20 glows


def items(xml, kind, car):
    """The text of the car's entry of type `kind`."""
    for block in re.split(r'(?=<Item type="CVehicle)', xml):
        if block.startswith(f'<Item type="{kind}"') and re.search(rf'<name value="{car}"/>', block[:300]):
            return block
    raise SystemExit(f"no {kind} entry for {car}")


def the_one(m, data, what):
    at = m.find(data)
    if at < 0 or m.find(data, at + 1) >= 0:
        raise SystemExit(f"{what}: {'not found (already patched?)' if at < 0 else 'found more than once'}")
    return at


def joaat(text):
    h = 0
    for c in text.lower().encode():
        h = (h + c) * 1025 & 0xFFFFFFFF
        h ^= h >> 6
    h = h * 9 & 0xFFFFFFFF
    return (h ^ h >> 11) * 32769 & 0xFFFFFFFF


def lamp_table(m, entry, start):
    """{lamp's hash: where its record is} for the car's coronaLUT, a run of 16-byte records some way after its glows"""
    rows = {int(h, 16) if re.fullmatch("[0-9A-F]{8}", h) else joaat(h): int(v)
            for h, v in re.findall(r'<Key>(?:hash_)?(\w+)</Key>\s*<Value value="(\d+)"/>', entry[entry.index("<coronaLUT>"):])}
    seen = {}
    for h, v in rows.items():
        data = struct.pack("<IIQ", h, 0, v)
        at = m.find(data, start, start + (1 << 20))
        while at >= 0:
            seen.setdefault(h, []).append(at)
            at = m.find(data, at + 1, start + (1 << 20))
    alone = sorted(x[0] for x in seen.values() if len(x) == 1)
    middle = alone[len(alone) // 2] if alone else 0
    out = {h: min(x, key=lambda q: abs(q - middle)) for h, x in seen.items()}
    if set(out) != set(rows) or max(out.values()) - min(out.values()) > 64 * len(rows):
        raise SystemExit("lamp table: not found whole (already patched?)")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("archive")
    ap.add_argument("xml")
    ap.add_argument("car")
    ap.add_argument("--wheel-width", type=float)
    ap.add_argument("--glows")
    ap.add_argument("--lamps")
    a = ap.parse_args()
    xml = open(a.xml, encoding="utf-8").read()
    writes = []
    with open(a.archive, "r+b") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
        if a.wheel_width is not None:
            wheels = re.findall(r"<wheelBone>hash_([0-9A-F]+)</wheelBone>(.*?)</Item>",
                                items(xml, "CVehicleResourceData", a.car), re.S)
            data = b"".join(struct.pack("<I6f", int(b, 16), *map(float, re.findall(r'value="([^"]+)"', rest)))
                            for b, rest in wheels)
            at = the_one(m, data, "wheel sizes")
            for k in range(len(wheels)):
                for field in (4, 12):    # wheelWidth, rimWidth
                    old = struct.unpack_from("<f", m, at + 28 * k + field)[0]
                    writes.append((at + 28 * k + field, struct.pack("<f", a.wheel_width)))
                print(f"wheel {k}: width {old:.3f} -> {a.wheel_width:.3f} m")
        if a.glows:
            whole = items(xml, "CVehicleModResourceData", a.car)
            entry = whole[whole.index("<coronaPositions>"):whole.index("</coronaPositions>")]
            old = [tuple(map(float, r)) for r in
                   re.findall(r'x="([^"]+)" y="([^"]+)" z="([^"]+)" w="([^"]+)"', entry)]
            new = json.load(open(a.glows))
            if len(new) != len(old):
                raise SystemExit(f"{len(new)} glows given, the car has {len(old)}")
            at = the_one(m, b"".join(struct.pack("<4f", *r) for r in old), "glows")
            for k, (o, n) in enumerate(zip(old, new)):
                if n is not None:
                    writes.append((at + 16 * k, struct.pack(f"<{len(n)}f", *n)))
                    print(f"glow {k}: {[round(x, 3) for x in o[:3]]} -> {[round(x, 3) for x in n]}")
            deal = json.load(open(a.lamps)) if a.lamps else {}
            table = lamp_table(m, whole, at) if deal else {}
            for lamp, (first, count) in deal.items():
                if first + count > len(old):
                    raise SystemExit(f"{lamp}: glows {first} to {first + count - 1}, the car has {len(old)}")
                key = int(lamp, 16) if re.fullmatch("[0-9A-F]{8}", lamp) else joaat(lamp)
                writes.append((table[key] + 8, struct.pack("<Q", first | count << 16 | (MANY if count > 20 else 0))))
                print(f"{lamp}: glows {first} to {first + count - 1}")
        # nothing is written unless everything was found
        for at, data in writes:
            f.seek(at)
            f.write(data)


if __name__ == "__main__":
    main()

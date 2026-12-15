#!/usr/bin/env python3
"""List the textures of a GTA V texture dictionary (.ytd) and save one A8R8G8B8 texture as PNG.

The input is the ytd's resource data as `openrage-cli deflate <file>.ytd <out.raw>` writes it:
the virtual segment (0x4000 bytes) followed by the physical one.

  python tools/import/ytd_texture.py <ytd.raw>                         list the textures
  python tools/import/ytd_texture.py <ytd.raw> <name> <out.png>        save texture <name>

A grcTexture is found by its name pointer (+0x28); width, height at +0x50, format at +0x58,
data pointer at +0x70. Only A8R8G8B8 (format 21) can be saved, which is what the `clr` colour
swatch atlas of GTA V cars uses. Exits with status 2 when <name> is not there.
"""
import struct
import sys
import zlib

VIRT_SIZE = 0x4000


def textures(raw):
    virt = raw[:VIRT_SIZE]
    for off in range(0, VIRT_SIZE - 8, 8):
        p = struct.unpack_from("<Q", virt, off)[0]
        if not 0x50000000 <= p < 0x50000000 + VIRT_SIZE:
            continue
        name = virt[p - 0x50000000:p - 0x50000000 + 48].split(b"\0")[0]
        if not (2 <= len(name) < 40 and all(32 < c < 127 for c in name)):
            continue
        base = off - 0x28
        if base < 0:
            continue
        w, h = struct.unpack_from("<HH", virt, base + 0x50)
        fmt = struct.unpack_from("<I", virt, base + 0x58)[0]
        data = struct.unpack_from("<Q", virt, base + 0x70)[0]
        if 0 < w <= 8192 and 0 < h <= 8192 and 0x60000000 <= data < 0x70000000:
            yield name.decode(), w, h, fmt, VIRT_SIZE + data - 0x60000000


def fmt_name(fmt):
    return struct.pack("<I", fmt).decode("latin-1") if fmt > 255 else str(fmt)


def write_png(path, w, h, bgra):
    rows = b"".join(
        b"\0" + bytes(c for i in range(w) for c in (bgra[(y * w + i) * 4 + 2], bgra[(y * w + i) * 4 + 1],
                                                     bgra[(y * w + i) * 4], 255))
        for y in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def main():
    if len(sys.argv) not in (2, 4):
        sys.exit(__doc__)
    raw = open(sys.argv[1], "rb").read()
    found = list(textures(raw))
    if len(sys.argv) == 2:
        for name, w, h, fmt, _ in found:
            print(f"{name:32s} {w}x{h} {fmt_name(fmt)}")
        return
    want, out = sys.argv[2], sys.argv[3]
    for name, w, h, fmt, at in found:
        if name == want:
            if fmt != 21:
                sys.exit(f"{want}: format {fmt_name(fmt)}, only A8R8G8B8 (21) can be saved")
            write_png(out, w, h, raw[at:at + w * h * 4])
            print(f"{want} {w}x{h} -> {out}")
            return
    print(f"{want}: not in this texture dictionary", file=sys.stderr)
    sys.exit(2)


if __name__ == "__main__":
    main()

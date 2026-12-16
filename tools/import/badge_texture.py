#!/usr/bin/env python3
"""Make a donor badge texture from a .glb car's badge atlas, for `openrage-cli ttpf replace`.

  python tools/import/badge_texture.py <car.glb> <material name part> <out.png> <width> <height>

Takes the base-colour image of the first material whose name contains <material name part> from the
images embedded in the .glb (not loose PNGs, which may be flipped), puts it over white (the donor's badge
textures are opaque) and pastes it, square, into the left of a <width> x <height> white image. Map the
badge's UVs with transplant_groups.py `ownuv=<slot>:<height/width>,1,0,0` (0.5,1,0,0 for 512 x 256).
"""
import io
import json
import struct
import sys

from PIL import Image


def main():
    glb, part, out, w, h = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
    raw = open(glb, "rb").read()
    n = struct.unpack("<I", raw[12:16])[0]
    g = json.loads(raw[20:20 + n])
    binary = raw[20 + n + 8:]
    mat = next(m for m in g["materials"] if part in m.get("name", ""))
    tex = g["textures"][mat["pbrMetallicRoughness"]["baseColorTexture"]["index"]]
    view = g["bufferViews"][g["images"][tex["source"]]["bufferView"]]
    data = binary[view.get("byteOffset", 0):view.get("byteOffset", 0) + view["byteLength"]]
    src = Image.open(io.BytesIO(data)).convert("RGBA")
    bg = Image.new("RGBA", src.size, (255, 255, 255, 255))
    bg.alpha_composite(src)
    img = Image.new("RGB", (w, h), (255, 255, 255))
    img.paste(bg.convert("RGB").resize((h, h), Image.LANCZOS), (0, 0))
    img.save(out)
    print(f"{mat['name']}: {src.size[0]}x{src.size[1]} -> {out} ({w}x{h}, atlas in the left {h}x{h})")


if __name__ == "__main__":
    main()

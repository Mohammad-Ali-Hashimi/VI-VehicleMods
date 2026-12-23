#!/usr/bin/env python3
"""The cabin screens' pictures in one color texture, for the donor's decal slot ("screen" in visible_cut's budget files).

    python tools/import/screen_atlas.py <out.png> <width> <height> <picture> <left,top,right,bottom> [<picture> <left,top,right,bottom> ...]

Every picture's part (fractions of it) becomes one row of the texture, all of the same height: the order and the parts are SCREENS in
visible_cut/cut.py. Thin lettering fades when it is made this small, so what is bright is drawn a little brighter."""
import sys

import numpy as np
from PIL import Image


def main():
    out, w, h, rest = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4:]
    pictures = list(zip(rest[::2], rest[1::2]))
    row = h // len(pictures)
    img = np.full((h, w, 4), 255, np.uint8)
    for k, (path, box) in enumerate(pictures):
        p = Image.open(path).convert("RGB")
        l, t, r, b = (float(x) for x in box.split(","))
        # light adds up in linear values, not in the stored ones
        a = (np.asarray(p.crop((round(l * p.width), round(t * p.height), round(r * p.width), round(b * p.height)))) / 255.) ** 2.2
        small = np.stack([np.asarray(Image.fromarray(a[:, :, c].astype(np.float32)).resize((w, row), Image.LANCZOS)) for c in range(3)], -1)
        img[k * row:(k + 1) * row, :, :3] = np.round(np.clip(small * 1.8, 0, 1) ** (1 / 2.2) * 255)
    Image.fromarray(img).save(out)


if __name__ == "__main__":
    main()

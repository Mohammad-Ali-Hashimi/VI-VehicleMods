#!/usr/bin/env python3
"""A donor's own badge normal map, redrawn with the import's emblem.

Every stock car has a normal map no other car uses, with its lettering on it (docs/findings.md, "Which textures are a car's
own"). Emblems that keep their UVs on the badge slot ("badge" in visible_cut's budget files) take their fine shape from it, without
more triangles.

    python tools/import/badge_atlas.py <out.png> <width> <height> <emblem mask.png> [<box width> <box height>]

<emblem mask.png>: its red channel is what stands out (letters, rings). It fills the map's top left box, which is the whole map unless
given in pixels; the rest is flat.

The game's map holds x to the right and y down the image, 0.5 for flat: on stock badges, whose letters stand out, the upper edges
have the low green and the left ones the low red."""
import sys

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

FINE = 4        # the slopes are worked out on a map this many times finer


def main():
    out, mask, box = sys.argv[1], sys.argv[4], [int(x) for x in sys.argv[5:7]]
    w, h = int(sys.argv[2]), int(sys.argv[3])
    bw, bh = box or (w, h)
    if bw > w or bh > h:
        sys.exit("the box is bigger than the map")
    red = Image.open(mask).convert("RGBA").getchannel("R").resize((bw * FINE, bh * FINE), Image.LANCZOS)
    edge = max(bw, bh) / 256      # as wide an edge at any size
    height = gaussian_filter((np.asarray(red) > 128).astype(float), 5 * edge)
    gy, gx = np.gradient(height)
    n = np.stack([-gx * 9 * edge, -gy * 9 * edge, np.ones_like(height)], -1)
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    xy = np.zeros((h, w, 2))
    xy[:bh, :bw] = n[:, :, :2].reshape(bh, FINE, bw, FINE, 2).mean((1, 3))
    if bw < w:
        xy[:, bw - 1] = 0
    if bh < h:
        xy[bh - 1] = 0
    img = np.zeros((h, w, 3), np.uint8)
    img[:, :, :2] = np.clip(np.round(xy * 127 + 127), 0, 255)
    Image.fromarray(img).save(out)


if __name__ == "__main__":
    main()

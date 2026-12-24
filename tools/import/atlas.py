#!/usr/bin/env python3
"""Draw the textures of a donor's own slots from the import's pictures.

    python tools/import/atlas.py <donor folder> <folder with the source car's textures as PNG> <out folder>

donor.json (visible_cut/donors/<car>) says what goes where:

  "atlas":    {<group>: {"size": [width, height], "color": <number in the pack>, "normal": <number>, "paper": [r, g, b]}}
              the group's textures; either may be missing. paper: the color where there is no picture (black)
  "pictures": [{"group": <group>, "texture": <name>, "from": [left, top, right, bottom], "to": [the same], "as": "own" | "flat",
                "raise": [<name>, <channel>, <over>], "light": <factor>, "behind": [r, g, b]}]
              from: the part of the source texture, to: its place in the atlas, both in fractions of the image. picture: another texture to draw
              instead, laid out the same. raise: what stands out of
              the surface, the bright parts (over 0.5, or what is given) of one channel, R G B or A, of a texture laid out like this one. light: how much
              brighter a screen is drawn, since thin lettering fades when it is made small. behind: the color
              behind see-through parts, if not the nearest one of the picture. "as" is for cut.py: parts keep their own
              triangles, or a flat screen becomes one rectangle.

Writes <number>.png for every texture and prints the `ttpf replace` arguments. The normal maps follow the game's: x to the right, y down
the image, 127 for flat; the upper edges of what stands out have the low green, the left ones the low red."""
import json
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt, gaussian_filter

FINE = 4        # slopes are worked out on a map this many times finer


def texture(folder, name):
    plain = lambda t: re.sub(r"[^0-9a-z]", "_", t.lower())      # exporters write brackets and spaces their own way
    for p in Path(folder).iterdir():
        if p.suffix.lower() == ".png" and plain(p.stem) == plain(name):
            return Image.open(p).convert("RGBA")
    sys.exit(f"no texture {name} in {folder}")


def crop(img, box):
    w, h = img.size
    return img.crop((round(box[0] * w), round(box[1] * h), round(box[2] * w), round(box[3] * h)))


def shrink(a, w, h):
    """An array of values per pixel, 0 to 1, to another size."""
    lanes = [np.asarray(Image.fromarray(a[:, :, c].astype(np.float32)).resize((w, h), Image.LANCZOS)) for c in range(a.shape[2])]
    return np.clip(np.stack(lanes, -1), 0, 1)


def color(img, w, h, light, behind):
    """The picture without its alpha: see-through pixels take the nearest solid one's color, so no edge shows a stray one, or 'behind'."""
    if behind:
        img = Image.alpha_composite(Image.new("RGBA", img.size, tuple(behind) + (255,)), img)
    a = np.asarray(img) / 255.
    clear = a[:, :, 3] < .5
    if clear.any() and not clear.all():
        near = distance_transform_edt(clear, return_distances=False, return_indices=True)
        a = a[near[0], near[1]]
    # light adds up in linear values, not in the stored ones
    return np.clip(shrink(a[:, :, :3] ** 2.2, w, h) * light, 0, 1) ** (1 / 2.2)


def slopes(img, channel, w, h, over=.5):
    """x and y of the normals of what stands out."""
    mask = img.getchannel(channel).resize((w * FINE, h * FINE), Image.LANCZOS)
    edge = max(w, h) / 256        # as wide an edge at any size
    gy, gx = np.gradient(gaussian_filter((np.asarray(mask) > over * 255).astype(float), 5 * edge))
    n = np.stack([-gx * 9 * edge, -gy * 9 * edge, np.ones_like(gx)], -1)
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return n[:, :, :2].reshape(h, FINE, w, FINE, 2).mean((1, 3))


def main():
    donor, source, out = sys.argv[1:4]
    j = json.loads((Path(donor) / "donor.json").read_text())
    Path(out).mkdir(parents=True, exist_ok=True)
    for group, a in j["atlas"].items():
        w, h = a["size"]
        paint = np.ones((h, w, 4))
        paint[:, :, :3] = np.array(a.get("paper", [0, 0, 0])) / 255
        xy = np.zeros((h, w, 2))
        for p in j["pictures"]:
            if p.get("group") != group:
                continue
            x0, y0, x1, y1 = (round(v * s) for v, s in zip(p["to"], (w, h, w, h)))
            paint[y0:y1, x0:x1, :3] = color(crop(texture(source, p.get("picture", p["texture"])), p["from"]), x1 - x0, y1 - y0,
                                              p.get("light", 1), p.get("behind"))
            if "raise" in p:
                name, channel, *over = p["raise"]
                xy[y0:y1, x0:x1] = slopes(crop(texture(source, name), p["from"]), channel, x1 - x0, y1 - y0, *over)
        if "color" in a:
            Image.fromarray(np.round(paint * 255).astype(np.uint8)).save(Path(out) / f"{a['color']}.png")
            print(f"'#{a['color']}' {a['color']}.png")
        if "normal" in a:
            n = np.zeros((h, w, 3), np.uint8)
            n[:, :, :2] = np.clip(np.round(xy * 127 + 127), 0, 255)
            Image.fromarray(n).save(Path(out) / f"{a['normal']}.png")
            print(f"'#{a['normal']}' {a['normal']}.png")


if __name__ == "__main__":
    main()

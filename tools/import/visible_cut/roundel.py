#!/usr/bin/env python3
"""Draw a black and white roundel with raised letters, sharp at any size, for a badge whose own picture is too small.

    python tools/import/visible_cut/roundel.py <out folder> [<size>]

Writes roundel.png (color) and roundel_raise.png (white: what stands out). The M340i's own is 256 pixels wide with the letters only
in its height map, and showed as a blot in game (Ali's photo, 2026-12-24). The places are that picture's, so the disc's texture
coordinates fit: the middle at (.486, .492), the field .266 and the disc .48 in radius."""
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

MIDDLE, FIELD, DISC = (.486, .492), .266, .480
FONT = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
FINE = 4
BLACK, SILVER, WHITE = (6, 6, 7), (205, 207, 210), (238, 239, 240)


def main():
    out, size = Path(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 512
    s = size * FINE
    cx, cy = MIDDLE[0] * s, MIDDLE[1] * s

    def disc(draw, r, fill):
        draw.ellipse([cx - r * s, cy - r * s, cx + r * s, cy + r * s], fill=fill)
    color, high = Image.new("RGB", (s, s), SILVER), Image.new("L", (s, s), 255)
    c, h = ImageDraw.Draw(color), ImageDraw.Draw(high)
    disc(c, DISC - .020, BLACK)                 # the rim is silver, past the disc's edge as well
    disc(h, DISC - .020, 0)
    disc(c, FIELD + .013, SILVER)
    disc(h, FIELD + .013, 255)
    disc(c, FIELD, BLACK)
    disc(h, FIELD, 0)
    box = [cx - FIELD * s, cy - FIELD * s, cx + FIELD * s, cy + FIELD * s]
    c.pieslice(box, 270, 360, fill=WHITE)
    c.pieslice(box, 90, 180, fill=WHITE)
    font = ImageFont.truetype(FONT, round(.150 * s))
    middle = (FIELD + .013 + DISC - .020) / 2
    for letter, angle in (("B", -45), ("M", 0), ("W", 45)):
        tile = Image.new("L", (s // 2, s // 2), 0)
        ImageDraw.Draw(tile).text((s // 4, s // 4), letter, font=font, anchor="mm", fill=255)
        l, t, r, b = tile.getbbox()             # centred on its ink
        tile = tile.crop((l - 40, t - 40, r + 40, b + 40)).rotate(-angle, Image.BICUBIC, expand=True)
        a = math.radians(angle)
        at = (round(cx + middle * s * math.sin(a) - tile.width / 2), round(cy - middle * s * math.cos(a) - tile.height / 2))
        color.paste(Image.new("RGB", tile.size, SILVER), at, tile)
        high.paste(255, (*at, at[0] + tile.width, at[1] + tile.height), tile)
    out.mkdir(parents=True, exist_ok=True)
    color.resize((size, size), Image.LANCZOS).save(out / "roundel.png")
    high.convert("RGB").resize((size, size), Image.LANCZOS).save(out / "roundel_raise.png")


if __name__ == "__main__":
    main()

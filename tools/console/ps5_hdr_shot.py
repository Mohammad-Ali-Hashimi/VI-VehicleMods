#!/usr/bin/env python3
"""Turn a PS5 HDR screenshot (.jxr, 16-bit PQ / BT.2020) into a normal-screen PNG.

  python tools/console/ps5_hdr_shot.py <shot.jxr> <out.png> [--white 203] [--peak 1000] [--width 1920]

PQ (SMPTE ST 2084) to nits, BT.2020 to BT.709 primaries, exposure so that `--white` nits (HDR
reference white, 203 by default) lands near paper white, a filmic curve that rolls highlights
off smoothly up to `--peak` nits, then sRGB. The .jxr itself stays the true HDR picture: Windows
Photos shows it in HDR on an HDR screen.
"""
import argparse

import imagecodecs
import numpy as np
from PIL import Image

ap = argparse.ArgumentParser()
ap.add_argument("src")
ap.add_argument("dst")
ap.add_argument("--white", type=float, default=203.0)
ap.add_argument("--peak", type=float, default=1000.0)
ap.add_argument("--width", type=int, default=1920)
a = ap.parse_args()

img = imagecodecs.jpegxr_decode(open(a.src, "rb").read())
if img.dtype != np.uint16:
    raise SystemExit(f"expected 16-bit PQ, got {img.dtype}")
e = img[..., :3].astype(np.float64) / 65535.0

# PQ EOTF -> absolute luminance (nits)
m1, m2 = 2610 / 16384, 2523 / 4096 * 128
c1, c2, c3 = 3424 / 4096, 2413 / 4096 * 32, 2392 / 4096 * 32
p = np.power(e, 1 / m2)
lin = 10000.0 * np.power(np.maximum(p - c1, 0) / (c2 - c3 * p), 1 / m1)

# BT.2020 -> BT.709 (linear light)
M = np.array([[1.6605, -0.5876, -0.0728],
              [-0.1246, 1.1329, -0.0083],
              [-0.0182, -0.1006, 1.1187]])
lin = np.clip(lin @ M.T, 0, None)

# Exposure: reference white -> 1.0, then a filmic roll-off (Hable) normalised to the peak.
x = lin / a.white


def hable(v):
    A, B, C, D, E, F = 0.15, 0.50, 0.10, 0.20, 0.02, 0.30
    return ((v * (A * v + C * B) + D * E) / (v * (A * v + B) + D * F)) - E / F


exposure = 2.0
w = a.peak / a.white
out = hable(x * exposure) / hable(np.array(w * exposure))
out = np.clip(out, 0, 1)

srgb = np.where(out <= 0.0031308, 12.92 * out, 1.055 * np.power(out, 1 / 2.4) - 0.055)
im = Image.fromarray((srgb * 255 + 0.5).astype(np.uint8))
if a.width and im.width > a.width:
    im = im.resize((a.width, round(im.height * a.width / im.width)), Image.LANCZOS)
im.save(a.dst)
print(f"{a.src} -> {a.dst} {im.size}, nits median {np.median(lin.mean(-1)):.0f}, "
      f"99.9% {np.percentile(lin.mean(-1), 99.9):.0f}")

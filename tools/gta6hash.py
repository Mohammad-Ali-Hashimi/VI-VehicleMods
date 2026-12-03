#!/usr/bin/env python3
"""GTA VI 64-bit entry-name hash (low half of MurmurHash3 x64-128, seed 0, ASCII
lower-cased), as in openrage crates/io/or-io/src/gta6/hash.rs.

  python tools/gta6hash.py packs/base/models/metapeds_c   -> 0x64E5405872DA5F9E
"""
import sys

M = (1 << 64) - 1
C1, C2 = 0x87C37B91114253D5, 0x4CF5AD432745937F


def _rotl(x, r):
    return ((x << r) | (x >> (64 - r))) & M


def _fmix(k):
    k ^= k >> 33
    k = (k * 0xFF51AFD7ED558CCD) & M
    k ^= k >> 33
    k = (k * 0xC4CEB9FE1A85EC53) & M
    return k ^ (k >> 33)


def _mix1(k):
    return (_rotl((k * C1) & M, 31) * C2) & M


def _mix2(k):
    return (_rotl((k * C2) & M, 33) * C1) & M


def hash64(text):
    b = text.lower().encode() if isinstance(text, str) else bytes(text).lower()
    h1 = h2 = 0
    n = len(b) // 16
    for i in range(n):
        k1 = int.from_bytes(b[i * 16:i * 16 + 8], "little")
        k2 = int.from_bytes(b[i * 16 + 8:i * 16 + 16], "little")
        h1 ^= _mix1(k1)
        h1 = (_rotl(h1, 27) + h2) & M
        h1 = (h1 * 5 + 0x52DCE729) & M
        h2 ^= _mix2(k2)
        h2 = (_rotl(h2, 31) + h1) & M
        h2 = (h2 * 5 + 0x38495AB5) & M
    tail = b[n * 16:]
    if len(tail) > 8:
        h2 ^= _mix2(int.from_bytes(tail[8:], "little"))
    if tail:
        h1 ^= _mix1(int.from_bytes(tail[:8], "little"))
    h1 ^= len(b)
    h2 ^= len(b)
    h1 = (h1 + h2) & M
    h2 = (h2 + h1) & M
    h1, h2 = _fmix(h1), _fmix(h2)
    return (h1 + h2) & M


if __name__ == "__main__":
    for name in sys.argv[1:]:
        print(f"0x{hash64(name):016X}  {name}")

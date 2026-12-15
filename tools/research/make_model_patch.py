#!/usr/bin/env python3
"""Make a model patch for payload/modelswap: the 64-byte windows that differ between a model's
original body and its edited body, each with its old and new bytes.

  python tools/research/make_model_patch.py <original archive> <edited archive> <entry start> <entry len> \
      <out.bin> [--restore]

<entry start>/<entry len>: the row's start and length in the (nested) archive copy (the body
begins 16 bytes in, past the zero slot). --restore swaps old and new.

Format (little endian): u32 magic 'VMP1', u32 window size, u32 count, then per window
u32 body offset, old[window], new[window].
"""
import struct
import sys

W = 64


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    restore = "--restore" in sys.argv
    orig_path, edit_path, start, length, out = args
    start, length = int(start, 0) + 16, int(length, 0) - 16
    with open(orig_path, "rb") as f:
        f.seek(start)
        old = f.read(length)
    with open(edit_path, "rb") as f:
        f.seek(start)
        new = f.read(length)
    if len(old) != length or len(new) != length:
        sys.exit("short read")
    if restore:
        old, new = new, old
    wins = [w for w in range(0, length - W + 1, W) if old[w:w + W] != new[w:w + W]]
    # Whole windows only; a tail shorter than a window is not patched.
    with open(out, "wb") as f:
        f.write(struct.pack("<4sII", b"VMP1", W, len(wins)))
        for w in wins:
            f.write(struct.pack("<I", w))
            f.write(old[w:w + W])
            f.write(new[w:w + W])
    changed = sum(sum(1 for a, b in zip(old[w:w + W], new[w:w + W]) if a != b) for w in wins)
    print(f"{out}: {len(wins)} windows, {changed} bytes changed")


if __name__ == "__main__":
    main()

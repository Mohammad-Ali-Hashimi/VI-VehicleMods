#!/usr/bin/env python3
"""Pull groups, children and vehicle glass windows out of the debug print that our openrage
build writes next to a raw export (VIMOD_RAW=1): <stem>.debug.txt."""
import re


def parse(path):
    t = open(path).read()
    frag = t.split("\nSkeleton {")[0]
    groups = [dict(bone=int(b), parent=None if p == "None" else int(re.search(r"\d+", p).group()))
              for b, p in re.findall(r"FragmentGroup \{\s+bone: (\d+),\s+bone_hash: \d+,\s+parent: (None|Some\(\s*\d+,?\s*\))", frag)]
    children = [dict(group=int(g), mass=float(m)) for g, m in
                re.findall(r"FragmentChild \{\s+group: (\d+),.*?mass: ([-\d.e]+),", frag, re.S)]
    windows = []
    for block in re.findall(r"GlassWindow \{\s+header: \[(.*?)\],", frag, re.S):
        h = bytes(int(x) for x in re.findall(r"\d+", block))
        windows.append(dict(child=int.from_bytes(h[0x44:0x46], "little"),
                            width=int.from_bytes(h[0x48:0x4A], "little"),
                            rows=int.from_bytes(h[0x4A:0x4C], "little"), header=h))
    return dict(groups=groups, children=children, windows=windows)

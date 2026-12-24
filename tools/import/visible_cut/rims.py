"""The import's own wheels on top of the wheels the game draws.

The game draws the donor's wheel at every wheel bone and nothing in the car's own archive takes it away. Rims laid over its tyre had
2 cm between their lip and the cover that hides the donor's spokes, and looked like a picture (sedan_bmws, in game). So the wheel is
whole: a tyre of its own that stands further out than the donor's, as far as the arch allows, and between its edge and the cover room
for what gives a wheel its depth. From the outside in:

- the tyre: sidewall with ribs and raised lettering, shoulder blocks, tread with grooves; it lies over the donor's;
- the rim's lip and its barrel, down to the cover;
- the import's spokes at their own depth, pushed out only where the cover would swallow them;
- the brake disc with its edge, its holes and the bell the hub sits in, and the caliper, on `caliper_*`, which steers but does not turn;
- the cover, a dark dish outside everything the donor has.

Normals on the cover lean in towards the axle, as in a real wheel's hollow: the lower half catches the light and
the upper half stays dark at every turn of the wheel.

Depths are metres outwards from the wheel bone in the donor's frame. Radii are for a rim of .27 m and grow with the rim:
  lip      how far out the tyre stands; the rim's edge is 4 mm deeper. A wheel bone moved inwards (donor.json wheel_bones) makes room
           for a deeper wheel: add as much here
  hub      how much further out the spokes come at the hub (nothing from radius .13 on)
  cover    [[radius, depth], ...], outside the donor's own wheel
  disc     [inner, outer] radius of the brake disc
  caliper  how far the caliper's face stays behind the tyre's side; it always stays behind the spokes
All four wheels face left (-x) in the file: the game turns the right ones round. The caliper keeps its own side."""
import json
import os

import numpy as np

STOCK = {"lip": .141, "hub": 0., "cover": [[0, .119], [.075, .119], [.10, .112], [.205, .112], [.221, .127], [.255, .127]], "disc": [.078, .172],
         "caliper": .022}
# a donor on steel wheels with a trim ring, which stands out .121 at radius .20 to .24 (the '72 Tulip, the Dominator Classic)
CLASSIC = {"cover": [[0, .119], [.10, .116], [.188, .116], [.198, .127], [.255, .127]]}
CLEAR = .006                  # the spokes' front stands at least this far out of the cover
LEAN = np.radians(50)          # of the cover; the brake disc leans half as much


def lathe(rings, tilt, mat, n=48):
    """A surface turned round the axle through [[radius, depth], ...]; normals lean in by tilt, or stand on it if None."""
    a = np.arange(n) * 2 * np.pi / n
    p = np.concatenate([np.c_[np.full(n, -x), np.cos(a) * r, np.sin(a) * r] for r, x in rings])
    if tilt is None:
        g = np.gradient(np.array(rings, float), axis=0) if len(rings) > 2 else np.repeat(np.diff(np.array(rings, float), axis=0), len(rings), 0)
        out = np.c_[g[:, 0], -g[:, 1]]          # outwards along the axle, and away from it
        out /= np.linalg.norm(out, axis=1)[:, None] + 1e-12
    else:
        out = np.tile([np.cos(tilt), -np.sin(tilt)], (len(rings), 1))
    m = np.concatenate([np.c_[np.full(n, -o), np.cos(a) * u, np.sin(a) * u] for o, u in out])
    i, j = np.arange(n), (np.arange(n) + 1) % n
    t = np.concatenate([np.r_[np.c_[i, j, i + n], np.c_[j, j + n, i + n]] + k * n for k in range(len(rings) - 1)])
    f = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
    keep = np.linalg.norm(f, axis=1) > 1e-10
    t, f = t[keep], f[keep]
    face = m[t].sum(1) if tilt is None else np.tile([-1., 0, 0], (len(t), 1))
    bad = (f * face).sum(1) < 0
    t[bad] = t[bad][:, ::-1]
    u, inv = np.unique(t.reshape(-1), return_inverse=True)
    return p[u], m[u], inv.reshape(-1, 3), mat


def forward(parts, shift, hub, big, cover):
    """How far each radius of a deep wheel has to come out to stand clear of the cover: [(radius, move)]. The hub always
    comes out by `hub`. On a wheel that is as shallow as the donor's the rest is 0."""
    r = np.concatenate([np.hypot(p[:, 1], p[:, 2]) for p, _, _, _ in parts])
    d = np.concatenate([-p[:, 0] for p, _, _, _ in parts]) + shift
    at = np.arange(0, r.max() + .02, .01)
    u = np.clip((.13 * big - at) / (.08 * big), 0, 1)
    base = hub * u * u * (3 - 2 * u)
    front = np.array([d[np.abs(r - x) < .0075].max(initial=-9) for x in at])
    front = np.where(front < -8, np.interp(at, at[front > -8], front[front > -8]), front)
    lack = np.maximum(0, np.interp(at, [c[0] for c in cover], [c[1] for c in cover]) + CLEAR - front - base)
    pad = np.pad(lack, 2, mode="edge")
    wide = np.max([pad[i:i + len(pad) - 2] for i in range(3)], 0)
    return at, base + np.mean([wide[i:i + len(at)] for i in range(3)], 0)


def spokes(q, nr, t, mat, shift, move, cover, simplify):
    r = np.hypot(q[:, 1], q[:, 2])
    q[:, 0] -= shift + np.interp(r, *move)
    deep = np.interp(r, [c[0] for c in cover], [c[1] for c in cover])
    # what the cover hides goes, and so does the rim's back
    seen = -q[:, 0] > deep - .001
    t = t[seen[t].any(1)]
    if not len(t):
        return []
    pp, nn, tt = simplify(q, nr, t)
    return [(pp, nn / (np.linalg.norm(nn, axis=1)[:, None] + 1e-9), tt, mat)]


def blocks(rings, n, down, back):
    """A strip between two rings whose outer one drops in every third step round: the shoulder blocks of a tread. Flat, so that they show."""
    a = np.arange(n + 1) * 2 * np.pi / n
    cut = lambda i, o: [o[0] - down, o[1] - back] if i % 3 == 0 else o
    p, m, t = [], [], []
    for i in range(n):
        (r0, x0), (r1, x1) = rings[0], cut(i, rings[1])
        q = np.array([[-x, np.cos(w) * r, np.sin(w) * r] for r, x, w in ((r0, x0, a[i]), (r1, x1, a[i]), (r1, x1, a[i + 1]), (r0, x0, a[i + 1]))])
        g = np.cross(q[2] - q[0], q[3] - q[1])
        out = np.array([-.5, np.cos(a[i]), np.sin(a[i])])
        k = [[0, 1, 2], [0, 2, 3]]
        if g @ out < 0:
            g, k = -g, [[0, 2, 1], [0, 3, 2]]
        t += [[c + 4 * i for c in f] for f in k]
        p.append(q)
        m.append(np.tile(g / np.linalg.norm(g), (4, 1)))
    return np.concatenate(p), np.concatenate(m), np.array(t), "tyre"


def lettering(r, height, depth, turn, which):
    """Raised letters round the sidewall, flat ones: they face out, read clockwise and stand on radius r."""
    d = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "lettering.json")))[which]
    q, t = np.array(d["xy"], float) * height, np.array(d["t"])
    a, rr = q[:, 0] / (r + height / 2) + turn, r + q[:, 1]
    p = np.c_[np.full(len(q), -depth), -np.sin(a) * rr, np.cos(a) * rr]
    g = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])[:, 0]
    t[g > 0] = t[g > 0][:, ::-1]
    return p, np.tile([-1., 0, 0], (len(p), 1)), t, "gloss"


def tyre(edge, rad, lip, unit, fine, steers=True):
    """The tyre from the rim's edge out over the sidewall, across the tread and .10 m behind the bone."""
    mm = .001 / unit
    ri, h, n = edge * .985, rad - edge * .985, 80 if fine else 40
    side = [[ri, lip - 14 * mm], [ri + .06 * h, lip - 5 * mm], [ri + .16 * h, lip - 1.5 * mm], [ri + .22 * h, lip - 1.5 * mm],
            [ri + .25 * h, lip - 3.5 * mm], [ri + .45 * h, lip - 2.5 * mm], [ri + .70 * h, lip - 5 * mm], [rad - 11 * mm, lip - 11 * mm]]
    if not fine:
        side = [side[i] for i in (0, 2, 4, 7)]
    out = [lathe(side, None, "tyre", n)]
    a, b, c = [rad - 11 * mm, lip - 11 * mm], [rad - 3.5 * mm, lip - 20 * mm], [rad, lip - 34 * mm]
    if fine:
        out += [blocks([a, b], 72, 5 * mm, 3 * mm), lathe([[rad - 13 * mm, lip - 13.5 * mm], [rad - 6 * mm, lip - 21 * mm], c], None, "tyre", 72)]      # closed under the gaps
    else:
        out.append(lathe([a, b, c], None, "tyre", n))
    # grooves on the half that shows, the rest plain
    end, wide = -.10 / unit, 26 * mm
    x, tread = c[1], [c]
    for _ in range(3 if fine and steers else 1):      # a wheel that never turns out shows little of its tread
        x -= wide
        tread += [[rad, x], [rad - 7 * mm, x - 1.5 * mm], [rad - 7 * mm, x - 7.5 * mm], [rad, x - 9 * mm]]
        x -= 9 * mm
    out.append(lathe(tread + [[rad, end]], None, "tyre", 48 if fine else 32))
    if fine:
        size = min(.36 * h, .024 / unit)
        for turn in (0, np.pi):
            out.append(lettering(ri + .47 * h, size, lip - 1.6 * mm, turn, "big"))
            out.append(lettering(ri + .50 * h, size * .55, lip - 2. * mm, turn + np.pi / 2, "small"))
    return out


def barrel(edge, lip, floor, unit, fine):
    """The rim's lip and the wall behind it, down to the cover."""
    mm, n = .001 / unit, 64 if fine else 40
    top = lip - 4 * mm
    return [lathe([[edge * 1.004, top - 8 * mm], [edge, top - 1 * mm], [edge * .985, top], [edge * .968, top - 1.5 * mm], [edge * .958, top - 7 * mm]],
                  None, "steel", n),
            lathe([[edge * .958, top - 7 * mm], [edge * .945, min(top - 12 * mm, floor + 8 * mm)], [edge * .935, floor]], None, "gloss", n)]


def brake(a, b, face, bell, unit, fine):
    """A disc of radii a to b that faces out at depth `face`, with holes, and the bell in its middle, which stands out `bell`."""
    mm, n = .001 / unit, 56 if fine else 32
    out = [lathe([[a, face], [b, face]], LEAN / 3, "steel", n), lathe([[b, face], [b + .5 * mm, face - 9 * mm]], None, "steel", n),
           lathe([[1e-4, face + bell], [a * .90, face + bell], [a * .98, face + bell - 2 * mm], [a, face]], None, "black", 32 if fine else 20)]
    if fine:
        turn = np.arange(6) * np.pi / 3
        spots = [(a + (b - a) * u, 2 * np.pi * (i + v) / 20) for i in range(20) for u, v in ((.22, 0), (.50, .3), (.78, .6))]
        p = np.array([[-face - .6 * mm, r * np.cos(w) + 3.6 * mm * np.cos(c), r * np.sin(w) + 3.6 * mm * np.sin(c)] for r, w in spots for c in turn])
        t = np.concatenate([np.array([[0, 2, 1], [0, 3, 2], [0, 4, 3], [0, 5, 4]]) + 6 * i for i in range(len(spots))])
        out.append((p, np.tile([-1., 0, 0], (len(p), 1)), t, "black"))
    return out


def build(mesh, size, simplify, axle, shape=None, unit=1.0, caliper=None, side="l", rad=None, fine=True):
    """[(positions from the bone, normals, triangles, material)] of one wheel. mesh: the rim's (positions, normals, triangles),
    or a list of such parts with a material each,
    axle along x, face at -x; size: its scale along x and across; axle: 'f' or 'r'; unit: metres of the donor's frame per unit here;
    shape: what differs from STOCK, a number or one
    per axle ({'f': , 'r': }); caliper: a (positions, normals, triangles) of the wheel's own side, or None;
    side: 'l' or 'r', the side of the car, for the caliper; rad: the donor's tyre; fine: with blocks, letters and holes."""
    s = {**STOCK, **{k: v[axle] if isinstance(v, dict) else v for k, v in (shape or {}).items()}}
    lip, hub = s["lip"] / unit, s["hub"] / unit
    if not isinstance(mesh, list):
        mesh = [(*mesh, "steel")]
    size = np.array([size[0], size[1], size[1]])
    edge = max(np.hypot(p[:, 1], p[:, 2]).max() for p, _, _, _ in mesh) * size[1]
    big = edge / .27                                # radii below are for a rim of .27 m
    cover = [[c * big, x / unit] for c, x in s["cover"]]
    rim_at = min((p[np.hypot(p[:, 1], p[:, 2]) * size[1] > .85 * edge, 0] * size[0]).min(initial=9) for p, _, _, _ in mesh)
    out = []
    mesh = [(p * size, nr / size, t, mat) for p, nr, t, mat in mesh]
    if cover[0][0] == 0:
        cover[0] = [1e-4, cover[0][1]]
    cover[-1][0] = edge * .945
    at = lambda x: np.interp(x, [c[0] for c in cover], [c[1] for c in cover])
    if rad:
        out += tyre(edge, rad * 1.003, lip, unit, fine, axle == "f") + barrel(edge, lip, at(edge * .945) - .001 / unit, unit, fine)
    out.append(lathe(cover, LEAN, "black", 48 if fine else 32))
    a, b = (x * big for x in s["disc"])
    room = lip - at(b)                              # what there is between the cover and the tyre's side
    d, bell = max(at(b) + .25 * room, at(a) + .002 / unit), min(.006 / unit, .1 * room)
    out += brake(a, b, d, bell, unit, fine)
    # the rim stands clear of the disc and its bell as well
    floor = [[0, d + bell], [a * .98, d + bell], [a, d], [b, d]] + [c for c in cover if c[0] > b + .001]
    shift = lip - .008 / unit + rim_at
    move = forward(mesh, shift, hub, big, floor)
    turning = []
    for p, nr, t, mat in mesh:
        turning += spokes(p, nr, t, mat, shift, move, floor, simplify)
    out += turning
    if caliper is not None and len(caliper[2]):
        c, m, k = caliper
        c, g = c.copy(), 1 if side == "r" else -1
        face = lip - max(s["caliper"] / unit, .3 * room)
        # and behind the spokes: they turn, it does not
        q = np.concatenate([np.c_[np.hypot(x[0][:, 1], x[0][:, 2]), -x[0][:, 0]] for x in turning])
        near = np.hypot(c[:, 1], c[:, 2]).min()
        crest = [q[np.abs(q[:, 0] - r) < .01 / unit, 1].max(initial=9) for r in np.linspace(max(near, .3 * edge), .78 * edge, 8)]
        face = max(min(face, min(crest) - .010 / unit), d + .008 / unit)
        c[:, 0] += g * face - (c[:, 0].max() if g > 0 else c[:, 0].min())
        k = k[np.abs(c[k][:, :, 0]).max(1) > at(b)]
        w, inv = np.unique(k.reshape(-1), return_inverse=True)
        out.append((c[w], m[w], inv.reshape(-1, 3), "gloss@caliper"))
    return out

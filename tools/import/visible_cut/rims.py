"""The import's own rims on top of the wheels the game draws.

The game draws the donor's wheel at every wheel bone and nothing in the car's own archive takes it away, so its tyre is the
tyre and its rim has to be hidden. On the Intruder its spokes came through a flat dark disc 4 cm behind the BMW's (m340i_intruder,
in game). So, from the outside in:

- the rim's lip, a smooth ring over the donor's rim edge;
- the import's spokes, pushed out towards the hub where they lie deeper than the donor's;
- the plate the spokes stand on, the brake disc and the caliper, the last on `caliper_*`, which steers but does not turn;
- the cover, a dark dish outside everything the donor has.

Normals on the cover and the brake disc lean in towards the axle, as in a real wheel's hollow: the lower half catches the light and
the upper half stays dark at every turn of the wheel.

Depths are metres outwards from the wheel bone in the donor's frame. Radii are for a rim of .27 m and grow with the rim:
  lip      how far out the rim's edge stands
  hub      how much further out the spokes come at the hub (nothing from radius .13 on)
  cover    [[radius, depth], ...], outside the donor's own wheel
  disc     [inner, outer] radius of the brake disc
  caliper  depth of the caliper's face
All four wheels face left (-x) in the file: the game turns the right ones round. The caliper keeps its own side."""
import numpy as np

STOCK = {"lip": .141, "hub": .020, "cover": [[0, .119], [.075, .119], [.10, .112], [.205, .112], [.221, .127], [.255, .127]], "disc": [.078, .168],
         "caliper": .123}
# a donor on steel wheels with a trim ring, which stands out .121 at radius .20 to .24 (the '72 Tulip, the Dominator Classic)
CLASSIC = {"cover": [[0, .119], [.10, .116], [.188, .116], [.198, .127], [.255, .127]]}
CLEAR = .010                  # the spokes' front stands at least this far out of the cover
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


def lips(edge, lip):
    top = lip + .0008
    return [lathe([[edge * .925, lip - .012], [edge * .935, top], [edge * .975, top], [edge * 1.004, lip - .009],
                   [edge * 1.006, lip - .034]], None, "steel", 64)]


def build(mesh, size, simplify, axle, shape=None, unit=1.0, caliper=None, side="l"):
    """[(positions from the bone, normals, triangles, material)] of one wheel. mesh: the rim's (positions, normals, triangles),
    or a list of such parts with a material each,
    axle along x, face at -x; size: its scale along x and across; axle: 'f' or 'r'; unit: metres of the donor's frame per unit here;
    shape: what differs from STOCK, a number or one
    per axle ({'f': , 'r': }); caliper: a (positions, normals, triangles) of the wheel's own side, or None;
    side: 'l' or 'r', the side of the car, for the caliper."""
    s = {**STOCK, **{k: v[axle] if isinstance(v, dict) else v for k, v in (shape or {}).items()}}
    lip, hub, face = s["lip"] / unit, s["hub"] / unit, s["caliper"] / unit
    if not isinstance(mesh, list):
        mesh = [(*mesh, "steel")]
    size = np.array([size[0], size[1], size[1]])
    edge = max(np.hypot(p[:, 1], p[:, 2]).max() for p, _, _, _ in mesh) * size[1]
    big = edge / .27                                # radii below are for a rim of .27 m
    # a rim far outside the donor's wheel (a wide car on a narrow donor) takes the cover, the disc and the caliper with it
    out_by = max(0., s["lip"] - .150)
    face += out_by / unit
    cover = [[c * big, (x + out_by) / unit] for c, x in s["cover"]]
    rim_at = min((p[np.hypot(p[:, 1], p[:, 2]) * size[1] > .85 * edge, 0] * size[0]).min(initial=9) for p, _, _, _ in mesh)
    out = []
    mesh = [(p * size, nr / size, t, mat) for p, nr, t, mat in mesh]
    move = forward(mesh, lip + rim_at, hub, big, cover)
    for p, nr, t, mat in mesh:
        out += spokes(p, nr, t, mat, lip + rim_at, move, cover, simplify)
    out += lips(edge, lip)
    if cover[0][0] == 0:
        cover[0] = [1e-4, cover[0][1]]
    cover[-1][0] = edge * .985
    out.append(lathe(cover, LEAN, "black"))
    a, b = (x * big for x in s["disc"])
    at = lambda x: np.interp(x, [c[0] for c in cover], [c[1] for c in cover])
    d = at(b) + .0025
    d = max(d, at(a) + .0015)
    out.append(lathe([[a, d], [b, d]], LEAN / 2, "steel"))
    # the plate the spokes grow from: theirs lies as deep as the donor's hub and is behind the cover
    out.append(lathe([[1e-4, at(0) + .0012], [.064 * big, at(0) + .0012]], LEAN / 4, "steel", 32))
    if caliper is not None and len(caliper[2]):
        c, m, k = caliper
        c, g = c.copy(), 1 if side == "r" else -1
        c[:, 0] += g * face - (c[:, 0].max() if g > 0 else c[:, 0].min())
        k = k[np.abs(c[k][:, :, 0]).max(1) > at(b)]
        w, inv = np.unique(k.reshape(-1), return_inverse=True)
        out.append((c[w], m[w], inv.reshape(-1, 3), "gloss@caliper"))
    return out

# How well a collision hull fits a car body: how many body vertices lie outside the hull (and how
# far), and how far the hull stands off the body.
# blender -b --factory-startup <car_rigged.blend> --python tools/blender/check_collision.py
import bpy
import mathutils
from mathutils.bvhtree import BVHTree

scene = bpy.context.scene
deps = bpy.context.evaluated_depsgraph_get()
body = scene.objects["bodyshell"]
hulls = [o for o in scene.objects if o.type == "MESH" and o.name.startswith("col_")]


def world_mesh(o):
    e = o.evaluated_get(deps)
    m = e.to_mesh()
    vs = [o.matrix_world @ v.co for v in m.vertices]
    fs = [tuple(p.vertices) for p in m.polygons]
    e.to_mesh_clear()
    return vs, fs


bv, _ = world_mesh(body)
for hull in hulls:
    hv, hf = world_mesh(hull)
    tree = BVHTree.FromPolygons(hv, hf)
    # a point is outside a closed mesh if the nearest face's normal points toward it
    out = []
    for p in bv[::3]:
        loc, normal, _, dist = tree.find_nearest(p)
        if loc is not None and (p - loc).dot(normal) > 0:
            out.append(dist)
    sample = len(bv[::3])
    btree = BVHTree.FromPolygons(bv, world_mesh(body)[1])
    gaps = sorted(btree.find_nearest(p)[3] for p in hv)
    print(f"COL {hull.name}: {len(hf)} faces; body vertices outside: {len(out)} of {sample} "
          f"({100 * len(out) / sample:.1f}%), worst {max(out, default=0):.3f} m, "
          f"outside by >5 cm: {sum(d > 0.05 for d in out)}")
    print(f"COL {hull.name}: hull vertex to body: median {gaps[len(gaps) // 2]:.3f} m, "
          f"max {gaps[-1]:.3f} m")

# air the hull encloses: points spread over each hull face, and their distance to the body
import random
random.seed(1)
for hull in hulls:
    hv, hf = world_mesh(hull)
    btree = BVHTree.FromPolygons(bv, world_mesh(body)[1])
    far = []
    for f in hf:
        a, b, c = (hv[i] for i in f[:3])
        for _ in range(20):
            u, v = random.random(), random.random()
            if u + v > 1:
                u, v = 1 - u, 1 - v
            p = a + (b - a) * u + (c - a) * v
            far.append((btree.find_nearest(p)[3], p))
    far.sort(key=lambda t: t[0])
    n = len(far)
    print(f"COL {hull.name}: hull surface to body: median {far[n // 2][0]:.3f} m, "
          f"90% {far[int(n * 0.9)][0]:.3f} m, max {far[-1][0]:.3f} m; "
          f">10 cm of air: {100 * sum(d > 0.10 for d, _ in far) / n:.1f}% of the surface")
    for d, p in far[-5:]:
        print(f"COL   air {d:.3f} m at {tuple(round(x, 2) for x in p)}")

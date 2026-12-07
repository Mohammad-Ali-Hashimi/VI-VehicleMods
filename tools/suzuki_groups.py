# Cut the game-ready Suzuki into the groups that go into a GTA VI car's geometries, thin each
# group to a vertex budget, and save positions, normals, UVs and triangles per group (.npz).
#   blender -b --factory-startup --disable-autoexec game/custom/suzuki/evitara.blend \
#     --python tools/suzuki_groups.py -- <out_dir> <scale_y> <dz> group=max_verts:max_tris ...
# Groups: paint, trim, glass, lights. Frame: X right, +Y forward, Z up, origin between the
# axles at axle height (as make_game_ready.py leaves it); scale_y stretches the length so the
# wheelbase matches the target car's, dz moves the body to the target's axle height.
import sys, os
import bpy, bmesh
import numpy as np

args = sys.argv[sys.argv.index("--") + 1:]
out_dir, scale_y, dz = args[0], float(args[1]), float(args[2])
budgets = {k: tuple(int(x) for x in v.split(":")) for k, v in (a.split("=") for a in args[3:])}
os.makedirs(out_dir, exist_ok=True)

PAINT = ("car paint", "metallicwhite", "metallicred", "blue")
TRIM = ("metallicblack", "mirror", "numberplate")


def group_of(obj_name, mat_name):
    o, m = obj_name.lower(), (mat_name or "").lower()
    if o.startswith("wheel"):
        return None  # the target car keeps its own wheels
    if o == "glass":
        return "glass"
    if o.startswith(("headlight", "taillight")):
        return "lights"
    if o.startswith("plate"):
        return "trim"
    if any(m.startswith(p) for p in PAINT):
        return "paint"
    if any(m.startswith(p) for p in TRIM):
        return "trim"
    return "trim"


# One mesh object per group, built from the faces of every part whose material maps to it.
parts = {}
deps = bpy.context.evaluated_depsgraph_get()
for obj in [o for o in bpy.data.objects if o.type == "MESH"]:
    ev = obj.evaluated_get(deps)
    me = ev.to_mesh()
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.transform(obj.matrix_world)
    for f in bm.faces:
        mat = obj.material_slots[f.material_index].material if obj.material_slots else None
        grp = group_of(obj.name, mat.name if mat else "")
        if grp:
            parts.setdefault(grp, []).append((obj.name, f.index))
    bm.free()
    ev.to_mesh_clear()


def build_group(grp):
    bm_all = bmesh.new()
    uv_all = bm_all.loops.layers.uv.new("UVMap")
    for obj in [o for o in bpy.data.objects if o.type == "MESH"]:
        keep = {fi for (on, fi) in parts.get(grp, []) if on == obj.name}
        if not keep:
            continue
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bm.transform(obj.matrix_world)
        uv = bm.loops.layers.uv.active
        vmap = {}
        for f in bm.faces:
            if f.index not in keep:
                continue
            vs = []
            for v in f.verts:
                if v not in vmap:
                    vmap[v] = bm_all.verts.new(v.co)
                vs.append(vmap[v])
            try:
                nf = bm_all.faces.new(vs)
            except ValueError:
                continue
            for l_new, l_old in zip(nf.loops, f.loops):
                l_new[uv_all].uv = l_old[uv].uv if uv else (0.0, 0.0)
        bm.free()
    me = bpy.data.meshes.new(grp)
    bm_all.to_mesh(me)
    bm_all.free()
    ob = bpy.data.objects.new(grp, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def corners(ob):
    """Triangulated corner data of the evaluated object, welded on (position, normal, uv)."""
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    me.calc_loop_triangles()
    uvl = me.uv_layers.active.data if me.uv_layers.active else None
    cn = me.corner_normals
    key_index, pos, nrm, uv, tris = {}, [], [], [], []
    for lt in me.loop_triangles:
        tri = []
        for li in lt.loops:
            v = me.vertices[me.loops[li].vertex_index].co
            n = cn[li].vector
            t = uvl[li].uv if uvl else (0.0, 0.0)
            k = (round(v.x, 5), round(v.y, 5), round(v.z, 5), round(n.x, 3), round(n.y, 3), round(n.z, 3), round(t[0], 4), round(t[1], 4))
            i = key_index.get(k)
            if i is None:
                i = key_index[k] = len(pos)
                pos.append((v.x, v.y, v.z)); nrm.append((n.x, n.y, n.z)); uv.append((t[0], t[1]))
            tri.append(i)
        tris.append(tri)
    ev.to_mesh_clear()
    return np.array(pos, np.float32), np.array(nrm, np.float32), np.array(uv, np.float32), np.array(tris, np.uint32)


for grp, (budget, tri_budget) in budgets.items():
    ob = build_group(grp)
    ob.data.transform(__import__("mathutils").Matrix.Diagonal((1.0, scale_y, 1.0, 1.0)))
    ob.data.transform(__import__("mathutils").Matrix.Translation((0.0, 0.0, dz)))
    for poly in ob.data.polygons:
        poly.use_smooth = True
    mod = ob.modifiers.new("dec", "DECIMATE")
    ratio, result = 1.0, None
    for _ in range(14):
        mod.ratio = ratio
        result = corners(ob)
        if len(result[0]) <= budget and len(result[3]) <= tri_budget:
            break
        ratio *= max(0.3, min(0.95, min(budget / len(result[0]), tri_budget / len(result[3])) * 0.97))
    pos, nrm, uv, tris = result
    np.savez(os.path.join(out_dir, grp + ".npz"), pos=pos, nrm=nrm, uv=uv, idx=tris)
    print(f"group {grp}: ratio {ratio:.3f} verts {len(pos)} (budget {budget}) tris {len(tris)} (budget {tri_budget}) "
          f"x[{pos[:,0].min():.2f} {pos[:,0].max():.2f}] y[{pos[:,1].min():.2f} {pos[:,1].max():.2f}] z[{pos[:,2].min():.2f} {pos[:,2].max():.2f}]")

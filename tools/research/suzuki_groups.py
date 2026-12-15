# Cut the game-ready Suzuki into the groups that go into a GTA VI car's geometries, thin each
# group to a vertex budget, and save positions, normals, UVs and triangles per group (.npz).
#   blender -b --factory-startup --disable-autoexec game/custom/suzuki/evitara.blend \
#     --python tools/research/suzuki_groups.py -- <out_dir> <scale_y> <dz> group=max_verts:max_tris ...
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



def group_of(obj_name, mat_name):
    """(group, tag): the geometry a face goes into, and its finish inside that geometry."""
    o, m = obj_name.lower(), (mat_name or "").lower()
    if o.startswith("wheel"):
        return None, None  # the target car keeps its own wheels
    if o == "glass":
        return "glass", "glass"
    for side in ("_l", "_r"):
        if o.startswith("headlight") and o.endswith(side):
            return "lights", "head" + side
        if o.startswith("taillight") and o.endswith(side):
            return "lights", "tail" + side
    if o.startswith("plate"):
        return "trim", "plate"
    if m.startswith("car paint"):
        return "paint", "paint"
    if any(m.startswith(p) for p in ("metallicwhite", "metallicred", "blue")):
        return "trim", "accent"  # badges, strips, reflectors
    if m.startswith("mirror"):
        return "trim", "chrome"
    if m.startswith("metallicblack02_pl"):
        return "trim", "plastic"  # cladding, bumpers' lower parts
    if m.startswith("metallicblack"):
        return "trim", "gloss"
    return "trim", "plastic"


def region_of(c, n):
    """The opening panel a face belongs to, by its centre c and normal n in the target car's
    frame (after the stretch and lift), cut on the target's own hinge lines (Tulip: front doors
    y 0.631 .. -0.366, rear doors -0.366 .. -1.17; bonnet behind y 0.686; boot hinge y -1.868)."""
    x, y, z = c
    side = "d" if x < 0 else "p"
    if abs(x) > 0.62 and 0.0 < z < 1.10:
        if -0.366 < y < 0.631:
            return "door_" + side + "f"
        if -1.05 < y <= -0.366:  # stops short of the rear wheel arch
            return "door_" + side + "r"
    if y > 0.75 and z > 0.62 and abs(x) < 0.80 and n[2] > 0.3:
        return "bonnet"
    if y < -1.9 and 0.35 < z < 0.80 and n[1] < -0.3 and abs(x) < 0.75:
        return "boot"
    return None


REGIONS = os.environ.get("VIMOD_REGIONS", "1") == "1"

# One mesh object per group, built from the faces of every part whose material maps to it.
parts = {}
deps = bpy.context.evaluated_depsgraph_get()
for obj in [o for o in bpy.data.objects if o.type == "MESH"]:
    ev = obj.evaluated_get(deps)
    me = ev.to_mesh()
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.transform(obj.matrix_world)
    bm.normal_update()
    for f in bm.faces:
        mat = obj.material_slots[f.material_index].material if obj.material_slots else None
        grp, tag = group_of(obj.name, mat.name if mat else "")
        if grp and REGIONS and not tag.startswith(("head", "tail")):
            c = f.calc_center_median()
            part = region_of((c.x, c.y * scale_y, c.z + dz), (f.normal.x, f.normal.y, f.normal.z))
            if part in ("bonnet", "boot") and grp == "glass":
                part = None  # the windscreen and rear window stay with the body
            if part:
                tag = tag + "@" + part
        if grp:
            parts.setdefault(grp, []).append((obj.name, f.index, tag))
    bm.free()
    ev.to_mesh_clear()


TAGS = []


def tag_index(tag):
    if tag not in TAGS:
        TAGS.append(tag)
    return TAGS.index(tag)


def build_group(grp):
    TAGS.clear()
    bm_all = bmesh.new()
    uv_all = bm_all.loops.layers.uv.new("UVMap")
    for obj in [o for o in bpy.data.objects if o.type == "MESH"]:
        keep = {fi: tag for (on, fi, tag) in parts.get(grp, []) if on == obj.name}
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
            nf.material_index = tag_index(keep[f.index])
            for l_new, l_old in zip(nf.loops, f.loops):
                l_new[uv_all].uv = l_old[uv].uv if uv else (0.0, 0.0)
        bm.free()
    me = bpy.data.meshes.new(grp)
    bm_all.to_mesh(me)
    for t in TAGS:  # one slot per tag, so the decimation keeps each face's tag
        me.materials.append(bpy.data.materials.get("tag_" + t) or bpy.data.materials.new("tag_" + t))
    bm_all.free()
    ob = bpy.data.objects.new(grp, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def corners(ob):
    """Triangulated corner data of the evaluated object, welded on (position, normal, uv)."""
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    me.set_sharp_from_angle(angle=__import__("math").radians(35.0))  # again after decimation
    me.calc_loop_triangles()
    uvl = me.uv_layers.active.data if me.uv_layers.active else None
    cn = me.corner_normals
    key_index, pos, nrm, uv, tag, tris = {}, [], [], [], [], []
    for lt in me.loop_triangles:
        tri = []
        ti = lt.material_index
        for li in lt.loops:
            v = me.vertices[me.loops[li].vertex_index].co
            n = cn[li].vector
            t = uvl[li].uv if uvl else (0.0, 0.0)
            k = (round(v.x, 5), round(v.y, 5), round(v.z, 5), round(n.x, 3), round(n.y, 3), round(n.z, 3), round(t[0], 4), round(t[1], 4), ti)
            i = key_index.get(k)
            if i is None:
                i = key_index[k] = len(pos)
                pos.append((v.x, v.y, v.z)); nrm.append((n.x, n.y, n.z)); uv.append((t[0], t[1])); tag.append(ti)
            tri.append(i)
        tris.append(tri)
    ev.to_mesh_clear()
    return np.array(pos, np.float32), np.array(nrm, np.float32), np.array(uv, np.float32), np.array(tris, np.uint32), np.array(tag, np.uint8)


for grp, (budget, tri_budget) in budgets.items():
    ob = build_group(grp)
    ob.data.transform(__import__("mathutils").Matrix.Diagonal((1.0, scale_y, 1.0, 1.0)))
    ob.data.transform(__import__("mathutils").Matrix.Translation((0.0, 0.0, dz)))
    # Smooth shading, but edges sharper than 35 degrees stay sharp (panel gaps, creases, lamp
    # edges): all-smooth made flat panels with hard edges shade as dark gradients.
    ob.data.set_sharp_from_angle(angle=__import__("math").radians(35.0))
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
    pos, nrm, uv, tris, tag = result
    np.savez(os.path.join(out_dir, grp + ".npz"), pos=pos, nrm=nrm, uv=uv, idx=tris, tag=tag, tags=np.array(TAGS))
    print("  tags", {t: int((tag == i).sum()) for i, t in enumerate(TAGS)})
    print(f"group {grp}: ratio {ratio:.3f} verts {len(pos)} (budget {budget}) tris {len(tris)} (budget {tri_budget}) "
          f"x[{pos[:,0].min():.2f} {pos[:,0].max():.2f}] y[{pos[:,1].min():.2f} {pos[:,1].max():.2f}] z[{pos[:,2].min():.2f} {pos[:,2].max():.2f}]")

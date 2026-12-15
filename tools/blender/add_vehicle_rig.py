# Give a game-ready car (from tools/blender/make_game_ready.py) a GTA VI vehicle skeleton, lower levels of
# detail and a collision hull, using a GTA VI car exported by openrage as the template.
#
#   blender -b --factory-startup <car.blend> --python tools/blender/add_vehicle_rig.py -- \
#       <template.gltf> <out folder> <name>
#
# - Skeleton: every bone of the template (same names and parents), each placed on the new car by
#   section: between the axles scaled by wheelbase, the front and rear overhangs by their own
#   lengths, width and height by the body's. The wheel bones sit exactly on the new car's hubs.
# - Parts are skinned rigidly to their bone (bodyshell, windscreen, headlight_l ..., wheel_lf ...).
# - LODs: the whole car thinned to about 40k, 10k and 2.5k triangles (<name>_lod1..3).
# - Collision: a convex hull of the body, thinned (col_<name>).
# Writes <name>_rigged.blend and <name>_rigged.glb.
import os
import sys

import bmesh
import bpy
import mathutils

argv = sys.argv[sys.argv.index("--") + 1:]
template, out_dir, name = argv[0], argv[1], argv[2]
log = []


def say(*a):
    line = " ".join(str(x) for x in a)
    print("RIG", line)
    log.append(line)


def extent(objs):
    pts = [o.matrix_world @ v.co for o in objs for v in o.data.vertices]
    lo = mathutils.Vector(tuple(min(p[k] for p in pts) for k in range(3)))
    hi = mathutils.Vector(tuple(max(p[k] for p in pts) for k in range(3)))
    return lo, hi


def tris(o):
    return sum(len(p.vertices) - 2 for p in o.data.polygons)


# ---- the new car as made_game_ready left it
car = {o.name: o for o in bpy.context.scene.objects if o.type == "MESH"}
wheels = {k: car[k] for k in ("wheel_lf", "wheel_rf", "wheel_lr", "wheel_rr")}
s_lo, s_hi = extent(list(car.values()))
s_front = (wheels["wheel_lf"].location.y + wheels["wheel_rf"].location.y) / 2
s_rear = (wheels["wheel_lr"].location.y + wheels["wheel_rr"].location.y) / 2
s_axle_z = wheels["wheel_lf"].location.z
say("car", name, "size", tuple(round(v, 3) for v in s_hi - s_lo), "axles", round(s_front, 3),
    round(s_rear, 3))

# ---- the template's skeleton and body
before = set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=template)
imported = [o for o in bpy.data.objects if o not in before]
arm = next(o for o in imported if o.type == "ARMATURE")
t_meshes = [o for o in imported if o.type == "MESH" and "Icosphere" not in o.name]
bpy.context.view_layer.update()
t_lo, t_hi = extent(t_meshes)
tb = arm.data.bones
head = {b.name: arm.matrix_world @ b.head_local for b in tb}
tail = {b.name: arm.matrix_world @ b.tail_local for b in tb}
parent = {b.name: b.parent.name if b.parent else None for b in tb}
order = [b.name for b in tb]  # parents come before children
t_front = (head["wheel_lf"].y + head["wheel_rf"].y) / 2
t_rear = (head["wheel_lr"].y + head["wheel_rr"].y) / 2
t_axle_z = head["wheel_lf"].z
say("template bones", len(order), "size", tuple(round(v, 3) for v in t_hi - t_lo), "axles",
    round(t_front, 3), round(t_rear, 3))
for o in imported:
    bpy.data.objects.remove(o)
for o in list(bpy.data.objects):  # the importer's bone shape
    if o.name.startswith("Icosphere"):
        bpy.data.objects.remove(o)


def lerp(v, a0, a1, b0, b1):
    return b0 if a1 == a0 else b0 + (v - a0) * (b1 - b0) / (a1 - a0)


def fit(p):
    """A template point placed on the new car, section by section."""
    if p.y >= t_front:
        y = lerp(p.y, t_front, t_hi.y, s_front, s_hi.y)
    elif p.y <= t_rear:
        y = lerp(p.y, t_lo.y, t_rear, s_lo.y, s_rear)
    else:
        y = lerp(p.y, t_rear, t_front, s_rear, s_front)
    x = lerp(p.x, t_lo.x, t_hi.x, s_lo.x, s_hi.x)
    if p.z <= t_axle_z:
        z = lerp(p.z, t_lo.z, t_axle_z, s_lo.z, s_axle_z)
    else:
        z = lerp(p.z, t_axle_z, t_hi.z, s_axle_z, s_hi.z)
    return mathutils.Vector((x, y, z))


hubs = {k: o.location.copy() for k, o in wheels.items()}

# ---- build the armature
data = bpy.data.armatures.new(name)
rig = bpy.data.objects.new(name, data)
bpy.context.scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
eb = data.edit_bones
for n in order:
    b = eb.new(n)
    h = fit(head[n])
    for corner, hub in hubs.items():  # wheel_lf, wheel_lf_drive, ... on the hub itself
        if n == corner or n.startswith(corner + "_"):
            h = hub.copy()
    d = tail[n] - head[n]
    if d.length < 1e-4:
        d = mathutils.Vector((0, 0.05, 0))
    b.head, b.tail = h, h + d
for n in order:
    if parent[n]:
        eb[n].parent = eb[parent[n]]
bpy.ops.object.mode_set(mode="OBJECT")
say("skeleton", len(data.bones), "bones")

# ---- rigid skinning: each part to its bone
part_bone = {"bodyshell": "bodyshell", "glass": "windscreen", "plate_f": "plate_f",
             "plate_r": "plate_r"}
for k in ("headlight_l", "headlight_r", "taillight_l", "taillight_r", *wheels):
    part_bone[k] = k
for pname, o in car.items():
    bone = part_bone.get(pname, "bodyshell")
    if bone not in data.bones:
        bone = "bodyshell"
    # wheel meshes were moved to their hub; put them back in car space for the skin
    if o.location.length > 0:
        o.data.transform(mathutils.Matrix.Translation(o.location))
        o.location = (0, 0, 0)
    o.parent = rig
    g = o.vertex_groups.new(name=bone)
    g.add(list(range(len(o.data.vertices))), 1.0, "REPLACE")
    o.modifiers.new("skin", "ARMATURE").object = rig
for o in list(bpy.data.objects):
    if o.type == "EMPTY":
        bpy.data.objects.remove(o)

# ---- levels of detail: the whole car thinned
full = sum(tris(o) for o in car.values())
for level, want in ((1, 40000), (2, 10000), (3, 2500)):
    copies = []
    for o in car.values():
        c = o.copy()
        c.data = o.data.copy()
        c.modifiers.clear()
        bpy.context.scene.collection.objects.link(c)
        copies.append(c)
    bpy.ops.object.select_all(action="DESELECT")
    for c in copies:
        c.select_set(True)
    bpy.context.view_layer.objects.active = copies[0]
    bpy.ops.object.join()
    lod = bpy.context.view_layer.objects.active
    lod.name = lod.data.name = f"{name}_lod{level}"
    for g in list(lod.vertex_groups):
        lod.vertex_groups.remove(g)
    m = lod.modifiers.new("thin", "DECIMATE")
    m.ratio = max(0.01, want / full)
    bpy.ops.object.modifier_apply(modifier=m.name)
    g = lod.vertex_groups.new(name="chassis")
    g.add(list(range(len(lod.data.vertices))), 1.0, "REPLACE")
    lod.modifiers.new("skin", "ARMATURE").object = rig
    lod.parent = rig
    lod.hide_render = True
    say(f"lod{level}", tris(lod), "tris")

# ---- collision: a convex hull of the body
body = car["bodyshell"]
src = bmesh.new()
src.from_mesh(body.data)
bm = bmesh.new()  # the body's points alone, then their hull
for v in src.verts:
    bm.verts.new(v.co)
src.free()
hull = bmesh.ops.convex_hull(bm, input=list(bm.verts))
inside = {g for g in hull["geom_interior"] + hull["geom_unused"] if isinstance(g, bmesh.types.BMVert)}
bmesh.ops.delete(bm, geom=list(inside), context="VERTS")
me = bpy.data.meshes.new(f"col_{name}")
bm.to_mesh(me)
bm.free()
col = bpy.data.objects.new(me.name, me)
bpy.context.scene.collection.objects.link(col)
bpy.context.view_layer.objects.active = col
m = col.modifiers.new("thin", "DECIMATE")
m.ratio = min(1.0, 300 / max(1, tris(col)))
bpy.ops.object.modifier_apply(modifier=m.name)
g = col.vertex_groups.new(name="chassis")
g.add(list(range(len(col.data.vertices))), 1.0, "REPLACE")
col.modifiers.new("skin", "ARMATURE").object = rig
col.parent = rig
col.hide_render = True
col.display_type = "WIRE"
say("collision", tris(col), "tris")

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out_dir, name + "_rigged.blend"))
bpy.ops.export_scene.gltf(filepath=os.path.join(out_dir, name + "_rigged.glb"), export_format="GLB",
                          export_yup=True, export_skins=True, export_tangents=True)
with open(os.path.join(out_dir, name + "_rig_report.txt"), "w") as f:
    f.write("\n".join(log) + "\n")
say("written", out_dir)

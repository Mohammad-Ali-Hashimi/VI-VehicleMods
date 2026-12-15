# Turn a downloaded car .blend into a GTA-style vehicle model, as far as Blender goes.
#
#   blender -b --factory-startup --disable-autoexec <car.blend> --python tools/blender/make_game_ready.py -- \
#       <out folder> <name> [--front=-y] [--target-tris=150000]
#
# Writes <out>/<name>.blend, <out>/<name>.glb and a report. What it does:
# - removes subdivision modifiers (bakes the base mesh) and applies every transform;
# - turns the car to face +Y (GTA's forward), Z up, origin between the axles at axle height;
# - splits each wheel pair into wheel_lf / wheel_rf / wheel_lr / wheel_rr (left = -X, the
#   driver's side when facing +Y);
# - merges the rest into GTA part names by material: bodyshell, glass, headlight_l/r,
#   taillight_l/r, plate_f / plate_r, misc;
# - thins the heaviest meshes (decimate) until the total is near the target;
# - parents everything to <name> > chassis, triangulates, and exports glTF.
# Embedded scripts in the source file are never run (--disable-autoexec).
import math
import os
import sys

import bmesh
import bpy
import mathutils

argv = sys.argv[sys.argv.index("--") + 1:]
out_dir, name = argv[0], argv[1]
opts = dict(a[2:].split("=", 1) for a in argv[2:] if a.startswith("--"))
front = opts.get("front", "-y")
target = int(opts.get("target-tris", "150000"))
os.makedirs(out_dir, exist_ok=True)
log = []


def say(*a):
    line = " ".join(str(x) for x in a)
    print("READY", line)
    log.append(line)


def tris_of(o):
    return sum(len(p.vertices) - 2 for p in o.data.polygons)


def meshes():
    return [o for o in bpy.context.scene.objects if o.type == "MESH"]


def extent(o):
    """World-space min and max of the mesh's vertices (bound_box goes stale after a transform)."""
    m = o.matrix_world
    pts = [m @ v.co for v in o.data.vertices] or [m.translation]
    lo = mathutils.Vector(tuple(min(p[k] for p in pts) for k in range(3)))
    hi = mathutils.Vector(tuple(max(p[k] for p in pts) for k in range(3)))
    return lo, hi


def center(o):
    lo, hi = extent(o)
    return (lo + hi) / 2


def size(o):
    lo, hi = extent(o)
    return hi - lo


def mats(o):
    return " ".join(s.material.name for s in o.material_slots if s.material)


# 1. bake: drop subdivision, make data single-user, apply transforms, unparent
for o in meshes():
    for m in list(o.modifiers):
        if m.type == "SUBSURF":
            o.modifiers.remove(m)
bpy.ops.object.select_all(action="DESELECT")
for o in bpy.context.scene.objects:
    o.select_set(True)
bpy.context.view_layer.objects.active = meshes()[0]
bpy.ops.object.make_single_user(object=True, obdata=True)
bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
for o in list(bpy.context.scene.objects):
    if o.type != "MESH":
        bpy.data.objects.remove(o)
bpy.ops.object.select_all(action="DESELECT")
for o in meshes():
    o.select_set(True)
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
say("parts", len(meshes()), "tris", sum(tris_of(o) for o in meshes()))

# 2. orientation: face +Y
turn = {"-y": math.pi, "+y": 0.0, "x": math.pi / 2, "-x": -math.pi / 2}[front]
if turn:
    rot = mathutils.Matrix.Rotation(turn, 4, "Z")
    for o in meshes():
        o.data.transform(rot)
        o.data.update()

# 3. axles: the tyre meshes (material "Tire") give the two axle positions and the wheel radius
tyres = [o for o in meshes() if "tire" in mats(o).lower()]
axles = sorted({round(center(o).y, 2) for o in tyres})
if len(axles) != 2:
    sys.exit(f"expected two tyre pairs, found axles at {axles}")
radius = max(size(o).z for o in tyres) / 2
axle_z = sum(center(o).z for o in tyres) / len(tyres)
origin = mathutils.Vector((0.0, sum(axles) / 2, axle_z))
for o in meshes():
    o.data.transform(mathutils.Matrix.Translation(-origin))
    o.data.update()
axles = [a - origin.y for a in axles]
say("axles y", [round(a, 3) for a in axles], "axle height", round(axle_z, 3), "wheel radius",
    round(radius, 3), "wheelbase", round(axles[1] - axles[0], 3))

# 4. wheel parts: anything that lies within a wheel's radius of an axle and below the axle
#    height plus the radius, and is no wider than a wheel pair. Split by side into four corners.
corners = {"wheel_lf": [], "wheel_rf": [], "wheel_lr": [], "wheel_rr": []}


def corner_of(x, y):
    side = "l" if x < 0 else "r"
    end = "f" if abs(y - axles[1]) < abs(y - axles[0]) else "r"
    return f"wheel_{side}{end}"


def near_axle(o):
    c = center(o)
    d = size(o)
    return (min(abs(c.y - a) for a in axles) < radius * 0.6 and abs(c.z) < radius * 0.6
            and d.y <= radius * 2.2 and d.z <= radius * 2.2)


for o in [o for o in meshes() if near_axle(o)]:
    bm = bmesh.new()
    bm.from_mesh(o.data)
    for key in corners:
        side, end = key[-2], key[-1]
        part = bm.copy()
        drop = [f for f in part.faces
                if corner_of(f.calc_center_median().x, f.calc_center_median().y) != key]
        bmesh.ops.delete(part, geom=drop, context="FACES")
        if part.faces:
            me = bpy.data.meshes.new(f"{key}_{o.name}")
            part.to_mesh(me)
            for s in o.material_slots:
                me.materials.append(s.material)
            piece = bpy.data.objects.new(me.name, me)
            bpy.context.scene.collection.objects.link(piece)
            corners[key].append(piece)
        part.free()
    bm.free()
    bpy.data.objects.remove(o)

# 5. body groups by material and side
groups = {}


def group_of(o):
    m = mats(o).lower()
    c = center(o)
    side = "l" if c.x < 0 else "r"
    if "glass" in m and "red" not in m:
        return "glass"
    if "front_white_light" in m or "headlight" in m:
        return "headlight_" + side
    if "glassred" in m or "taillight" in m:
        return "taillight_" + side
    if "numberplate" in m:
        return "plate_f" if c.y > 0 else "plate_r"
    return "bodyshell"


def split_sides(o):
    """Two objects, one per side of x = 0, for a part that spans both (a light bar)."""
    out = []
    for side in ("l", "r"):
        bm = bmesh.new()
        bm.from_mesh(o.data)
        drop = [f for f in bm.faces if (f.calc_center_median().x < 0) != (side == "l")]
        bmesh.ops.delete(bm, geom=drop, context="FACES")
        if bm.faces:
            me = bpy.data.meshes.new(f"{o.name}_{side}")
            bm.to_mesh(me)
            for sl in o.material_slots:
                me.materials.append(sl.material)
            piece = bpy.data.objects.new(me.name, me)
            bpy.context.scene.collection.objects.link(piece)
            out.append(piece)
        bm.free()
    bpy.data.objects.remove(o)
    return out


for o in [o for o in meshes() if not o.name.startswith("wheel_")]:
    g = group_of(o)
    if g[:-1] in ("headlight_", "taillight_"):
        for piece in split_sides(o):
            groups.setdefault(group_of(piece), []).append(piece)
    else:
        groups.setdefault(g, []).append(o)


def join(objs, new_name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = o.data.name = new_name
    return o


parts = {}
for key, objs in list(corners.items()) + list(groups.items()):
    if objs:
        parts[key] = join(objs, key)

# 6. thin: each wheel to at most --wheel-tris, then the body parts, largest first, until the total
#    is near the target. A wheel is seen small on screen; the body is what people look at.
wheel_budget = int(opts.get("wheel-tris", "8000"))


def thin(o, want):
    keep = max(0.05, want / tris_of(o))
    if keep >= 0.98:
        return
    mod = o.modifiers.new("thin", "DECIMATE")
    mod.ratio = keep
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.modifier_apply(modifier=mod.name)
    say("thinned", o.name, "to", tris_of(o), "tris")


say("before thinning", sum(tris_of(o) for o in parts.values()), "tris")
for key, o in parts.items():
    if key.startswith("wheel_") and tris_of(o) > wheel_budget:
        thin(o, wheel_budget)
total = sum(tris_of(o) for o in parts.values())
if total > target:
    body = sorted((o for k, o in parts.items() if not k.startswith("wheel_")), key=tris_of,
                  reverse=True)
    for o in body:
        total = sum(tris_of(p) for p in parts.values())
        if total <= target:
            break
        thin(o, max(tris_of(o) - (total - target), tris_of(o) * 0.05))

# 7. hierarchy, triangulate, report
root = bpy.data.objects.new(name, None)
chassis = bpy.data.objects.new("chassis", None)
bpy.context.scene.collection.objects.link(root)
bpy.context.scene.collection.objects.link(chassis)
chassis.parent = root
for key, o in parts.items():
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.to_mesh(o.data)
    bm.free()
    if key.startswith("wheel_"):
        # a wheel's origin at its own hub, as GTA's wheel bones are
        c = center(o)
        hub = mathutils.Vector((c.x, c.y, 0.0))
        o.data.transform(mathutils.Matrix.Translation(-hub))
        o.location = hub
    o.parent = chassis
lo = mathutils.Vector((1e9,) * 3)
hi = -lo
bpy.context.view_layer.update()
for o in parts.values():
    a, b = extent(o)
    lo = mathutils.Vector(map(min, lo, a))
    hi = mathutils.Vector(map(max, hi, b))
for key, o in sorted(parts.items()):
    say(f"part {key:12} tris {tris_of(o):7} verts {len(o.data.vertices):7}")
say("total tris", sum(tris_of(o) for o in parts.values()), "verts",
    sum(len(o.data.vertices) for o in parts.values()))
say("size", tuple(round(v, 3) for v in hi - lo), "min", tuple(round(v, 3) for v in lo),
    "max", tuple(round(v, 3) for v in hi))

for t in list(bpy.data.texts):  # never carry the source file's scripts along
    bpy.data.texts.remove(t)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out_dir, name + ".blend"))
bpy.ops.export_scene.gltf(filepath=os.path.join(out_dir, name + ".glb"), export_format="GLB",
                          export_yup=True, export_tangents=True, export_apply=True)
with open(os.path.join(out_dir, name + "_report.txt"), "w") as f:
    f.write("\n".join(log) + "\n")
say("written", out_dir)

# Showcase renders of a rigged car: angles, LODs side by side, and the collision hull.
# blender -b --factory-startup <car_rigged.blend> --python tools/blender/render_showcase.py -- <output prefix>
import math
import sys

import bpy
import mathutils

out = sys.argv[sys.argv.index("--") + 1]
scene = bpy.context.scene
objs = [o for o in scene.objects if o.type == "MESH"]
lods = sorted((o for o in objs if "_lod" in o.name), key=lambda o: o.name)
col = [o for o in objs if o.name.startswith("col_")]
main = [o for o in objs if o not in lods and o not in col]

scene.render.engine = "BLENDER_EEVEE" if "BLENDER_EEVEE" in {e.identifier for e in
    bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items} else "BLENDER_EEVEE_NEXT"
scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
scene.render.film_transparent = False
world = scene.world or bpy.data.worlds.new("w")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes.get("Background")
bg.inputs[0].default_value = (0.55, 0.6, 0.68, 1)
bg.inputs[1].default_value = 0.9

# ground
bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, -0.37))
ground = bpy.context.active_object
gm = bpy.data.materials.new("ground")
gm.use_nodes = True
gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.18, 0.18, 0.19, 1)
gm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.8
ground.data.materials.append(gm)

# sun and fill
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy = 4
sun.rotation_euler = (math.radians(50), math.radians(10), math.radians(-30))
scene.collection.objects.link(sun)
fill = bpy.data.objects.new("fill", bpy.data.lights.new("fill", "AREA"))
fill.data.energy = 600
fill.data.size = 6
fill.location = (-4, -5, 4)
fill.rotation_euler = (math.radians(55), 0, math.radians(-40))
scene.collection.objects.link(fill)

cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
scene.collection.objects.link(cam)
scene.camera = cam


def show(visible):
    for o in objs:
        o.hide_render = o not in visible


def shoot(name, eye, look=(0, 0, 0.2), lens=45):
    cam.location = eye
    cam.data.lens = lens
    cam.rotation_euler = (mathutils.Vector(look) - mathutils.Vector(eye)).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = f"{out}_{name}.png"
    bpy.ops.render.render(write_still=True)
    print("SHOW", name)


show(main)
shoot("front", (4.2, 5.6, 1.5))
shoot("rear", (-4.4, -5.4, 1.7))
shoot("side", (7.5, 0, 0.6), lens=50)
shoot("top", (0, 0, 9), look=(0, 0, 0), lens=40)
shoot("wheel_closeup", (1.9, 2.4, 0.2), look=(0.9, 1.34, 0.0), lens=55)

# LODs side by side: full, lod1, lod2, lod3
spacing = 2.6
copies = []
for i, group in enumerate([main] + [[l] for l in lods]):
    for o in group:
        c = o.copy()
        c.modifiers.clear()
        c.parent = None
        c.matrix_world = o.matrix_world.copy()
        c.location.x += (i - 1.5) * spacing
        c.hide_render = False
        scene.collection.objects.link(c)
        copies.append(c)
show([])
for c in copies:
    c.hide_render = False
shoot("lods", (0, 13, 3.2), look=(0, 0, 0.2), lens=40)
for c in copies:
    bpy.data.objects.remove(c)

# collision hull over the car
if col:
    wire = bpy.data.materials.new("hull")
    wire.use_nodes = True
    p = wire.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (1, 0.35, 0.1, 1)
    p.inputs["Alpha"].default_value = 0.35
    wire.surface_render_method = "BLENDED" if hasattr(wire, "surface_render_method") else None
    hull = col[0]
    hull.modifiers.clear()
    hull.data.materials.clear()
    hull.data.materials.append(wire)
    show(main + [hull])
    shoot("collision", (4.2, 5.6, 1.8))

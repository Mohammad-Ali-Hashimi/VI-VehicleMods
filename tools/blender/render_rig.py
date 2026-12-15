# Render a rigged car see-through with its key bones marked, side and top views.
# blender -b --factory-startup <car_rigged.blend> --python tools/blender/render_rig.py -- <output prefix>
import sys

import bpy
import mathutils

out = sys.argv[sys.argv.index("--") + 1]
scene = bpy.context.scene
rig = next(o for o in scene.objects if o.type == "ARMATURE")
KEY = {"wheel_": (1, 0.2, 0.2), "door_": (0.2, 0.6, 1), "bonnet": (1, 0.8, 0.1), "boot": (1, 0.8, 0.1),
       "headlight_": (1, 1, 1), "taillight_": (1, 0, 0.6), "steeringwheel": (0.2, 1, 0.3),
       "seat_dside_f": (0.2, 1, 0.3), "seat_pside_f": (0.2, 1, 0.3), "exhaust": (0.6, 0.3, 1),
       "engine": (1, 0.5, 0), "windscreen": (0.4, 1, 1), "plate_": (0.8, 0.8, 0.8)}
marked = 0
for b in rig.data.bones:
    colour = next((c for k, c in KEY.items() if b.name.startswith(k) and "_mover" not in b.name
                   and "droop" not in b.name), None)
    if colour is None or b.name.endswith(("_drive", "_glass")):
        continue
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.06, location=rig.matrix_world @ b.head_local)
    s = bpy.context.active_object
    mat = bpy.data.materials.new(b.name)
    mat.diffuse_color = (*colour, 1)
    s.data.materials.append(mat)
    s.show_in_front = True
    marked += 1
for o in scene.objects:
    if o.type == "MESH" and (o.name.endswith(("_lod1", "_lod2", "_lod3")) or o.name.startswith("col_")):
        o.hide_render = True
scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "MATERIAL"
scene.display.shading.show_xray = True
scene.display.shading.xray_alpha = 0.35
scene.render.resolution_x, scene.render.resolution_y = 1600, 900
if not scene.world:
    scene.world = bpy.data.worlds.new("w")
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
scene.collection.objects.link(cam)
scene.camera = cam
cam.data.type = "ORTHO"
cam.data.ortho_scale = 5.0
import math
# length (Y) runs left to right in both pictures
for view, loc, rot in (("side", (8, 0, 0.4), (math.pi / 2, 0, math.pi / 2)),
                       ("top", (0, 0, 8), (0, 0, math.pi / 2))):
    cam.location = loc
    cam.rotation_euler = rot
    scene.render.filepath = f"{out}_bones_{view}.png"
    bpy.ops.render.render(write_still=True)
print("RIGRENDER marked", marked)

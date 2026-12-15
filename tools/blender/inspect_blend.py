# Report what a .blend holds: objects, their size, triangles, materials and hierarchy.
# blender -b --factory-startup --disable-autoexec <file.blend> --python tools/blender/inspect_blend.py
import bpy
import mathutils

scene = bpy.context.scene
deps = bpy.context.evaluated_depsgraph_get()
total = 0
lo = mathutils.Vector((1e9, 1e9, 1e9))
hi = -lo
print("INSPECT scene", scene.name, "unit", scene.unit_settings.system, scene.unit_settings.scale_length)
for o in sorted(scene.objects, key=lambda o: o.name):
    tris = 0
    if o.type == "MESH":
        m = o.evaluated_get(deps).to_mesh()
        m.calc_loop_triangles()
        tris = len(m.loop_triangles)
        o.evaluated_get(deps).to_mesh_clear()
        for c in o.bound_box:
            w = o.matrix_world @ mathutils.Vector(c)
            lo = mathutils.Vector(map(min, lo, w))
            hi = mathutils.Vector(map(max, hi, w))
    total += tris
    mats = [s.material.name for s in o.material_slots if s.material] if o.type == "MESH" else []
    print("INSPECT obj", o.type, repr(o.name), "parent", o.parent.name if o.parent else "-",
          "tris", tris, "dims", tuple(round(d, 3) for d in o.dimensions),
          "mods", [m.type for m in o.modifiers], "mats", mats[:6])
print("INSPECT total tris", total, "bounds size", tuple(round(v, 3) for v in (hi - lo)),
      "min", tuple(round(v, 3) for v in lo), "max", tuple(round(v, 3) for v in hi))
print("INSPECT images", len(bpy.data.images), [i.name for i in bpy.data.images][:20])
print("INSPECT texts (scripts)", [t.name for t in bpy.data.texts])

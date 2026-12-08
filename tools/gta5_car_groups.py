# Cut a GTA V vehicle (openrage `mesh export` .glb of its _hi .yft) into groups for the Tulip's
# geometry slots, thin each to a budget and save them as .npz for tools/transplant_groups.py.
#
#   blender -b --factory-startup --disable-autoexec --python tools/gta5_car_groups.py -- \
#       <car.glb> <swatch.png|-> <out_dir> group=max_verts:max_tris ...
#
# Each triangle gets a group, a finish and a Tulip bone:
# - group from the GTA V shader (paint, glass, lamps, trim, interior) and the source bone;
# - finish of `clr`-textured trim from the colour swatch its UVs sit on (black / chrome / accent);
# - bone: the source bone's Tulip namesake (doors, windows, lamps, steering wheel), else bodyshell.
# Tags are "<finish>@b.<tulip bone>". Groups with more than one slot (paint, trim, int) are split
# into <group>_a/_b/... by the names given on the command line; see SPLITS below.
# Frame: the car is scaled uniformly so its wheelbase matches the Tulip's and moved so its axles
# sit on the Tulip's (front +Y, Z up), so the body sits over the Tulip's own wheels.
import json, math, os, struct, sys
from collections import Counter
import bpy, bmesh
import numpy as np
from mathutils import Matrix

args = sys.argv[sys.argv.index("--") + 1:]
glb, swatch_png, out_dir = args[:3]
budgets = {k: tuple(int(x) for x in v.split(":")) for k, v in (a.split("=") for a in args[3:])}
os.makedirs(out_dir, exist_ok=True)

TULIP_FRONT, TULIP_REAR, TULIP_AXLE_Z = 1.470, -1.476, -0.0525
TULIP_BONES = None  # filled from the Tulip export if VIMOD_TULIP_GLTF is set
tg = os.environ.get("VIMOD_TULIP_GLTF")
if tg:
    t = json.load(open(tg))
    TULIP_BONES = {t["nodes"][j]["name"] for j in t["skins"][0]["joints"]}

# ---- read the glb -------------------------------------------------------------------------
raw = open(glb, "rb").read()
n = struct.unpack("<I", raw[12:16])[0]
g = json.loads(raw[20:20 + n])
binary = raw[20 + n + 8:]
CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def acc(i):
    a = g["accessors"][i]
    v = g["bufferViews"][a["bufferView"]]
    dt, nc = np.dtype(CT[a["componentType"]]), NCOMP[a["type"]]
    off = v.get("byteOffset", 0) + a.get("byteOffset", 0)
    st = v.get("byteStride", dt.itemsize * nc)
    idx = off + np.arange(a["count"])[:, None] * st + np.arange(dt.itemsize * nc)[None, :]
    out = np.frombuffer(np.frombuffer(binary, np.uint8)[idx].tobytes(), dt).reshape(a["count"], nc)
    if a.get("normalized"):
        out = out / np.iinfo(dt).max
    return out


skin = g["skins"][0]
jnames = [g["nodes"][k]["name"] for k in skin["joints"]]
ibm = acc(skin["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1)  # column-major
jpos = np.array([np.linalg.inv(m)[:3, 3] for m in ibm])
J = {nm: jpos[i] for i, nm in enumerate(jnames)}

# ---- frame -----------------------------------------------------------------------------------
front = (J["wheel_lf"] + J["wheel_rf"]) / 2
rear = (J["wheel_lr"] + J["wheel_rr"]) / 2
if front[1] < rear[1]:
    sys.exit("front wheels are not at +Y")
scale = (TULIP_FRONT - TULIP_REAR) / (front[1] - rear[1])
src_c = (front + rear) / 2
dst_c = np.array([0.0, (TULIP_FRONT + TULIP_REAR) / 2, TULIP_AXLE_Z])
print(f"wheelbase {front[1]-rear[1]:.3f} -> {TULIP_FRONT-TULIP_REAR:.3f}, scale {scale:.4f}, "
      f"track {abs(J['wheel_lf'][0])*scale:.3f}")


def to_tulip(p):
    return (p - src_c) * scale + dst_c


# ---- colour swatches of `clr` ----------------------------------------------------------------
swatch = None
if swatch_png != "-":
    im = bpy.data.images.load(swatch_png)
    w, h = im.size
    swatch = np.array(im.pixels[:]).reshape(h, w, 4)[::-1]  # top row first, like UV v


def swatch_finish(u, v):
    if swatch is None:
        return "black"
    h, w = swatch.shape[:2]
    r, gg, b = swatch[int((v % 1.0) * h) % h, int((u % 1.0) * w) % w, :3]
    if b > 0.12 and b > r * 1.5:
        return "accent"  # i8 blue
    if r > 0.5 and gg < 0.3:
        return "accent"  # red
    if min(r, gg, b) > 0.7:
        return "chrome"  # white / silver
    return "black"


SHADERS = {"E029BF8E": "paint", "F9FB7331": "paint", "7C98D207": "glass", "E515A6E7": "lightsem",
           "D963B58B": "mesh", "1FA3ECEE": "detail", "FFE6FBEA": "badge", "2A92AEE4": "interior",
           "0F8BD089": "interior", "1D5F09CE": "tire", "8A7A2BEF": "plate"}
LAMPS = {"headlight_l": "headlight_l", "headlight_r": "headlight_r",
         "daylight_l": "headlight_l", "daylight_r": "headlight_r",
         "indicator_lf.001": "headlight_l", "indicator_rf.001": "headlight_r",
         "indicator_lf": "indicator_lf", "indicator_rf": "indicator_rf",
         "taillight_l": "taillight_l", "taillight_r": "taillight_r",
         "indicator_lr": "taillight_l", "indicator_rr": "taillight_r",
         "reversinglight_l": "reversinglight_l", "reversinglight_r": "reversinglight_r",
         "platelight": "platelight"}
INSIDE = {"Interior", "seat_dside_f", "seat_pside_f", "steeringwheel", "dials", "dashglow", "interiorlight"}
DOORS = {"door_dside_f": "door_dside_f", "handle_dside_f": "handle_dside_f", "doorlight_lf": "door_dside_f",
         "window_lf": "window_lf", "door_pside_f": "door_pside_f", "handle_pside_f": "handle_pside_f",
         "doorlight_rf": "door_pside_f", "window_rf": "window_rf", "boot": "boot",
         "windscreen": "windscreen", "windscreen_r": "windscreen_r", "window_lr": "window_lr",
         "window_rr": "window_rr", "steeringwheel": "steeringwheel", "dials": "dials",
         "Interior": "Interior", "seat_dside_f": "seat_base_lf", "seat_pside_f": "seat_base_rf"}
DOOR_SIDE = {"door_dside_f", "handle_dside_f", "window_lf", "door_pside_f", "handle_pside_f", "window_rf"}


def lamp_bone(src, x):
    if src == "brakelight_m":
        return "brakelight_l" if x < 0 else "brakelight_r"
    return LAMPS.get(src)


def classify(shader, tex, src, c, uv, nrm):
    """(group, finish, tulip bone) for one triangle, or None to drop it."""
    if src.startswith(("wheel", "hub")) or shader == "tire":
        return None
    x = c[0]
    lamp = lamp_bone(src, x)
    door = DOORS.get(src)
    if shader == "plate":
        return None
    if shader == "glass":
        if lamp:
            return ("lens_f" if lamp.startswith(("headlight", "indicator_")) else "lens_r", "lens",
                    lamp + "_glass")
        return "glass", "glass", door or "bodyshell"
    if shader in ("lightsem", "badge") and lamp:
        # only the faces that look out of the car light up; the housings go with the trim
        out = np.array([c[0], c[1] - src_c[1], 0.0])
        out /= np.linalg.norm(out) + 1e-9
        if float(np.dot(nrm, out)) > 0.35:
            return "lamps", "lamp", lamp
        return "trim", "chrome", lamp
    if shader == "paint":
        if src in DOOR_SIDE or src == "boot":
            return "paintdoor" if src != "boot" else "paint", "paint", door
        return "paint", "paint", "bodyshell"
    inside_tex = tex in ("interior", "interior_b", "cloth_grey", "carpet_grey", "script_rt_dials_digital")
    in_cabin = CABIN is not None and all(CABIN[0][k] <= c[k] <= CABIN[1][k] for k in range(3))
    always_inside = src in ("steeringwheel", "seat_dside_f", "seat_pside_f", "dials", "dashglow")
    if always_inside or (in_cabin and (shader == "interior" or src in INSIDE or inside_tex
                                       or (src in ("chassis", "misc_g") and shader in ("detail", "mesh", "lightsem")))):
        part = "int_b" if src in ("steeringwheel", "seat_dside_f", "seat_pside_f") or src in DOOR_SIDE else "int_a"
        return part, "int", door or "Interior"
    finish = "black"
    if tex == "clr":
        finish = swatch_finish(*uv)
    elif tex in ("logo", "i8_sign_1", "redg"):
        finish = "accent"
    if src in DOOR_SIDE:
        return "trimdoor", finish, door
    return "trim", finish, door or "bodyshell"


# ---- triangles ---------------------------------------------------------------------------------
tris = []  # (group, tag, p0, p1, p2)
prims = g["meshes"][0]["primitives"]
CABIN = None
# the cabin: from behind the seats to in front of the steering wheel, inside the doors
if "seat_dside_f" in J and "steeringwheel" in J:
    seat, wheel = J["seat_dside_f"], J["steeringwheel"]
    CABIN = (np.array([-abs(seat[0]) - 0.32, seat[1] - 0.75, seat[2] - 0.35]),
             np.array([abs(seat[0]) + 0.32, wheel[1] + 0.55, 2.0]))
    print("cabin", np.round(CABIN[0], 2), np.round(CABIN[1], 2))

counts = Counter()
for p in prims:
    a = p["attributes"]
    mat = g["materials"][p["material"]]
    shader = SHADERS.get(mat["name"][7:], "mesh")
    tex = next((t["texture"].lower() for t in mat["extras"]["rage"]["textures"] if t["parameter"] == "DiffuseSampler"), "")
    pos = acc(a["POSITION"])
    uv = acc(a["TEXCOORD_0"]) if "TEXCOORD_0" in a else np.zeros((len(pos), 2))
    jo, wt = acc(a["JOINTS_0"]), acc(a["WEIGHTS_0"])
    dom = jo[np.arange(len(jo)), wt.argmax(1)]
    idx = acc(p["indices"]).reshape(-1, 3)
    tp = to_tulip(pos)
    for t in idx:
        src = Counter(jnames[dom[k]] for k in t).most_common(1)[0][0]
        c = pos[t].mean(0)
        nn = np.cross(pos[t[1]] - pos[t[0]], pos[t[2]] - pos[t[0]])
        nn = nn / (np.linalg.norm(nn) + 1e-12)
        r = classify(shader, tex, src, c, uv[t].mean(0), nn)
        if r is None:
            counts["dropped"] += 1
            continue
        grp, finish, bone = r
        if TULIP_BONES is not None and bone not in TULIP_BONES:
            bone = "bodyshell"
        tris.append((grp, f"{finish}@b.{bone}", tp[t[0]], tp[t[1]], tp[t[2]]))
        counts[grp] += 1
print("triangles by group", dict(counts))

# Groups that fill more than one slot: split by y (front to back) in proportion to the budgets.
SPLITS = {}
for name in budgets:
    base = name.rsplit("_", 1)[0] if name.rsplit("_", 1)[-1] in ("a", "b", "c", "d") and name not in ("int_a", "int_b") else name
    if base != name:
        SPLITS.setdefault(base, []).append(name)
for base, names in SPLITS.items():
    mine = [i for i, t in enumerate(tris) if t[0] == base]
    mine.sort(key=lambda i: -(tris[i][2][1] + tris[i][3][1] + tris[i][4][1]))
    total = sum(budgets[nm][1] for nm in names)
    at = 0
    for k, nm in enumerate(sorted(names)):
        take = len(mine) - at if k == len(names) - 1 else round(len(mine) * budgets[nm][1] / total)
        for i in mine[at:at + take]:
            tris[i] = (nm,) + tris[i][1:]
        at += take
        print(f"split {base} -> {nm}: {take} triangles")

# ---- build, thin and save each group ------------------------------------------------------------


def build(grp):
    tags = []
    bm = bmesh.new()
    for (gname, tag, a, b, c) in tris:
        if gname != grp:
            continue
        if tag not in tags:
            tags.append(tag)
        vs = [bm.verts.new(p) for p in (a, b, c)]
        try:
            f = bm.faces.new(vs)
            f.material_index = tags.index(tag)
        except ValueError:
            pass
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    me = bpy.data.meshes.new(grp)
    bm.to_mesh(me)
    bm.free()
    for t in tags:
        me.materials.append(bpy.data.materials.get(t) or bpy.data.materials.new(t))
    ob = bpy.data.objects.new(grp, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob, tags


def corners(ob):
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    me.set_sharp_from_angle(angle=math.radians(35.0))
    me.calc_loop_triangles()
    cn = me.corner_normals
    key_index, pos, nrm, tag, out = {}, [], [], [], []
    for lt in me.loop_triangles:
        tri = []
        for li in lt.loops:
            v = me.vertices[me.loops[li].vertex_index].co
            nn = cn[li].vector
            k = (round(v.x, 5), round(v.y, 5), round(v.z, 5), round(nn.x, 3), round(nn.y, 3), round(nn.z, 3), lt.material_index)
            i = key_index.get(k)
            if i is None:
                i = key_index[k] = len(pos)
                pos.append((v.x, v.y, v.z)); nrm.append((nn.x, nn.y, nn.z)); tag.append(lt.material_index)
            tri.append(i)
        out.append(tri)
    ev.to_mesh_clear()
    return (np.array(pos, np.float32).reshape(-1, 3), np.array(nrm, np.float32).reshape(-1, 3),
            np.array(out, np.uint32).reshape(-1, 3), np.array(tag, np.uint8))


for grp, (budget, tri_budget) in budgets.items():
    ob, tags = build(grp)
    if not ob.data.polygons:
        print(f"group {grp}: empty")
        continue
    ob.data.set_sharp_from_angle(angle=math.radians(35.0))
    for poly in ob.data.polygons:
        poly.use_smooth = True
    mod = ob.modifiers.new("dec", "DECIMATE")
    ratio, result = 1.0, None
    for _ in range(18):
        mod.ratio = ratio
        result = corners(ob)
        if len(result[0]) <= budget and len(result[2]) <= tri_budget:
            break
        ratio *= max(0.2, min(0.97, min(budget / len(result[0]), tri_budget / len(result[2])) * 0.98))
    pos, nrm, idx, tag = result
    uv = np.zeros((len(pos), 2), np.float32)
    np.savez(os.path.join(out_dir, grp + ".npz"), pos=pos, nrm=nrm, uv=uv, idx=idx, tag=tag, tags=np.array(tags))
    print(f"group {grp}: ratio {ratio:.3f} verts {len(pos)} (budget {budget}) tris {len(idx)} (budget {tri_budget}) "
          f"x[{pos[:,0].min():.2f} {pos[:,0].max():.2f}] y[{pos[:,1].min():.2f} {pos[:,1].max():.2f}] z[{pos[:,2].min():.2f} {pos[:,2].max():.2f}]")
    print("  tags", {t: int((tag == i).sum()) for i, t in enumerate(tags)})

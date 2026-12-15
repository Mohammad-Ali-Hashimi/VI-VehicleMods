# Copy an openrage glTF export with one extra (unused) vertex in every primitive except the
# skipped ones (by global geometry number), to find which geometries refuse a new vertex count.
import json, struct, sys

src_dir, stem, out_dir, skip = sys.argv[1], sys.argv[2], sys.argv[3], {int(x) for x in sys.argv[4].split(",") if x}
g = json.load(open(f"{src_dir}/{stem}.gltf"))
buf = bytearray(open(f"{src_dir}/{stem}.bin", "rb").read())
SIZE = {5126: 4, 5125: 4, 5123: 2, 5121: 1}
N = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
k = 0
for m in g["meshes"]:
    for p in m["primitives"]:
        if k not in skip:
            for name, ai in list(p["attributes"].items()):
                a = g["accessors"][ai]
                v = g["bufferViews"][a["bufferView"]]
                esz = SIZE[a["componentType"]] * N[a["type"]]
                stride = v.get("byteStride", esz)
                start = v.get("byteOffset", 0) + a.get("byteOffset", 0)
                data = bytearray()
                for i in range(a["count"]):
                    data += buf[start + i * stride: start + i * stride + esz]
                data += data[-esz:]
                while len(buf) % 4:
                    buf.append(0)
                g["bufferViews"].append({"buffer": 0, "byteOffset": len(buf), "byteLength": len(data)})
                buf += data
                na = dict(a)
                na.pop("byteOffset", None)
                na["bufferView"] = len(g["bufferViews"]) - 1
                na["count"] = a["count"] + 1
                g["accessors"].append(na)
                p["attributes"][name] = len(g["accessors"]) - 1
        k += 1
g["buffers"][0]["byteLength"] = len(buf)
open(f"{out_dir}/{stem}.bin", "wb").write(buf)
json.dump(g, open(f"{out_dir}/{stem}.gltf", "w"))
print("geometries", k, "skipped", sorted(skip))

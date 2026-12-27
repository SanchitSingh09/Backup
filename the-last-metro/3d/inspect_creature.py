"""
THE LAST METRO — primary creature asset inspection.

Verifies that the rigged derivative of the uploaded Tripo PBR model still has
its original anatomy, materials, textures and skin weights intact.

usage: python3 inspect_creature.py [path/to/asset.glb]
"""
import bpy, sys, os, json
from mathutils import Vector

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
SRC = ARGS[0] if ARGS else "/home/user/Backup/the-last-metro/creature_asset/creature_rigged.glb"

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC)

objs = list(bpy.context.scene.objects)
meshes = [o for o in objs if o.type == 'MESH']
arms = [o for o in objs if o.type == 'ARMATURE']

print("=" * 70)
print("ASSET", os.path.basename(SRC), round(os.path.getsize(SRC) / 1e6, 2), "MB")
print("objects", len(objs), "meshes", len(meshes), "armatures", len(arms))

tv = tf = 0
for o in meshes:
    me = o.data
    tv += len(me.vertices)
    tf += len(me.polygons)
    print(f"  mesh {o.name!r} verts={len(me.vertices)} faces={len(me.polygons)} "
          f"mats={[m.name for m in me.materials]}")
    print(f"       modifiers={[m.type for m in o.modifiers]} "
          f"vgroups={len(o.vertex_groups)} parent={o.parent.name if o.parent else None}")
    # uv layers / colour attributes survive?
    print(f"       uv_layers={[l.name for l in me.uv_layers]} "
          f"colour_attrs={[a.name for a in me.color_attributes]}")
print("TOTAL verts", tv, "tris(quads)", tf)

for m in bpy.data.materials:
    if not m.use_nodes:
        continue
    tex = []
    for n in m.node_tree.nodes:
        if n.type == 'TEX_IMAGE' and n.image:
            img = n.image
            tex.append(f"{img.name} {img.size[0]}x{img.size[1]} {img.file_format} "
                       f"{'packed' if img.packed_file else 'external'}")
    print("MATERIAL", m.name, "blend", m.blend_method)
    for t in tex:
        print("   tex", t)

for a in arms:
    print("ARMATURE", a.name, "bones", len(a.data.bones))
    print("   ", ", ".join(b.name for b in a.data.bones))

print("ACTIONS", [a.name for a in bpy.data.actions])

# unposed bounds (metres) — used for scene placement
mins = [1e9] * 3
maxs = [-1e9] * 3
for o in meshes:
    for c in o.bound_box:
        w = o.matrix_world @ Vector(c)
        for k in range(3):
            mins[k] = min(mins[k], w[k])
            maxs[k] = max(maxs[k], w[k])
print("BOUNDS min", [round(x, 3) for x in mins], "max", [round(x, 3) for x in maxs])
print("SIZE", [round(maxs[k] - mins[k], 3) for k in range(3)])

# weight sanity: every vertex must be influenced, weights should sum to ~1
if meshes and meshes[0].vertex_groups:
    o = meshes[0]
    bad = 0
    sums = []
    for v in o.data.vertices:
        s = sum(g.weight for g in v.groups)
        sums.append(s)
        if s < 0.5:
            bad += 1
    import statistics
    print("WEIGHTS min/mean/max",
          round(min(sums), 3), round(statistics.fmean(sums), 3), round(max(sums), 3),
          "| under-weighted verts", bad, f"of {len(sums)}")
print("=" * 70)

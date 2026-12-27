import bpy, os, sys
bpy.ops.wm.read_factory_settings(use_empty=True)
p = "/tmp/creature_slim.glb"
try:
    bpy.ops.import_scene.gltf(filepath=p)
    print("IMPORT OK")
except Exception as e:
    print("IMPORT FAILED:", type(e).__name__, e)
    sys.exit(1)

objs = list(bpy.context.scene.objects)
meshes = [o for o in objs if o.type == 'MESH']
print("OBJECTS:", len(objs), "MESHES:", len(meshes))
tot_v = tot_f = 0
for o in meshes:
    me = o.data
    tot_v += len(me.vertices); tot_f += len(me.polygons)
    print(f"  mesh '{o.name}' verts={len(me.vertices)} faces={len(me.polygons)} mats={len(me.materials)} dims={tuple(round(x,2) for x in o.dimensions)}")
print("TOTAL verts", tot_v, "faces", tot_f)

mats = [m for m in bpy.data.materials]
print("MATERIALS:", len(mats))
for m in mats[:6]:
    tex = []
    if m.use_nodes:
        for n in m.node_tree.nodes:
            if n.type == 'TEX_IMAGE' and n.image:
                tex.append(f"{n.image.name} {n.image.size[0]}x{n.image.size[1]}")
    print("  ", m.name, "| textures:", tex)

print("IMAGES:", [(i.name, i.size[0], i.size[1]) for i in bpy.data.images])
print("ACTIONS:", [a.name for a in bpy.data.actions])
print("ARMATURES:", [o.name for o in objs if o.type == 'ARMATURE'])
for o in meshes:
    print("  modifiers:", o.name, [m.type for m in o.modifiers], "vgroups:", len(o.vertex_groups))
mins = [1e9]*3; maxs = [-1e9]*3
for o in meshes:
    for c in o.bound_box:
        w = o.matrix_world @ __import__("mathutils").Vector(c)
        for k in range(3):
            mins[k] = min(mins[k], w[k]); maxs[k] = max(maxs[k], w[k])
print("BOUNDS min", [round(x,2) for x in mins], "max", [round(x,2) for x in maxs])

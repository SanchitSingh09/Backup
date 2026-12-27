import bpy
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath="/tmp/creature_lite.glb")
m = bpy.data.materials[0]
print("MATERIAL", m.name)
nt = m.node_tree
for n in nt.nodes:
    print(" NODE", n.type, n.name)
    if n.type == 'BSDF_PRINCIPLED':
        for inp in n.inputs:
            if inp.is_linked:
                print("    ", inp.name, "<= linked", inp.links[0].from_node.type, inp.links[0].from_socket.name)
            elif hasattr(inp, "default_value"):
                try:
                    v = inp.default_value
                    v = tuple(round(x,3) for x in v) if hasattr(v, "__len__") else round(v,3)
                    if inp.name in ("Base Color","Metallic","Roughness","Alpha"):
                        print("    ", inp.name, "=", v)
                except Exception: pass

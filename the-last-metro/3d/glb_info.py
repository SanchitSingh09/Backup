#!/usr/bin/env python3
"""Report what a GLB actually contains -- mesh, skin, textures, actions.

Exists because a rigged export can look fine on disk and still be an unrigged
mesh with no textures: check the file, not the intent.

    python3 3d/glb_info.py creature_asset/creature_rigged_quad.glb
"""
import os
import sys

import bpy


def main():
    path = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else sys.argv[1]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=path)
    print("%s  (%.1f MB)" % (path, os.path.getsize(path) / 1e6))
    for o in [o for o in bpy.data.objects if o.type == "MESH"]:
        print("  mesh %-22s verts %6d tris %6d vgroups %2d mats %d"
              % (o.name[:22], len(o.data.vertices),
                 sum(len(p.vertices) - 2 for p in o.data.polygons),
                 len(o.vertex_groups), len(o.data.materials)))
        mods = [m.type for m in o.modifiers]
        print("  modifiers %s   parent %s" % (mods, o.parent.name if o.parent else None))
    for o in [o for o in bpy.data.objects if o.type == "ARMATURE"]:
        print("  armature %-19s bones %d" % (o.name, len(o.data.bones)))
        print("  bones: %s" % ", ".join(b.name for b in o.data.bones))
    imgs = [(i.name, tuple(i.size)) for i in bpy.data.images if i.name != "Render Result"]
    print("  images %d %s" % (len(imgs), imgs[:6]))
    print("  actions %s" % [a.name for a in bpy.data.actions])


if __name__ == "__main__":
    main()

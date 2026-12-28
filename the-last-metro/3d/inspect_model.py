#!/usr/bin/env python3
"""
Inspect an uploaded GLB before it goes anywhere near the film.

    python3 3d/inspect_model.py /tmp/Model/*.glb

Prints, per file: object list, per-mesh vertex/triangle counts, whether it is
rigged or has any animation clips, the bounding box in metres, vertex weight
coverage, and texture inventory.  That tells us whether a quadruped rig has to be
built from scratch (no armature, no clips) or can be reused.
"""
import os
import sys

import bpy
from mathutils import Vector


def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def inspect(path):
    clear()
    print("\n=== %s (%.1f MB)" % (os.path.basename(path), os.path.getsize(path) / 1e6))
    try:
        bpy.ops.import_scene.gltf(filepath=path)
    except Exception as exc:
        print("IMPORT FAILED:", exc)
        return

    objs = list(bpy.data.objects)
    meshes = [o for o in objs if o.type == "MESH"]
    arms = [o for o in objs if o.type == "ARMATURE"]
    print("objects: %d  meshes: %d  armatures: %d  empties: %d"
          % (len(objs), len(meshes), len(arms), len([o for o in objs if o.type == "EMPTY"])))

    tris = 0
    lo = Vector((1e9, 1e9, 1e9))
    hi = Vector((-1e9, -1e9, -1e9))
    for o in meshes:
        me = o.data
        t = len(me.loop_triangles) if me.loop_triangles else 0
        if t == 0:
            me.calc_loop_triangles()
            t = len(me.loop_triangles)
        tris += t
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            lo = Vector((min(lo.x, w.x), min(lo.y, w.y), min(lo.z, w.z)))
            hi = Vector((max(hi.x, w.x), max(hi.y, w.y), max(hi.z, w.z)))
        mods = [m.type for m in o.modifiers]
        print("  mesh %-28s verts %6d  tris %6d  groups %2d  mods %s"
              % (o.name[:28], len(me.vertices), t, len(o.vertex_groups), mods))

    dim = hi - lo
    print("bbox  size %.3f x %.3f x %.3f m   min (%.3f, %.3f, %.3f)"
          % (dim.x, dim.y, dim.z, lo.x, lo.y, lo.z))
    print("total triangles: %d" % tris)

    for a in arms:
        bones = list(a.data.bones)
        print("armature %s: %d bones" % (a.name, len(bones)))
        roots = [b.name for b in bones if b.parent is None]
        print("  roots:", roots[:8])
        print("  names:", [b.name for b in bones][:24])
    if not arms:
        print("armature: NONE — a rig has to be built")

    print("animation clips:", [a.name for a in bpy.data.actions] or "NONE")

    imgs = [i for i in bpy.data.images if i.size[0] > 0]
    print("textures: %d" % len(imgs))
    for i in imgs[:10]:
        print("   %-30s %dx%d" % (i.name[:30], i.size[0], i.size[1]))
    mats = [m for m in bpy.data.materials]
    print("materials: %d" % len(mats))
    for m in mats[:6]:
        print("   %s" % m.name)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    if not args:
        sys.exit("usage: inspect_model.py <file.glb> [...]")
    for p in args:
        inspect(p)

#!/usr/bin/env python3
"""
Give the tail six bones instead of two.

With two bones the tail can either lie flat on the floor or clear it, not both:
it hinges at the root instead of bending along its length, and the contact solve
in motion_quad had to curl the tip 35 degrees to stay out of the floor.  It also
under-covered the geometry -- the chain ends at y 0.455 while the tail mesh runs
to y 0.49.

This rebuilds the chain from tail_1's root to the tail's actual tip, re-weights,
and exports with the full influence set (the exporter's four-influence default is
what cost the shoulder 3x in section 49).

    python3 3d/tail_rebuild.py --glb creature_asset/creature_rigged_quad.glb
"""
import argparse
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import rebind_export as R        # noqa: E402

SEGMENTS = 6


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--glb", required=True)
    ap.add_argument("--smooth", type=int, default=10)
    ap.add_argument("--segments", type=int, default=SEGMENTS)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()

    glb = os.path.normpath(a.glb if os.path.isabs(a.glb)
                           else os.path.join(HERE, "..", a.glb))
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    bpy.ops.import_scene.gltf(filepath=glb)
    arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
    ob = max((o for o in bpy.data.objects if o.type == "MESH"),
             key=lambda o: len(o.data.vertices))

    # weld first: the exporter re-splits at seams, and smoothing weights on split
    # twins tears the surface open (section 49)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=1e-6)
    bpy.ops.object.mode_set(mode="OBJECT")
    print("welded to %d verts" % len(ob.data.vertices))

    # the tail's real extent: the furthest tail-weighted vertex from tail_1's root
    gn = [g.name for g in ob.vertex_groups]
    dom = np.full(len(ob.data.vertices), -1)
    for v in ob.data.vertices:
        if v.groups:
            dom[v.index] = max(v.groups, key=lambda g: g.weight).group
    names = np.array([gn[d] if d >= 0 else "" for d in dom])
    mask = np.array([n.startswith("tail") for n in names])
    co = np.array([list(v.co) for v in ob.data.vertices])[mask]
    root = arm.data.bones["tail_1"].head_local.copy()
    d = np.linalg.norm(co - np.array(root), axis=1)
    tip = Vector(co[int(d.argmax())].tolist())
    print("tail root %s  tip %s  span %.3f m"
          % (tuple(round(x, 3) for x in root), tuple(round(x, 3) for x in tip),
             (tip - root).length))

    # rebuild the chain
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.data.edit_bones
    for nm in list(eb.keys()):
        if nm.startswith("tail"):
            eb.remove(eb[nm])
    prev = None
    axis = tip - root
    for j in range(a.segments):
        b = eb.new("tail_%d" % (j + 1))
        b.head = root + axis * (j / a.segments)
        b.tail = root + axis * ((j + 1) / a.segments)
        b.roll = 0.0
        if prev is not None:
            b.parent = prev
            b.use_connect = True
        prev = b
    bpy.ops.object.mode_set(mode="OBJECT")
    print("chain: %d bones, each %.3f m" % (a.segments, (tip - root).length / a.segments))

    R.rebind(ob, arm, 4.0, a.smooth, 0.0)

    target = a.out or glb
    bpy.ops.object.select_all(action="DESELECT")
    for o in (ob, arm):
        o.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.export_scene.gltf(filepath=target, export_format="GLB",
                              export_apply=False, export_yup=True,
                              use_selection=True, export_skins=True,
                              export_animations=False,
                              export_all_influences=True)
    mb = os.path.getsize(target) / 1e6
    print("wrote %s (%.2f MB)" % (target, mb))
    if mb < 5.0:
        raise SystemExit("exported file is suspiciously small")


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    sys.argv = [sys.argv[0]] + args
    main()

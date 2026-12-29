#!/usr/bin/env python3
"""
Re-weight the shipped GLB and export it with the full influence set.

The exported file carried at most four bone influences per vertex because that is
the glTF exporter's default, and renormalising four influences after a smooth
bind is what hard-edged the shoulder: the same bind measures 3.6x with eight
influences and 11.9x with four.  Nothing about the mesh, the rig, the material or
the animation changes here -- only which vertices the armature pulls on and by
how much.

    python3 3d/rebind_export.py --glb 3d/assets/creature_quad.glb --smooth 10
"""
import argparse
import os
import shutil
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def rebind(ob, arm, falloff=4.0, smooth=10, drop=0.0):
    for g in list(ob.vertex_groups):
        ob.vertex_groups.remove(g)
    for b in arm.data.bones:
        ob.vertex_groups.new(name=b.name)
    segs = [(b.name, b.head_local.copy(), b.tail_local.copy())
            for b in arm.data.bones]
    mw = ob.matrix_world
    nv = len(ob.data.vertices)
    nb = len(segs)
    name_to_col = {n: i for i, (n, _, _) in enumerate(segs)}
    W = np.zeros((nv, nb), np.float32)
    for v in ob.data.vertices:
        wp = mw @ v.co
        ds = []
        for name, h, t in segs:
            ab = t - h
            tt = max(0.0, min(1.0, (wp - h).dot(ab) / max(1e-9, ab.length_squared)))
            ds.append(((wp - (h + ab * tt)).length, name))
        ds.sort()
        dmin = ds[0][0]
        near = [(dd, n) for dd, n in ds if dd <= max(dmin * 2.2, dmin + 0.02)][:4]
        ws = [(1.0 / ((dd + 0.015) ** falloff), n) for dd, n in near]
        tot = sum(w for w, _ in ws)
        for w, n in ws:
            W[v.index, name_to_col[n]] = w / tot

    e = np.empty(len(ob.data.edges) * 2, np.int32)
    ob.data.edges.foreach_get("vertices", e)
    e = e.reshape(-1, 2)
    e0, e1 = e[:, 0], e[:, 1]
    deg = np.zeros(nv, np.float32)
    np.add.at(deg, e0, 1.0)
    np.add.at(deg, e1, 1.0)
    deg[deg == 0] = 1.0
    for _ in range(smooth):
        S = np.zeros_like(W)
        np.add.at(S, e0, W[e1])
        np.add.at(S, e1, W[e0])
        W = 0.5 * W + 0.5 * (S / deg[:, None])
    if drop:
        # distant bones end up with a few percent of a spine vertex; a few percent
        # of a rotating leg is still a visible pull, and that is what crumpled the
        # spine ridge once eight influences were allowed.  Keep the blend close.
        W = np.where(W >= drop, W, 0.0)
    W /= np.maximum(W.sum(axis=1, keepdims=True), 1e-9)

    for j, g in enumerate(ob.vertex_groups):
        col = W[:, j]
        for i in np.nonzero(col > 1e-5)[0]:
            g.add([int(i)], float(col[i]), "REPLACE")
    print("rebound: %d verts, %d groups, %d smoothing passes, drop %.2f"
          % (nv, nb, smooth, drop))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--glb", required=True)
    ap.add_argument("--smooth", type=int, default=10)
    ap.add_argument("--falloff", type=float, default=4.0)
    ap.add_argument("--out", default=None, help="write somewhere else")
    ap.add_argument("--influences", type=int, default=8,
                    help="4 is the glTF default and the portable choice")
    ap.add_argument("--drop", type=float, default=0.0,
                    help="discard influences weaker than this, then renormalise")
    a = ap.parse_args()

    glb = a.glb if os.path.isabs(a.glb) else os.path.join(HERE, "..", a.glb)
    glb = os.path.normpath(glb)
    print("importing %s  exists=%s" % (glb, os.path.exists(glb)))
    # the startup scene ships a cube, a camera and a light; the creature is the
    # mesh with the most vertices and the armature is the only one there
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    bpy.ops.import_scene.gltf(filepath=glb)
    new = list(bpy.data.objects)
    arm = [o for o in new if o.type == "ARMATURE"][0]
    ob = max((o for o in new if o.type == "MESH"),
             key=lambda o: len(o.data.vertices))
    if len(ob.data.vertices) < 1000:
        raise SystemExit("refusing to export: picked %s with %d verts"
                         % (ob.name, len(ob.data.vertices)))
    print("imported %s + %s" % (arm.name, ob.name))

    # The exporter re-splits vertices wherever normals or UVs are discontinuous.
    # Smoothing weights on the *imported* mesh therefore gives coincident twins
    # different weights, and the surface tears open at those seams.  Weld first so
    # every twin smooths with the same neighbourhood, then rebind.
    before = len(ob.data.vertices)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=1e-6)
    bpy.ops.object.mode_set(mode="OBJECT")
    print("welded %d -> %d verts" % (before, len(ob.data.vertices)))

    rebind(ob, arm, a.falloff, a.smooth, a.drop)

    bak = glb.replace(".glb", ".prev.glb")
    if not a.out and not os.path.exists(bak):
        shutil.copy2(glb, bak)
        print("backed up the previous bind to %s" % os.path.basename(bak))

    bpy.ops.object.select_all(action="DESELECT")
    for o in (ob, arm):
        o.select_set(True)
    bpy.context.view_layer.objects.active = arm
    target = a.out or glb
    bpy.ops.export_scene.gltf(filepath=target, export_format="GLB",
                              export_apply=False, export_yup=True,
                              use_selection=True, export_skins=True,
                              export_animations=False,
                              export_all_influences=(a.influences > 4))
    mb = os.path.getsize(target) / 1e6
    print("wrote %s (%.2f MB)" % (target, mb))
    if mb < 5.0:
        raise SystemExit("exported file is suspiciously small: %.2f MB" % mb)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    sys.argv = [sys.argv[0]] + args
    main()

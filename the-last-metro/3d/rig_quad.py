#!/usr/bin/env python3
"""
Build a quadruped rig for the uploaded crawler scan (e722ab33) and bind it.

The scan has no rig, so every bone position is derived from the geometry rather
than guessed: feet are found where the mesh actually touches the floor, limb
joints sit above those feet, the spine follows the body's centre line, and the
head goes at the end with the smaller cross-section.

    python3 3d/rig_quad.py --in /tmp/model_b_lite.glb --out creature_asset/creature_rigged_quad.glb

Writes the rigged GLB and a rest-pose render so the bind can be inspected.
"""
import argparse
import math
import os
import sys

import bpy
from mathutils import Vector


def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def strip_ground(ob, frac=0.035):
    """Remove the slab of floor the photogrammetry captured with the creature.

    Measured before removal: the bottom 10% of vertices spans the whole 0.88 x
    0.98 m footprint, so every "foot" landed on flat ground.  Faces whose
    vertices all sit within `frac` of the minimum height are deleted; the
    threshold is tightened if it would eat more than a third of the mesh.
    """
    import bmesh
    me = ob.data
    mw = ob.matrix_world
    zs = [(mw @ v.co).z for v in me.vertices]
    lo, hi = min(zs), max(zs)
    H = hi - lo
    for f in (frac, frac * 0.7, frac * 0.5):
        thr = lo + H * f
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.verts.ensure_lookup_table()
        doom = []
        for face in bm.faces:
            if all((mw @ v.co).z < thr for v in face.verts):
                doom.append(face)
        if not doom:
            bm.free()
            continue
        frac_faces = len(doom) / max(1, len(bm.faces))
        if frac_faces > 0.34 and f > frac * 0.5:
            bm.free()
            continue
        bmesh.ops.delete(bm, geom=doom, context="FACES")
        bm.to_mesh(me)
        bm.free()
        me.update()
        print("stripped ground: %.0f%% of faces below z=%.3f" % (frac_faces * 100, thr))
        return True
    print("strip_ground: nothing removed")
    return False


def world_verts(ob):
    mw = ob.matrix_world
    return [mw @ v.co for v in ob.data.vertices]


def cluster_feet(verts, lo_z, hi_z):
    """four limb tips, one per quadrant.

    The lowest points are not the feet: this scan has the belly resting on the
    floor and the limbs held out to the sides, so the lowest vertices cluster
    under the body (measured: all four within 6 cm of each other).  The limbs are
    found instead as the furthest-from-centre vertex in each quadrant, which is
    where the claws actually are.
    """
    H = hi_z - lo_z
    zmax = lo_z + H * 0.62                      # ignore the spine ridge
    body = [v for v in verts if v.z < zmax]
    if len(body) < 400:
        return None
    cx = sum(v.x for v in body) / len(body)
    cy = sum(v.y for v in body) / len(body)
    quads = {}
    for v in body:
        key = ("F" if v.y > cy else "B") + ("L" if v.x < cx else "R")
        quads.setdefault(key, []).append(v)
    if len(quads) < 4:
        return None
    out = {}
    for key, vs in quads.items():
        tip = max(vs, key=lambda v: (v.x - cx) ** 2 + (v.y - cy) ** 2 - 2.0 * (v.z - lo_z) ** 2)
        near = [v for v in vs if (v - tip).length < 0.10]
        acc = Vector((0, 0, 0))
        for v in near:
            acc += v
        out[key] = acc / len(near)
    return out if len(out) == 4 else None


def section_width(verts, y, band=0.05):
    sel = [v for v in verts if abs(v.y - y) < band]
    if not sel:
        return 1e9
    return max(v.z for v in sel) - min(v.z for v in sel)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="src", required=True)
    ap.add_argument("--out", default="creature_asset/creature_rigged_quad.glb")
    ap.add_argument("--test-render", default=None)
    a = ap.parse_args()

    clear()
    bpy.ops.import_scene.gltf(filepath=a.src)
    ob = [o for o in bpy.data.objects if o.type == "MESH"][0]
    bpy.context.view_layer.update()
    vs = world_verts(ob)
    lo = Vector((min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs)))
    hi = Vector((max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs)))
    print("geometry bbox %.2f x %.2f x %.2f" % (hi.x - lo.x, hi.y - lo.y, hi.z - lo.z))

    # ---- align the body axis before anything is measured --------------------
    # The scan sits diagonally in X-Y: the torso drifts from +X/-Y at the top to
    # full width at the floor, so a rig built on the bounding box pointed the
    # spine across the animal.  The principal axis becomes +Y.
    import numpy as np
    pts = np.array([[(ob.matrix_world @ v.co).x, (ob.matrix_world @ v.co).y]
                    for v in ob.data.vertices])
    pts = pts - pts.mean(axis=0)
    evals, evecs = np.linalg.eigh(np.cov(pts.T))
    major = evecs[:, int(np.argmax(evals))]
    angle = math.atan2(major[1], major[0]) - math.pi / 2.0
    ob.rotation_euler[2] += angle
    bpy.context.view_layer.update()
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.context.view_layer.update()
    vs = world_verts(ob)
    lo = Vector((min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs)))
    hi = Vector((max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs)))
    print("aligned by %.1f deg -> bbox %.2f x %.2f x %.2f"
          % (math.degrees(angle), hi.x - lo.x, hi.y - lo.y, hi.z - lo.z))

    strip_ground(ob)
    bpy.context.view_layer.update()
    vs = world_verts(ob)
    lo = Vector((min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs)))
    hi = Vector((max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs)))
    print("creature-only bbox %.2f x %.2f x %.2f"
          % (hi.x - lo.x, hi.y - lo.y, hi.z - lo.z))

    feet = cluster_feet(vs, lo.z, lo.z + (hi.z - lo.z) * 0.22)
    if not feet or len(feet) < 4:
        print("could not resolve four feet, got:", feet and list(feet.keys()))
        return
    print("feet:", {k: (round(v.x, 2), round(v.y, 2), round(v.z, 2)) for k, v in feet.items()})

    # which end is the head: the end whose cross-section is smaller
    y_lo_big = section_width(vs, lo.y + 0.12)
    y_hi_big = section_width(vs, hi.y - 0.12)
    forward = 1.0 if y_hi_big < y_lo_big else -1.0
    print("head end: %s (section %.2f vs %.2f)"
          % ("+Y" if forward > 0 else "-Y", y_hi_big, y_lo_big))

    body_z = lo.z + (hi.z - lo.z) * 0.62
    arm_data = bpy.data.armatures.new("quad_rig")
    arm = bpy.data.objects.new("quad_rig", arm_data)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_data.edit_bones

    def bone(name, head, tail, parent=None, connect=False):
        b = eb.new(name)
        b.head = Vector(head)
        b.tail = Vector(tail)
        if parent:
            b.parent = eb[parent]
            b.use_connect = connect
        return b

    # spine runs tail -> head along the body axis
    y_back = (feet["BL"][1] + feet["BR"][1]) / 2.0
    y_front = (feet["FL"][1] + feet["FR"][1]) / 2.0
    y_tail = lo.y if forward > 0 else hi.y
    y_head = hi.y if forward > 0 else lo.y
    segs = 5
    spine_names = []
    for i in range(segs):
        t0 = i / segs
        t1 = (i + 1) / segs
        y0 = y_tail + (y_head - y_tail) * t0
        y1 = y_tail + (y_head - y_tail) * t1
        z0 = body_z * (1.0 if 0 < i < segs - 1 else 0.92)
        nm = "spine_%d" % (i + 1)
        bone(nm, (0, y0, z0), (0, y1, z0), spine_names[-1] if spine_names else None,
             connect=bool(spine_names))
        spine_names.append(nm)

    # neck + head + skull at the forward end
    hy = y_head - forward * 0.10
    bone("neck", (0, y_head - forward * 0.14, body_z * 0.95),
         (0, hy, body_z * 0.88), spine_names[-1])
    bone("head", (0, hy, body_z * 0.88),
         (0, y_head + forward * 0.10, body_z * 0.72), "neck", True)
    bone("skull", (0, y_head + forward * 0.10, body_z * 0.72),
         (0, y_head + forward * 0.18, body_z * 0.62), "head", True)

    # tail chain at the rear
    prev = spine_names[0]
    for i in range(1, 4):
        y0 = y_tail - forward * 0.06 * (i - 1)
        y1 = y_tail - forward * 0.16 * i
        nm = "tail_%d" % i
        bone(nm, (0, y0, body_z * 0.85), (0, y1, body_z * 0.62), prev,
             connect=(i == 1))
        prev = nm

    # legs: hip/shoulder above each foot, knee between, then the foot itself
    for key, foot in feet.items():
        side = key[1]
        front = key[0] == "F"
        hip_y = y_front if front else y_back
        hip_z = body_z * 0.95
        knee = Vector(((foot.x + 0) * 0.5 + foot.x * 0.5, (hip_y + foot.y) * 0.5,
                       (hip_z + foot.z) * 0.5 + 0.02))
        up = "leg_%s%s_1" % ("F" if front else "H", side)
        mid = "leg_%s%s_2" % ("F" if front else "H", side)
        tip = "leg_%s%s_3" % ("F" if front else "H", side)
        parent = "spine_4" if front else "spine_2"
        bone(up, (foot.x * 0.45, hip_y, hip_z), knee, parent)
        bone(mid, knee, (foot.x, foot.y, foot.z + 0.04), up, True)
        bone(tip, (foot.x, foot.y, foot.z + 0.04),
             (foot.x + (0.06 if foot.x > 0 else -0.06), foot.y - forward * 0.10,
              foot.z - 0.01), mid, True)

    bpy.ops.object.mode_set(mode="OBJECT")
    print("bones: %d" % len(arm_data.bones))

    # ---- bind ---------------------------------------------------------------
    # ARMATURE_AUTO returned 100% unweighted on this scan (it is non-manifold, so
    # heat weighting has nothing to diffuse through).  Weights are computed from
    # distance to the bone segments instead: every vertex takes the three nearest
    # bones with an inverse-square falloff, which binds a scan reliably.
    for b in arm_data.bones:
        ob.vertex_groups.new(name=b.name)
    segs = [(b.name, b.head_local.copy(), b.tail_local.copy()) for b in arm_data.bones]
    mw = ob.matrix_world
    mw_inv = mw.inverted()
    for v in ob.data.vertices:
        wp = mw @ v.co
        ds = []
        for name, h, t in segs:
            ab = t - h
            ab_len2 = max(1e-9, ab.length_squared)
            tt = max(0.0, min(1.0, (wp - h).dot(ab) / ab_len2))
            closest = h + ab * tt
            ds.append(((wp - closest).length, name))
        ds.sort()
        dmin = ds[0][0]
        # only bones competitive with the nearest one: an inverse-square blend
        # over three nearest bones dragged the torso onto the leg bones and the
        # body folded when a leg lifted
        near = [(d, n) for d, n in ds if d <= max(dmin * 2.2, dmin + 0.02)][:4]
        ws = [(1.0 / ((d + 0.015) ** 4), name) for d, name in near]
        tot = sum(w for w, _ in ws)
        for w, name in ws:
            ob.vertex_groups[name].add([v.index], w / tot, "REPLACE")
    mod = ob.modifiers.new("Armature", "ARMATURE")
    mod.object = arm
    ob.parent = arm
    ob.matrix_parent_inverse = arm.matrix_world.inverted()
    print("vertex groups after bind: %d" % len(ob.vertex_groups))

    # report weight coverage: any vertices with no group are frozen in space
    unweighted = 0
    for v in ob.data.vertices:
        if not v.groups or sum(g.weight for g in v.groups) < 1e-4:
            unweighted += 1
    print("unweighted verts: %d / %d (%.2f%%)"
          % (unweighted, len(ob.data.vertices), 100.0 * unweighted / len(ob.data.vertices)))

    out = a.out if os.path.isabs(a.out) else os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), a.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_apply=False,
                              export_yup=True, use_selection=True)
    print("wrote %s (%.1f MB)" % (out, os.path.getsize(out) / 1e6))

    if a.test_render:
        render_test(arm, ob, a.test_render)


def render_test(arm, ob, path):
    """rest pose and a posed leg, so the bind can be judged before animating"""
    import math
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 20
    sc.cycles.device = "CPU"
    sc.render.resolution_x, sc.render.resolution_y = 460, 380
    w = bpy.data.worlds.new("w")
    sc.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.06, 0.07, 0.09, 1)
    bpy.ops.mesh.primitive_plane_add(size=6)
    fl = bpy.context.object
    fm = bpy.data.materials.new("f")
    fm.use_nodes = True
    fm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.10, 0.10, 0.11, 1)
    fl.data.materials.append(fm)
    key = bpy.data.lights.new("k", "AREA")
    key.energy = 500
    key.size = 3
    ko = bpy.data.objects.new("k", key)
    sc.collection.objects.link(ko)
    ko.location = (2.2, -2.4, 2.6)
    ko.rotation_euler = (math.radians(55), 0, math.radians(45))
    cd = bpy.data.cameras.new("c")
    cd.lens = 52
    cam = bpy.data.objects.new("c", cd)
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.location = (0.62, -0.86, 0.52)
    cam.rotation_euler = (Vector((0, 0.02, 0.20)) - Vector(cam.location)).to_track_quat("-Z", "Y").to_euler()

    os.makedirs(path, exist_ok=True)
    for tag, pose in (("rest", False), ("posed", True)):
        if pose:
            for nm, ang in (("leg_FL_1", -0.75), ("leg_FL_2", 1.0), ("leg_FL_3", -0.4),
                            ("leg_HR_1", 0.45), ("spine_3", 0.12), ("head", 0.22)):
                pb = arm.pose.bones.get(nm)
                if pb:
                    pb.rotation_mode = "XYZ"
                    pb.rotation_euler.x = ang
            bpy.context.view_layer.update()
        sc.render.filepath = os.path.join(path, "%s.png" % tag)
        bpy.ops.render.render(write_still=True)
    print("test renders in", path)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    sys.argv = [sys.argv[0]] + args
    main()

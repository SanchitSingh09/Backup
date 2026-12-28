#!/usr/bin/env python3
"""
Rig probe — answer one question before building on the rig:

    after import, does a posed bone actually move things?

For each import configuration it measures two independent things:

  1. DEFORM   — a mesh vertex near the hand, before and after rotating
                `Bip01 L UpperArm` by 1 rad.  This is what the body needs.
  2. PARENT   — a cube bone-parented to the same bone, same rotation.  This is
                what a garment/passenger prop needs.

Both must move for the rig to be usable.  A configuration that fixes units but
freezes poses shows up here as DEFORM 0.000 with PARENT 0.000.

Usage:
    export LD_LIBRARY_PATH=$PWD/3d/stublibs
    python3 3d/rig_probe.py [AvatarName]

Note: pose bones import as QUATERNION; `rotation_euler` on them is a silent
no-op.  The probe forces `rotation_mode = "XYZ"` first — a mistake that wasted
several rounds of work before it was noticed.
"""
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BONE = "Bip01 L UpperArm"
ANGLE = 1.0


def _setup(name, mode):
    """import one avatar; returns (armature, mesh)"""
    fbx = os.path.join(ROOT, "creature_asset", "avatars", name, name + ".fbx")
    if not os.path.exists(fbx):
        raise SystemExit("avatar not fetched: " + fbx)
    if mode == "default":
        bpy.ops.import_scene.fbx(filepath=fbx, use_anim=False)
    elif mode == "global100":
        bpy.ops.import_scene.fbx(filepath=fbx, use_anim=False, global_scale=100.0)
    elif mode == "prepost_off":
        bpy.ops.import_scene.fbx(filepath=fbx, use_anim=False,
                                 use_prepost_rot=False)
    elif mode == "apply_transform":
        bpy.ops.import_scene.fbx(filepath=fbx, use_anim=False)
        arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
        mesh = next(o for o in bpy.data.objects if o.type == "MESH")
        bpy.ops.object.select_all(action="DESELECT")
        arm.select_set(True)
        mesh.select_set(True)
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.transform_apply(location=False, rotation=False,
                                       scale=True)
    else:
        raise SystemExit("unknown mode " + mode)
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    mesh = next(o for o in bpy.data.objects if o.type == "MESH")
    for pb in arm.pose.bones:
        pb.rotation_mode = "XYZ"
    return arm, mesh


def _hand_point(arm, mesh):
    """world position of the vertex nearest the left wrist, so any deform shows"""
    dg = bpy.context.evaluated_depsgraph_get()
    wrist = arm.matrix_world @ arm.pose.bones["Bip01 L Forearm"].head
    ev = mesh.evaluated_get(dg)
    me = ev.to_mesh()
    best = None
    for v in me.vertices:
        p = mesh.matrix_world @ v.co
        d = (p - wrist).length
        if best is None or d < best[0]:
            best = (d, p.copy())
    ev.to_mesh_clear()
    return best[1]


def _probe(mode, name):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    arm, mesh = _setup(name, mode)

    bpy.ops.mesh.primitive_cube_add(size=0.05, location=(0, 0, 1.4))
    cube = bpy.context.object
    cube.parent = None
    bpy.ops.object.select_all(action="DESELECT")
    cube.select_set(True)
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    arm.data.bones.active = arm.data.bones[BONE]
    bpy.ops.object.parent_set(type="BONE", keep_transform=True)
    bpy.context.view_layer.update()

    hand0 = _hand_point(arm, mesh)
    cube0 = cube.matrix_world.translation.copy()

    arm.pose.bones[BONE].rotation_euler.y = ANGLE
    bpy.context.view_layer.update()

    hand1 = _hand_point(arm, mesh)
    cube1 = cube.matrix_world.translation.copy()

    scale = arm.matrix_world.to_scale().x
    height = max(p.z for p in
                 [mesh.matrix_world @ Vector(c) for c in mesh.bound_box]) - \
        min(p.z for p in
            [mesh.matrix_world @ Vector(c) for c in mesh.bound_box])
    print("%-16s arm_scale=%.3f  height=%6.3f m  DEFORM %6.3f m  PARENT %6.3f m"
          % (mode, scale, height, (hand1 - hand0).length, (cube1 - cube0).length))


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else "Male_Adult_04"
    print("probe avatar %s, bone %s rotated %.1f rad" % (name, BONE, ANGLE))
    for mode in ("default", "apply_transform", "prepost_off", "global100"):
        try:
            _probe(mode, name)
        except Exception as exc:
            print("%-16s failed: %s" % (mode, exc))


if __name__ == "__main__":
    main()

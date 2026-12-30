"""Poses for the CC0 MakeHuman rig, authored in world space.

Why not reuse the film's pose library: it writes Euler angles tuned on a Bip01 rig's local
bone axes, and section 99 showed three different ways of carrying those numbers to this rig
all failed -- change of basis bent the elbows inward, a matrix copy exploded the figure, and
a rotation-only copy tipped it onto its face.

So these poses are written the other way round.  Every bone is **aimed along a world-space
direction** ("the upper arm points down and slightly out"), and the local rotation is solved
from the bone's own rest direction with a swing quaternion.  Bone rolls then stop mattering:
whatever axis the rig uses internally, the limb ends up pointing where it was told, and that
can be measured afterwards by reading the bone's world direction back.

Directions are given in Blender world axes: -Z is down, -Y is the direction the figures
face, +X is the figure's left.
"""

import math

import bpy
from mathutils import Vector, Quaternion

import rigmap

DOWN = (0.0, 0.0, -1.0)
FWD = (0.0, -1.0, 0.0)


def _v(d):
    v = Vector(d)
    if v.length < 1e-9:
        return Vector(DOWN)
    return v.normalized()


def aim(arm, canonical, direction, twist_deg=0.0):
    """Point a bone along a world direction, keeping its head where the chain put it.

    Rotation only: assigning a full matrix would also assign translation, which tears this
    rig apart because its bones are unconnected (section 99).
    """
    pb = rigmap.bone(arm, canonical)
    if pb is None:
        return None
    rest = (pb.bone.tail_local - pb.bone.head_local)
    if rest.length < 1e-9:
        return None
    rest.normalize()
    target = _v(direction)
    q = rest.rotation_difference(target)
    if abs(twist_deg) > 1e-6:
        q = Quaternion(target, math.radians(twist_deg)) @ q
    head = pb.matrix.translation.copy()
    # The swing has to be applied to the bone's REST orientation, not to identity: setting
    # the matrix to q alone pointed the arms along +Y instead of down, which the read-back
    # in `report()` caught immediately.
    rest_rot = pb.bone.matrix_local.to_3x3()
    m = (q.to_matrix() @ rest_rot).to_4x4()
    m.translation = head
    pb.matrix = m
    bpy.context.view_layer.update()
    return pb


def _mirror(d, side):
    return (d[0] * (1 if side == "L" else -1), d[1], d[2])


def reset(arm):
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.location = (0, 0, 0)
    bpy.context.view_layer.update()


def stand(arm, lean=2.0, weight=0.0, head_turn=0.0, arms="down"):
    """Relaxed standing: arms hanging with a slight bend, weight on one leg."""
    reset(arm)
    aim(arm, "Pelvis", (0.02 * weight, -0.06, 1.0))
    aim(arm, "Spine", (0.01 * weight, -0.04 - lean * 0.004, 1.0))
    aim(arm, "Spine1", (0.0, -0.02, 1.0))
    aim(arm, "Spine2", (0.0, 0.0, 1.0))
    aim(arm, "Neck", (0.0, -0.05, 1.0))
    aim(arm, "Head", (math.sin(math.radians(head_turn)) * 0.25, -0.04, 1.0),
        twist_deg=head_turn)
    for side in ("L", "R"):
        s = 1 if side == "L" else -1
        if arms == "down":
            aim(arm, "%s UpperArm" % side, (-0.16 * s, -0.05, -1.0))
            aim(arm, "%s Forearm" % side, (-0.10 * s, -0.16, -1.0))
        else:                                  # hands loosely in front, as if waiting
            aim(arm, "%s UpperArm" % side, (-0.20 * s, -0.14, -1.0))
            aim(arm, "%s Forearm" % side, (-0.05 * s, -0.55, -0.85))
        aim(arm, "%s Hand" % side, (-0.05 * s, -0.20, -1.0))
        # legs: loaded leg straight, free leg slightly bent and turned out
        free = (side == "R") if weight >= 0 else (side == "L")
        aim(arm, "%s Thigh" % side, (-0.045 * s, -0.02, -1.0))
        aim(arm, "%s Calf" % side,
            (-0.02 * s, 0.16 if free else 0.03, -1.0))
        aim(arm, "%s Foot" % side, (-0.02 * s, -0.55, -0.84))
    bpy.context.view_layer.update()


def sit(arm, lean=6.0, head_turn=0.0):
    """Seated: thighs forward along the seat, shins down, hands resting on the thighs."""
    reset(arm)
    aim(arm, "Pelvis", (0.0, 0.18, 1.0))
    aim(arm, "Spine", (0.0, -0.02 - lean * 0.01, 1.0))
    aim(arm, "Spine1", (0.0, -0.10, 1.0))
    aim(arm, "Spine2", (0.0, -0.06, 1.0))
    aim(arm, "Neck", (0.0, -0.10, 1.0))
    aim(arm, "Head", (math.sin(math.radians(head_turn)) * 0.25, -0.05, 1.0),
        twist_deg=head_turn)
    for side in ("L", "R"):
        s = 1 if side == "L" else -1
        # hands rest on the thighs: forearm runs forward and down to meet the thigh,
        # which sits about 8 cm below and 35 cm in front of the elbow when seated
        aim(arm, "%s UpperArm" % side, (-0.22 * s, -0.10, -0.97))
        aim(arm, "%s Forearm" % side, (-0.10 * s, -0.93, -0.35))
        aim(arm, "%s Hand" % side, (-0.06 * s, -0.98, -0.16))
        aim(arm, "%s Thigh" % side, (-0.10 * s, -0.98, -0.10))
        aim(arm, "%s Calf" % side, (-0.02 * s, 0.06, -1.0))
        aim(arm, "%s Foot" % side, (-0.02 * s, -0.60, -0.80))
    bpy.context.view_layer.update()


def idle(arm, phase=0.0, head_turn=0.0):
    """A slow sway, for figures standing about.  phase in turns."""
    sway = math.sin(2 * math.pi * phase)
    reset(arm)
    aim(arm, "Pelvis", (0.03 * sway, -0.05, 1.0))
    aim(arm, "Spine", (-0.02 * sway, -0.04, 1.0))
    aim(arm, "Spine1", (0.0, -0.03, 1.0))
    aim(arm, "Spine2", (0.0, 0.0, 1.0))
    aim(arm, "Neck", (0.0, -0.05, 1.0))
    aim(arm, "Head", (0.06 * sway, -0.04, 1.0), twist_deg=head_turn + 6 * sway)
    for side in ("L", "R"):
        s = 1 if side == "L" else -1
        aim(arm, "%s UpperArm" % side, (-0.17 * s - 0.03 * sway, -0.06, -1.0))
        aim(arm, "%s Forearm" % side, (-0.10 * s, -0.18 - 0.05 * sway, -1.0))
        aim(arm, "%s Hand" % side, (-0.05 * s, -0.20, -1.0))
        aim(arm, "%s Thigh" % side, (-0.05 * s, -0.02, -1.0))
        aim(arm, "%s Calf" % side, (-0.02 * s, 0.06, -1.0))
        aim(arm, "%s Foot" % side, (-0.02 * s, -0.55, -0.84))
    bpy.context.view_layer.update()


def lift_pelvis(arm, height):
    """Raise or lower the whole figure for seated poses (the only translated bone)."""
    pb = rigmap.bone(arm, "Pelvis")
    if pb is None:
        return
    pb.location = (pb.location.x, pb.location.y, pb.location.z + height)
    bpy.context.view_layer.update()


def report(arm, bones=("L UpperArm", "L Thigh", "L Calf", "Head")):
    """Read back world directions, so the pose can be checked numerically."""
    out = {}
    for c in bones:
        pb = rigmap.bone(arm, c)
        if pb is None:
            continue
        d = (pb.tail - pb.head)
        if d.length < 1e-9:
            continue
        d.normalize()
        out[c] = tuple(round(v, 3) for v in d)
    return out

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


def level(arm, canonical):
    """Hold a bone at its rest *world* orientation, whatever its parents do.

    `aim` cannot do this.  It expresses the target relative to the bone's own rest matrix
    in its parent's frame, so a shin rotated a few degrees drags the foot with it -- which
    is why every sheet so far had the figure on tip-toe with the soles tilted.  A foot on
    the floor has to override the inherited rotation, so this writes the bone's world
    orientation directly (rotation only, translation untouched).
    """
    pb = rigmap.bone(arm, canonical)
    if pb is None:
        return None
    m = pb.bone.matrix_local.to_3x3().to_4x4()
    m.translation = pb.matrix.translation
    pb.matrix = m
    bpy.context.view_layer.update()
    return pb


def stand(arm, lean=2.0, weight=0.0, head_turn=0.0, arms="down"):
    """Relaxed standing: arms hanging with a slight bend, weight on one leg.

    Lateral signs matter and were inverted in the first version: the figure faces -Y, so
    its left is +X, and `+x * s` splays a limb outward while `-x * s` pulls it across the
    body.  Signed the wrong way, the knees converged and the upper arms were pressed into
    the ribs, which is what ballooned the deltoids through the shirt.
    """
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
            aim(arm, "%s UpperArm" % side, (0.26 * s, -0.05, -1.0))
            aim(arm, "%s Forearm" % side, (-0.02 * s, -0.14, -1.0))
        else:                                  # hands loosely in front, as if waiting
            aim(arm, "%s UpperArm" % side, (0.16 * s, -0.14, -1.0))
            aim(arm, "%s Forearm" % side, (-0.04 * s, -0.55, -0.85))
        aim(arm, "%s Hand" % side, (-0.03 * s, -0.12, -1.0))
        # legs: loaded leg straight, free leg slightly bent forward at the knee
        free = (side == "R") if weight >= 0 else (side == "L")
        aim(arm, "%s Thigh" % side, (0.045 * s, -0.02, -1.0))
        aim(arm, "%s Calf" % side,
            (-0.01 * s, 0.06 if free else 0.02, -1.0))
        level(arm, "%s Foot" % side)            # sole flat on the floor
    bpy.context.view_layer.update()


def aim_at(arm, canonical, point, twist_deg=0.0):
    """Point a bone at a world-space point, pivoting on the bone's own head.

    Needed because a seated hand has to land on a *measured* spot on the thigh; aiming the
    forearm "forward" instead put the hands together over the belly (section 100).
    """
    pb = rigmap.bone(arm, canonical)
    if pb is None:
        return None
    d = Vector(point) - pb.head
    if d.length < 1e-9:
        return None
    aim(arm, canonical, tuple(d), twist_deg)
    return tuple(round(v, 3) for v in d.normalized())


def thigh_surface(arm, side, lift=0.055, forward=0.30):
    """A point on top of a posed thigh, where a seated hand rests.

    Must be called after the legs are posed: `sit()` rotates the hips, so a point computed
    from the rest pose is in the wrong place.  `forward` is metres along the thigh from the
    hip joint, `lift` is the offset from the bone axis up to the top of the thigh -- about
    its radius at 1.75 m.
    """
    pb = rigmap.bone(arm, "%s Thigh" % side)
    if pb is None:
        return None
    d = pb.tail - pb.head
    L = d.length
    if L < 1e-9:
        return None
    t = min(max(forward / L, 0.05), 0.92)
    p = pb.head + d.normalized() * (t * L)
    return Vector((p.x, p.y, p.z + lift))


def min_z(arm):
    """Lowest vertex that a face actually references, over the armature's mesh children.

    Unreferenced vertices have to be skipped: `base.obj` carries 5778 loose vertices, and
    their positions are meaningless (section 101).  Measuring them made `ground()` read the
    floor as 0.028 m and put a standing figure 28 mm into the platform.
    """
    deps = bpy.context.evaluated_depsgraph_get()
    zmin = None
    for ch in arm.children:
        if ch.type != "MESH":
            continue
        ev = ch.evaluated_get(deps)
        me = ev.to_mesh()
        used = set()
        for poly in me.polygons:
            used.update(poly.vertices)
        mw = ev.matrix_world
        for i in used:
            z = (mw @ me.vertices[i].co).z
            if zmin is None or z < zmin:
                zmin = z
        ev.to_mesh_clear()
    return zmin


def ground(arm, target=0.0):
    """Slide the whole figure so its lowest rendered vertex sits on `target`.

    A sole thickens the shoe by ~10 mm, so a posed figure has to come down by exactly that
    much or it floats above the platform.  Measures the evaluated mesh (garments and soles
    included), not the bones, and returns the shift applied.
    """
    zmin = min_z(arm)
    if zmin is None:
        return None
    lift_pelvis(arm, target - zmin)
    return round(target - zmin, 4)


def sit(arm, lean=6.0, head_turn=0.0, hand_lift=0.055, hand_forward=0.30,
        seat_height=None, ankle_h=0.082):
    """Seated: thighs forward along the seat, shins down, hands resting on the thighs.

    Order matters.  Legs first, arms last: the hands are aimed at points measured on the
    *posed* thighs, because placing them from the shoulder ("forearm forward and down")
    put them together over the belly (section 100).
    """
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
        aim(arm, "%s Thigh" % side, (0.10 * s, -0.98, -0.10))
    bpy.context.view_layer.update()

    # The seat lift comes before the shins, not after: the hip joint has to be at seat
    # height before the knee is where it will actually be, or the shin is solved against a
    # knee that then drops 0.41 m.  `spine01` is not the hip joint and its rest height is
    # 1.28 m, so the seat cannot be assumed -- the figure is translated until the *thigh
    # head* sits one buttock-thickness above the seat.
    if seat_height is not None:
        hip = rigmap.bone(arm, "L Thigh")
        if hip is not None:
            lift_pelvis(arm, seat_height + 0.035 - hip.head.z)
            bpy.context.view_layer.update()

    # Shins are solved, not guessed.  Aiming them straight down put the seated feet 5.7 cm
    # through the platform, because a 0.45 m seat is lower than the lower leg is long.  The
    # calf is aimed at the direction whose vertical drop is knee_z - ankle_h, which lands
    # the ankle at a fixed height whatever the seat height is.
    for side in ("L", "R"):
        s = 1 if side == "L" else -1
        calf = rigmap.bone(arm, "%s Calf" % side)
        ankle = rigmap.bone(arm, "%s Foot" % side)
        if calf is None or ankle is None:
            continue
        knee = calf.head.copy()
        # `lowerleg01` is only 0.191 m long: MakeHuman splits each limb into a chain, and the
        # map picks the proximal bone.  Rotating it still swings the whole shin, because the
        # rest of the chain is its child -- but the shin's *length* is knee-to-ankle
        # (0.375 m), not the bone's.  Using the bone length clamped the solve and left the
        # shins vertical, 5.4 cm through the floor.
        r = (ankle.head - knee).length
        drop = min(max(knee.z - ankle_h, 0.0), r * 0.995)
        fwd = math.sqrt(max(r * r - drop * drop, 0.0))
        aim(arm, "%s Calf" % side, (0.02 * s, -fwd, -drop))
        level(arm, "%s Foot" % side)            # sole flat on the floor
    bpy.context.view_layer.update()

    for side in ("L", "R"):
        s = 1 if side == "L" else -1
        target = thigh_surface(arm, side, lift=hand_lift, forward=hand_forward)
        # elbow drops just outside and a little behind the hip
        aim(arm, "%s UpperArm" % side, (0.20 * s, 0.06, -0.98))
        bpy.context.view_layer.update()
        if target is None:
            continue
        aim_at(arm, "%s Forearm" % side, target)
        bpy.context.view_layer.update()
        aim_at(arm, "%s Hand" % side, target)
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
        aim(arm, "%s UpperArm" % side, (0.15 * s + 0.03 * sway, -0.06, -1.0))
        aim(arm, "%s Forearm" % side, (-0.02 * s, -0.18 - 0.05 * sway, -1.0))
        aim(arm, "%s Hand" % side, (-0.03 * s, -0.16, -1.0))
        aim(arm, "%s Thigh" % side, (0.045 * s, -0.02, -1.0))
        aim(arm, "%s Calf" % side, (-0.01 * s, 0.06, -1.0))
        level(arm, "%s Foot" % side)
    bpy.context.view_layer.update()


def lift_pelvis(arm, height):
    """Raise or lower the whole figure for seated poses (the only translated bone).

    Two bugs lived here, both found by measuring rather than looking:

    1. `pb.location.z` is not world up.  A pose bone's `location` is expressed in its own
       rest frame, where Y runs along the bone, so for a vertical bone `.z` points roughly
       horizontally.  Asking for a 0.455 m drop moved the hip joint 0.05 m.
    2. The pelvis bone is `spine01`, and the legs are **not** its children -- they hang off
       `root` at the floor.  Translating `spine01` therefore moved only the torso, dropping
       it 0.40 m onto stationary legs and crushing the spine to 7 cm.

    So the shift is applied to `root`, in world space, which carries the whole figure.
    """
    pb = arm.pose.bones.get("root") or rigmap.bone(arm, "Pelvis")
    if pb is None:
        return None
    m = pb.matrix.copy()
    m.translation = m.translation + Vector((0.0, 0.0, height))
    pb.matrix = m
    bpy.context.view_layer.update()
    return round(height, 4)


def hip_z(arm, side="L"):
    """Height of the hip joint -- the thigh bone's head -- in world space."""
    pb = rigmap.bone(arm, "%s Thigh" % side)
    return None if pb is None else pb.head.z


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

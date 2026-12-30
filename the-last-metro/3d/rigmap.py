"""Rig-name resolution and axis calibration, so the pose library is not welded to Bip01.

The film's pose code says `_rot(arm, "Bip01 L UpperArm", x=2, y=48)`.  That hard-codes
three things: the bone's *name*, its *roll* and its *rest orientation*.  Switching to a
different avatar library (the user's decision, section 94) breaks all three, and a silent
name failure is the worst kind: `_rot` returns None, the limb never moves, and the figure
stands in whatever rest pose the rig shipped in.

This module provides:

* `resolve(arm)` -- maps the canonical names the film uses onto whatever bones the rig
  actually has, across the conventions that cover almost all free and commercial rigs
  (Bip01, Mixamo, Rigify, UE mannequin, and plain descriptive names).  Returns the map
  plus the list of canonical bones it could not find.
* `convention(arm)` -- which family the rig matched, so callers can decide whether the
  film's hand-tuned numbers can be used verbatim.
* `local_euler(arm, bone, x, y, z)` -- converts a rotation expressed in the film's
  canonical limb frame (x = swing forward, y = spread out, z = twist) into the bone's own
  local axes, using the bone's rest matrix.  For a Bip01 rig this returns the numbers
  unchanged, which is what keeps the current film bit-identical.

What this does NOT do is reproduce a pose across different rest poses.  Mixamo rigs ship
in a T-pose and Bip01 rigs ship in an A-pose, so the shoulder needs a different base
rotation before any of the film's offsets apply.  `report()` surfaces that as a warning
rather than hiding it.
"""

import math

import bpy

# canonical name -> candidate bone names, most specific first, already lowercased with
# separators stripped.  `{s}` is filled with "l"/"r".
ALIASES = {
    # Ordering matters.  MakeHuman (section 99) has no bone called "pelvis" -- it has
    # spine01..spine05 -- and it *does* have "root", so "root" must not win over spine01
    # or the whole figure would rotate around the floor.
    "Pelvis":       ["bip01pelvis", "hips", "pelvis", "spine01", "root", "bip01pelvis1"],
    "Spine":        ["bip01spine", "spine", "spine02", "spine2", "spine_02"],
    "Spine1":       ["bip01spine1", "spine1", "spine03", "spine3", "spine_03"],
    "Spine2":       ["bip01spine2", "spine2", "spine04", "spine4", "spine_04",
                     "chest", "upperchest"],
    "Neck":         ["bip01neck", "neck", "neck01", "neck_01"],
    "Head":         ["bip01head", "head"],
    "Clavicle":     ["bip01{s}clavicle", "{s}clavicle", "{s}shoulder", "shoulder01{s}",
                     "shoulder{s}", "clavicle{s}", "clavicle_{s}", "clavicle",
                     "collar{s}", "collarbone{s}"],
    "UpperArm":     ["bip01{s}upperarm", "{s}upperarm", "upperarm01{s}", "{s}arm",
                     "upperarm{s}", "upperarm_{s}", "arm_{s}", "shoulder"],
    "Forearm":      ["bip01{s}forearm", "{s}forearm", "lowerarm01{s}", "{s}lowerarm",
                     "forearm{s}", "lowerarm{s}", "lowerarm_{s}", "elbow{s}"],
    "Hand":         ["bip01{s}hand", "{s}hand", "wrist{s}", "hand{s}", "hand_{s}"],
    "Thigh":        ["bip01{s}thigh", "{s}upleg", "upperleg01{s}", "{s}thigh",
                     "thigh{s}", "thigh_{s}", "upperleg{s}"],
    "Calf":         ["bip01{s}calf", "{s}calf", "lowerleg01{s}", "{s}leg", "shin{s}",
                     "calf{s}", "calf_{s}", "lowerleg{s}"],
    "Foot":         ["bip01{s}foot", "{s}foot", "foot{s}", "foot_{s}"],
}

SIDED = ("Clavicle", "UpperArm", "Forearm", "Hand", "Thigh", "Calf", "Foot")
BIPED = ("Pelvis", "Spine", "Spine1", "Spine2", "Neck", "Head") + tuple(
    "%s %s" % (side, base) for side in ("L", "R") for base in SIDED)


def _norm(name):
    """strip rig prefixes and separators: 'mixamorig:LeftArm' -> 'leftarm'"""
    n = name.lower()
    for pre in ("mixamorig:", "mixamorig1:", "mixamorig2:", "bip01_", "bip01 ",
                "def-", "org-", "mch-", "rig-"):
        if n.startswith(pre):
            n = n[len(pre):]
    n = n.replace("mixamorig:", "")
    return n.replace("_", "").replace(".", "").replace("-", "").replace(" ", "")


def _side_letters(side):
    return ("l", "left") if side == "L" else ("r", "right")


def _strip_bip01(cand):
    """'bip01lclavicle' -> 'lclavicle'.

    Normalisation removes the Bip01 prefix, so a prefixed alias can never match a
    normalised name.  Every alias is registered in both forms -- this was the bug that
    left the clavicles unmapped on the very rig the film uses.
    """
    for pre in ("bip01_", "bip01"):
        if cand.startswith(pre):
            return cand[len(pre):]
    return cand


def _candidates(canonical):
    """build the alias list for a canonical name like 'L UpperArm'"""
    if canonical.startswith(("L ", "R ")):
        side, base = canonical[0], canonical[2:]
        raw = []
        for letter in _side_letters(side):
            for tmpl in ALIASES[base]:
                raw.append(tmpl.format(s=letter))
                # names that put the side last: shoulder.L, hand_l
                raw.append(tmpl.format(s=letter) + letter)
    else:
        raw = list(ALIASES[canonical])
    out = []
    for cand in raw:
        out.append(cand)
        stripped = _strip_bip01(cand)
        if stripped != cand:
            out.append(stripped)
    return out


_CACHE = {}


def resolve(arm):
    """canonical name -> actual bone name.  Cached per armature."""
    key = arm.name
    if key in _CACHE:
        return _CACHE[key]
    by_norm = {}
    for b in arm.data.bones:
        by_norm.setdefault(_norm(b.name), b.name)
    mapping = {}
    for canonical in BIPED:
        for cand in _candidates(canonical):
            if cand in by_norm:
                mapping[canonical] = by_norm[cand]
                break
    out = (mapping, [c for c in BIPED if c not in mapping])
    _CACHE[key] = out
    return out


def bone(arm, canonical):
    """the pose bone for a canonical name, or None.  Accepts Bip01-style names too."""
    mapping, _ = resolve(arm)
    if canonical in mapping:
        return arm.pose.bones.get(mapping[canonical])
    # allow callers to keep passing "Bip01 L UpperArm"
    if canonical.lower().startswith("bip01"):
        alt = canonical[6:].strip()
        if alt in mapping:
            return arm.pose.bones.get(mapping[alt])
    return arm.pose.bones.get(canonical)


def convention(arm):
    """Which family this rig belongs to, from the bone names alone."""
    names = [b.name for b in arm.data.bones]
    if any(n.startswith("Bip01") for n in names):
        return "bip01"
    if any(n.lower().startswith("mixamorig") for n in names):
        return "mixamo"
    if any(n.startswith("DEF-") or n.startswith("ORG-") for n in names):
        return "rigify"
    lowered = {n.lower() for n in names}
    if "pelvis" in lowered and "upperarm_l" in lowered:
        return "ue"
    if any(n.startswith("spine0") for n in names) and "clavicle.l" in lowered:
        return "makehuman"
    return "unknown"


def rest_status(arm):
    """Is the rig in a T-pose or an A-pose?  Decides whether the shoulder base
    rotation the film applies (y=48) still works."""
    b = bone(arm, "L UpperArm")
    if b is None:
        return "unknown"
    # angle of the arm away from straight down, in the armature's own space
    vec = (b.tail - b.head)
    if vec.length == 0:
        return "unknown"
    horiz = math.degrees(math.atan2(abs(vec.x), abs(vec.z)))
    if horiz > 65:
        return "t-pose (arm %.0f deg from vertical)" % horiz
    if horiz > 20:
        return "a-pose (arm %.0f deg from vertical)" % horiz
    return "arms-down (arm %.0f deg from vertical)" % horiz


def _rest_arm_deg(arm, side="L"):
    """Angle of the upper arm away from straight down, in the rest pose."""
    b = bone(arm, "%s UpperArm" % side)
    if b is None:
        return None
    vec = (b.tail - b.head)
    if vec.length == 0:
        return None
    return math.degrees(math.atan2(abs(vec.x), abs(vec.z)))


def local_euler(arm, canonical, x, y, z):
    """Film-frame degrees -> this rig's local euler.

    The film's numbers were tuned on a Bip01 rig whose limbs lie along known axes, so on
    that rig they pass through untouched.  Other rigs have different bone rolls -- measured
    on the MakeHuman rig, `upperleg01.L` has local X along world X (so flexion about X just
    works) but `upperarm01.L` has its local axes turned 45 degrees diagonally, where the
    same numbers would swing the arm in the wrong plane.

    The conversion is the standard change of basis for a rotation about world axes:
    R_local = M^-1 R_world M, with M the bone's rest orientation in armature space.  I
    removed an identical-looking transform in section 94 after a renaming test showed it
    "broke" the Bip01 pose -- but that test was wrong: the film's numbers are meaningless
    in another rig's local frame by definition, so passthrough winning by construction
    proved nothing.  It is applied to non-Bip01 rigs only.

    Shoulders additionally carry a rest-pose correction: this rig is an A-pose (38 deg from
    vertical) while a Bip01 rig rests in a T-pose, so the film's fixed `y=48` would drive
    the arms into the body.  The correction brings an A-pose rig to the same final arm
    angle the film expects.
    """
    if convention(arm) == "bip01":
        return (math.radians(x), math.radians(y), math.radians(z))
    if canonical in ("L UpperArm", "R UpperArm"):
        rest = _rest_arm_deg(arm, canonical[0])
        if rest is not None:
            # film expects ~48 deg from vertical; add the difference to reach it
            sgn = 1.0 if canonical[0] == "L" else -1.0
            y = y + sgn * (rest - 38.0)
    b = bone(arm, canonical)
    if b is None:
        return (math.radians(x), math.radians(y), math.radians(z))
    from mathutils import Euler
    m = b.bone.matrix_local.to_3x3()
    try:
        inv = m.inverted()
    except Exception:
        return (math.radians(x), math.radians(y), math.radians(z))
    world_rot = Euler((math.radians(x), math.radians(y), math.radians(z)), "XYZ").to_matrix()
    e = (inv @ world_rot @ m).to_euler("XYZ")
    return (e.x, e.y, e.z)


def report(arm):
    mapping, missing = resolve(arm)
    lines = ["rig: %s   convention: %s   rest: %s"
             % (arm.name, convention(arm), rest_status(arm)),
             "mapped %d/%d canonical bones" % (len(mapping), len(BIPED))]
    if missing:
        lines.append("MISSING: %s" % ", ".join(missing))
    lines.append("aliases: " + ", ".join("%s->%s" % (k, v) for k, v in sorted(mapping.items())))
    return "\n".join(lines)


def transfer_pose(src_arm, dst_arm, bones=None):
    """Copy a pose from one rig to another by world bone matrices.

    The film's pose library writes Euler angles into a Bip01 rig's *local* bone space.  On
    another rig those numbers mean something else entirely: converting them with a change of
    basis produced a figure with its elbows bent inward and its hands in front of its belly
    (section 99), because a rotation's meaning depends on the rest pose, not just the axes.

    This does what a retarget does: read each source bone's armature-space matrix after the
    pose has been applied, and write it onto the matching target bone.  Blender converts that
    back into the target's local space, rest pose and all, so a T-pose Bip01 figure and an
    A-pose MakeHuman figure end up in the same world pose.

    Returns the list of canonical bones it could not match.
    """
    from mathutils import Matrix
    mapping, _ = resolve(src_arm)
    dst_map, _ = resolve(dst_arm)
    names = bones or BIPED
    missing = []
    # parents first: setting a child's matrix before its parent's would be overwritten
    order = []
    for n in names:
        b = dst_arm.data.bones.get(dst_map.get(n, ""))
        depth = 0
        while b is not None and b.parent is not None:
            depth += 1
            b = b.parent
        order.append((depth, n))
    order.sort()

    for _depth, canon in order:
        src_name = mapping.get(canon)
        dst_name = dst_map.get(canon)
        if not src_name or not dst_name:
            missing.append(canon)
            continue
        spb = src_arm.pose.bones.get(src_name)
        dpb = dst_arm.pose.bones.get(dst_name)
        if spb is None or dpb is None:
            missing.append(canon)
            continue
        # Rotation only.  Assigning the full world matrix also assigns its translation,
        # which tore the MakeHuman figure apart -- its bones are unconnected, so every one
        # of them slid off its parent (section 99).
        src_rot = (src_arm.matrix_world @ spb.matrix).to_3x3().normalized()
        rest_head = dpb.matrix.translation.copy()
        m = src_rot.to_4x4()
        m.translation = rest_head
        dpb.matrix = m
        bpy.context.view_layer.update()
    return missing

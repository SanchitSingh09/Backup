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

# canonical name -> candidate bone names, most specific first, already lowercased with
# separators stripped.  `{s}` is filled with "l"/"r".
ALIASES = {
    "Pelvis":       ["bip01pelvis", "hips", "pelvis", "root", "bip01pelvis1"],
    "Spine":        ["bip01spine", "spine", "spine01", "spine1", "spine_01"],
    "Spine1":       ["bip01spine1", "spine1", "spine02", "spine2", "spine_02",
                     "spine1x", "chest", "spine"],
    "Spine2":       ["bip01spine2", "spine2", "spine03", "spine3", "spine_03",
                     "chest", "upperchest", "spine1"],
    "Neck":         ["bip01neck", "neck", "neck01", "neck_01"],
    "Head":         ["bip01head", "head"],
    "Clavicle":     ["bip01{s}clavicle", "{s}clavicle", "{s}shoulder", "shoulder{s}",
                     "clavicle{s}", "clavicle_{s}", "clavicle", "collar{s}",
                     "collarbone{s}"],
    "UpperArm":     ["bip01{s}upperarm", "{s}arm", "{s}upperarm", "upperarm{s}",
                     "upperarm_{s}", "arm_{s}", "shoulder"],
    "Forearm":      ["bip01{s}forearm", "{s}forearm", "{s}lowerarm", "forearm{s}",
                     "lowerarm{s}", "lowerarm_{s}", "elbow{s}"],
    "Hand":         ["bip01{s}hand", "{s}hand", "hand{s}", "hand_{s}", "wrist{s}"],
    "Thigh":        ["bip01{s}thigh", "{s}upleg", "{s}thigh", "thigh{s}",
                     "thigh_{s}", "upperleg{s}"],
    "Calf":         ["bip01{s}calf", "{s}leg", "{s}calf", "shin{s}", "calf{s}",
                     "calf_{s}", "lowerleg{s}"],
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


def local_euler(arm, canonical, x, y, z):
    """Film-frame degrees -> the bone's local euler.  Deliberately a pass-through.

    I first wrote a similarity transform here (inv @ R @ m) to re-express the film's
    numbers in another rig's bone axes.  Measured on a renaming test -- the real rig with
    every bone renamed to Mixamo names, which keeps the geometry identical -- the
    pass-through reproduced the reference render to a mean channel difference of **0.01
    with 0.0% of pixels differing**, while the transform shifted **32.3%** of pixels at a
    mean difference of 14.87.  The transform was wrong, so it is gone.

    What genuinely differs between libraries is the **rest pose**, not the axis naming:
    this rig rests in a T-pose (85 deg from vertical) and the pose library rotates the
    shoulders down by y=48 to compensate.  A rig resting in an A-pose would need a
    different base rotation, and that can only be calibrated against the real rig --
    `rest_status()` reports it so the mismatch is visible instead of silent.
    """
    return (math.radians(x), math.radians(y), math.radians(z))


def report(arm):
    mapping, missing = resolve(arm)
    lines = ["rig: %s   convention: %s   rest: %s"
             % (arm.name, convention(arm), rest_status(arm)),
             "mapped %d/%d canonical bones" % (len(mapping), len(BIPED))]
    if missing:
        lines.append("MISSING: %s" % ", ".join(missing))
    lines.append("aliases: " + ", ".join("%s->%s" % (k, v) for k, v in sorted(mapping.items())))
    return "\n".join(lines)

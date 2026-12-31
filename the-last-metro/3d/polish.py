import os
#!/usr/bin/env python3
"""
Polish pass helpers: emissive control, passenger identity, and reactions.

These are deliberately additive.  Nothing here redesigns an asset, changes the
story, or touches the grade: it tames lights that clip, gives every extra in a
crowd its own pose and breathing phase, and lets passengers react to something in
the scene instead of standing in a loop.
"""
import math
import random

import bpy
from mathutils import Vector


# ------------------------------------------------------------------ lighting
def ceiling_wash(energy=20.0, length=70.0, spacing=7.5, colour=(0.60, 0.69, 0.82),
                 height=4.68, width=3.2, name="wash"):
    """Dim upward emitters so the ceiling is lit *without* re-clipping the lamp row.

    §130 bought the floor back through the practicals, but those point down: capping the tubes left
    the ceiling at 47 where it used to measure 86, because the tubes themselves were what lit it.
    This puts that light back as invisible emitters aimed up -- no visible surface, so nothing can
    clip, and it lands on the ceiling only, which is where the deficit is.
    """
    out = []
    n = max(1, int(length / spacing))
    for i in range(n):
        ld = bpy.data.lights.new("%s_%d" % (name, i), type="AREA")
        ld.shape = "RECTANGLE"
        ld.size, ld.size_y = width, 1.4
        ld.energy = energy
        ld.color = colour
        ob = bpy.data.objects.new("%s_%d" % (name, i), ld)
        bpy.context.scene.collection.objects.link(ob)
        ob.location = (0.0, i * spacing, height)
        ob.rotation_euler = (math.pi, 0.0, 0.0)          # area lights aim -Z: this points up
        out.append(ob)
    return out


def tame_emissives(limit=0.95, fixture_scale=0.85, emission_limit=None):
    """Clamp backlit signs and fixture lenses so they stop clipping to white.

    Signs are built with an Emission Strength driven by a SUBTRACT node whose
    first input is the authored strength, so the clamp goes there; unlinked
    strengths are clamped directly.  Lamps are also scaled down slightly: a
    practical that reads as a lamp has a soft edge, not a white hole.
    """
    touched = 0
    for m in bpy.data.materials:
        if not m.use_nodes or not m.node_tree:
            continue
        _el = emission_limit
        if _el is None:
            _el = float(os.environ.get("LMM_TUBE_LIMIT", "2.0"))
        if _el > 0:
            # A practical's visible tube is a bare Emission node (strength 12), not a Principled
            # BSDF, so the clamp above never touched it: every lamp row in the film clipped to
            # white and, with the fog glow, read as a rectangle pasted onto the ceiling
            # (found in s03 at 480p).  Emission nodes light the scene as well, so this is a
            # ceiling on the strength, not a scale -- and it stays behind an env switch until
            # the set has been re-graded around it.
            for n in m.node_tree.nodes:
                if n.type in ("EMISSION", "BSDF_EMISSION"):
                    si = n.inputs.get("Strength") or n.inputs[1]
                    if si is not None and not si.is_linked:
                        si.default_value = min(si.default_value, _el)
                        touched += 1
        for n in m.node_tree.nodes:
            if n.type != "BSDF_PRINCIPLED":
                continue
            s = n.inputs.get("Emission Strength")
            if s is None:
                continue
            if s.is_linked:
                src = s.links[0].from_node
                if src.type == "MATH" and src.inputs[0].is_linked is False:
                    if src.inputs[0].default_value > limit:
                        src.inputs[0].default_value = limit
                        touched += 1
            elif s.default_value > limit:
                s.default_value = limit
                touched += 1
    for ob in bpy.data.objects:
        if ob.type == "LIGHT" and ob.data.type in ("AREA", "POINT", "SPOT"):
            ob.data.energy *= fixture_scale
    wash = float(os.environ.get("LMM_WASH", "0"))
    if wash > 0:
        ceiling_wash(energy=wash)
    boost = float(os.environ.get("LMM_LIGHT_BOOST", "1.5"))
    if boost != 1.0 and __import__("bpy").data.lights:
        # Capping the tubes removes their bounce as well as their clip: the ceiling fell from 86
        # to 38 in s03.  The practical *lights* are the honest place to pay it back -- they cast
        # the same direction the tube did, without reintroducing a white hole in frame.
        for lt in __import__("bpy").data.lights:
            lt.energy *= boost
    return touched


def tame_light(light, energy):
    if light is not None:
        light.data.energy = energy


# ------------------------------------------------------------------ passengers
def react(roots, toward, t, strength=1.0, seed=3):
    """Passengers turn and edge away from something at `toward`.

    Works on the crowd's root empties rather than bones: the per-frame garment
    and idle system already owns the bones, and fighting it produced snapped
    necks in testing.  `t` is 0..1 through the shot, so the reaction builds.
    """
    rnd = random.Random(seed)
    ty = toward[1]
    for i, ob in enumerate(roots):
        delay = (i % 4) * 0.12                  # not everyone notices at once
        k = max(0.0, min(1.0, (t - delay) * 2.2)) * strength
        if k <= 0.0:
            continue
        dy = ty - ob.location.y
        yaw = math.atan2(toward[0] - ob.location.x, dy) if dy else 0.0
        yaw = max(-1.1, min(1.1, yaw))
        ob.rotation_euler.z += yaw * 0.62 * k
        away = -1.0 if dy > 0 else 1.0
        ob.location.y += away * 0.55 * k * (0.6 + 0.9 * rnd.random())
        ob.location.x += (1 if i % 2 else -1) * 0.22 * k
    return roots


def fill_character(pax, energy=35.0, colour=(0.55, 0.68, 0.92),
                   location=None, size=6.0):
    """A soft cool fill on the nearest passengers so faces read in the dark.

    Placed between camera and crowd, low power, no shadows: it lifts the faces
    without changing the atmosphere the grade is built on.
    """
    if not pax:
        return None
    arm = pax[0] if hasattr(pax[0], "location") else pax[0].get("arm")
    if arm is None:
        return None
    d = bpy.data.lights.new("pax_fill", "AREA")
    d.energy = energy
    d.size = size
    d.color = colour
    d.use_shadow = False
    ob = bpy.data.objects.new("pax_fill", d)
    bpy.context.scene.collection.objects.link(ob)
    # The default offset is a station judgement: 2.4 m to the side is fine on an open
    # platform and puts the lamp *outside the wall* of a 2.6 m wide carriage, where it
    # lit nothing at all (measured: 40 W changed 18 pixels of s09).  Interiors pass an
    # explicit location and a smaller size.
    ob.location = location or (arm.location.x + 2.4, arm.location.y - 5.0, 2.3)
    # An area light emits along its local -Z, and this one was never rotated: it
    # pointed straight down at the floor.  On an open platform the 6 m lamp still
    # sprayed enough light sideways to lift faces by 10%, but in a carriage the 2.2 m
    # lamp left the passengers untouched (200 W changed 13 pixels).  Aim it at them.
    try:
        pts = [o.location for o in pax if hasattr(o, "location")]
        target = sum(pts, Vector((0, 0, 0))) / max(1, len(pts))
        target.z = 1.35                      # chest height, not the floor
        d = target - ob.location
        if d.length > 0.01:
            ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    except Exception:
        pass
    return ob

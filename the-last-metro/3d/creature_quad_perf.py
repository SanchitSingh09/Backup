#!/usr/bin/env python3
"""
Drop-in replacement for `creature_perf.Creature` that drives the *quadruped*.

`creature_perf.Creature` animates `creature_rigged_v2.glb`, the older rig with
spine_1..6, torso_1..3, arm chains and tentacle chains, by summing sines over its
bones.  That is a different animal from the finished asset: 25 bones, four legs,
IK foot plants, a gait that had to be fitted to what the legs can physically do.

This class keeps the same interface the film's shots use --
`Creature(location=, yaw=, scale=)`, `cre.perform(t, mode, reach=, rear=, snap=)`,
`cre.arm`, `cre.mesh`, `cre.clear()`, `cre.snap_to_floor()` -- and poses the
quadruped from a `motion_quad.Motion` instead.  The shots therefore do not have to
be re-written to get the new creature; what they *do* need is re-framing, because
the camera work was staged for a bigger, many-limbed animal.
"""
import math
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gait_quad as G            # noqa: E402
import motion_quad as M          # noqa: E402

# film modes -> (behaviour, seconds of that behaviour to build)
MODE_BEHAVIOUR = {
    "idle": ("idle", 12.0),
    "stalk": ("stalk", 14.0),
    "walk": ("walk", 14.0),
    "run": ("run", 10.0),
    "lunge": ("stalk", 13.0),      # the strike is blended in at the end
}

_CACHE = {}

# The film's shots were staged around creature_rigged_v2.glb, which measures
# 3.15 x 3.29 x 3.50 m.  The quadruped measures 0.88 x 0.98 x 0.53 m.  Matching
# body *length* (3.15 / 0.88 = 3.6) keeps it inside framings built for the old
# animal without turning a long low quadruped into a stubby giant -- matching its
# height instead would need 6.6x.  Override with LMM_QUAD_SCALE.
SCALE_MATCH = float(os.environ.get("LMM_QUAD_SCALE", "3.6"))


def _motion_for(mode, q):
    """one Motion per mode, reused across shots -- a build is not free"""
    key = (id(q), mode)
    if key in _CACHE:
        return _CACHE[key]
    name, dur = MODE_BEHAVIOUR.get(mode, MODE_BEHAVIOUR["idle"])
    script = [(name, dur, {})]
    if mode == "lunge":
        script = [(name, dur, {}), ("strike", 1.4, {})]
    m = M.Motion(q, script, tail_solve=False)
    _CACHE[key] = m
    return m


class Creature:
    """the quadruped, wearing the interface the film's shots already speak"""

    def __init__(self, location=(0, 0, 0), yaw=0.0, scale=1.0, name="Creature"):
        self.quad = G.Quad(location=location, yaw=yaw,
                           scale=scale * SCALE_MATCH, name=name)
        self.arm = self.quad.arm
        self.mesh = self.quad.mesh
        self.scale = scale * SCALE_MATCH
        self.base_z = location[2]
        # where a rim or key should aim: a quadruped's back, not the 1.9 m chest
        # height every shot in film4.py was written against.  0.53 m is the mesh's
        # own height, so 0.29 x scale lands just above the spine.
        self.rim_z = 0.29 * self.scale
        self._modes = {}
        self._t0 = {}

    # ---------------------------------------------------------- compatibility
    def clear(self):
        for pb in self.arm.pose.bones:
            pb.rotation_euler = (0, 0, 0)
            pb.location = (0, 0, 0)

    def rot(self, name, x=0.0, y=0.0, z=0.0):
        pb = self.arm.pose.bones.get(name)
        if pb:
            pb.rotation_euler = (x, y, z)

    def snap_to_floor(self, floor_z=None):
        """the gait already plants its feet; nothing to snap"""
        return

    def perform(self, t, mode="idle", reach=0.0, rear=0.0, snap=True):
        # The shots set cre.arm.location every frame, but Motion.apply() assigns
        # arm.location outright (the gait carries its own path), which teleported
        # the creature to the world origin -- the reason shot s05 rendered empty.
        # Keep the shot's ground placement and take only the body height from the
        # gait, which already scales with the instance.
        place = self.arm.location.copy()
        m = _motion_for(mode, self.quad)
        total = sum(d for _, d, _ in m.script)
        # lunge: drive the strike into the last part of the clip by `reach`
        tt = t % total
        if mode == "lunge" and reach > 0.0:
            strike_at = total - 1.4
            tt = strike_at + min(1.4, reach * 1.4)
        m.apply(tt)
        self.arm.location.x = place.x
        self.arm.location.y = place.y
        # Motion.apply() writes the gait's body height in *local* units straight
        # into arm.location.z, but the instance is scaled, so a mesh that should
        # stand at 0.9 m sat at 0.19 m and the animal sank 0.69 m into the floor --
        # a flat lump in s05 and entirely below the window sill in s10.
        # + 0.0556 is the mesh's own standing offset in local units (its claws sit
        # 5.6 cm below the body origin), measured from the evaluated mesh, so the
        # animal's feet land exactly on the floor level the shot asks for.
        self.arm.location.z = place.z + (self.arm.location.z + 0.0556) * self.scale
        bpy.context.view_layer.update()

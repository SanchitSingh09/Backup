#!/usr/bin/env python3
"""
Quadruped motion engine: the layer that turns a rig into something that looks
alive.  Supersedes the cyclic part of gait_quad.py, which was correct about foot
contact but robotic -- every cycle identical, no acceleration, no secondary motion.

What is different here
----------------------
**Phase runs on distance, not time.**  Each leg's cycle position advances by
`ds / cycle_distance`, not by `dt / period`.  Speed can then ramp up and down while
the feet go on planting exactly where they land, because a planted foot is a fixed
point in the world and stays one -- there is no separate "when do I lift" rule to
get out of step with the body.

**Planting is recorded, not predicted.**  Pass one integrates the whole timeline at
`dt` and records, for every foot, the world point of every plant and the sample it
happened at.  Pass two fills in the swing arcs between consecutive plant records.
Transitions therefore cannot desynchronise the feet: the records already exist.

**Secondary motion is simulated, not keyframed.**  The tail (6 segments), neck and
head carry damped springs driven by the body's own angular and vertical
acceleration, so they lag, overshoot and settle.  Breathing is a slow scale on the
chest with its own period, and the head scans at irregular intervals.

Behaviour segments
------------------
    ("walk", 3.0, dict(speed=0.37, cycle=0.29)),
    ("run",  2.0, dict(speed=0.93, cycle=0.54)),

with `speed`, `cycle` (distance per cycle), `duty`, `lift`, `crouch`, `sway`,
`yaw_rate`.  Parameters cross-fade over `blend` seconds at every boundary, and the
foot phases never reset, so walk-to-run is continuous rather than a cut.

    python3 3d/motion_quad.py --selftest
"""
import argparse
import math
import os
import random
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gait_quad as G                      # noqa: E402  (rig, IK, lunge keys)

LEGS = G.LEGS
GROUND = G.GROUND_LOCAL_Z
# The scan's belly sits 17 mm below the plane its soles rest on (mesh min z -0.267
# against soles at -0.250), so with the feet planted it is through the floor
# before any crouch is applied.  Riding the whole rig up by that depth fixes the
# belly but pushes every body height authored against the old ground plane out of
# place -- the landing forefoot came up 26 mm short and the strike sank 65 mm --
# so the crouches are fitted around it instead.  See section 50.
BELLY_DEPTH = 0.0
FWD = Vector((0.0, -1.0, 0.0))             # the creature faces -Y

BEHAVIOURS = {
    #                 speed  cycle  duty  lift  crouch sway  yaw    spine tail head
    "idle":  dict(speed=0.00, cycle=0.26, duty=0.74, lift=0.030, crouch=0.020,
                   bob=0.008,
                  sway=0.006, yaw_rate=0.0, spine=0.015, tail=0.030, head=0.030),
    "walk":  dict(speed=0.37, cycle=0.29, duty=0.66, lift=0.055, crouch=0.040,
                   bob=0.016,
                  sway=0.016, yaw_rate=0.0, spine=0.030, tail=0.060, head=0.045),
    "crawl": dict(speed=0.15, cycle=0.19, duty=0.80, lift=0.020, crouch=0.058,
                   bob=0.010,
                  sway=0.020, yaw_rate=0.0, spine=0.050, tail=0.035, head=0.030),
    "stalk": dict(speed=0.27, cycle=0.28, duty=0.74, lift=0.035, crouch=0.050,
                   bob=0.010,
                  sway=0.010, yaw_rate=0.0, spine=0.020, tail=0.050, head=0.040),
    "run":   dict(speed=0.93, cycle=0.54, duty=0.36, lift=0.115, crouch=0.045,
                   bob=0.018,
                  sway=0.018, yaw_rate=0.0, spine=0.070, tail=0.110, head=0.075),
    # a gather: one cycle of steps that travel nowhere, so every foot finishes
    # on its plant before a strike (without this the strike was blended into a
    # mid-stride pose and dragged planted feet 336 mm)
    "settle": dict(speed=0.00, cycle=0.055, duty=0.72, lift=0.022, crouch=0.022,
                   sway=0.004, yaw_rate=0.0, spine=0.05, tail=0.10, head=0.05,
                   settle_time=0.9),
    "turn":  dict(speed=0.00, cycle=0.048, duty=0.70, lift=0.040, crouch=0.045,
                   bob=0.012,
                  sway=0.016, yaw_rate=0.85, spine=0.030, tail=0.070, head=0.060),
}
OFFSETS = {"FL": 0.00, "HL": 0.27, "FR": 0.52, "HR": 0.79}

# all six behaviours, with the transitions happening inside the blend windows
SHOWCASE = [("idle", 1.6, {}),
            ("walk", 2.6, {}),
            ("run", 2.0, {}),
            ("turn", 1.8, {}),
            ("crawl", 2.0, {}),
            ("stalk", 2.6, {}),
            ("settle", 0.9, {}),
            ("strike", 1.4, {})]
STRIKE_BLEND = 0.35

PNAMES = ("speed", "cycle", "duty", "lift", "crouch", "sway", "yaw_rate",
          "spine", "tail", "head", "bob")
FITTED = {}            # behaviour -> (speed, cycle) that the legs can actually do
TURN_RADIUS = 0.30     # mean distance from the body centre out to the feet
MAX_CADENCE = 4.2      # cycles per second, an anatomical ceiling for these legs


def smooth(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3.0 - 2.0 * u)


class Spring:
    """critically-ish damped spring, for secondary motion that lags and settles"""
    __slots__ = ("x", "v", "k", "c")

    def __init__(self, k=60.0, c=None):
        self.x = 0.0
        self.v = 0.0
        self.k = k
        self.c = 2.0 * math.sqrt(k) * 0.55 if c is None else c

    def step(self, dt, target, drive=0.0):
        a = -self.k * (self.x - target) - self.c * self.v + drive
        self.v += a * dt
        self.x += self.v * dt
        return self.x


class Motion:
    @staticmethod
    def fit_cycles(q, limit=0.94, max_cadence=3.2):
        """shrink each behaviour's speed until its foot targets fit the leg chain

        The scan's legs are straight enough that this matters: FL reaches 0.452 m
        of chain over a 0.449 m hip-to-foot span, so a big stride simply does not
        reach.  Fitting here means the timeline is feasible by construction.
        """
        # hard cap per leg, from the triangle itself: a foot can travel this far
        # fore-aft before the hip-to-foot span passes the chain length
        budgets = {}
        for k in LEGS:
            sp = q.plant_local(k) - q.hip[k]
            L = q.reach[k]
            half = math.sqrt(max(0.0, L * L - sp.z * sp.z - sp.x * sp.x))
            budgets[k] = 2.0 * max(0.0, half - abs(sp.y))
        cap_stride = min(budgets.values())

        out = {}
        for nm, b in BEHAVIOURS.items():
            # In this engine the cycle IS the stride: the foot travels
            # duty*cycle through the body during stance.  Fitting `speed` instead
            # changed nothing about reach and the feet floated 122 mm.
            cyc = b["cycle"]
            if b["speed"] < 1e-6 and b.get("yaw_rate"):
                # a pivot's stride is an arc length; taking it from the strain
                # fit collapsed it to 9 mm and made the legs wrap 28 times a
                # second.  One step per ~0.9 rad instead.
                out[nm] = (0.0, max(0.06, abs(b["yaw_rate"]) * TURN_RADIUS / 3.0))
                continue
            for _ in range(14):
                q.g = dict(b)
                q.g.update(yaw_rate=b.get("yaw_rate", 0.0), toe=-0.2,
                           phase=dict(OFFSETS), cadence=b["cycle"])
                q.g["cycle"] = cyc
                # strain() divides by cadence to get a stride, so hand it a
                # synthetic cadence that reproduces this cycle at this speed
                q.g["cadence"] = 1.0
                # stance sweep = speed*duty*cadence; with cadence 1 that is
                # duty*cycle only if speed == cycle (it was cyc*duty, which
                # under-checked the sweep by a factor of the duty factor)
                q.g["speed"] = cyc
                if q.strain() <= limit or cyc <= 0.01:
                    break
                cyc *= 0.88
            # the synthetic strain check is permissive about where the foot is
            # in the stride; this cap is not
            # a planted foot sits at the front of the sweep and ends at the back,
            # so its excursion from the neutral stance is the whole sweep, not
            # half of it; 0.9 of the budget left the run at strain 1.00 with the
            # soles sliding 144 mm
            cyc = min(cyc, 0.75 * cap_stride / max(1e-3, b["duty"]))
            sp = b["speed"]
            cad = sp / max(1e-4, cyc)
            if cad > max_cadence:                 # legs cannot cycle that fast
                sp = max_cadence * cyc
            out[nm] = (sp, cyc)
        q.g = dict(G.GAITS["walk"])
        return out

    def __init__(self, q, script, dt=1.0 / 240.0, seed=7, tail_solve=True):
        self.q = q
        self.tail_solve = tail_solve
        self.script = script
        self.dt = dt
        self.rng = random.Random(seed)
        self.blend = 0.45
        if not FITTED:
            FITTED.update(Motion.fit_cycles(q))
        self.n = int(round(sum(s[1] for s in script) / dt)) + 2
        self.t = [i * dt for i in range(self.n)]
        self.name = []
        for nm, dur, par in script:
            self.name += [nm] * int(round(dur / dt))
        self.name += [script[-1][0]] * (self.n - len(self.name))
        self.build()

    # ------------------------------------------------------------- parameters
    def _fitted(self, nm):
        sp, cyc = FITTED.get(nm, (None, None))
        b = dict(BEHAVIOURS.get(nm, BEHAVIOURS["walk"]))
        if sp is not None:
            b["speed"], b["cycle"] = sp, cyc
        return b

    def params(self, i):
        """behaviour parameters at sample i, cross-faded across boundaries"""
        nm = self.name[i]
        base = self._fitted(nm)
        for s in self.script:
            if s[0] == nm:
                base.update({k: v for k, v in s[2].items() if k not in ("speed", "cycle")})
                break
        # find how far we are from the nearest boundary, in seconds
        t = self.t[i]
        acc = 0.0
        for k, (nmk, dur, par) in enumerate(self.script):
            if t <= acc + dur or k == len(self.script) - 1:
                local = t - acc
                prevnm = self.script[k - 1][0] if k > 0 else nmk
                prevpar = self._fitted(prevnm)
                if k > 0:
                    prevpar.update({q2: v for q2, v in self.script[k - 1][2].items()
                                    if q2 not in ("speed", "cycle")})
                if local < self.blend and k > 0:
                    u = smooth(local / self.blend)
                    return {p: prevpar.get(p, 0.0) + (base.get(p, 0.0) - prevpar.get(p, 0.0)) * u
                for p in PNAMES}
                nxt = self.script[k + 1] if k + 1 < len(self.script) else None
                if nxt and (acc + dur - t) < self.blend:
                    np = self._fitted(nxt[0])
                    np.update({q2: v for q2, v in nxt[2].items()
                               if q2 not in ("speed", "cycle")})
                    u = smooth(1.0 - (acc + dur - t) / self.blend)
                    return {p: base.get(p, 0.0) + (np.get(p, 0.0) - base.get(p, 0.0)) * u
                for p in PNAMES}
                return base
            acc += dur
        return base

    # ---------------------------------------------------------------- build
    def build(self):
        q, dt, n = self.q, self.dt, self.n
        self.P = [Vector((0, 0, 0))] * n
        self.yaw = [0.0] * n
        self.phase = {k: [0.0] * n for k in LEGS}
        self.par = [None] * n
        pos = Vector((0.0, 0.0, 0.0))
        yaw = 0.0
        ph = dict.fromkeys(LEGS, 0.0)
        self.plant = {k: [] for k in LEGS}         # (sample, world Vector)
        for i in range(n):
            p = dict(self.params(i))
            self.par[i] = p
            # the body is not a rigid block on rails: it rises on each step and
            # rolls toward the supporting side.  Without this every behaviour
            # rendered to the same silhouette (checked, not assumed).
            # Body bob and lateral sway.  These were switched off until the
            # stance was tucked (section 42) because the whole reach budget was
            # 10-25 mm.  The dip is one-sided -- down from nominal, never up -- so
            # it brings the hip toward the planted foot and costs no reach at all;
            # only the lateral sway has to fit inside the budget.
            ph_b = ph["FL"] * 2.0 * math.pi
            body_z = (-GROUND + BELLY_DEPTH - p["crouch"]
                      - p.get("bob", 0.0) * (0.5 + 0.5 * math.sin(2.0 * ph_b + 0.4)))
            side = p.get("sway", 0.0) * math.sin(ph_b + 1.1)
            self.P[i] = Vector((pos.x + side * math.cos(yaw),
                                pos.y - side * math.sin(yaw), body_z))
            self.yaw[i] = yaw
            for k in LEGS:
                self.phase[k][i] = ph[k]
            # advance
            ds = p["speed"] * dt
            # a pivot has to step: driving the phase from speed alone left the
            # turn frozen mid-stride with the legs winding up (107 mm float)
            if p["yaw_rate"]:
                ds = max(ds, abs(p["yaw_rate"]) * dt * TURN_RADIUS)
            if p.get("settle_time"):
                # step in place: phase driven by time, not by distance, so one
                # full cycle's worth of steps lands every foot on its plant
                ds = p["cycle"] * dt / max(1e-4, p["settle_time"])
            if ds > 1e-9:
                pos += ds * (Matrix.Rotation(yaw, 3, "Z") @ FWD)
            yaw += p["yaw_rate"] * dt
            for k in LEGS:
                before = ph[k]
                # no leg cycles faster than this, whatever the parameters say
                step = min(ds / max(1e-4, p["cycle"]), MAX_CADENCE * dt)
                ph[k] += step
                if math.floor(ph[k]) > math.floor(before):
                    self.plant[k].append((i, self.plant_point(k, i)))
            self.yaw[i] = yaw

        i_start = next((i for i in range(n) if self.par[i]["speed"] > 1e-6
                        or abs(self.par[i].get("yaw_rate", 0.0)) > 1e-6), 0)

        # swing arcs between consecutive plant records (pass two)
        self.target = {k: [Vector((0, 0, 0))] * n for k in LEGS}
        # ground truth for contact, recorded where the decision is made rather
        # than inferred later from the phase (which is wrong through a suspension)
        self.grounded = {k: [True] * n for k in LEGS}
        for k in LEGS:
            recs = self.plant[k]
            if len(recs) < 2:
                # nothing moved: every frame sits on its first plant
                p0 = recs[0][1] if recs else self.plant_point(k, 0)
                for i in range(n):
                    self.target[k][i] = self.to_body(k, i, p0)
                continue
            # Seed a plant at the moment the animal first moves.  Without it the
            # interval from the idle to the first real plant is not a cycle, and
            # the foot teleported to that plant in one frame (119 mm of slide).
            if recs and recs[0][0] > i_start:
                recs.insert(0, (i_start, self.plant_point(k, i_start)))

            # before the first recorded plant the foot has not stepped yet, so it
            # must sit where it started.  Falling through to the first plant put
            # the idle foot 208 mm forward of itself (56 mm of float, all four
            # feet, and a bogus strain of 1.17)
            i0 = recs[0][0]
            if i0 > 0:
                p0 = self.plant_point(k, 0)
                for i in range(i0):
                    self.target[k][i] = self.to_body(k, i, p0)
                    self.grounded[k][i] = True
            for i in range(i0, n):
                fr = self.phase[k][i] % 1.0
                j = 0
                for m in range(len(recs) - 1):
                    if recs[m][0] <= i < recs[m + 1][0]:
                        j = m
                        break
                else:
                    j = len(recs) - 2 if i >= recs[-2][0] else 0
                A = recs[j][1]
                B = recs[j + 1][1]
                iA, iB = recs[j][0], recs[j + 1][0]
                duty = self.par[i]["duty"]
                span = max(1, iB - iA)
                u = (i - iA) / span
                if u <= duty:
                    world = A                      # planted: dead still
                    self.grounded[k][i] = True
                else:
                    self.grounded[k][i] = False
                    s = smooth((u - duty) / max(1e-4, 1.0 - duty))
                    world = A.lerp(B, s)
                    world.z += self.par[i]["lift"] * math.sin(math.pi * s)
                self.target[k][i] = self.to_body(k, i, world)

        self.build_secondary()
        # The tail contact solve costs about five minutes per build.  That is
        # fine once for a showcase; it is not fine per shot when a film
        # instantiates a creature twenty-two times, so it can be skipped.
        if getattr(self, "tail_solve", True):
            self.clear_tail()
        # clear_floor() removed: the model's belly sits 17 mm below its own soles
        # at rest, so no lift can clear it, and every attempt floated the feet
        # instead.  The crouch and bob are tuned at source instead.

    def clear_tail(self, clearance=0.002, iters=5, window=11):
        """let the tail rest on the floor instead of sinking through it.

        The scan's tail hangs, so at any crouch its underside is below the floor
        plane -- 73 mm at the crawl.  A real tail does not sink; it bends where it
        meets the ground.  So measure the underside, and rotate the two tail bones
        up by however much that sample needs.  Measured response is 0.116 m of
        lift per radian on both bones, so the solve converges in three passes.
        Nothing is applied where the tail already clears.
        """
        self.tail_lift = np.zeros(self.n)
        slope = 0.116
        for it in range(iters):
            need = np.zeros(self.n)
            # every second sample: the mesh evaluation is what makes this slow,
            # and the result is smoothed over eleven samples anyway, so the odd
            # ones are interpolated.  Halves the cost of every build.
            # alternate the offset each pass so both half-resolutions are
            # measured directly -- a fixed stride left the odd frames under-lifted
            # full resolution.  A half-rate solve plateaus at -26 mm: the
            # smoothing plus the skipped frames leave peaks under-lifted no
            # matter how many passes run.  Correct beats fast here -- the cost is
            # about five minutes per Motion build.
            idx = list(range(self.n))
            if idx[-1] != self.n - 1:
                idx.append(self.n - 1)
            mask = self._tail_mask()
            mw = np.array(self.q.mesh.matrix_world)
            for i in idx:
                self.apply(i * self.dt + 1e-6)
                bpy.context.view_layer.update()
                dg = bpy.context.evaluated_depsgraph_get()
                ode = self.q.mesh.evaluated_get(dg)
                dme = ode.to_mesh()
                co = np.empty(len(dme.vertices) * 3)
                dme.vertices.foreach_get("co", co)
                z = (co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3])[:, 2]
                need[i] = max(0.0, clearance - float(z[mask].min()))
                ode.to_mesh_clear()
            if idx[1] - idx[0] > 1:
                # conservative, not average: the larger neighbour covers the
                # skipped sample rather than modelling it away
                for k in range(1, self.n, idx[1] - idx[0]):
                    need[k] = max(need[k - 1], need[min(k + 1, self.n - 1)])
            # no early exit: a pass only measures half the samples, so a clear
            # pass proves nothing about the other half (that bug read -51 mm)
            step = np.minimum(need / slope, 0.32)
            k = np.ones(window) / window
            step = np.convolve(np.pad(step, window // 2, mode="edge"), k, mode="same")
            self.tail_lift += step[window // 2:-(window // 2)]

    def _tail_mask(self):
        if getattr(self, "_tmask", None) is None:
            me = self.q.mesh.data
            gn = [g.name for g in self.q.mesh.vertex_groups]
            dom = np.full(len(me.vertices), -1)
            for v in me.vertices:
                if v.groups:
                    dom[v.index] = max(v.groups, key=lambda g: g.weight).group
            self._tmask = np.array([gn[d].startswith("tail") if d >= 0 else False
                                    for d in dom])
        return self._tmask

    def clear_floor(self, clearance=0.004, window=9, margin=0.98):
        """lift the body only as far as the mesh and the legs both allow.

        Lifting to clear the belly outright floated the planted feet 86 mm: an IK
        target a leg cannot reach leaves the foot in the air.  So the lift is
        capped analytically.  For a planted foot the hip can rise until the hip-to
        target distance equals the chain length, and that height is a closed form:

            delta_max = d.z + sqrt(R^2 - d.x^2 - d.y^2)

        with d the hip-to-target vector and R the chain length.  Take the smallest
        cap over the planted feet, lift by the belly deficit or the cap, whichever
        is smaller, and smooth it so the ride is a swell rather than a pop.
        """
        lift = np.zeros(self.n)
        caps = np.full(self.n, np.inf)
        needs = np.zeros(self.n)
        for i in range(self.n):
            self.apply(i * self.dt + 1e-6)
            bpy.context.view_layer.update()
            dg = bpy.context.evaluated_depsgraph_get()
            ode = self.q.mesh.evaluated_get(dg)
            dme = ode.to_mesh()
            co = np.empty(len(dme.vertices) * 3)
            dme.vertices.foreach_get("co", co)
            mw = np.array(self.q.mesh.matrix_world)
            zmin = (co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3])[:, 2].min()
            ode.to_mesh_clear()
            need = max(0.0, clearance - float(zmin))

            cap = 1e9
            mwq = self.q.arm.matrix_world
            for k in LEGS:
                if not self.grounded[k][i]:
                    continue
                hip_w = mwq @ self.q.hip[k]
                tgt_w = mwq @ self.target[k][i]
                d = tgt_w - hip_w
                h2 = d.x * d.x + d.y * d.y
                R = self.q.reach[k] * self.q.scale * margin
                cap = min(cap, d.z + math.sqrt(max(0.0, R * R - h2)))
            caps[i] = max(0.0, cap)
            needs[i] = need

        # during flight no foot is planted, so nothing caps the lift there -- and a
        # big lift in flight carries into the stance that follows and floats it.
        # Cap every sample by the tightest neighbouring stance constraint.
        caps = np.where(np.isfinite(caps), caps, np.inf)
        pad = np.pad(caps, 12, mode="edge")
        caps = np.array([pad[j:j + 25].min() for j in range(len(caps))])
        lift = np.minimum(needs, caps)

        k = np.ones(window) / window
        sm = np.convolve(np.pad(lift, window // 2, mode="edge"), k, mode="same")
        sm = sm[window // 2:-(window // 2)]
        # smoothing can push a sample past its own cap; clamp back
        sm = np.minimum(sm, lift * 1.5 + 0.002)
        for i in range(self.n):
            self.P[i].z += float(sm[i])
        self.clear_lift = [self.P[i].z for i in range(self.n)]

    def plant_point(self, k, i):
        """where foot k meets the floor, given the body pose at sample i"""
        P, yaw = self.P[i], self.yaw[i]
        r = self.q.foot_xy(k)
        off = Matrix.Rotation(yaw, 3, "Z") @ Vector((r.x, r.y, 0.0))
        return Vector((P.x + off.x, P.y + off.y, 0.0))

    def to_body(self, k, i, world):
        P, yaw = self.P[i], self.yaw[i]
        d = Matrix.Rotation(-yaw, 3, "Z") @ Vector((world.x - P.x, world.y - P.y, 0.0))
        return Vector((d.x, d.y, world.z - P.z))

    # --------------------------------------------------------- secondary motion
    def build_secondary(self):
        """springs for the tail chain, neck and head, driven by body acceleration"""
        dt, n = self.dt, self.n
        self.tail_s = [Spring(90.0 / (1.0 + 0.35 * j)) for j in range(6)]
        self.tail_x = [Spring(70.0 / (1.0 + 0.35 * j)) for j in range(6)]
        self.neck = Spring(40.0)
        self.head = Spring(55.0)
        self.breath = [0.0] * n
        self.tailz = [[0.0] * n for _ in range(6)]
        self.tailx = [[0.0] * n for _ in range(6)]
        self.neckv = [0.0] * n
        self.headv = [0.0] * n
        self.lean = [0.0] * n
        prev_v = 0.0
        for i in range(1, n):
            p = self.par[i]
            # Body velocity and acceleration from the intended motion, smoothed
            # before differencing.  The intended speed can still step by 0.081
            # m/s in one sample at a behaviour boundary, which differentiates to
            # 19.5 m/s^2 and pitched the skull 208 mm under the floor for a
            # frame.  A body of this size cannot jerk, so the drive is low-passed
            # with a ~90 ms constant and nothing downstream sees the step.
            a = min(1.0, dt / 0.09)
            v = prev_v + (p["speed"] - prev_v) * a
            acc = (v - prev_v) / dt
            prev_v = v
            lyaw = getattr(self, "_lyaw", p["yaw_rate"])
            yaw_rate = lyaw + (p["yaw_rate"] - lyaw) * a
            dyaw = (yaw_rate - getattr(self, "_lyaw", yaw_rate)) / dt
            self._lyaw = yaw_rate
            # the drive: what the body does to the things hanging off it
            # a one-sample spike in acc or dyaw throws the whole tail; these
            # bounds are far outside anything a body of this size can do
            acc = max(-25.0, min(25.0, acc))
            dyaw = max(-30.0, min(30.0, dyaw))
            drive = -acc * 0.55 - dyaw * 0.22
            tgt = -yaw_rate * 0.30 + p["tail"] * math.sin(i * dt * 2.3)
            for j in range(6):
                parent = self.tail_s[j - 1].x * 0.55 if j else tgt
                d = drive * (1.0 if j == 0 else 0.45)
                self.tailz[j][i] = max(-0.7, min(0.7, self.tail_s[j].step(dt, parent * 0.7, d)))
                self.tailx[j][i] = self.tail_x[j].step(
                    dt, (self.tail_x[j - 1].x * 0.5 if j else 0.0), -acc * 0.25)
            # neck and head: lag the body, and counter-pitch to keep the head level
            self.neckv[i] = self.neck.step(dt, -acc * 0.06, -acc * 0.30)
            self.headv[i] = self.head.step(dt, self.neckv[i] * 0.35, -acc * 0.18)
            self.lean[i] = max(-0.35, min(0.35, -acc * 0.02))
            self.breath[i] = math.sin(i * dt * 1.85) * 0.5 + 0.5

    # ------------------------------------------------------------- evaluation
    def sample(self, t):
        f = min(max(t / self.dt, 0.0), self.n - 1.001)
        i = int(f)
        return i, f - i

    def strike_local(self, t):
        """seconds into the strike segment, or None outside it"""
        acc = 0.0
        for nm, dur, _ in self.script:
            if acc <= t < acc + dur:
                return (t - acc) if nm == "strike" else None
            acc += dur
        return None

    def strike_weight(self, t):
        """1 inside a strike segment, ramped over STRIKE_BLEND at each end"""
        acc = 0.0
        for nm, dur, _ in self.script:
            if acc <= t < acc + dur:
                if nm != "strike":
                    return 0.0
                local, left = t - acc, acc + dur - t
                return smooth(min(local, left) / STRIKE_BLEND + 0.5)
            acc += dur
        return 0.0

    def apply(self, t):
        q = self.q
        i, u = self.sample(t)
        j = min(i + 1, self.n - 1)
        P = self.P[i].lerp(self.P[j], u)
        yaw = self.yaw[i] + (self.yaw[j] - self.yaw[i]) * u
        p = self.par[i]
        q.arm.location = P
        q.arm.rotation_euler.z = yaw
        tgt = {k: self.target[k][i].lerp(self.target[k][j], u) for k in LEGS}

        # a strike is a scripted sequence, not a cycle: blend into it over
        # STRIKE_BLEND so the feet gather instead of cutting to a new pose
        w = self.strike_weight(t)
        head_extra = (0.0, 0.0, 0.0, 0.0)
        # (the strike's own planted feet are snapped inside lunge_state below)
        if w > 0.0:
            acc, start = 0.0, 0.0
            for nm, dur, _ in self.script:
                if nm == "strike":
                    start = acc
                    break
                acc += dur
            body, starget, head_extra, by, vz = G.lunge_state(q, max(0.0, t - start))
            for k in LEGS:
                tgt[k] = tgt[k].lerp(starget[k], w)
            P = P.lerp(P + body - Vector((0.0, 0.0, 0.0)), w * 0.0) + \
                Matrix.Rotation(yaw, 3, "Z") @ body * w
            P.z = self.P[i].z * (1.0 - w) + (body.z) * w
            q.arm.location = P
        for k in LEGS:
            q.ik[k].location = tgt[k]
            q.arm.pose.bones["leg_%s_3" % k].rotation_euler.x = 0.0

        # spine: gait sway plus the body's own lean against acceleration
        lean = self.lean[i]
        # (the loop variable must not be called w: it shadowed the strike blend
        # weight, which silently disabled the planting pass below and scaled the
        # strike's head angles by 0.6-1.0 instead of the blend)
        for si, nm in enumerate(("spine_1", "spine_2", "spine_3", "chest")):
            pb = q.arm.pose.bones.get(nm)
            if not pb:
                continue
            wt = 0.6 + 0.4 * si / 3.0
            pb.rotation_euler.x = lean * wt + p["spine"] * 0.3 * math.sin(t * 1.7 + si)
            pb.rotation_euler.z = p["spine"] * wt * math.sin(t * 2.1 - si * 0.8)
        # tail: simulated chain
        for ti, nm in enumerate(("tail_%d" % (ti + 1) for ti in range(6))):
            pb = q.arm.pose.bones.get(nm)
            if pb:
                pb.rotation_euler.z = self.tailz[ti][i]
                # the lift from clear_tail, ramped along the chain so the tail
                # bends rather than hinges at its root
                lift = getattr(self, "tail_lift", None)
                add = 0.0
                if lift is not None:
                    add = float(lift[min(i, self.n - 1)]) * (1.0 if ti == 0 else 0.6)
                pb.rotation_euler.x = self.tailx[ti][i] + add
        # Planted soles are snapped inside the strike only.  Here it fought the
        # bob: with the body dipping, a planted foot is out of reach, and the
        # correction walked the target down until the leg pointed at the floor.

        # neck and head, plus breathing on the chest
        nk = self.neckv[i] + head_extra[0] * w
        hd = self.headv[i] + head_extra[1] * w
        sk = head_extra[2] * w
        pb = q.arm.pose.bones.get("neck")
        if pb:
            pb.rotation_euler.x = nk
        pb = q.arm.pose.bones.get("head")
        if pb:
            pb.rotation_euler.x = hd
            pb.rotation_euler.z = self._look(t) * 0.6 * (1.0 - w)
        pb = q.arm.pose.bones.get("skull")
        if pb:
            pb.rotation_euler.x = sk
            pb.rotation_euler.z = self._look(t) * 0.4 * (1.0 - w)
        cb = q.arm.pose.bones.get("chest")
        if cb and self.breath:
            b = 1.0 + 0.018 * self.breath[i]
            cb.scale = (1.0, b, 1.0)
        bpy.context.view_layer.update()

    def _look(self, t):
        """head scanning: irregular intervals, ease in and out, with a hold"""
        k = int(t / 1.9)
        rng = random.Random(self.rng_seed_base() + k)
        target = rng.uniform(-0.22, 0.22)
        u = (t % 1.9) / 1.9
        # drift to the target over the first 40% of the interval, then hold
        return target * smooth(u / 0.4) if u < 0.4 else target

    def rng_seed_base(self):
        return getattr(self, "_sb", 11) or 11


def selftest():
    G.clear()
    q = G.Quad()
    script = [("idle", 1.2, {}), ("walk", 1.7, {}), ("run", 1.2, {}),
              ("turn", 1.2, {}), ("crawl", 1.2, {})]
    m = Motion(q, script)
    print("timeline %.1f s, %d samples" % (sum(s[1] for s in script), m.n))
    for k in LEGS:
        print("  %s plant events %d" % (k, len(m.plant[k])))
    return m


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        selftest()

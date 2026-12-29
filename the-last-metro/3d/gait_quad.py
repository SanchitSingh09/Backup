#!/usr/bin/env python3
"""
Gait engine for the quadruped rig: walk, stalk, crawl, run, turn, lunge.

The point of the whole file is one guarantee -- **a foot in stance does not move**.
It is not tuned towards that, it is built that way: each foot is driven by an IK
target that is computed to sit still in world space for the whole stance, so
sliding cannot creep in.  The body then moves under it, and the leg angles fall
out of the IK solve.

Working in body space
---------------------
The creature advances at `speed` (and turns at `yaw_rate`).  A foot that is
planted on the ground therefore appears to drift *backwards* through the body by
exactly the distance the body travelled since it was planted.  For a gait with
constant speed v and yaw rate w, the world displacement of the body during an
interval tau is

    D0(tau) = v * ( (1 - cos(w*tau)) / w ,  -sin(w*tau) / w , 0 )      (w != 0)
    D0(tau) = v * ( 0, -tau, 0 )                                       (w == 0)

(the body's forward is -Y in model space).  Un-rotating that by the yaw accumulated
over tau gives the stance target in armature space:

    plant(tau) = Rz(-w*tau) @ (plant_local - D0(tau))

Swing interpolates the foot from where the stance ended back to `plant_local`,
lifting on an arc.  Because both endpoints are computed from the same formula the
cycle is continuous: at the instant a foot lands it is exactly at plant_local,
which is where its next stance begins.

Verifying it
------------
`--verify` advances the armature along the gait's own motion and reads the deformed
contact point out of the evaluated depsgraph every frame, then reports the largest
distance a planted foot moved and the largest error against the floor.  The film
must move the creature at the gait's `speed`; if it moves it at another speed the
feet stay where they are and the creature visibly skates -- which is the correct
failure, and a visible one.

    export LD_LIBRARY_PATH=$PWD/3d/stublibs
    python3 3d/gait_quad.py --verify
    python3 3d/gait_quad.py --sheet creature_asset/_gait
"""
import argparse
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GLB = os.path.join(ROOT, "creature_asset/creature_rigged_quad.glb")

LEGS = ("FL", "FR", "HL", "HR")
# soles in model space, measured: all four contacts sit on this plane
GROUND_LOCAL_Z = -0.25
# forward is -Y (the head is at -Y), so "backward" -- the direction a planted foot
# drifts in body space -- is +Y
FWD = Vector((0.0, -1.0, 0.0))

GAITS = {
    # speed m/s, cadence s/cycle, duty = fraction of the cycle in stance
    "walk": dict(speed=0.50, cadence=0.85, duty=0.66, lift=0.055, sway=0.012,
                 phase={"FL": 0.00, "HL": 0.25, "FR": 0.50, "HR": 0.75},
                 spine=0.030, tail=0.090, head=0.050, crouch=0.090, toe=-0.22),
    # lateral sequence, small steps, body lowered: belly skims the floor
    "crawl": dict(speed=0.15, cadence=1.25, duty=0.80, lift=0.020, sway=0.008,
                  phase={"FL": 0.00, "HL": 0.25, "FR": 0.50, "HR": 0.75},
                  spine=0.050, tail=0.050, head=0.030, crouch=0.115, toe=-0.10),
    # slow, deliberate, head carried low and forward
    "stalk": dict(speed=0.28, cadence=1.05, duty=0.74, lift=0.035, sway=0.010,
                  phase={"FL": 0.00, "HL": 0.25, "FR": 0.50, "HR": 0.75},
                  spine=0.020, tail=0.070, head=0.040, crouch=0.105, toe=-0.18),
    # diagonal pairs, short duty: most of the cycle is airborne
    "run": dict(speed=1.80, cadence=0.58, duty=0.36, lift=0.115, sway=0.020,
                phase={"FL": 0.00, "HR": 0.08, "FR": 0.50, "HL": 0.58},
                spine=0.070, tail=0.160, head=0.090, crouch=0.070, toe=-0.30),
    # in place, stepping round: same machinery, v = 0 and yaw rate instead
    "turn": dict(speed=0.00, yaw_rate=0.85, cadence=1.00, duty=0.70, lift=0.040,
                 sway=0.014, phase={"FL": 0.00, "HL": 0.25, "FR": 0.50, "HR": 0.75},
                 spine=0.030, tail=0.100, head=0.060, crouch=0.095, toe=-0.20),
}


def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def D0(tau, speed, yaw_rate):
    """world displacement of the body over `tau` seconds of steady gait"""
    w = yaw_rate
    if abs(w) < 1e-6:
        return Vector((0.0, -speed * tau, 0.0))
    return Vector((speed * (1.0 - math.cos(w * tau)) / w,
                   -speed * math.sin(w * tau) / w, 0.0))


def ease(s):
    return s * s * (3.0 - 2.0 * s)


class Quad:
    """the rigged quadruped plus four world-locked foot targets"""

    def __init__(self, location=(0.0, 0.0, 0.25), yaw=0.0, scale=1.0,
                 glb=GLB, name="Creature"):
        bpy.ops.import_scene.gltf(filepath=glb)
        new = list(bpy.context.selected_objects)
        arm = [o for o in new if o.type == "ARMATURE"][0]
        mesh = [o for o in new if o.type == "MESH"][0]
        arm.name, mesh.name = name + "_rig", name
        arm.location = location
        arm.rotation_euler = (0.0, 0.0, yaw)
        arm.scale = (scale, scale, scale)
        self.arm, self.mesh, self.scale = arm, mesh, scale
        for pb in arm.pose.bones:
            pb.rotation_mode = "XYZ"
            pb.ik_stretch = 0.0

        # rest position of each foot, in armature space
        self.rest, self.hip, self.reach = {}, {}, {}
        for k in LEGS:
            self.rest[k] = arm.data.bones["leg_%s_2" % k].tail_local.copy()
            self.rest[k].z = GROUND_LOCAL_Z
            self.hip[k] = arm.data.bones["leg_%s_1" % k].head_local.copy()
            self.reach[k] = (arm.data.bones["leg_%s_1" % k].length
                             + arm.data.bones["leg_%s_2" % k].length)

        # one IK target per leg, parented to the armature so it rides with the
        # body; its local coordinates are therefore body-space target positions
        self.ik = {}
        for k in LEGS:
            e = bpy.data.objects.new("ik_%s" % k, None)
            e.empty_display_size = 0.02
            bpy.context.scene.collection.objects.link(e)
            e.parent = arm
            e.matrix_parent_inverse = Matrix.Identity(4)
            e.location = self.rest[k]
            pb = arm.pose.bones["leg_%s_2" % k]
            c = pb.constraints.new("IK")
            c.target = e
            c.chain_count = 2          # knee + hip; the toe rides along
            c.use_tail = True
            self.ik[k] = e

        self.set_gait("walk")

    # ------------------------------------------------------------------ gait
    def set_gait(self, name, **over):
        self.gait_name = name
        g = dict(GAITS[name])
        g.update(over)
        g.setdefault("yaw_rate", 0.0)
        self.g = g
        # the scan's legs are almost dead straight, so most gaits as first written
        # asked the feet to go further than the chain is long.  Fit on the way in:
        # every caller then gets a feasible gait and a speed that matches it.
        self.fit()
        return self.g

    @property
    def period(self):
        return self.g["cadence"]

    def body_delta(self, t):
        """how far the body moves off its nominal placement, in body axes

        The crouch, the sway and the bob all shift the body, and the foot targets
        are parented to the body -- so a bob of +/-13.8 mm moved every foot by the
        same 13.8 mm off the floor.  The delta is therefore carried explicitly and
        subtracted from the targets, which are otherwise defined against the floor.
        """
        g = self.g
        ph = t / g["cadence"] * math.tau
        return Vector((g["sway"] * math.sin(ph + 0.6), 0.0,
                       -g["crouch"] + g["lift"] * 0.25 * math.sin(2.0 * ph)))

    def foot_xy(self, k):
        """where foot k stands, horizontally.

        Not the scanned foot position: tucked toward the hip.  Measured in
        stance_study.py, the forelegs arrive at zero slack in the scan (FL spans
        0.452 m on a 0.452 m chain, FR is 3 mm past it), so a forefoot could not
        travel at all.  Tucking the forefeet 50 mm toward their hips buys about
        110 mm of stride; a bent knee joint on its own buys 9 mm, because the
        span is measured between the hip and the foot and moving the knee moves
        neither.  Tucking also *gives* the bent knee, since the IK then has to
        flex to reach a nearer point.
        """
        p = self.rest[k].copy()
        hip = self.hip[k]
        # bias the tuck rearward: the span shrinks by the same amount whichever
        # way the foot comes toward the hip, so take it out of the fore-aft
        # stance rather than out of the width, which is what reads head-on
        d = Vector(((p.x - hip.x) * TUCK_WIDTH, p.y - hip.y, 0.0))
        if d.length > 1e-6:
            d.normalize()
            p.x -= d.x * STANCE_TUCK.get(k, 0.0)
            p.y -= d.y * STANCE_TUCK.get(k, 0.0)
        return p

    def plant_local(self, k):
        """where foot k meets the ground, in armature space (uncrouched)"""
        p = self.foot_xy(k)
        p.z = GROUND_LOCAL_Z
        return p

    def plant(self, k, tau):
        """foot target in armature space for a foot `tau` seconds into stance"""
        w = self.g["yaw_rate"]
        R = Matrix.Rotation(-w * tau, 3, "Z")
        return R @ (self.plant_local(k) - D0(tau, self.g["speed"], w))

    def foot_target(self, k, t):
        """target for foot k at time t, plus whether it is in stance"""
        g = self.g
        T, duty = g["cadence"], g["duty"]
        p = (t / T + g["phase"][k]) % 1.0
        if p < duty:                                   # stance: planted
            return self.plant(k, p * T) - self.body_delta(t), True, 0.0
        s = (p - duty) / (1.0 - duty)                  # swing: return
        a = self.plant(k, duty * T)
        b = self.plant(k, 0.0)
        pos = a.lerp(b, ease(s))
        pos.z += g["lift"] * math.sin(math.pi * s)
        return pos - self.body_delta(t), False, s

    def pose(self, t, root=None, yaw=None):
        """set every bone and IK target for time t

        `root`/`yaw` are the armature's placement at this instant; the gait's own
        advance is *not* applied here -- the caller moves the creature.  If the
        caller advances it at the gait's speed the planted feet stand still in the
        world, which is the whole contract.
        """
        g = self.g
        if root is not None:
            self.arm.location = root
        if yaw is not None:
            self.arm.rotation_euler.z = yaw

        T = g["cadence"]
        ph = t / T * math.tau

        # body: crouch, sway and a small bob, applied along the creature's own
        # axes and then undone inside every foot target, so the feet stay on the floor
        delta = self.body_delta(t)
        base = Vector(self.arm.location)
        base += Matrix.Rotation(self.arm.rotation_euler.z, 3, "Z") @ delta
        self.arm.location = base

        for k in LEGS:
            pos, stance, s = self.foot_target(k, t)
            self.ik[k].location = pos
            # the toe bone is a child of the shin, so once the IK moves the shin
            # the toe's own axes point anywhere; rotating it produced claws that
            # lifted 70 mm off the floor.  It stays unrotated and the claws follow
            # the shin, which is what a toe does.  Contact is the ankle, which in
            # this scan sits at sole level (z = -0.25).
            self.arm.pose.bones["leg_%s_3" % k].rotation_euler.x = 0.0

        # spine, tail and head: counter-rotation against the stride, so the body
        # reads as driven by the legs rather than as a rigid box on four sticks
        for i, nm in enumerate(("spine_1", "spine_2", "spine_3", "chest")):
            u = i / 3.0
            pb = self.arm.pose.bones.get(nm)
            if pb:
                pb.rotation_euler.z = g["spine"] * (0.5 + u) * math.sin(ph - u * 1.7)
                pb.rotation_euler.x = -g["spine"] * 0.5 * math.sin(2 * ph - u * 2.2)
        for i, nm in enumerate(("neck", "head", "skull")):
            pb = self.arm.pose.bones.get(nm)
            if pb:
                pb.rotation_euler.z = g["head"] * (1 - i * 0.25) * math.sin(ph * 0.5 + 0.7)
                pb.rotation_euler.x = g["head"] * 0.4 * math.sin(ph * 0.5)
        for i, nm in enumerate(("tail_1", "tail_2")):
            pb = self.arm.pose.bones.get(nm)
            if pb:
                pb.rotation_euler.z = g["tail"] * math.sin(ph * 0.8 - i * 1.1)
                pb.rotation_euler.x = g["tail"] * 0.4 * math.sin(ph * 0.8 - i * 1.1 + 0.9)
        bpy.context.view_layer.update()

    def strain(self, samples=24):
        """worst hip->target distance over the cycle, as a fraction of leg length"""
        worst = 0.0
        T = self.g["cadence"]
        for k in LEGS:
            for i in range(samples):
                pos, _, _ = self.foot_target(k, T * i / samples)
                worst = max(worst, (pos - self.hip[k]).length / self.reach[k])
        return worst

    def fit(self, limit=0.93, tries=8):
        """shrink speed and yaw rate until every target is inside the leg's reach"""
        for _ in range(tries):
            r = self.strain()
            if r <= limit:
                return r
            scale = (limit / r) ** 1.6
            self.g["speed"] *= scale
            self.g["yaw_rate"] *= scale
            self.g["crouch"] = min(0.14, self.g["crouch"] * 1.08)
        return self.strain()

    # -------------------------------------------------------------- measuring
    def contact(self):
        """world position of each sole, from the evaluated rig (not from intent)"""
        bpy.context.view_layer.update()
        out = {}
        for k in LEGS:
            pb = self.arm.pose.bones["leg_%s_2" % k]   # ankle == sole in this scan
            out[k] = (self.arm.matrix_world @ pb.tail).copy()
        return out

    def advance(self, t):
        """where the armature must be at time t for the gait to be planted"""
        w = self.g["yaw_rate"]
        yaw0 = 0.0
        # integrate the body's own motion from zero
        # the caller only says where the creature stands on the floor; the crouch
        # is applied inside pose(), which is also where the body-space targets get
        # their `crouch` offset -- applying it in both places put the body 97 mm
        # too high and every foot 200 mm off the floor.
        d = D0(t, self.g["speed"], w)
        return Vector((0.0, 0.0, -GROUND_LOCAL_Z)) + d, yaw0 + w * t


# --------------------------------------------------------------------------- #
def verify(gaits, frames_per_cycle=48, verbose=False):
    """advance the creature at each gait's own speed and measure the feet"""
    clear()
    q = Quad()
    print("gait verification: armature advanced at each gait's own speed")
    print("  %-6s %-7s %-9s %-9s %-9s %-8s %-6s" %
          ("gait", "period", "max slide", "floor err", "swing low", "lift", "strain"))
    bad = []
    for name in gaits:
        g = q.set_gait(name)
        asked = GAITS[name]["speed"]
        strain = q.strain()
        if abs(g["speed"] - asked) > 1e-4 or abs(g["crouch"] - GAITS[name]["crouch"]) > 1e-4:
            print("  %-6s fit to the legs: speed %.2f -> %.2f m/s, crouch %.3f -> %.3f"
                  % (name, asked, g["speed"], GAITS[name]["crouch"], g["crouch"]))
        T = g["cadence"]
        n = frames_per_cycle
        tracks = {k: [] for k in LEGS}
        stance = {k: [] for k in LEGS}
        for f in range(n):
            t = T * f / n
            root, yaw = q.advance(t)
            q.pose(t, root=root, yaw=yaw)
            c = q.contact()
            for k in LEGS:
                tracks[k].append(c[k])
                stance[k].append(q.foot_target(k, t)[1])
        slide = 0.0
        floor = 0.0
        under = 1e9      # lowest a swinging foot goes: must not break the floor
        peak = 0.0       # how high it lifts
        for k in LEGS:
            for i in range(1, n):
                if stance[k][i] and stance[k][i - 1]:
                    d = (tracks[k][i] - tracks[k][i - 1])
                    slide = max(slide, math.hypot(d.x, d.y))
                    floor = max(floor, abs(tracks[k][i].z))
            for i in range(n):
                if not stance[k][i]:
                    under = min(under, tracks[k][i].z)
                    peak = max(peak, tracks[k][i].z)
        if verbose:
            for k in LEGS:
                st = [tracks[k][i] for i in range(n) if stance[k][i]]
                sw = [tracks[k][i] for i in range(n) if not stance[k][i]]
                print("     %s stance n=%2d  z %.1f..%.1f mm   swing min z %s"
                      % (k, len(st),
                         min(p.z for p in st) * 1000, max(p.z for p in st) * 1000,
                         ("%.1f mm" % (min(p.z for p in sw) * 1000)) if sw else "-"))
        ok = slide < 0.010 and floor < 0.010 and under > -0.002
        print("  %-6s %5.2fs  %6.1f mm  %6.1f mm  %6.1f mm  %5.1f mm  %5.2f  %s"
              % (name, T, slide * 1000, floor * 1000, under * 1000, peak * 1000,
                 strain, "" if ok else "<-- FAILS"))
        if not ok:
            bad.append(name)
    return bad


def sheet(outdir, gait="walk", n=6, res=420, lunge=False):
    """a few frames of one cycle, side on, with a floor grid to read plants off"""
    clear()
    q = Quad()
    g = q.set_gait(gait)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 14
    sc.cycles.device = "CPU"
    sc.render.resolution_x = res
    sc.render.resolution_y = int(res * 0.72)
    sc.world = bpy.data.worlds.new("w")
    sc.world.use_nodes = True
    bg = sc.world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.34, 0.37, 0.43, 1)
    bg.inputs[1].default_value = 1.6
    key = bpy.data.lights.new("k", "AREA")
    key.energy = 260.0
    key.size = 2.4
    ko = bpy.data.objects.new("k", key)
    sc.collection.objects.link(ko)
    ko.location = (1.6, -1.4, 2.2)
    ko.rotation_euler = (0.62, 0.0, 0.85)

    # floor with a 0.1 m checker so a sliding foot is obvious
    bpy.ops.mesh.primitive_plane_add(size=8, location=(0, 0, 0))
    fl = bpy.context.object
    m = bpy.data.materials.new("floor")
    m.use_nodes = True
    nt = m.node_tree
    tex = nt.nodes.new("ShaderNodeTexChecker")
    tex.inputs["Scale"].default_value = 16.0
    tex.inputs["Color1"].default_value = (0.30, 0.30, 0.32, 1)
    tex.inputs["Color2"].default_value = (0.16, 0.16, 0.18, 1)
    nt.links.new(tex.outputs["Color"], nt.nodes["Principled BSDF"].inputs["Base Color"])
    fl.data.materials.append(m)

    cd = bpy.data.cameras.new("c")
    cd.type = "ORTHO"
    cd.ortho_scale = 1.15
    cam = bpy.data.objects.new("c", cd)
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.location = Vector((2.3, -0.55, 0.34))

    os.makedirs(outdir, exist_ok=True)
    files = []
    for f in range(n):
        if lunge:
            t = LUNGE_T * f / (n - 1)
            lunge_pose(q, t)
        else:
            t = g["cadence"] * f / n
            root, yaw = q.advance(t)
            q.pose(t, root=root, yaw=yaw)
        # follow the creature: with a fixed camera the run simply walks out of
        # frame by the fourth frame and the cycle cannot be read
        look = Vector((q.arm.location.x, q.arm.location.y, 0.06))
        cam.location = look + Vector((2.3, -0.55, 0.34))
        cam.rotation_euler = (look - cam.location).to_track_quat("-Z", "Y").to_euler()
        fpath = os.path.join(outdir, "%s_%02d.png" % ("lunge" if lunge else gait, f))
        sc.render.filepath = fpath
        bpy.ops.render.render(write_still=True)
        files.append(fpath)
    return files


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("-v", "--verbose", action="store_true")
    ap.add_argument("--gaits", default=",".join(GAITS))
    ap.add_argument("--frames", type=int, default=48)
    ap.add_argument("--sheet", default=None)
    ap.add_argument("--verify-lunge", action="store_true")
    ap.add_argument("--sheet-lunge", default=None)
    a = ap.parse_args()
    names = a.gaits.split(",")
    if a.verify:
        bad = verify(names, frames_per_cycle=a.frames, verbose=a.verbose)
        print("\n%s" % ("ALL GAITS PLANTED" if not bad else "FAILED: " + ", ".join(bad)))
    if a.verify_lunge:
        clear()
        q = Quad()
        q.set_gait("walk")
        worst_on = worst_off = 0.0
        planted_frames = 0
        worst_reach = 0.0
        planted_strain = 0.0
        for f in range(57):
            t = LUNGE_T * f / 56
            lunge_pose(q, t)
            c = q.contact()
            for k in LEGS:
                _, _, _, on = _lerp_keys(LUNGE_KEYS[k], t)[1:]
                # compare in WORLD space: the target is a world point and the
                # hip was being taken in armature space, which inflated the strain
                tgt = q.ik[k].matrix_world.translation
                hipw = q.arm.matrix_world @ q.hip[k]
                worst_reach = max(worst_reach, (tgt - hipw).length / q.reach[k])
                # only count a foot as planted when BOTH bracketing keys are
                # planted; in between it is mid liftoff or touchdown by design
                if on >= 0.999:
                    planted_frames += 1
                    planted_strain = max(planted_strain, (tgt - hipw).length / q.reach[k])
                    worst_on = max(worst_on, abs(c[k].z))
                else:
                    worst_off = max(worst_off, abs(c[k].z))
        print("lunge: %.1f s, 57 frames" % LUNGE_T)
        print("  planted keys: worst |z| off the floor  %.1f mm  over %d foot-frames"
              % (worst_on * 1000, planted_frames))
        print("  airborne keys: highest foot           %.1f mm" % (worst_off * 1000))
        print("  worst hip->target strain              %.2f of leg length" % worst_reach)
        print("  strain while planted (must stay <1)   %.2f" % planted_strain)
    if a.sheet_lunge:
        sheet(a.sheet_lunge, n=6, lunge=True)
    if a.sheet:
        fs = sheet(a.sheet, gait=names[0])
        print("frames:", len(fs))


# --------------------------------------------------------------------------- #
# lunge / strike: not a cycle, so not part of the gait table
# --------------------------------------------------------------------------- #
# Measured axes, not assumed: on this rig a POSITIVE x rotation on neck/head/skull
# moves the snout forward and up (neck +0.4 gives dy -36 mm, dz +57 mm), and a
# negative one pulls it back and down.  The first version of this file used the
# negative sign for the strike, so the attack drove the head into the floor -- which
# is exactly what it looked like.
#
# Positions are body axes (x lateral, y backward-positive, z up), floor at
# GROUND_LOCAL_Z, times in seconds.  `vz` is the body's vertical offset from its
# nominal stand: it can only sit at or below 0 while feet are planted, because this
# animal's legs are 0.452 m (fore) and 0.295 m (hind) and dead straight at rest.
# stance refinement: how far each foot is tucked toward its hip (metres)
STANCE_TUCK = {"FL": 0.050, "FR": 0.050, "HL": 0.015, "HR": 0.015}
TUCK_WIDTH = 0.35      # share of the tuck taken out of the stance width

LUNGE_T = 1.40

# Deep enough that the knees keep a bend while feet are planted.  At a 0.94
# strain the two-bone chain is nearly straight, the IK solve is singular, and the
# soles floated 26 mm with the leg reporting only 90% extension.
# The drop here is limited to ~45 mm.  The scan's belly already sits 17 mm
# below the sole plane, so the old 112 mm coil put the underside 129 mm under
# the floor -- measured, not guessed.  A coil still reads at this depth because
# the chest is low and the haunches load visibly.
# The body must not translate while a foot is planted: the coil used to push off
# from 0.50 onwards with all four feet still down, which dragged every sole 60 mm
# through the floor.  Every translation below now starts after the feet that
# would resist it have left the ground.

LUNGE_BODY = [(0.00, 0.000, -0.030),   # settled
              (0.22, 0.030, -0.045),   # coil: weight back and down
              (0.58, 0.032, -0.047),   # hold until the feet leave (front 0.56, hind 0.58)
              (0.70, -0.055, -0.042),  # drive, airborne
              (0.86, -0.280, -0.036),  # surge and land
              (1.05, -0.280, -0.032),  # settle onto the forefeet
              (1.40, -0.280, -0.026)]

LUNGE_HEAD = [(0.00, 0.00, 0.00, 0.00),    # neck, head, skull
              (0.22, -0.30, -0.18, -0.10),  # draw back
              (0.50, -0.34, -0.20, -0.12),
              (0.62, 0.30, 0.16, 0.08),
              (0.84, 0.92, 0.56, 0.32),     # extended through the strike
              (1.05, 0.62, 0.38, 0.20),
              (1.40, 0.28, 0.16, 0.09)]

LUNGE_SPINE = [(0.00, 0.00), (0.22, 0.05), (0.50, 0.06),
               (0.62, 0.02), (0.84, -0.02), (1.05, -0.01), (1.40, 0.00)]

#            t     x       y       z      contacts
LUNGE_KEYS = {
    # front feet lift at 0.56 and land at 0.86; hind lift at 0.58, land at 1.02.
    # The windows overlap so the animal is briefly airborne, and every body
    # translation in LUNGE_BODY happens inside those windows.
    # FL lands 0.19 m ahead of its hip: 0.26 m was past this leg's reach at a
    # shallow coil, and the difference was a planted foot against one hanging up.
    "FL": [(0.00, 0.123, -0.445, 0.000, 1),
           (0.56, 0.123, -0.445, 0.000, 1),
           (0.68, 0.150, -0.505, 0.140, 0),
           (0.78, 0.165, -0.615, 0.090, 0),
           (0.86, 0.175, -0.680, 0.000, 1),
           (1.40, 0.175, -0.680, 0.000, 1)],
    "FR": [(0.00, 0.388, -0.266, 0.000, 1),
           (0.56, 0.388, -0.266, 0.000, 1),
           (0.68, 0.398, -0.350, 0.145, 0),
           (0.78, 0.408, -0.500, 0.095, 0),
           (0.86, 0.415, -0.590, 0.000, 1),
           (1.40, 0.415, -0.590, 0.000, 1)],
    # hind feet push the animal off, then leave the ground at 0.58
    "HL": [(0.00, -0.132, -0.045, 0.000, 1),
           (0.58, -0.132, -0.045, 0.000, 1),
           (0.70, -0.140, -0.090, 0.075, 0),
           (0.88, -0.146, -0.180, 0.065, 0),
           (1.02, -0.150, -0.235, 0.000, 1),
           (1.40, -0.150, -0.235, 0.000, 1)],
    "HR": [(0.00, 0.077, 0.135, 0.000, 1),
           (0.58, 0.077, 0.135, 0.000, 1),
           (0.70, 0.082, 0.090, 0.080, 0),
           (0.88, 0.088, 0.000, 0.070, 0),
           (1.02, 0.092, -0.055, 0.000, 1),
           (1.40, 0.092, -0.055, 0.000, 1)],
}

# The coil needs reach it no longer gets from sinking the body.  Tucking the feet
# toward their hips through the coil buys the same slack in the direction the
# legs can actually give it, and it is what a gathering animal does anyway.
LUNGE_TUCK = {"FL": (0.02, 0.123), "FR": (0.24, 0.388),
              "HL": (-0.14, -0.132), "HR": (-0.02, 0.077)}


LUNGE_KEYS_ORIG = {k: list(v) for k, v in LUNGE_KEYS.items()}


def _tuck_lunge_keys(tuck=0.018, unpull=0.012, per_leg=None):
    """rebuild the coil keys from the authored originals, so this is idempotent

    FR gets a larger tuck: its hip-to-foot span is the widest of the four
    (0.148 m of lateral offset), so it runs out of reach first -- measured at
    1.017 of leg length through the coil before this.
    """
    per_leg = per_leg or {"FR": 0.045}
    for k, (hx, fx) in LUNGE_TUCK.items():
        tuck = per_leg.get(k, tuck)
        rows = []
        for (t, x, y, z, on) in LUNGE_KEYS_ORIG[k]:
            if 0.10 <= t <= 0.66:
                x = x - math.copysign(tuck, fx - hx)
                y = y + unpull
            rows.append((t, x, y, z, on))
        LUNGE_KEYS[k] = rows


_tuck_lunge_keys()


def _lerp_keys(keys, t):
    if t <= keys[0][0]:
        return keys[0]
    for a, b in zip(keys, keys[1:]):
        if t <= b[0]:
            u = ease((t - a[0]) / max(1e-6, b[0] - a[0]))
            return tuple(a[i] + (b[i] - a[i]) * u for i in range(len(a)))
    return keys[-1]


def stance_shift(q, k):
    """how far the stance tuck moved foot k from where the scan put it"""
    f, r = q.foot_xy(k), q.rest[k]
    return (f.x - r.x, f.y - r.y)


def snap_feet(q, keys, iters=3, tol=0.0004):
    """drive planted soles onto the floor by correcting the IK target height

    The sole is the far end of the foot bone, so its height depends on how the
    knee happened to bend; a target at floor height does not put the sole there.
    Two or three passes converge to well under a millimetre.
    """
    err = {}
    for _ in range(iters):
        bpy.context.view_layer.update()
        c = q.contact()
        worst = 0.0
        for k in keys:
            e = c[k].z
            if abs(e) <= tol:
                continue
            # never snap a foot the chain cannot reach: the correction would be
            # applied again and again and pull the leg straight down through the
            # floor (measured: targets at -0.65 m, 812 mm of penetration)
            hipw = q.arm.matrix_world @ q.hip[k]
            if (q.ik[k].matrix_world.translation - hipw).length > 0.985 * q.reach[k]:
                continue
            # local z equals world z: the armature is only ever yawed
            q.ik[k].location.z -= max(-0.02, min(0.02, e))
            worst = max(worst, abs(e))
        err = {k: c[k].z for k in keys}
        if worst <= tol:
            break
    bpy.context.view_layer.update()
    return err


def lunge_state(q, t):
    """(body offset, {leg: target in body axes}, head angles) for a strike frame.

    Split out of lunge_pose so the motion engine can blend a strike against a
    walking gait instead of cutting to it.
    """
    by, vz = _lerp_keys([(k[0], k[1], k[2]) for k in LUNGE_BODY], t)[1:]
    targets = {}
    for k in LEGS:
        x, y, z, on = _lerp_keys(LUNGE_KEYS[k], t)[1:]
        # the stance was tucked toward the hips after these keys were authored,
        # so the whole strike has to move with it or the feet start 50 mm off
        dx, dy = stance_shift(q, k)
        targets[k] = Vector((x + dx, y - by + dy, GROUND_LOCAL_Z - vz + z))
    nk, hd, sk = _lerp_keys(LUNGE_HEAD, t)[1:]
    sx = _lerp_keys(LUNGE_SPINE, t)[1]
    return (Vector((0.0, by, -GROUND_LOCAL_Z + vz)), targets, (nk, hd, sk, sx),
            by, vz)


def lunge_pose(q, t, root=None, yaw=0.0, snap=True):
    """one frame of the strike"""
    base = Vector(root) if root is not None else Vector((0.0, 0.0, 0.0))
    arm = q.arm
    arm.rotation_euler.z = yaw
    by, vz = _lerp_keys([(k[0], k[1], k[2]) for k in LUNGE_BODY], t)[1:]
    arm.location = Vector((0.0, by, -GROUND_LOCAL_Z + vz)) + base

    for k in LEGS:
        x, y, z, on = _lerp_keys(LUNGE_KEYS[k], t)[1:]
        # the body moved by (by, vz) in body axes, so the floor moved the other
        # way through it; get this wrong and the feet float by the whole offset
        # (it was 402 mm on the first attempt)
        dx, dy = stance_shift(q, k)
        q.ik[k].location = Vector((x + dx, y - by + dy, GROUND_LOCAL_Z - vz + z))
        arm.pose.bones["leg_%s_3" % k].rotation_euler.x = 0.0

    nk, hd, sk = _lerp_keys(LUNGE_HEAD, t)[1:]
    for nm, ang in (("neck", nk), ("head", hd), ("skull", sk)):
        pb = arm.pose.bones.get(nm)
        if pb:
            pb.rotation_euler = (ang, 0.0, 0.0)

    sx = _lerp_keys(LUNGE_SPINE, t)[1]
    for i, nm in enumerate(("spine_1", "spine_2", "spine_3", "chest")):
        pb = arm.pose.bones.get(nm)
        if pb:
            pb.rotation_euler.x = sx * (0.7 + 0.3 * i / 3.0)
            pb.rotation_euler.z = 0.0
    for i, nm in enumerate(("tail_1", "tail_2")):
        pb = arm.pose.bones.get(nm)
        if pb:
            pb.rotation_euler.z = -0.16 * sx * (1.0 + i)
    bpy.context.view_layer.update()
    if snap:
        planted = [k for k in LEGS if _lerp_keys(LUNGE_KEYS[k], t)[4] >= 0.999]
        if planted:
            snap_feet(q, planted)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    sys.argv = [sys.argv[0]] + args
    main()

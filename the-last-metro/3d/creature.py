"""
THE LAST METRO — creature construction + procedural animation.

Built to the supplied reference: tall emaciated pale humanoid, elongated
skull-head with gaping maw, ribbed torso, long clawed arms, whip tentacles
from the back, serpentine tail lower body.

Geometry is regenerated every frame from parametric functions of time, so
locomotion (tail undulation, limb swing, tentacle drag, body bob) is genuine
animated geometry rather than a static pose.
"""
import math
from mathutils import Vector
from geom import tube, merge, smooth_curve, lerp_profile, update_mesh


def _tail(t, phase, amp=0.42, walking=1.0):
    """serpentine lower body: coils on the ground, rises into the torso"""
    ctrl = [
        (1.05, -1.30, 0.13), (0.55, -1.95, 0.10), (-0.30, -1.85, 0.10),
        (-0.72, -1.15, 0.16), (-0.45, -0.50, 0.46), (-0.12, -0.10, 0.95),
        (0.0, 0.00, 1.26),
    ]
    pts = smooth_curve(ctrl, 26)
    out = []
    for i, p in enumerate(pts):
        u = i / (len(pts) - 1)                     # 0 tip -> 1 base
        # lateral travelling wave, strongest at the tip
        w = amp * (1.0 - u) ** 1.6 * walking
        x = w * math.sin(phase - u * 5.2)
        z = p[2] + 0.05 * (1.0 - u) * math.sin(phase * 1.7 - u * 4.0) * walking
        out.append((x, p[1], z))
    return out


def _body(t, phase, walking=1.0):
    """ribbed torso + neck; slight counter-rotation to the tail"""
    lean = 0.035 * math.sin(phase * 0.7) * walking
    bob = 0.045 * math.sin(phase * 2.0) * walking
    ctrl = [
        (0.0, 0.00, 1.26),
        (0.0, 0.02 + lean, 1.74 + bob),
        (0.0, 0.05 + lean * 1.4, 2.10 + bob),
        (0.0, 0.06 + lean, 2.44 + bob * 0.6),
        (0.0, 0.12, 2.74 + bob * 0.5),
    ]
    return smooth_curve(ctrl, 18)


def _head(t, twitch=1.0):
    """elongated skull, tilted back, maw slightly agape"""
    turn = 0.10 * math.sin(t * 0.55) * twitch
    lift = 0.03 * math.sin(t * 0.9 + 1.0) * twitch
    ctrl = [
        (0.0, 0.08, 2.66),
        (turn * 0.4, 0.30, 2.98 + lift),
        (turn * 0.8, 0.58, 3.18 + lift),
        (turn * 1.1, 0.84, 3.26 + lift * 1.4),
        (turn * 1.2, 1.02, 3.22 + lift * 1.7),
    ]
    return smooth_curve(ctrl, 16)


def _arm(side, t, phase, walking=1.0):
    """very long thin arm, elbow trailing, three elongated clawed fingers"""
    s = side
    swing = math.sin(phase + (0.0 if s > 0 else math.pi)) * 0.13 * walking
    shoulder = (0.26 * s, 0.06, 2.38)
    elbow = (0.66 * s, 0.14 + swing, 1.72 - abs(swing) * 0.3)
    wrist = (0.82 * s, 0.26 + swing * 1.6, 0.98 - abs(swing) * 0.5)
    ctrl = [shoulder, ((shoulder[0]+elbow[0])/2, (shoulder[1]+elbow[1])/2 - 0.06,
                       (shoulder[2]+elbow[2])/2), elbow,
            ((elbow[0]+wrist[0])/2 + 0.03*s, (elbow[1]+wrist[1])/2, (elbow[2]+wrist[2])/2),
            wrist]
    arm = smooth_curve(ctrl, 16)
    radii = lerp_profile([0.155, 0.135, 0.105, 0.082, 0.062, 0.048], 16)

    fingers = []
    for f in range(3):
        spread = (f - 1) * 0.085
        tip = (wrist[0] + spread * s, wrist[1] + 0.30 + abs(spread) * 0.4,
               wrist[2] - 0.42 + abs(spread) * 0.10)
        mid = ((wrist[0] + tip[0]) / 2 + 0.02 * s, (wrist[1] + tip[1]) / 2 + 0.05,
               (wrist[2] + tip[2]) / 2)
        fp = smooth_curve([wrist, mid, tip], 9)
        fr = lerp_profile([0.030, 0.019, 0.011, 0.004], 9)
        fingers.append(tube(fp, fr, sides=5))
    return tube(arm, radii, sides=8), fingers


def _tentacle(i, t, walking=1.0):
    """whip-like appendage from the upper back, trailing with inertia"""
    s = 1 if i % 2 == 0 else -1
    base = (0.10 * s + 0.04 * (i - 2), -0.10, 2.46 - 0.03 * (i % 3))
    ph = t * 1.4 + i * 1.1
    sway = math.sin(ph) * 0.16 * walking
    sway2 = math.cos(ph * 0.8 + 1.3) * 0.22 * walking
    length = 1.15 + 0.22 * (i % 3)
    ctrl = [
        base,
        (base[0] + 0.22 * s, base[1] - 0.26, base[2] + 0.18 + sway * 0.4),
        (base[0] + 0.42 * s + sway, base[1] - 0.52, base[2] - 0.02 + sway2 * 0.5),
        (base[0] + 0.52 * s + sway * 1.7, base[1] - 0.66 + sway2, base[2] - 0.30 - sway * 0.4),
        (base[0] + 0.44 * s + sway * 2.2, base[1] - 0.62 + sway2 * 1.4, base[2] - 0.62 - sway2 * 0.5),
    ]
    pts = smooth_curve(ctrl, 14)
    rr = lerp_profile([0.040, 0.030, 0.021, 0.012, 0.004], 14)
    return tube(pts, rr, sides=5)


def build_creature(t, walking=1.0, mode="walk"):
    """returns merged (verts, faces) for the whole creature at time t"""
    phase = t * (3.4 if mode == "run" else 2.0)
    parts = []

    tail = _tail(t, phase, amp=0.42 if mode == "walk" else 0.22, walking=walking)
    tail_r = lerp_profile([0.030, 0.13, 0.26, 0.40, 0.46, 0.38, 0.32], 26)
    # ribbed modulation along the tail
    tail_r = [r * (1.0 + 0.115 * math.sin(k * 1.6)) for k, r in enumerate(tail_r)]
    parts.append(tube(tail, tail_r, sides=10, cap_end=False))

    body = _body(t, phase, walking)
    body_r = lerp_profile([0.30, 0.27, 0.30, 0.34, 0.24, 0.16], 18)
    body_r = [r * (1.0 + 0.135 * math.sin(k * 2.4)) for k, r in enumerate(body_r)]
    parts.append(tube(body, body_r, sides=10, cap_start=False))

    head = _head(t, twitch=walking)
    head_r = [(0.135, 0.135), (0.115, 0.165), (0.086, 0.150), (0.060, 0.120),
              (0.040, 0.086), (0.022, 0.050), (0.008, 0.020)]
    head_r = [head_r[min(int(k / 15 * 6), 6)] for k in range(16)]
    parts.append(tube(head, head_r, sides=10))

    # lower jaw, agape
    jaw = [(p[0] * 0.9, p[1] - 0.03, p[2] - 0.07 - 0.05 * (k / 15))
           for k, p in enumerate(head)]
    jar = [(r[0] * 0.58, r[1] * 0.46) for r in head_r]
    parts.append(tube(jaw, jar, sides=8))

    for s in (1, -1):
        arm, fingers = _arm(s, t, phase, walking)
        parts.append(arm)
        parts.extend(fingers)

    for i in range(6):
        parts.append(_tentacle(i, t, walking))

    return merge(*parts)


class Creature:
    def __init__(self, name, mat, obj):
        self.obj = obj
        self.name = name

    def update(self, t, walking=1.0, mode="walk"):
        v, f = build_creature(t, walking, mode)
        update_mesh(self.obj, v, f)


# ------------------------------------------------------------- passengers
def passenger_mesh():
    """simple low-poly commuter silhouette (coat, head, legs)"""
    parts = []
    # torso / coat
    torso = smooth_curve([(0, 0, 0.78), (0, 0, 1.02), (0, 0.01, 1.30), (0, 0.02, 1.46)], 8)
    parts.append(tube(torso, lerp_profile([0.17, 0.19, 0.20, 0.15], 8), sides=8))
    # head
    head = smooth_curve([(0, 0.02, 1.46), (0, 0.03, 1.56), (0, 0.03, 1.66)], 6)
    parts.append(tube(head, lerp_profile([0.10, 0.115, 0.075], 6), sides=8))
    # legs
    for s in (1, -1):
        leg = smooth_curve([(0.07*s, 0, 0.80), (0.07*s, 0.01, 0.42), (0.07*s, 0.0, 0.04)], 7)
        parts.append(tube(leg, lerp_profile([0.085, 0.070, 0.055], 7), sides=6))
    # arms
    for s in (1, -1):
        arm = smooth_curve([(0.16*s, 0.01, 1.42), (0.21*s, 0.05, 1.15), (0.20*s, 0.10, 0.88)], 7)
        parts.append(tube(arm, lerp_profile([0.060, 0.050, 0.042], 7), sides=6))
    return merge(*parts)

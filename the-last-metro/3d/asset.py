"""
PHASE 1 — primary creature asset.

Builds a single high-resolution creature mesh AND a matching skeleton from the
same control curves, so every bone sits exactly inside the geometry it drives.

Anatomy preserved from the reference:
  elongated skull-head with gaping maw, ribbed torso, long clawed arms,
  whip tentacles from the upper back, serpentine tail lower body,
  pale mottled pink-grey skin.
"""
import math
import numpy as np
from mathutils import Vector
from geom import tube, merge, smooth_curve, lerp_profile


# ------------------------------------------------------------------ curves
def tail_curve(n=40):
    ctrl = [(1.00, -1.15, 0.12), (0.55, -1.70, 0.09), (-0.20, -1.65, 0.09),
            (-0.58, -1.00, 0.14), (-0.36, -0.45, 0.38), (-0.10, -0.10, 0.72),
            (0.0, 0.0, 1.02)]
    return smooth_curve(ctrl, n)


def body_curve(n=28):
    ctrl = [(0.0, 0.0, 1.02), (0.0, 0.02, 1.45), (0.0, 0.03, 1.85),
            (0.0, 0.05, 2.20), (0.0, 0.07, 2.50), (0.0, 0.10, 2.74)]
    return smooth_curve(ctrl, n)


def head_curve(n=20):
    ctrl = [(0.0, 0.10, 2.72), (0.0, 0.34, 3.02), (0.0, 0.62, 3.24),
            (0.0, 0.90, 3.38), (0.0, 1.14, 3.44)]
    return smooth_curve(ctrl, n)


def jaw_curve(n=18):
    h = head_curve(n)
    return [(p[0], p[1] - 0.015, p[2] - 0.125 - 0.075 * (k / (n - 1)))
            for k, p in enumerate(h)]


def arm_curve(side, n=20):
    s = side
    ctrl = [(0.22 * s, 0.06, 2.46), (0.48 * s, 0.10, 2.06),
            (0.66 * s, 0.14, 1.62), (0.77 * s, 0.20, 1.14),
            (0.82 * s, 0.26, 0.66)]
    return smooth_curve(ctrl, n)


def finger_curves(side, n=10):
    s = side
    wrist = arm_curve(side, 5)[-1]
    out = []
    for f in range(4):
        spread = (f - 1.5) * 0.070
        tip = (wrist[0] + spread * 1.8 * s + 0.03 * s, wrist[1] + 0.36, wrist[2] - 0.74)
        mid = ((wrist[0] + tip[0]) / 2 + 0.03 * s, (wrist[1] + tip[1]) / 2 + 0.04,
               (wrist[2] + tip[2]) / 2 - 0.02)
        out.append(smooth_curve([wrist, mid, tip], n))
    return out


def tentacle_curves(i, n=18):
    s = 1 if i % 2 == 0 else -1
    base = (0.09 * s + 0.035 * (i - 2), -0.08, 2.52 - 0.03 * (i % 3))
    ctrl = [base,
            (base[0] + 0.22 * s, base[1] - 0.26, base[2] + 0.18),
            (base[0] + 0.42 * s, base[1] - 0.52, base[2] - 0.02),
            (base[0] + 0.52 * s, base[1] - 0.66, base[2] - 0.30),
            (base[0] + 0.44 * s, base[1] - 0.62, base[2] - 0.62)]
    return smooth_curve(ctrl, n)


# ------------------------------------------------------------------ mesh
SIDES_BODY = 18
SIDES_LIMB = 10
SIDES_THIN = 6


def build_mesh():
    parts = []

    # --- serpentine tail
    tp = tail_curve(40)
    tr = lerp_profile([0.018, 0.075, 0.150, 0.235, 0.265, 0.225, 0.205], 40)
    tr = [r * (1.0 + 0.10 * math.sin(k * 1.35)) for k, r in enumerate(tr)]
    parts.append(tube(tp, tr, sides=SIDES_BODY, cap_end=False))

    # --- ribbed torso
    bp = body_curve(28)
    br = lerp_profile([0.205, 0.200, 0.235, 0.255, 0.195, 0.135], 28)
    br = [r * (1.0 + 0.13 * math.sin(k * 2.1)) for k, r in enumerate(br)]
    parts.append(tube(bp, br, sides=SIDES_BODY, cap_start=False, cap_end=False))

    # --- rib ridges: raised rings around the torso
    for k in range(7):
        u = 0.10 + k * 0.105
        i = int(u * (len(bp) - 1))
        c = Vector(bp[i])
        rr = br[i] * 1.10
        ring = []
        for a in range(20):
            ang = 2 * math.pi * a / 20
            ring.append((c[0] + math.cos(ang) * rr,
                         c[1] + math.sin(ang) * rr * 0.92,
                         c[2] + 0.028 * math.sin(ang * 2)))
        ring.append(ring[0])
        parts.append(tube(ring, [0.030] * len(ring), sides=6,
                          cap_start=False, cap_end=False))

    # --- skull
    hp = head_curve(20)
    hprof = [(0.150, 0.165), (0.158, 0.205), (0.128, 0.190), (0.092, 0.150),
             (0.060, 0.105), (0.033, 0.062), (0.011, 0.022)]
    hr = [hprof[min(int(k / 19 * 6), 6)] for k in range(20)]
    parts.append(tube(hp, hr, sides=14, cap_start=False))

    # --- lower jaw, agape
    jp = jaw_curve(18)
    jr = [(r[0] * 0.70, r[1] * 0.52) for r in
          [hprof[min(int(k / 17 * 6), 6)] for k in range(18)]]
    parts.append(tube(jp, jr, sides=10))

    # --- brow ridges over the skull
    for s in (1, -1):
        brow = smooth_curve([(0.055 * s, 0.30, 3.06), (0.075 * s, 0.52, 3.16),
                             (0.045 * s, 0.72, 3.18)], 8)
        parts.append(tube(brow, lerp_profile([0.035, 0.028, 0.014], 8), sides=6))

    # --- arms + claws
    for s in (1, -1):
        ap = arm_curve(s)
        ar = lerp_profile([0.148, 0.130, 0.102, 0.076, 0.052], 20)
        parts.append(tube(ap, ar, sides=SIDES_LIMB))
        for fp in finger_curves(s):
            parts.append(tube(fp, lerp_profile([0.040, 0.027, 0.014, 0.003], 10),
                              sides=SIDES_THIN))

    # --- back tentacles
    for i in range(6):
        tcp = tentacle_curves(i)
        parts.append(tube(tcp, lerp_profile([0.042, 0.031, 0.021, 0.012, 0.004], 18),
                          sides=SIDES_THIN))

    # --- spinal nodules down the back
    for k in range(9):
        u = 0.12 + k * 0.10
        i = int(u * (len(bp) - 1))
        c = Vector(bp[i])
        rr = br[i]
        nod = smooth_curve([(c[0], c[1] - rr * 0.85, c[2] - 0.05),
                            (c[0], c[1] - rr * 1.12, c[2] + 0.01),
                            (c[0], c[1] - rr * 0.98, c[2] + 0.06)], 5)
        parts.append(tube(nod, lerp_profile([0.045, 0.055, 0.020], 5), sides=6))

    return merge(*parts)


# ------------------------------------------------------------------ skeleton
def build_bones():
    """(name, head, tail, parent, connected) built from the same curves"""
    bones = []
    tp = tail_curve(12)
    bp = body_curve(10)
    hp = head_curve(8)

    # tail chain: tip -> base
    tail_pts = [tp[0], tp[2], tp[4], tp[6], tp[8], tp[10], tp[11]]
    prev = None
    for i in range(len(tail_pts) - 1):
        name = f"tail_{i+1}"
        bones.append((name, tail_pts[i], tail_pts[i + 1], prev, prev is not None))
        prev = name

    # spine chain: base -> neck
    spine_pts = [bp[0], bp[3], bp[6], bp[9]]
    for i in range(len(spine_pts) - 1):
        name = f"spine_{i+1}"
        parent = prev if i == 0 else f"spine_{i}"
        bones.append((name, spine_pts[i], spine_pts[i + 1], parent, i > 0 or prev is not None))
    neck = "spine_3"

    # head
    bones.append(("head", hp[0], hp[4], neck, True))
    bones.append(("head_tip", hp[4], hp[7], "head", True))
    jawp = jaw_curve(6)
    bones.append(("jaw", jawp[0], jawp[5], "head", False))

    # arms
    for s, tag in ((1, "L"), (-1, "R")):
        ap = arm_curve(s, 12)
        bones.append((f"shoulder_{tag}", ap[0], ap[3], "spine_3", False))
        bones.append((f"upperarm_{tag}", ap[3], ap[7], f"shoulder_{tag}", True))
        bones.append((f"forearm_{tag}", ap[7], ap[11], f"upperarm_{tag}", True))
        bones.append((f"hand_{tag}", ap[11], (ap[11][0], ap[11][1] + 0.05, ap[11][2] - 0.10),
                      f"forearm_{tag}", True))
        for f, fp in enumerate(finger_curves(s, 10)):
            bones.append((f"finger_{tag}{f}", fp[0], fp[5], f"hand_{tag}", False))
            bones.append((f"finger_{tag}{f}b", fp[5], fp[9], f"finger_{tag}{f}", True))

    # tentacles: 3 bones each
    for i in range(6):
        tcp = tentacle_curves(i, 12)
        bones.append((f"tent_{i}_1", tcp[0], tcp[4], "spine_3", False))
        bones.append((f"tent_{i}_2", tcp[4], tcp[8], f"tent_{i}_1", True))
        bones.append((f"tent_{i}_3", tcp[8], tcp[11], f"tent_{i}_2", True))

    return bones


def bone_segments(bones):
    segs = []
    for name, h, t, parent, conn in bones:
        segs.append((name, np.array(h, dtype=np.float64), np.array(t, dtype=np.float64)))
    return segs


def compute_weights(verts, segs, max_infl=4, power=3.6):
    """distance-based smooth skinning: every vertex gets the nearest bones,
       weighted by inverse distance so joints blend instead of tearing"""
    V = np.asarray(verts, dtype=np.float64)
    n = len(segs)
    D = np.zeros((len(V), n))
    for j, (name, a, b) in enumerate(segs):
        ab = b - a
        L2 = float(ab @ ab) + 1e-12
        t = np.clip(((V - a) @ ab) / L2, 0.0, 1.0)
        proj = a + t[:, None] * ab
        D[:, j] = np.linalg.norm(V - proj, axis=1)
    W = 1.0 / (D ** power + 1e-8)
    keep = np.argsort(-W, axis=1)[:, :max_infl]
    Wk = np.zeros_like(W)
    rows = np.arange(len(V))[:, None]
    Wk[rows, keep] = W[rows, keep]
    Wk /= Wk.sum(axis=1, keepdims=True)
    return Wk

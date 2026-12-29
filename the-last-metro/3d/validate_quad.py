#!/usr/bin/env python3
"""
Validation for the quadruped motion: measure what a viewer would otherwise have to
take on trust.

Per rendered frame it reports:

  slide      how far a planted foot moved between frames -- the direct measure of
             skating, taken from the deformed rig, not from the animation intent
  floor      how far a planted sole is from the floor
  penetr.    the lowest deformed mesh vertex, which catches a limb going through
             the floor even when the soles are correct
  strain     the worst hip-to-ankle distance as a fraction of the chain length;
             above ~0.98 the two-bone IK is singular and the sole floats
  stretch    the worst edge elongation in the deformed mesh, i.e. how hard the
             skin is being pulled at a joint
  balance    signed distance from the projected centre of mass to the edge of the
             support polygon of the planted feet; negative means it is falling over

    python3 3d/validate_quad.py
    python3 3d/validate_quad.py --fps 24 --script walk,run
"""
import argparse
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gait_quad as G            # noqa: E402
import motion_quad as M          # noqa: E402

LEGS = G.LEGS


def hull2d(pts):
    pts = sorted(set((round(p[0], 5), round(p[1], 5)) for p in pts))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def inside_margin(poly, p):
    """positive inside, negative outside, in metres"""
    if len(poly) < 3:
        return -1.0
    best = 1e9
    inside = True
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        ex, ey = b[0] - a[0], b[1] - a[1]
        px, py = p[0] - a[0], p[1] - a[1]
        cross = ex * py - ey * px
        L = math.hypot(ex, ey)
        if L < 1e-9:
            continue
        if cross < 0:
            inside = False
        best = min(best, abs(cross) / L)
    return best if inside else -best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fps", type=float, default=24.0)
    ap.add_argument("--script", default=None, help="comma list, subset of SHOWCASE")
    ap.add_argument("--edges", type=int, default=4000)
    a = ap.parse_args()

    script = M.SHOWCASE
    if a.script:
        want = set(a.script.split(","))
        script = [s for s in M.SHOWCASE if s[0] in want]

    G.clear()
    q = G.Quad()
    m = M.Motion(q, script)
    total = sum(s[1] for s in script)
    print("validating %.1f s of motion at %g fps" % (total, a.fps))

    # a fixed sample of edges, for stretch
    me = q.mesh.data
    rng = np.random.default_rng(3)
    ne = len(me.edges)
    eidx = rng.choice(ne, size=min(a.edges, ne), replace=False)
    ev = np.array([list(me.edges[i].vertices) for i in eidx])
    rest = np.array([list(v.co) for v in me.vertices])
    rest_len = np.linalg.norm(rest[ev[:, 0]] - rest[ev[:, 1]], axis=1)
    # ignore microscopic rest edges: a 0.05 mm edge stretching to 1 mm reads as
    # "20x stretch" and tells you nothing about how the skin is deforming
    keep = rest_len > 2e-3
    ev, rest_len = ev[keep], rest_len[keep]

    # Which part of the animal is the lowest vertex?  The lowest vertex of the
    # whole mesh is almost always the tail or a claw, both of which are meant to
    # reach the floor -- for three sections this harness reported that as "the
    # belly".  Split the mesh by dominant bone so penetration is reported per
    # region and the torso is never confused with a dragging tail again.
    gn = [g.name for g in q.mesh.vertex_groups]
    domb = np.full(len(me.vertices), -1)
    for v in me.vertices:
        if v.groups:
            domb[v.index] = max(v.groups, key=lambda g: g.weight).group
    names = [gn[d] if d >= 0 else "" for d in domb]
    m_torso = np.array([n in ("spine_1", "spine_2", "spine_3", "chest", "neck")
                        for n in names])
    m_tail = np.array([n.startswith("tail") for n in names])

    # the last sample is the clamped end of the timeline and reports an
    # unevaluated mesh, which showed up as a phantom 169 mm penetration
    nframes = int(total * a.fps) - 1
    prev = None
    rows = []
    for f in range(nframes):
        t = f / a.fps
        m.apply(t)
        # without this the depsgraph can hand back the previous frame's mesh,
        # which showed up as a phantom 207 mm of penetration at one boundary
        bpy.context.view_layer.update()
        c = q.contact()
        stance = {}
        i, _ = m.sample(t)
        sl = m.strike_local(t)
        for k in LEGS:
            if sl is not None:
                # inside a strike the phase is frozen, so the cycle says nothing
                # about contact; use the strike's own flags
                stance[k] = G._lerp_keys(G.LUNGE_KEYS[k], sl)[4] >= 0.999
            else:
                stance[k] = m.grounded[k][i]
        # deformed mesh
        dg = bpy.context.evaluated_depsgraph_get()
        ode = q.mesh.evaluated_get(dg)
        dme = ode.to_mesh()
        n = len(dme.vertices)
        co = np.empty(n * 3)
        dme.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        mw = np.array(q.mesh.matrix_world)
        wco = co @ mw[:3, :3].T + mw[:3, 3]
        minz = wco[:, 2].min()
        ztorso = wco[m_torso, 2].min() if m_torso.any() else 0.0
        ztail = wco[m_tail, 2].min() if m_tail.any() else 0.0
        zbody = wco[~(m_torso | m_tail), 2].min()
        stretch, sat = 0.0, None
        if len(ev):
            d = np.linalg.norm(wco[ev[:, 0]] - wco[ev[:, 1]], axis=1)
            ratio = d / rest_len
            k = int(ratio.argmax())
            stretch = float(ratio[k])
            sat = (rest[ev[k, 0]] + rest[ev[k, 1]]) * 0.5
        com = wco.mean(axis=0)
        ode.to_mesh_clear()

        slide = 0.0
        if prev is not None:
            for k in LEGS:
                if stance[k] and prev["stance"][k]:
                    d = c[k] - prev["c"][k]
                    slide = max(slide, math.hypot(d.x, d.y))
        floor = max((abs(c[k].z) for k in LEGS if stance[k]), default=0.0)
        strain = max((c[k] - (q.arm.matrix_world @ q.hip[k])).length / q.reach[k]
                     for k in LEGS if stance[k]) if any(stance.values()) else 0.0
        poly = hull2d([(c[k].x, c[k].y) for k in LEGS if stance[k]])
        nplanted = sum(1 for k in LEGS if stance[k])
        # fewer than three contact points has no inside, so report the distance to
        # the nearest contact instead of the hull margin
        if nplanted == 0:
            bal = 0.0          # airborne: no support polygon to be inside of
        elif nplanted < 3:
            bal = min(math.hypot(com[0] - c[k].x, com[1] - c[k].y)
                      for k in LEGS if stance[k])
        else:
            bal = inside_margin(poly, (com[0], com[1]))
        rows.append((t, slide, floor, minz, strain, stretch, bal,
                     m.name[min(m.sample(t)[0], m.n - 1)], nplanted, sat,
                     ztorso, ztail, zbody))
        prev = {"c": {k: c[k].copy() for k in LEGS}, "stance": stance}

    def rep(label, idx, fmt="%+.3f"):
        worst = max(rows, key=lambda r: abs(r[idx]))
        print("  %-9s worst %s at t=%.2f s (%s)" % (label, fmt % worst[idx], worst[0], worst[7]))
        return worst[idx]

    print("results:")
    for label, idx in (("slide", 1), ("floor", 2)):
        top = sorted(rows, key=lambda r: -r[idx])[:3]
        print("  %-9s worst %.1f mm" % (label, top[0][idx] * 1000))
        for r in top:
            print("              t=%.2f s  %.1f mm  (%s)" % (r[0], r[idx] * 1000, r[7]))
    # penetration, reported by region: the torso is the one that must never go
    # through, the tail and the claws are meant to touch
    for label, idx in (("torso", 10), ("tail", 11), ("limbs", 12)):
        wr = min(rows, key=lambda r: r[idx])
        print("  %-9s lowest %+.1f mm at t=%.2f s (%s)   %s"
              % (label, wr[idx] * 1000, wr[0], wr[7],
                 "CLEAR" if wr[idx] >= 0 else "through the floor"))
    below = sum(1 for r in rows if r[10] < 0)
    print("  %-9s frames with the torso through the floor: %d / %d"
          % ("", below, len(rows)))
    print("  strain    worst %.2f of chain length" % max(r[4] for r in rows))
    ws = max(rows, key=lambda r: r[5])
    print("  stretch   worst edge %.2f x rest length at t=%.2f (%s)"
          % (ws[5], ws[0], ws[7]))
    if ws[9] is not None:
        print("            at rest position x %+.3f y %+.3f z %+.3f"
              % (ws[9][0], ws[9][1], ws[9][2]))
    flight = [r for r in rows if r[8] == 0]
    print("  flight    %d frames with no foot down (allowed for a bound, not for a walk)"
          % len(flight))
    bad = [r for r in rows if r[6] < 0]
    print("  balance   %.1f mm worst margin%s"
          % (min(r[6] for r in rows) * 1000,
             "" if not bad else "   <-- COM outside support in %d frames, worst %.1f mm at t=%.2f (%s)"
             % (len(bad), min(r[6] for r in bad) * 1000, min(bad, key=lambda r: r[6])[0],
                min(bad, key=lambda r: r[6])[7])))


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    sys.argv = [sys.argv[0]] + args
    main()

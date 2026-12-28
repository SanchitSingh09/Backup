#!/usr/bin/env python3
"""
How much stride can this animal actually have?

The answer is not a matter of opinion: it is a triangle.  A two-bone leg can span
anything up to L1+L2, so the stride available at a foot is set by how far that
foot's target can travel before the hip-to-foot distance passes the chain length.

Three things can change the answer:

  * where the foot is placed (tuck it under the hip and the span shrinks)
  * how high the body sits (lower body, shorter span -- but the belly is on the
    floor in the scan, 17 mm below its own soles)
  * a bent-knee rest pose, which does nothing by itself: bending a knee without
    moving the hip or the foot cannot change the span, because the span is
    measured between those two points

This script sweeps the first two and reports the thirds as a check, so the rig
change can be aimed at something real.

    python3 3d/stance_study.py
"""
import math
import os
import sys

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gait_quad as G            # noqa: E402


def main():
    G.clear()
    q = G.Quad()
    me = q.mesh.data
    mw = q.mesh.matrix_world
    zmin = min((mw @ v.co).z for v in me.vertices)
    print("scan: soles at %.3f, lowest belly vertex at %.3f (%.1f mm below the soles)\n"
          % (G.GROUND_LOCAL_Z, zmin, (G.GROUND_LOCAL_Z - zmin) * -1000))

    print("leg   hip -> foot span   chain length   slack now   stride now")
    for k in G.LEGS:
        hip = q.hip[k]
        foot = q.plant_local(k)
        d = (foot - hip).length
        L = q.reach[k]
        # a foot swinging straight fore-aft (about the body axis) eats the most
        # reach per metre of stride; solve d(δ) = L for δ
        span = foot - hip
        half = math.sqrt(max(0.0, L * L - span.z * span.z - span.x * span.x))
        stride = 2.0 * max(0.0, half - abs(span.y))
        print("  %-3s  %.3f m          %.3f m        %4.0f mm     %4.0f mm"
              % (k, d, L, (L - d) * 1000, stride * 1000))

    print("\nstride available if the feet are tucked under the hip:")
    print("  tuck      FL      FR      HL      HR     belly at")
    for tuck in (0.00, 0.02, 0.04, 0.06, 0.08, 0.10):
        row, belly = [], None
        for k in G.LEGS:
            hip = q.hip[k]
            foot = q.plant_local(k)
            span = foot - hip
            # tuck = move the foot toward the hip, horizontally
            h = Vector((span.x, span.y, 0.0))
            if h.length > 1e-6:
                h.normalize()
            newf = foot - h * min(tuck, Vector((span.x, span.y, 0.0)).length)
            span = newf - hip
            L = q.reach[k]
            half = math.sqrt(max(0.0, L * L - span.z * span.z - span.x * span.x))
            row.append(2.0 * max(0.0, half - abs(span.y)))
            belly = newf.z
        print("  %4.0f mm  " % (tuck * 1000)
              + "  ".join("%4.0f" % (s * 1000) for s in row)
              + "   %+.0f mm" % (belly * 1000))

    print("\nwhat a bent knee does on its own (hip and foot fixed):")
    for bend_mm in (0.0, 10.0, 20.0, 40.0):
        h = 0.0
        # knee pushed off the hip-foot line by h adds length to the chain
        add = []
        for k in G.LEGS:
            hip, foot = q.hip[k], q.plant_local(k)
            d = (foot - hip).length
            L1 = q.reach[k] / 2.0
            L = 2.0 * math.sqrt((d / 2.0) ** 2 + (bend_mm / 1000.0) ** 2)
            add.append((L - d) * 1000)
        print("  knee %2.0f mm off-axis -> chain grows %4.0f mm -> slack %4.0f mm"
              % (bend_mm, L * 1000 - d * 1000, sum(add) / len(add)))


if __name__ == "__main__":
    d = L = None
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    sys.argv = [sys.argv[0]] + args
    main()

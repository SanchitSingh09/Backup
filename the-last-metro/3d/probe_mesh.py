#!/usr/bin/env python3
"""
Print hard numbers about a mesh so rig anchors come from data, not from reading
coordinates off a render.

Two things this exists to stop:

  * `anchor_views.py` aimed its cameras with `(-d).to_track_quat("-Z", "Y")`.
    For the top view the "up" hint is parallel to the view direction, which is
    degenerate, so that camera's roll fell back to an arbitrary value -- the top
    grid was rotated by an unknown angle and its square grid hid the rotation.
    Every x/y I read off it was in a frame I had assumed rather than measured.
  * The +40.1 deg PCA figure came from the XY covariance of the whole cloud,
    and a sprawled four-legged animal's covariance is not its body axis.

    python3 3d/probe_mesh.py --in /tmp/model_b_lite.glb
"""
import argparse
import sys

import bpy
import numpy as np
from mathutils import Vector


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="src", required=True)
    ap.add_argument("--bins", type=int, default=16)
    a = ap.parse_args()

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a.src)
    ob = [o for o in bpy.data.objects if o.type == "MESH"][0]
    bpy.context.view_layer.update()
    mw = ob.matrix_world
    print("matrix_world rotation:\n%s" % (
        "\n".join("  " + " ".join("%7.3f" % v for v in r) for r in mw.to_3x3())))
    P = np.array([list(mw @ v.co) for v in ob.data.vertices])
    n = len(P)
    lo, hi = P.min(axis=0), P.max(axis=0)
    print("verts %d   bbox %.3f x %.3f x %.3f" % (n, *(hi - lo)))
    print("min %s" % np.round(lo, 3))
    print("max %s" % np.round(hi, 3))

    # body axis candidates: how much does the cloud extend along each world axis
    print("\nextent per axis: X %.3f  Y %.3f  Z %.3f" % tuple(hi - lo))

    # ---- profile along Y, the axis the side elevation says the body runs on ---
    print("\nprofile along Y (body axis). xr = lateral span, zr = height span,")
    print("z95 = top surface, x@z95 = lateral centre of the top surface")
    print("   ybin        n    xmin   xmax   zmin   zmax    z95   x@z95")
    edges = np.linspace(lo[1], hi[1], a.bins + 1)
    for i in range(a.bins):
        m = (P[:, 1] >= edges[i]) & (P[:, 1] < edges[i + 1])
        if not m.any():
            continue
        S = P[m]
        z95 = np.percentile(S[:, 2], 95)
        top = S[np.abs(S[:, 2] - z95) < 0.01]
        print("%6.2f..%6.2f %5d %6.3f %6.3f %6.3f %6.3f %6.3f %6.3f"
              % (edges[i], edges[i + 1], m.sum(), S[:, 0].min(), S[:, 0].max(),
                 S[:, 2].min(), S[:, 2].max(), z95, np.median(top[:, 0])))

    # ---- where the body is: slices with narrow lateral span are limbs, wide are body
    print("\nlateral span per Y bin (wide = torso, narrow = limb/head/tail):")
    row = []
    for i in range(a.bins):
        m = (P[:, 1] >= edges[i]) & (P[:, 1] < edges[i + 1])
        row.append(P[m, 0].ptp() if m.any() else 0.0)
    print("  " + " ".join("%5.2f" % v for v in row))

    # ---- lowest geometry, clustered: candidate feet -------------------------
    print("\nlowest 6%% of vertices, clustered at 0.05 m:")
    thr = lo[2] + (hi[2] - lo[2]) * 0.06
    L = P[P[:, 2] <= thr]
    print("  n = %d  (z <= %.3f)" % (len(L), thr))
    cell = 0.05
    grid = {}
    for p in L:
        grid.setdefault(tuple(np.floor(p[:3] / cell).astype(int)), []).append(p)
    seen, clusters = set(), []
    for k in list(grid):
        if k in seen:
            continue
        stack, cur = [k], []
        seen.add(k)
        while stack:
            c = stack.pop()
            cur.extend(grid[c])
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for dz in (-1, 0, 1):
                        nb = (c[0] + dx, c[1] + dy, c[2] + dz)
                        if nb in grid and nb not in seen:
                            seen.add(nb)
                            stack.append(nb)
        clusters.append(np.array(cur))
    clusters.sort(key=len, reverse=True)
    for c in clusters[:8]:
        m = c.mean(axis=0)
        print("  n=%5d centre (%6.3f,%6.3f,%6.3f)  spread x %.2f y %.2f z %.2f"
              % (len(c), m[0], m[1], m[2], *(c.max(axis=0) - c.min(axis=0))))

    # ---- lateral extremes per Y half: limb tips ----------------------------
    print("\nmost lateral vertex in each quadrant of the body (x sign x y sign):")
    for sx in (-1, 1):
        for sy in (-1, 1):
            m = (P[:, 0] * sx > 0) & (P[:, 1] * sy > 0)
            if not m.any():
                continue
            S = P[m]
            idx = np.argmax(np.abs(S[:, 0]))
            print("  x%+d y%+d  n=%5d  tip (%6.3f,%6.3f,%6.3f)"
                  % (sx, sy, m.sum(), *S[idx]))

    # ---- PCA of XY, for the record -----------------------------------------
    C = P[:, :2] - P[:, :2].mean(axis=0)
    ev, evec = np.linalg.eigh(np.cov(C.T))
    major = evec[:, int(np.argmax(ev))]
    print("\nPCA of XY (whole cloud incl. sprawl): angle from +Y = %.1f deg, eigen %s"
          % (np.degrees(np.arctan2(major[1], major[0]) - np.pi / 2)[0:1] if False
             else np.degrees(np.arctan2(major[1], major[0])) - 90.0, np.round(ev, 5)))


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    sys.argv = [sys.argv[0]] + args
    main()

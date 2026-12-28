#!/usr/bin/env python3
"""Find the thin flexible parts of the scan -- tendrils and the tail curl -- as
numbers, so extra bones can be placed on them instead of guessed at."""
import sys
import bpy
import numpy as np
from mathutils import Vector

def main():
    src = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "/tmp/model_b_lite.glb"
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=src)
    ob = [o for o in bpy.data.objects if o.type == "MESH"][0]
    bpy.context.view_layer.update()
    mw = ob.matrix_world
    P = np.array([list(mw @ v.co) for v in ob.data.vertices])

    # --- thinness: a strand vertex has few neighbours inside 25 mm -----------
    cell = 0.025
    keys = np.floor(P / cell).astype(int)
    grid = {}
    for i, k in enumerate(map(tuple, keys)):
        grid.setdefault(k, []).append(i)
    dens = np.zeros(len(P))
    for i, k in enumerate(map(tuple, keys)):
        n = 0
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    n += len(grid.get((k[0]+dx, k[1]+dy, k[2]+dz), ()))
        dens[i] = n
    print("neighbours within 25 mm: median %.0f, 10th pct %.0f" % (np.median(dens), np.percentile(dens, 10)))
    thin = P[(dens <= np.percentile(dens, 6))]
    print("thin set n=%d" % len(thin))
    for lo, hi, name in ((0.10, 0.40, "upper/front (tendrils?)"), (-0.27, -0.05, "lower (legs/feet)")):
        m = (thin[:, 2] >= lo) & (thin[:, 2] <= hi)
        print("  %-24s n=%5d  x %+.2f..%+.2f  y %+.2f..%+.2f" %
              (name, m.sum(), thin[m, 0].min() if m.any() else 0, thin[m, 0].max() if m.any() else 0,
               thin[m, 1].min() if m.any() else 0, thin[m, 1].max() if m.any() else 0))

    # cluster the thin upper strands (single link, 30 mm)
    up = thin[(thin[:, 2] > 0.10)]
    cell2 = 0.03
    g2 = {}
    for p in up:
        g2.setdefault(tuple(np.floor(p / cell2).astype(int)), []).append(p)
    seen, clusters = set(), []
    for k in list(g2):
        if k in seen:
            continue
        stack, cur = [k], []
        seen.add(k)
        while stack:
            c = stack.pop()
            cur.extend(g2[c])
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for dz in (-1, 0, 1):
                        nb = (c[0]+dx, c[1]+dy, c[2]+dz)
                        if nb in g2 and nb not in seen:
                            seen.add(nb)
                            stack.append(nb)
        clusters.append(np.array(cur))
    clusters.sort(key=len, reverse=True)
    print("\nthin upper strands, largest %d clusters:" % min(10, len(clusters)))
    for c in clusters[:10]:
        m = c.mean(axis=0)
        print("  n=%4d centre (%+.3f,%+.3f,%+.3f)  extent x%.2f y%.2f z%.2f"
              % (len(c), m[0], m[1], m[2], *(c.max(axis=0)-c.min(axis=0))))

    # --- tail curl: centroid per angular bin around the ring -----------------
    tail = P[(P[:, 1] > 0.12)]
    print("\ntail region (y > 0.12): n=%d" % len(tail))
    ctr = np.array([tail[:, 0].mean(), tail[:, 1].mean()])
    ang = np.arctan2(tail[:, 1]-ctr[1], tail[:, 0]-ctr[0])
    r = np.hypot(tail[:, 0]-ctr[0], tail[:, 1]-ctr[1])
    print("  ring centre (%+.3f,%+.3f)  radius mean %.3f max %.3f" % (ctr[0], ctr[1], r.mean(), r.max()))
    order = []
    for b in range(16):
        m = (ang >= -np.pi + b*np.pi/8) & (ang < -np.pi + (b+1)*np.pi/8)
        if m.sum() < 20:
            continue
        c = tail[m].mean(axis=0)
        order.append((b, c, m.sum()))
    print("  path around the ring (angle bin, centre, n):")
    for b, c, n in order:
        print("    %2d  (%+.3f,%+.3f,%+.3f)  n=%4d" % (b, c[0], c[1], c[2], n))

if __name__ == "__main__":
    main()

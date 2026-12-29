#!/usr/bin/env python3
"""
Can the 9.5:1 shoulder stretch be halved by re-weighting alone?

The weights are baked into the exported GLB, so the honest way to test a change
is to re-run the bind on the imported mesh and measure with the same metric the
validator uses: worst edge elongation over a fixed random sample of real edges,
plus the 95th and 99th percentile so a fix that only moves the tail is visible.

    python3 3d/shoulder_probe.py --frames 4.96 --label base
"""
import argparse
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gait_quad as G            # noqa: E402
import motion_quad as M          # noqa: E402


def rebind(ob, arm, falloff, smooth, top=0):
    """the same inverse-distance bind as rig_quad.bind, on the imported mesh"""
    arm_data = arm.data
    for g in list(ob.vertex_groups):
        ob.vertex_groups.remove(g)
    for b in arm_data.bones:
        ob.vertex_groups.new(name=b.name)
    segs = [(b.name, b.head_local.copy(), b.tail_local.copy())
            for b in arm_data.bones]
    mw = ob.matrix_world
    for v in ob.data.vertices:
        wp = mw @ v.co
        ds = []
        for name, h, t in segs:
            ab = t - h
            ab_len2 = max(1e-9, ab.length_squared)
            tt = max(0.0, min(1.0, (wp - h).dot(ab) / ab_len2))
            ds.append(((wp - (h + ab * tt)).length, name))
        ds.sort()
        dmin = ds[0][0]
        near = [(dd, n) for dd, n in ds if dd <= max(dmin * 2.2, dmin + 0.02)][:4]
        ws = [(1.0 / ((dd + 0.015) ** falloff), n) for dd, n in near]
        tot = sum(w for w, _ in ws)
        for w, n in ws:
            ob.vertex_groups[n].add([v.index], w / tot, "REPLACE")
    if smooth:
        # Laplacian passes done in numpy rather than via the operator: the
        # operator will not poll in background Blender, and this is deterministic
        # and about a hundred times faster on 82k verts.
        nv = len(ob.data.vertices)
        nb = len(ob.vertex_groups)
        W = np.zeros((nv, nb), np.float32)
        idx = {g.name: g.index for g in ob.vertex_groups}
        for v in ob.data.vertices:
            for ge in v.groups:
                W[v.index, ge.group] = ge.weight
        e = np.empty(len(ob.data.edges) * 2, np.int32)
        ob.data.edges.foreach_get("vertices", e)
        e = e.reshape(-1, 2)
        e0, e1 = e[:, 0], e[:, 1]
        deg = np.zeros(nv, np.float32)
        np.add.at(deg, e0, 1.0)
        np.add.at(deg, e1, 1.0)
        deg[deg == 0] = 1.0
        for _ in range(smooth):
            S = np.zeros_like(W)
            np.add.at(S, e0, W[e1])
            np.add.at(S, e1, W[e0])
            W = 0.5 * W + 0.5 * (S / deg[:, None])
        if top:
            # glTF stores a fixed number of influences and renormalises, so a bind
            # that looks smooth in Blender can export hard-edged.  Simulate it.
            cut = np.partition(W, -top, axis=1)[:, -top][:, None]
            W = np.where(W >= cut, W, 0.0)
        W /= np.maximum(W.sum(axis=1, keepdims=True), 1e-9)
        for g in ob.vertex_groups:
            g.remove(range(nv))
        for j, g in enumerate(ob.vertex_groups):
            col = W[:, j]
            nz = np.nonzero(col > 1e-5)[0]
            for i in nz:
                g.add([int(i)], float(col[i]), "REPLACE")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", default="4.96")
    ap.add_argument("--falloff", default="4.0")
    ap.add_argument("--smooth", default="3")
    ap.add_argument("--label", default="")
    ap.add_argument("--top", type=int, default=0,
                    help="keep only the N strongest influences (export sim)")
    ap.add_argument("--keep", action="store_true",
                    help="measure the weights as shipped in the GLB")
    ap.add_argument("--edges", type=int, default=40000)
    a = ap.parse_args()

    G.clear()
    q = G.Quad()
    m = M.Motion(q, M.SHOWCASE)

    me = q.mesh.data
    rng = np.random.default_rng(3)
    eidx = rng.choice(len(me.edges), size=min(a.edges, len(me.edges)),
                      replace=False)
    ev = np.array([list(me.edges[i].vertices) for i in eidx])
    rest = np.array([list(v.co) for v in me.vertices])
    rest_len = np.linalg.norm(rest[ev[:, 0]] - rest[ev[:, 1]], axis=1)
    keep = rest_len > 2e-3
    ev, rest_len = ev[keep], rest_len[keep]

    fall = [float(x) for x in a.falloff.split(",")]
    sms = [int(x) for x in a.smooth.split(",")]
    frames = [float(x) for x in a.frames.split(",")]

    for fo in fall:
        for sm in sms:
            if not a.keep:
                rebind(q.mesh, q.arm, fo, sm, a.top)
            bpy.context.view_layer.update()
            worst, p99, p95, where = 0.0, 0.0, 0.0, None
            for t in frames:
                m.apply(t)
                bpy.context.view_layer.update()
                dg = bpy.context.evaluated_depsgraph_get()
                ode = q.mesh.evaluated_get(dg)
                dme = ode.to_mesh()
                co = np.empty(len(dme.vertices) * 3)
                dme.vertices.foreach_get("co", co)
                co = co.reshape(-1, 3)
                cur = np.linalg.norm(co[ev[:, 0]] - co[ev[:, 1]], axis=1)
                ratio = cur / rest_len
                w = float(ratio.max())
                if w > worst:
                    worst, where = w, t
                p99 = max(p99, float(np.percentile(ratio, 99)))
                p95 = max(p95, float(np.percentile(ratio, 95)))
                ode.to_mesh_clear()
            print("%-22s falloff %.2f smooth %2d   worst %5.2fx  p99 %4.2f  "
                  "p95 %4.2f   (t=%.2f)"
                  % (a.label, fo, sm, worst, p99, p95, where), flush=True)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    sys.argv = [sys.argv[0]] + args
    main()

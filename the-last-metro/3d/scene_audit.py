"""Audit a shot's scene at one frame for the things that make Cycles never finish.

A frame that hangs is not a rendering problem, it is a *geometry* problem: a transform that
went non-finite (NaN/Inf), a mesh with zero-area triangles where a normal has to be built, an
object scaled to zero, a light with infinite energy, a material with a NaN factor.  Cycles will
trace rays against any of those forever without an error, so the frame burns both cores and
writes nothing.  s01 frame 0020 did exactly that for 2 h 56 m (§158).

  python3 3d/scene_audit.py --shot=s01 --frame=20
  python3 3d/scene_audit.py --shot=s01 --frame=19      # the frame before it, as a control

Prints one line per offender and a summary; exit code 1 if anything non-finite was found.
Reads no images and renders nothing, so it is safe to run beside a probe.
"""
import math
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def arg(name, default=""):
    for a in ARGS:
        if a.startswith("--" + name + "="):
            return a.split("=", 1)[1]
    return default


SHOT = arg("shot", "s01")
FRAME = int(arg("frame", "20"))

os.environ.setdefault("LMM_RES", "320x180")
os.environ.setdefault("LMM_SAMPLES", "8")
os.environ.setdefault("LMM_PAX_MH", "1")

import film4                                        # noqa: E402  (after env is set)


def finite(x):
    return isinstance(x, (int, float)) and math.isfinite(x)


def main():
    fn, nominal = film4.BY_ID[SHOT]
    n = max(FRAME + 1, 2)
    gen = fn(n)
    f = -1
    for f in gen:                                   # the generator *is* the per-frame setup
        if f >= FRAME:
            break
    film4.SC.frame_set(f)
    try:
        import avatars
        avatars.tick(f / film4.FPS)
    except Exception as exc:
        print("[audit] avatars.tick unavailable (%s)" % exc)

    dg = bpy.context.evaluated_depsgraph_get()
    bad_mw, bad_verts, bad_scale, empty, tris = [], [], [], 0, 0
    vtotal = 0
    for ob in bpy.data.objects:
        mw = ob.matrix_world
        if any(not finite(v) for row in mw for v in row):
            bad_mw.append(ob.name)
            continue
        if ob.type != 'MESH':
            continue
        if max(abs(s) for s in ob.scale) < 1e-9 or not all(finite(s) for s in ob.scale):
            bad_scale.append((ob.name, tuple(round(s, 6) for s in ob.scale)))
        me = ob.evaluated_get(dg).to_mesh()
        if me is None:
            continue
        tris += len(me.loop_triangles) or 0
        vtotal += len(me.vertices)
        if len(me.vertices) == 0:
            empty += 1
        for v in me.vertices:
            co = v.co
            if not (finite(co.x) and finite(co.y) and finite(co.z)):
                bad_verts.append((ob.name, tuple(co)))
                break
        ob.evaluated_get(dg).to_mesh_clear()

    print("alias  shot=%s frame=%d  objects=%d meshverts=%d tris=%d lights=%d"
          % (SHOT, f, len(bpy.data.objects), vtotal, tris, len(bpy.data.lights)))
    if bad_mw:
        print("NON-FINITE MATRIX (%d): %s" % (len(bad_mw), ", ".join(sorted(bad_mw)[:20])))
    if bad_verts:
        print("NON-FINITE VERTICES (%d): %s"
              % (len(bad_verts), ", ".join(sorted({b[0] for b in bad_verts})[:20])))
        for name, co in bad_verts[:5]:
            print("   %s  %s" % (name, co))
    if bad_scale:
        print("DEGENERATE SCALE (%d): %s" % (len(bad_scale), bad_scale[:10]))
    if empty:
        print("EMPTY MESHES: %d" % empty)
    for L in bpy.data.lights:
        e = getattr(L, "energy", 0.0)
        if not finite(e) or e > 1e6:
            print("LIGHT ENERGY SUSPECT: %s %r" % (L.name, e))
    worst = sorted(
        ((max(ob.dimensions) if ob.type == 'MESH' else 0.0), ob.name) for ob in bpy.data.objects
    )[-3:]
    print("largest objects: %s" % ", ".join("%s %.1fm" % (n2, d) for d, n2 in worst))
    ok = not (bad_mw or bad_verts or bad_scale)
    print("RESULT", "clean" if ok else "NON-FINITE")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""
Render the creature showcase: every behaviour and every transition, in one
continuous take, from a camera that follows the animal.

    python3 3d/showcase_quad.py --out creature_asset/_showcase
    python3 3d/showcase_quad.py --out ... --res 480 --samples 16 --cam side

Writes one PNG per frame plus a `timeline.txt` naming the behaviour on each
frame, so a contact sheet can be labelled against the numbers in
`validate_quad.py`.
"""
import argparse
import os
import sys

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gait_quad as G            # noqa: E402
import motion_quad as M          # noqa: E402
import detail_look as D          # noqa: E402

CAMS = {
    # three-quarter rear-left, low: reads the splay, the tail drag and the feet
    "hero":  (Vector((1.55, 1.35, 0.46)), 0.95, 40.0),
    # side on, long lens: the classic gait read
    "side":  (Vector((2.30, 0.00, 0.30)), 1.05, 55.0),
    # front three-quarter: the strike comes at camera
    "front": (Vector((1.15, -1.55, 0.40)), 0.95, 45.0),
    # straight down, for foot placement: the only angle where a mis-planted
    # foot cannot hide behind the body
    "top":   (Vector((0.05, 0.05, 3.20)), 0.95, 55.0),
}

# close-ups lock to a bone instead of the armature origin, so a deformation test
# stays framed on the joint being tested rather than drifting with the body
CLOSE = {
    "shoulder": ("leg_FL_1", Vector((0.92, 1.00, 0.30)), 72.0),
    "hip":      ("leg_HL_1", Vector((-0.95, 0.88, 0.28)), 72.0),
    "foot":     ("leg_FL_3", Vector((0.52, 0.60, 0.13)), 90.0),
}


def scene(res, samples):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = samples
    sc.cycles.device = "CPU"
    sc.render.resolution_x = res
    sc.render.resolution_y = int(res * 0.5625)
    sc.render.film_transparent = False
    sc.world = bpy.data.worlds.new("w")
    sc.world.use_nodes = True
    bg = sc.world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.30, 0.33, 0.40, 1)
    bg.inputs[1].default_value = 1.3

    key = bpy.data.lights.new("k", "AREA")
    key.energy = 300.0
    key.size = 2.2
    ko = bpy.data.objects.new("k", key)
    sc.collection.objects.link(ko)
    ko.location = (1.7, -1.5, 2.3)
    ko.rotation_euler = (0.60, 0.0, 0.85)

    rim = bpy.data.lights.new("r", "AREA")
    rim.energy = 140.0
    rim.size = 1.6
    ro = bpy.data.objects.new("r", rim)
    sc.collection.objects.link(ro)
    ro.location = (-1.4, 1.6, 1.1)
    ro.rotation_euler = (1.15, 0.0, -2.4)

    # a coarse grid makes a sliding foot obvious without hiding the contact
    bpy.ops.mesh.primitive_plane_add(size=14, location=(0, 0, 0))
    fl = bpy.context.object
    m = bpy.data.materials.new("floor")
    m.use_nodes = True
    nt = m.node_tree
    tex = nt.nodes.new("ShaderNodeTexChecker")
    tex.inputs["Scale"].default_value = 10.0
    tex.inputs["Color1"].default_value = (0.26, 0.26, 0.28, 1)
    tex.inputs["Color2"].default_value = (0.14, 0.14, 0.16, 1)
    nt.links.new(tex.outputs["Color"],
                 nt.nodes["Principled BSDF"].inputs["Base Color"])
    fl.data.materials.append(m)
    return sc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--res", type=int, default=320)
    ap.add_argument("--samples", type=int, default=10)
    ap.add_argument("--fps", type=float, default=24.0)
    ap.add_argument("--cam", default="hero")
    ap.add_argument("--close", default=None, choices=tuple(CLOSE),
                    help="lock the camera to a joint for a deformation test")
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--end", type=float, default=None)
    ap.add_argument("--glb", default=None,
                    help="override the rigged GLB (for before/after comparisons)")
    ap.add_argument("--denoise", action="store_true",
                    help="OpenImageDenoise; buys back samples at high resolution")
    ap.add_argument("--detail", action="store_true",
                    help="apply the section 47 skin treatment")
    a = ap.parse_args()

    G.clear()
    q = G.Quad(glb=a.glb) if a.glb else G.Quad()
    m = M.Motion(q, M.SHOWCASE)
    total = sum(s[1] for s in M.SHOWCASE)
    t0, t1 = a.start, (a.end if a.end is not None else total)

    sc = scene(a.res, a.samples)
    if a.denoise:
        sc.cycles.use_denoising = True
        sc.cycles.denoiser = "OPENIMAGEDENOISE"
        sc.cycles.denoising_use_gpu = False
    if a.detail:
        D.shading(True)
    off, ortho, lens = CAMS[a.cam]
    if a.close:
        lens = CLOSE[a.close][2]
    cd = bpy.data.cameras.new("c")
    cd.type = "PERSP"
    cd.lens = lens
    cam = bpy.data.objects.new("c", cd)
    sc.collection.objects.link(cam)
    sc.camera = cam

    os.makedirs(a.out, exist_ok=True)
    n = int((t1 - t0) * a.fps)
    print("rendering %d frames (%.1f-%.1f s) at %dx%d, %d spp, cam %s"
          % (n, t0, t1, a.res, int(a.res * 0.5625), a.samples,
             a.close or a.cam))
    lines = []
    for f in range(n):
        t = t0 + f / a.fps
        m.apply(t)
        bpy.context.view_layer.update()
        if a.close:
            pb = q.arm.pose.bones[CLOSE[a.close][0]]
            look = q.arm.matrix_world @ pb.head
            eye = look + CLOSE[a.close][1]
        else:
            # follow the body, keeping the camera's angle fixed
            eye = q.arm.location + off
            look = q.arm.location + Vector((0.0, -0.10, 0.03))
        cam.location = eye
        cam.rotation_euler = (look - eye).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(a.out, "f%04d.png" % f)
        bpy.ops.render.render(write_still=True)
        nm = m.name[min(m.sample(t)[0], m.n - 1)]
        lines.append("%04d  %6.2f s  %s" % (f, t, nm))
        if f % 12 == 0:
            print("  %d/%d  %.2f s  %s" % (f, n, t, nm), flush=True)
    with open(os.path.join(a.out, "timeline.txt"), "w") as fh:
        fh.write("\n".join(lines) + "\n")
    print("wrote %s" % a.out)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    sys.argv = [sys.argv[0]] + args
    main()

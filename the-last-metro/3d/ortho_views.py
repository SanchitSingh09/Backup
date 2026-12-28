#!/usr/bin/env python3
"""
Orthographic elevations with a camera basis that is built explicitly instead of
being derived, so a pixel maps to a known world coordinate.

`anchor_views.py` used `(-d).to_track_quat("-Z", "Y")`.  For the top view the
requested up hint is parallel to the view direction, the quaternion solve is
degenerate, and the roll falls back to an arbitrary value -- the top grid came
out rotated by an unknown angle, and a square grid on a radially symmetric model
hides rotation completely.  So every x/y read off that image was in a frame
nobody had measured.

Here each camera's rotation is written down as a matrix, and the axes are printed
on the image.  Views:

    xy  (top)    image right = +X,  image up = +Y
    yz  (side)   image right = +Y,  image up = +Z
    xz  (front)  image right = +X,  image up = +Z

    python3 3d/ortho_views.py --in /tmp/model_b_lite.glb --out creature_asset/_ortho \
        --marks 3d/feet_probe.json
"""
import argparse
import json
import os
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector

RES = 860
HALF = 0.55

# camera at +axis, looking back at the origin; rows are the camera axes in world
VIEWS = {
    #        position        X_cam        Y_cam        Z_cam
    "xy": (Vector((0, 0, 3)), Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))),
    "yz": (Vector((3, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1)), Vector((1, 0, 0))),
    "xz": (Vector((0, -3, 0)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, -1, 0))),
}
AXIS_LABEL = {"xy": ("+X right", "+Y up"), "yz": ("+Y right", "+Z up"),
              "xz": ("+X right", "+Z up")}

MARK_COLOURS = [(255, 80, 80), (90, 220, 120), (90, 170, 255), (245, 220, 80),
                (240, 120, 240), (120, 245, 235)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="src", required=True)
    ap.add_argument("--out", default="creature_asset/_ortho")
    ap.add_argument("--marks", default=None, help="json: {label: [x,y,z]} or list")
    ap.add_argument("--grid", type=float, default=0.1)
    ap.add_argument("--half", type=float, default=HALF)
    a = ap.parse_args()

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a.src)
    ob = [o for o in bpy.data.objects if o.type == "MESH"][0]
    bpy.context.view_layer.update()

    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 14
    sc.cycles.device = "CPU"
    mat = bpy.data.materials.new("clay")
    nb = None
    mat.use_nodes = True
    nb = mat.node_tree.nodes["Principled BSDF"]
    nb.inputs["Base Color"].default_value = (0.66, 0.64, 0.60, 1)
    nb.inputs["Roughness"].default_value = 0.9
    ob.data.materials.clear()
    ob.data.materials.append(mat)
    sc.render.resolution_x = sc.render.resolution_y = RES
    sc.world = bpy.data.worlds.new("w")
    sc.world.use_nodes = True
    bgn = sc.world.node_tree.nodes["Background"]
    bgn.inputs[0].default_value = (0.18, 0.20, 0.24, 1)
    bgn.inputs[1].default_value = 1.3

    cd = bpy.data.cameras.new("c")
    cd.type = "ORTHO"
    cd.ortho_scale = a.half * 2.0
    cam = bpy.data.objects.new("c", cd)
    sc.collection.objects.link(cam)
    sc.camera = cam

    marks = {}
    if a.marks:
        with open(a.marks) as f:
            raw = json.load(f)
        marks = raw if isinstance(raw, dict) else {"m%d" % i: p for i, p in enumerate(raw)}

    os.makedirs(a.out, exist_ok=True)
    from PIL import Image, ImageDraw

    def to_px(p):
        co = world_to_camera_view(sc, cam, Vector(p))
        return co.x * RES, (1.0 - co.y) * RES

    for name, (pos, xc, yc, zc) in VIEWS.items():
        cam.matrix_world = Matrix((xc, yc, zc)).transposed().to_4x4()
        cam.location = pos
        f = os.path.join(a.out, "%s.png" % name)
        sc.render.filepath = f
        bpy.ops.render.render(write_still=True)

        img = Image.open(f).convert("RGB")
        dr = ImageDraw.Draw(img, "RGBA")
        # grid in world space, projected -- lines are drawn from real coordinates
        g = a.grid
        k = int(a.half / g)
        for i in range(-k, k + 1):
            v = i * g
            major = (i % 5 == 0)
            col = (255, 255, 255, 90) if major else (255, 255, 255, 34)
            # line of constant coordinate i: vary the other axis
            for ax, fixed in ((0, v), (1, v)):
                pass
            if name == "xy":
                p0, p1 = to_px((v, -a.half, 0)), to_px((v, a.half, 0))
                dr.line([p0, p1], fill=col, width=1)
                p0, p1 = to_px((-a.half, v, 0)), to_px((a.half, v, 0))
                dr.line([p0, p1], fill=col, width=1)
            elif name == "yz":
                p0, p1 = to_px((0, v, -a.half)), to_px((0, v, a.half))
                dr.line([p0, p1], fill=col, width=1)
                p0, p1 = to_px((0, -a.half, v)), to_px((0, a.half, v))
                dr.line([p0, p1], fill=col, width=1)
            else:
                p0, p1 = to_px((v, 0, -a.half)), to_px((v, 0, a.half))
                dr.line([p0, p1], fill=col, width=1)
                p0, p1 = to_px((-a.half, 0, v)), to_px((a.half, 0, v))
                dr.line([p0, p1], fill=col, width=1)
        # axis numbers on the top and left edges
        for i in range(-k, k + 1, 5):
            v = i * g
            if name == "xy":
                x, y = to_px((v, a.half, 0))
                dr.text((x + 2, 4), "%+.1f" % v, fill=(255, 255, 255, 215))
                x, y = to_px((-a.half, v, 0))
                dr.text((4, y + 1), "%+.1f" % v, fill=(255, 255, 255, 215))
            elif name == "yz":
                x, y = to_px((0, v, a.half))
                dr.text((x + 2, 4), "%+.1f" % v, fill=(255, 255, 255, 215))
                x, y = to_px((0, -a.half, v))
                dr.text((4, y + 1), "%+.1f" % v, fill=(255, 255, 255, 215))
            else:
                x, y = to_px((v, 0, a.half))
                dr.text((x + 2, 4), "%+.1f" % v, fill=(255, 255, 255, 215))
                x, y = to_px((-a.half, 0, v))
                dr.text((4, y + 1), "%+.1f" % v, fill=(255, 255, 255, 215))
        dr.text((6, RES - 16), "%s   %s, %s   grid %.2f m"
                % (name, *AXIS_LABEL[name], g), fill=(255, 255, 255, 240))
        for i, (lab, p) in enumerate(marks.items()):
            x, y = to_px(p)
            c = MARK_COLOURS[i % len(MARK_COLOURS)]
            dr.line([(x - 7, y), (x + 7, y)], fill=c + (255,), width=2)
            dr.line([(x, y - 7), (x, y + 7)], fill=c + (255,), width=2)
            dr.text((x + 8, y - 12), lab, fill=c + (255,))
        img.save(f)
        print("wrote", f)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    sys.argv = [sys.argv[0]] + args
    main()

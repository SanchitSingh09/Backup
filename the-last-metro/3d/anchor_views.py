#!/usr/bin/env python3
"""
Render the prepared quadruped with a metric grid so limb anchors can be read off
the geometry instead of guessed by a heuristic.

Top (looking down -Z), side (looking along -X) and front (looking along +Y) are
orthographic, so one pixel is a known number of metres and a coordinate read from
the image is the coordinate in the rig.

    python3 3d/anchor_views.py --in /tmp/model_b_lite.glb --out creature_asset/_anchors
"""
import argparse
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

HALF = 0.62          # metres either side of centre shown in each view
RES = 900            # pixels


def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def prepare(src, align=True):
    """same preparation the rig uses: import, PCA-align, strip ground"""
    bpy.ops.import_scene.gltf(filepath=src)
    ob = [o for o in bpy.data.objects if o.type == "MESH"][0]
    bpy.context.view_layer.update()
    pts = np.array([[(ob.matrix_world @ v.co).x, (ob.matrix_world @ v.co).y]
                    for v in ob.data.vertices])
    pts = pts - pts.mean(axis=0)
    evals, evecs = np.linalg.eigh(np.cov(pts.T))
    major = evecs[:, int(np.argmax(evals))]
    angle = math.atan2(major[1], major[0]) - math.pi / 2.0
    if align:
        ob.rotation_euler[2] += angle
    else:
        angle = 0.0
    bpy.context.view_layer.update()
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return ob, math.degrees(angle)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="src", required=True)
    ap.add_argument("--out", default="creature_asset/_anchors")
    ap.add_argument("--no-align", action="store_true")
    a = ap.parse_args()

    clear()
    ob, angle = prepare(a.src, align=not a.no_align)
    vs = [ob.matrix_world @ v.co for v in ob.data.vertices]
    lo = Vector((min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs)))
    hi = Vector((max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs)))
    centre = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, (lo.z + hi.z) / 2))
    print(json.dumps({"pca_deg": round(angle, 2),
                      "bbox": [round(hi.x - lo.x, 3), round(hi.y - lo.y, 3), round(hi.z - lo.z, 3)],
                      "centre": [round(c, 3) for c in centre]}))

    sc = bpy.context.scene
    # Workbench needs EGL, which this headless build does not have, so the views
    # are Cycles with a flat clay material and a bright world: geometry only.
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 12
    sc.cycles.device = "CPU"
    flat = bpy.data.materials.new("clay")
    flat.use_nodes = True
    nb = flat.node_tree.nodes["Principled BSDF"]
    nb.inputs["Base Color"].default_value = (0.62, 0.60, 0.57, 1)
    nb.inputs["Roughness"].default_value = 0.85
    ob.data.materials.clear()
    ob.data.materials.append(flat)
    sc.render.film_transparent = False
    sc.render.resolution_x = sc.render.resolution_y = RES
    sc.world = bpy.data.worlds.new("w")
    sc.world.use_nodes = True
    sc.world.node_tree.nodes["Background"].inputs[0].default_value = (0.25, 0.26, 0.30, 1)
    sc.world.node_tree.nodes["Background"].inputs[1].default_value = 1.6

    cd = bpy.data.cameras.new("c")
    cd.type = "ORTHO"
    cd.ortho_scale = HALF * 2.0
    cam = bpy.data.objects.new("c", cd)
    sc.collection.objects.link(cam)
    sc.camera = cam

    os.makedirs(a.out, exist_ok=True)
    views = {
        # name: (camera direction from centre, up axis)
        "top": (Vector((0, 0, 3)), Vector((0, 1, 0))),
        "side": (Vector((3, 0, 0)), Vector((0, 0, 1))),
        "front": (Vector((0, -3, 0)), Vector((0, 0, 1))),
    }
    meta = {"centre": [centre.x, centre.y, centre.z], "half": HALF, "res": RES, "views": {}}
    for name, (d, up) in views.items():
        cam.location = centre + d
        cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(a.out, "%s.png" % name)
        bpy.ops.render.render(write_still=True)
        meta["views"][name] = {"dir": [d.x, d.y, d.z]}
    with open(os.path.join(a.out, "meta.json"), "w") as f:
        json.dump(meta, f, indent=1)
    print("wrote", a.out)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    sys.argv = [sys.argv[0]] + args
    main()

#!/usr/bin/env python3
"""
Prepare the uploaded quadruped scan for the film.

The source GLBs are 5M-triangle photogrammetry scans with 4K textures, no rig and
no animation.  This step makes them usable: decimate to a workable density,
shrink textures, orient and scale to metres, and save both a compact GLB for the
render pipeline and a turntable so the shape can be checked before rigging.

    python3 3d/prep_creature.py --in /tmp/model_a.glb --tris 120000 --out 3d/assets/creature_quad.glb
"""
import argparse
import math
import os
import sys

import bpy
from mathutils import Vector


def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="src", required=True)
    ap.add_argument("--out", default="3d/assets/creature_quad.glb")
    ap.add_argument("--tris", type=int, default=120000)
    ap.add_argument("--tex", type=int, default=2048)
    ap.add_argument("--turn", default=None)
    a = ap.parse_args()

    clear()
    bpy.ops.import_scene.gltf(filepath=a.src)
    ob = [o for o in bpy.data.objects if o.type == "MESH"][0]
    me = ob.data
    me.calc_loop_triangles()
    tris0 = len(me.loop_triangles)

    # ---- decimate to a density the renderer can carry -----------------------
    target = max(8000, a.tris)
    ratio = min(1.0, target / max(1, tris0))
    bpy.context.view_layer.objects.active = ob
    if ratio < 0.999:
        m = ob.modifiers.new("dec", "DECIMATE")
        m.decimate_type = "COLLAPSE"
        m.ratio = ratio
        m.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=m.name)
    me = ob.data
    me.calc_loop_triangles()
    print("decimated %d -> %d tris (ratio %.4f)" % (tris0, len(me.loop_triangles), ratio))

    # ---- orient: the scan arrives Z-up but lying on its side in some uploads;
    # stand it on the floor and face it down -Y, which is where the film cameras
    # look.  Measured from the bounding box rather than assumed.
    bpy.context.view_layer.update()
    bb = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    lo = Vector((min(v.x for v in bb), min(v.y for v in bb), min(v.z for v in bb)))
    hi = Vector((max(v.x for v in bb), max(v.y for v in bb), max(v.z for v in bb)))
    dim = hi - lo
    print("raw bbox %.3f x %.3f x %.3f" % (dim.x, dim.y, dim.z))
    # longest horizontal axis is the body axis; put it on +Y, floor at z=0
    if dim.x > dim.y:
        ob.rotation_euler[2] = math.radians(90)
        bpy.context.view_layer.update()
        bb = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
        lo = Vector((min(v.x for v in bb), min(v.y for v in bb), min(v.z for v in bb)))
        hi = Vector((max(v.x for v in bb), max(v.y for v in bb), max(v.z for v in bb)))
    ob.location = (-(lo.x + hi.x) * 0.5, -(lo.y + hi.y) * 0.5, -lo.z)
    bpy.context.view_layer.update()
    bb = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    lo = Vector((min(v.x for v in bb), min(v.y for v in bb), min(v.z for v in bb)))
    hi = Vector((max(v.x for v in bb), max(v.y for v in bb), max(v.z for v in bb)))
    dim = hi - lo
    print("oriented bbox %.3f x %.3f x %.3f (body %.2f m long, %.2f m tall)"
          % (dim.x, dim.y, dim.z, dim.y, dim.z))

    # ---- textures down to a sane size ---------------------------------------
    for img in bpy.data.images:
        if img.size[0] > a.tex:
            img.scale(a.tex, a.tex)
            print("texture %s -> %d" % (img.name[:28], a.tex))
        img.pack()

    for o in bpy.data.objects:
        o.select_set(True)
    out = a.out if os.path.isabs(a.out) else os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), a.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=out, export_format="GLB",
                              export_apply=True, export_yup=True)
    print("wrote %s (%.1f MB)" % (out, os.path.getsize(out) / 1e6))

    # ---- turntable: four views on a neutral floor ---------------------------
    if a.turn:
        sc = bpy.context.scene
        sc.render.engine = "CYCLES"
        sc.cycles.samples = 24
        sc.cycles.device = "CPU"
        sc.render.resolution_x, sc.render.resolution_y = 420, 300
        sc.render.film_transparent = False
        world = bpy.data.worlds.new("w")
        sc.world = world
        world.use_nodes = True
        world.node_tree.nodes["Background"].inputs[0].default_value = (0.05, 0.055, 0.07, 1)
        world.node_tree.nodes["Background"].inputs[1].default_value = 1.0
        bpy.ops.mesh.primitive_plane_add(size=8, location=(0, 0, 0))
        floor = bpy.context.object
        fm = bpy.data.materials.new("floor")
        fm.use_nodes = True
        fm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.09, 0.09, 0.10, 1)
        fm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.8
        floor.data.materials.append(fm)
        key = bpy.data.lights.new("key", "AREA")
        key.energy = 400
        key.size = 3
        ko = bpy.data.objects.new("key", key)
        sc.collection.objects.link(ko)
        ko.location = (2.6, -2.2, 2.8)
        ko.rotation_euler = (math.radians(55), 0, math.radians(50))
        cam_d = bpy.data.cameras.new("c")
        cam_d.lens = 55
        cam = bpy.data.objects.new("c", cam_d)
        sc.collection.objects.link(cam)
        sc.camera = cam
        outdir = os.path.join(os.path.dirname(out), "_turntable")
        os.makedirs(outdir, exist_ok=True)
        for i in range(4):
            ang = math.radians(45 + i * 90)
            r = 1.9
            cam.location = (math.sin(ang) * r, -math.cos(ang) * r, 0.85)
            direction = Vector((0, 0, 0.45)) - Vector(cam.location)
            cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
            sc.render.filepath = os.path.join(outdir, "turn_%d.png" % i)
            bpy.ops.render.render(write_still=True)
        print("turntable in", outdir)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    sys.argv = [sys.argv[0]] + args
    main()

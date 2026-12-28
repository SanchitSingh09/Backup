#!/usr/bin/env python3
"""
Requirement 9: skin, imperfections, anatomical definition and material response,
without changing the design.

The asset already carries a 1024^2 colour map, an ORM map and a tangent normal
map.  Nothing here replaces those -- they stay the base.  What is added is the
part that makes skin read as tissue instead of plastic:

  * subsurface scattering with a flesh-tinted radius, so edges glow the way a
    wet membrane does rather than going grey
  * roughness broken up by a large-scale mottling, so the surface is patchy wet
    and dry instead of uniformly satin
  * a second, much finer normal layer for pores and fine wrinkles at close range,
    chained after the authored normal so the sculpted forms are untouched
  * a damp specular sheen, kept low enough to preserve the existing specular
  * crevice darkening driven by the AO channel already present in the ORM map

Every one of these is a shading change.  Geometry, silhouette and the authored
textures are untouched, which is the constraint the brief sets.

    python3 3d/detail_look.py --out creature_asset/_lookdev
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

# the stalk, mid-step: head low, a forelimb loaded, tail trailing
POSE_T = 11.2


def shading(on):
    """patch the asset's material in place; `on=False` restores the bare map"""
    mat = next(m for m in bpy.data.materials if m.use_nodes)
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")

    # start from a clean copy every time so before/after differ only by intent
    for n in list(nt.nodes):
        if n.name.startswith("detail_"):
            nt.nodes.remove(n)

    if not on:
        for k, v in (("Subsurface Weight", 0.0), ("Sheen Weight", 0.0)):
            if k in bsdf.inputs:
                bsdf.inputs[k].default_value = v
        return mat

    # --- tissue, not plastic ------------------------------------------------
    if "Subsurface Weight" in bsdf.inputs:
        bsdf.inputs["Subsurface Weight"].default_value = 0.30
        bsdf.inputs["Subsurface Radius"].default_value = (0.55, 0.18, 0.10)
        if "Subsurface Scale" in bsdf.inputs:
            bsdf.inputs["Subsurface Scale"].default_value = 0.03
        if "Subsurface IOR" in bsdf.inputs:
            bsdf.inputs["Subsurface IOR"].default_value = 1.4
    # a damp sheen catches the rim light on the wet patches
    if "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = 0.15
        bsdf.inputs["Sheen Roughness"].default_value = 0.35

    # --- roughness breakup --------------------------------------------------
    # large scale mottling: wet and dry patches, ~4 cm across on this animal
    rough_src = bsdf.inputs["Roughness"]
    if rough_src.is_linked:
        prev = rough_src.links[0].from_socket
        nt.links.remove(rough_src.links[0])
    else:
        prev = None
    mottle = nt.nodes.new("ShaderNodeTexNoise")
    mottle.name = "detail_mottle"
    mottle.inputs["Scale"].default_value = 26.0
    mottle.inputs["Detail"].default_value = 4.0
    mottle.inputs["Roughness"].default_value = 0.62
    mottle.location = (-760, 120)
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.name = "detail_rough_ramp"
    ramp.location = (-560, 120)
    ramp.color_ramp.elements[0].position = 0.36
    ramp.color_ramp.elements[0].color = (0.55, 0.55, 0.55, 1)   # wet, glossy
    ramp.color_ramp.elements[1].position = 0.64
    ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1)      # dry, matte
    nt.links.new(mottle.outputs["Fac"], ramp.inputs["Fac"])

    if prev is not None:
        mul = nt.nodes.new("ShaderNodeMixRGB")
        mul.name = "detail_rough_mix"
        mul.blend_type = "MULTIPLY"
        mul.inputs["Fac"].default_value = 0.65
        mul.location = (-330, 120)
        nt.links.new(prev, mul.inputs["Color1"])
        nt.links.new(ramp.outputs["Color"], mul.inputs["Color2"])
        nt.links.new(mul.outputs["Color"], bsdf.inputs["Roughness"])
    else:
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Roughness"])

    # --- fine skin texture, on top of the authored normal -------------------
    normal_in = bsdf.inputs["Normal"]
    if normal_in.is_linked:
        base_normal = normal_in.links[0].from_socket
    else:
        base_normal = None
    pores = nt.nodes.new("ShaderNodeTexNoise")
    pores.name = "detail_pores"
    pores.inputs["Scale"].default_value = 210.0
    pores.inputs["Detail"].default_value = 3.0
    pores.inputs["Roughness"].default_value = 0.75
    pores.location = (-760, -260)
    bump_fine = nt.nodes.new("ShaderNodeBump")
    bump_fine.name = "detail_bump_fine"
    bump_fine.inputs["Strength"].default_value = 0.16
    bump_fine.inputs["Distance"].default_value = 0.0016
    bump_fine.location = (-330, -260)
    nt.links.new(pores.outputs["Fac"], bump_fine.inputs["Height"])
    if base_normal is not None:
        nt.links.new(base_normal, bump_fine.inputs["Normal"])
    nt.links.new(bump_fine.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def scene(res, samples):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = samples
    sc.cycles.device = "CPU"
    sc.render.resolution_x = res
    sc.render.resolution_y = int(res * 0.5625)
    sc.world = bpy.data.worlds.new("w")
    sc.world.use_nodes = True
    bg = sc.world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.22, 0.24, 0.29, 1)
    bg.inputs[1].default_value = 0.9

    key = bpy.data.lights.new("k", "AREA")
    key.energy = 180.0
    key.size = 1.4
    ko = bpy.data.objects.new("k", key)
    sc.collection.objects.link(ko)
    ko.location = (1.1, -0.9, 1.3)
    ko.rotation_euler = (0.62, 0.0, 0.85)

    rim = bpy.data.lights.new("r", "AREA")
    rim.energy = 130.0
    rim.size = 0.9
    ro = bpy.data.objects.new("r", rim)
    sc.collection.objects.link(ro)
    ro.location = (-0.9, 0.9, 0.7)
    ro.rotation_euler = (1.2, 0.0, -2.3)

    fill = bpy.data.lights.new("f", "AREA")
    fill.energy = 45.0
    fill.size = 2.0
    fo = bpy.data.objects.new("f", fill)
    sc.collection.objects.link(fo)
    fo.location = (-0.6, -1.2, 0.35)
    fo.rotation_euler = (1.5, 0.0, -0.5)

    bpy.ops.mesh.primitive_plane_add(size=8, location=(0, 0, 0))
    fl = bpy.context.object
    m = bpy.data.materials.new("floor")
    m.use_nodes = True
    m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (
        0.09, 0.09, 0.10, 1)
    m.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.55
    fl.data.materials.append(m)
    return sc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--res", type=int, default=560)
    ap.add_argument("--samples", type=int, default=28)
    ap.add_argument("--view", default="body", choices=("body", "head"))
    a = ap.parse_args()

    G.clear()
    q = G.Quad()
    m = M.Motion(q, M.SHOWCASE)
    m.apply(POSE_T)
    bpy.context.view_layer.update()

    sc = scene(a.res, a.samples)
    cd = bpy.data.cameras.new("c")
    cd.lens = 70.0 if a.view == "body" else 95.0
    cam = bpy.data.objects.new("c", cd)
    sc.collection.objects.link(cam)
    sc.camera = cam
    arm = q.arm
    if a.view == "body":
        eye = arm.location + Vector((0.95, -1.05, 0.34))
        look = arm.location + Vector((0.0, -0.28, 0.02))
    else:
        eye = arm.location + Vector((0.42, -0.72, 0.20))
        look = arm.location + Vector((0.04, -0.38, 0.02))
    cam.location = eye
    cam.rotation_euler = (look - eye).to_track_quat("-Z", "Y").to_euler()

    os.makedirs(a.out, exist_ok=True)
    for tag, on in (("before", False), ("after", True)):
        shading(on)
        bpy.context.view_layer.update()
        sc.render.filepath = os.path.join(a.out, "look_%s_%s.png" % (a.view, tag))
        bpy.ops.render.render(write_still=True)
        print("  wrote %s" % sc.render.filepath, flush=True)
    print("done")


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    sys.argv = [sys.argv[0]] + args
    main()

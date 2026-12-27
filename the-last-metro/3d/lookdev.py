"""
THE LAST METRO — look-dev library for the 3D sets.

Everything here is about getting the *look* of take 3 out of grey-box territory:

  wet_floor()     dark, puddle-varied roughness so practicals streak across it
  concrete()      subtle bump + dirt, kills the flat plastic read
  haze()          real volumetric cube (low density, anisotropic back-scatter)
  practical()     visible fluorescent tube geometry + its area light
  creature_rim()  cold back light that separates the creature from the crowd
  grade_world()   per-set world colour, exposure and fog pairing

All helpers are additive: existing sets keep their layout, only materials,
lights and atmosphere change.
"""
import bpy, math
import numpy as np
from mathutils import Vector


def _nodes(mat):
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        if n.type not in ("OUTPUT_MATERIAL",):
            nt.nodes.remove(n)
    out = [n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"][0]
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs[0], out.inputs[0])
    return nt, bsdf


def wet_floor(name="wet_floor", base=(0.045, 0.047, 0.055), puddle=0.55,
              scale=3.2, rough_dry=0.42, rough_wet=0.045):
    """dark platform concrete with standing water"""
    mat = bpy.data.materials.new(name)
    nt, bsdf = _nodes(mat)
    bsdf.inputs["Base Color"].default_value = (*base, 1)
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["IOR"].default_value = 1.42
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.55

    coord = nt.nodes.new("ShaderNodeTexCoord")
    # puddle mask
    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = scale
    n1.inputs["Detail"].default_value = 4.0
    n1.inputs["Roughness"].default_value = 0.62
    nt.links.new(coord.outputs["Object"], n1.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 1.0 - puddle
    ramp.color_ramp.elements[0].color = (rough_wet, rough_wet, rough_wet, 1)
    ramp.color_ramp.elements[1].position = 1.0 - puddle + 0.16
    ramp.color_ramp.elements[1].color = (rough_dry, rough_dry, rough_dry, 1)
    nt.links.new(n1.outputs["Fac"], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], bsdf.inputs["Roughness"])

    # fine surface grain
    n2 = nt.nodes.new("ShaderNodeTexNoise")
    n2.inputs["Scale"].default_value = 90.0
    n2.inputs["Detail"].default_value = 6.0
    nt.links.new(coord.outputs["Object"], n2.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.12
    bump.inputs["Distance"].default_value = 0.02
    nt.links.new(n2.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def concrete(name="lookdev_concrete", base=(0.11, 0.113, 0.12), bump_scale=24.0,
             bump_strength=0.22, dirt=0.35):
    mat = bpy.data.materials.new(name)
    nt, bsdf = _nodes(mat)
    coord = nt.nodes.new("ShaderNodeTexCoord")

    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 2.2
    n1.inputs["Detail"].default_value = 8.0
    n1.inputs["Roughness"].default_value = 0.7
    nt.links.new(coord.outputs["Object"], n1.inputs["Vector"])

    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = 'RGBA'
    mix.inputs[6].default_value = (*base, 1)
    mix.inputs[7].default_value = (base[0] * (1 - dirt), base[1] * (1 - dirt),
                                   base[2] * (1 - dirt) * 0.9, 1)
    nt.links.new(n1.outputs["Fac"], mix.inputs[0])
    nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])

    rough = nt.nodes.new("ShaderNodeMapRange")
    rough.inputs[1].default_value = 0.0
    rough.inputs[2].default_value = 1.0
    rough.inputs[3].default_value = 0.78          # damp concrete
    rough.inputs[4].default_value = 0.42
    nt.links.new(n1.outputs["Fac"], rough.inputs[0])
    nt.links.new(rough.outputs[0], bsdf.inputs["Roughness"])

    n2 = nt.nodes.new("ShaderNodeTexNoise")
    n2.inputs["Scale"].default_value = bump_scale * 4
    n2.inputs["Detail"].default_value = 8.0
    nt.links.new(coord.outputs["Object"], n2.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = 0.015
    nt.links.new(n2.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def haze(size=(80, 120, 14), loc=(0, 30, 5), density=0.012,
         color=(0.55, 0.66, 0.85), anisotropy=0.45):
    """real volumetric air — the thing that makes shafts read as light"""
    mat = bpy.data.materials.new("haze")
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL":
            nt.nodes.remove(n)
    out = [n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"][0]
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (*color, 1)
    vol.inputs["Density"].default_value = density
    vol.inputs["Anisotropy"].default_value = anisotropy
    nt.links.new(vol.outputs[0], out.inputs["Volume"])

    bpy.ops.mesh.primitive_cube_add(location=loc)
    ob = bpy.context.object
    ob.name = "haze"
    ob.scale = (size[0] / 2, size[1] / 2, size[2] / 2)
    ob.data.materials.append(mat)
    ob.visible_shadow = False
    return ob


def practical(loc, length=1.2, color=(0.80, 0.88, 1.0), power=55.0, radius=0.06,
              fixture=True, rot=(0, 0, 0)):
    """visible fluorescent tube + its area light"""
    if fixture:
        bpy.ops.mesh.primitive_cylinder_add(radius=radius, depth=length,
                                            location=loc, rotation=(0, math.pi / 2, 0))
        tube = bpy.context.object
        tube.name = "ptube"
        m = bpy.data.materials.new("ptube_mat")
        m.use_nodes = True
        nt = m.node_tree
        for n in list(nt.nodes):
            if n.type != "OUTPUT_MATERIAL":
                nt.nodes.remove(n)
        out = [n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"][0]
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs[0].default_value = (*color, 1)
        em.inputs[1].default_value = 12.0
        nt.links.new(em.outputs[0], out.inputs[0])
        tube.data.materials.append(m)

    bpy.ops.object.light_add(type='AREA', location=loc, rotation=rot)
    L = bpy.context.object
    L.name = "practical"
    L.data.energy = power
    L.data.size = length
    L.data.size_y = 0.18
    L.data.color = color
    return L


def creature_rim(target_getter, color=(0.52, 0.72, 1.0), power=900.0, size=1.6,
                 offset=(0.0, 2.4, 2.2)):
    """cold back light that rides with the creature"""
    loc = Vector(target_getter()) + Vector(offset)
    bpy.ops.object.light_add(type='AREA', location=loc)
    L = bpy.context.object
    L.name = "creature_rim"
    L.data.energy = power
    L.data.size = size
    L.data.color = color
    d = Vector(target_getter()) - L.location
    L.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    return L


def grade_world(color, strength=1.0, exposure=0.0):
    w = bpy.data.worlds.new("W_lookdev" if bpy.data.worlds.get("W") else "W")
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (*color, 1)
    bg.inputs[1].default_value = strength
    bpy.context.scene.world = w
    bpy.context.scene.view_settings.exposure = exposure
    return w

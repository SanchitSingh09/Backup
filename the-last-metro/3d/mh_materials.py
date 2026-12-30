"""Materials and hair for the CC0 MakeHuman humans.

None of these use image textures except the eyeball.  There is a reason: the MakeHuman
*base* assets shipped with the core repository (mesh, rig, weights, eye meshes) do **not**
include body skin textures -- those live in the separate system-asset pack, which is not
reachable from here.  Rather than ship a model with no skin at all, the skin is built from
object-space masks plus subsurface scattering, so it has real tonal variation, pores and
lips without a texture.

The masks use **Object** coordinates, so they follow the figure when it is moved or scaled.
They are keyed to the head's actual measured landmarks (eye line z = 1.573 m on the base
build), which is why the constants below look arbitrary -- they are measured, not chosen.
"""

import bpy


def _nt(mat):
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        if n.type == "BSDF_PRINCIPLED":
            return nt, n
    return nt, None


def _obj_coords(nt):
    tc = nt.nodes.new("ShaderNodeTexCoord")
    return tc.outputs["Object"]


def _noise(nt, coords, scale, detail=6.0, rough=0.55):
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    n.inputs["Roughness"].default_value = rough
    if coords is not None:
        nt.links.new(coords, n.inputs["Vector"])
    return n


def _sep(nt, coords):
    s = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(coords, s.inputs[0])
    return s


def _maprange(nt, src, a, b, c=0.0, d=1.0):
    """MapRange that insists on ascending From values.

    The first version of this module passed descending ranges (From Min > From Max) to
    build the lip band.  Blender clamps the *output*, not the input, so a descending range
    evaluates to 1 over the entire face -- which painted a pink stripe from the hairline to
    the chin and took a mask-as-emission render to find.  Every helper below is built from
    ascending ranges only, so that class of bug cannot recur.
    """
    if a > b:
        raise ValueError("_maprange needs ascending From values, got %r..%r" % (a, b))
    m = nt.nodes.new("ShaderNodeMapRange")
    nt.links.new(src, m.inputs["Value"])
    m.inputs["From Min"].default_value = a
    m.inputs["From Max"].default_value = b
    m.inputs["To Min"].default_value = c
    m.inputs["To Max"].default_value = d
    return m


def _sub(nt, src, k):
    n = nt.nodes.new("ShaderNodeMath")
    n.operation = "SUBTRACT"
    nt.links.new(src, n.inputs[0])
    n.inputs[1].default_value = k
    return n


def _band(nt, src, centre, half):
    """1 at `centre`, smoothly 0 at +/-`half`.  Ascending by construction."""
    d = _sub(nt, src, centre)
    ab = nt.nodes.new("ShaderNodeMath")
    ab.operation = "ABSOLUTE"
    nt.links.new(d.outputs[0], ab.inputs[0])
    m = nt.nodes.new("ShaderNodeMapRange")
    nt.links.new(ab.outputs[0], m.inputs["Value"])
    m.inputs["From Min"].default_value = 0.0
    m.inputs["From Max"].default_value = half
    m.inputs["To Min"].default_value = 1.0
    m.inputs["To Max"].default_value = 0.0
    return m


def _sock(x):
    """accept a node or a socket, so helpers can be nested without .outputs[0] noise"""
    return x.outputs[0] if hasattr(x, "outputs") else x


def _mul(nt, a, b):
    n = nt.nodes.new("ShaderNodeMath")
    n.operation = "MULTIPLY"
    nt.links.new(_sock(a), n.inputs[0])
    nt.links.new(_sock(b), n.inputs[1])
    return n


def _min(nt, a, b):
    n = nt.nodes.new("ShaderNodeMath")
    n.operation = "MINIMUM"
    nt.links.new(_sock(a), n.inputs[0])
    nt.links.new(_sock(b), n.inputs[1])
    return n


def skin_mat(name, tone=(0.46, 0.31, 0.24), eye_z=1.573, mouth_z=1.492,
             brow_z=1.605):
    """Skin: base tone, mottling, pores, lips and a brow shadow, all object-space.

    `eye_z`, `mouth_z` and `brow_z` are the measured heights of those landmarks on the
    built mesh; pass different values if the figure is built at another scale.
    """
    mat = bpy.data.materials.new(name)
    nt, bsdf = _nt(mat)
    coords = _obj_coords(nt)
    xyz = _sep(nt, coords)

    # --- base tone with slow mottling, so skin is not one flat colour
    mottle = _noise(nt, coords, 22.0, 4.0, 0.6)
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MIX"
    mix.inputs[0].default_value = 0.22
    mix.inputs[6].default_value = (tone[0], tone[1], tone[2], 1.0)
    mix.inputs[7].default_value = (tone[0] * 0.80, tone[1] * 0.72, tone[2] * 0.72, 1.0)
    nt.links.new(mottle.outputs["Fac"], mix.inputs[0])

    # --- lips: a narrow band at mouth height, narrow in x, only on the front of the face
    zband = _band(nt, xyz.outputs["Z"], mouth_z, 0.011)
    xband = _band(nt, xyz.outputs["X"], 0.0, 0.020)
    yfront = _maprange(nt, xyz.outputs["Y"], -0.085, -0.055, 0.0, 1.0)
    lip = _mul(nt, _mul(nt, zband, xband), yfront)

    lipmix = nt.nodes.new("ShaderNodeMix")
    lipmix.data_type = "RGBA"
    lipmix.blend_type = "MIX"
    nt.links.new(lip.outputs[0], lipmix.inputs[0])
    nt.links.new(mix.outputs[2], lipmix.inputs[6])
    lipmix.inputs[7].default_value = (tone[0] * 0.74, tone[1] * 0.46, tone[2] * 0.44, 1)

    # --- brow shadow: a soft band above the eyes, not the whole face
    browband = _band(nt, xyz.outputs["Z"], brow_z, 0.016)
    browy = _maprange(nt, xyz.outputs["Y"], -0.085, -0.060, 0.0, 1.0)
    brow = _mul(nt, browband, browy)
    browfac = nt.nodes.new("ShaderNodeMath")
    browfac.operation = "MULTIPLY"
    nt.links.new(brow.outputs[0], browfac.inputs[0])
    browfac.inputs[1].default_value = 0.45
    browmix = nt.nodes.new("ShaderNodeMix")
    browmix.data_type = "RGBA"
    browmix.blend_type = "MULTIPLY"
    nt.links.new(browfac.outputs[0], browmix.inputs[0])
    nt.links.new(lipmix.outputs[2], browmix.inputs[6])
    browmix.inputs[7].default_value = (0.62, 0.55, 0.50, 1)
    nt.links.new(browmix.outputs[2], bsdf.inputs["Base Color"])

    # --- roughness varies so highlights are not one flat sheen
    rn = _noise(nt, coords, 140.0, 6.0, 0.6)
    # floor raised after hard specular blobs appeared on the cheekbones: the low-poly
    # face cannot carry a tight highlight without faceting
    rr = _maprange(nt, rn.outputs["Fac"], 0.3, 0.7, 0.46, 0.64)
    nt.links.new(rr.outputs[0], bsdf.inputs["Roughness"])

    # --- pores
    pores = _noise(nt, coords, 900.0, 8.0, 0.7)
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.10
    bump.inputs["Distance"].default_value = 0.0005
    nt.links.new(pores.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    # --- subsurface: what stops skin reading as painted plastic
    if "Subsurface Weight" in bsdf.inputs:
        # kept low: at 0.22 with an 18 mm radius the nose and chin glowed red, which is
        # SSS doing exactly what SSS does, just far too strongly for this geometry
        bsdf.inputs["Subsurface Weight"].default_value = 0.11
        bsdf.inputs["Subsurface Radius"].default_value = (0.009, 0.003, 0.002)
        bsdf.inputs["Subsurface Scale"].default_value = 0.007
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.42
    return mat


def eye_mat(name, image_path):
    """Eyeball: the CC0 brown iris texture on the fitted proxy UVs."""
    mat = bpy.data.materials.new(name)
    nt, bsdf = _nt(mat)
    tex = nt.nodes.new("ShaderNodeTexImage")
    bpy.data.images.load(image_path, check_existing=True)
    tex.image = bpy.data.images[image_path.split("/")[-1]]
    tex.interpolation = "Cubic"
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.08
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.6
    # a hint of wetness: the cornea is the only truly glossy thing on a face
    coat = bsdf.inputs.get("Coat Weight")
    if coat is not None:
        coat.default_value = 0.35
    return mat


def hair_mat(name, colour=(0.045, 0.032, 0.026)):
    mat = bpy.data.materials.new(name)
    nt, bsdf = _nt(mat)
    coords = _obj_coords(nt)
    n = _noise(nt, coords, 60.0, 8.0, 0.7)
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MIX"
    mix.inputs[0].default_value = 0.35
    mix.inputs[6].default_value = (colour[0], colour[1], colour[2], 1)
    mix.inputs[7].default_value = (colour[0] * 1.9, colour[1] * 1.8, colour[2] * 1.7, 1)
    nt.links.new(n.outputs["Fac"], mix.inputs[0])
    nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.42
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.35
    # anisotropic sheen is what separates hair from felt; approximating with a low
    # roughness plus an emission-free sheen keeps it cheap in Cycles
    sheen = bsdf.inputs.get("Sheen Weight")
    if sheen is not None:
        sheen.default_value = 0.25
    return mat

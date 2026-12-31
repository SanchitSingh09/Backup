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

    # --- base tone in two scales.
    # One noise layer at scale 22 was not enough: at 0.3 m the skin still read as a single
    # flat chalky colour.  What real skin has that paint does not is *blotchy redness* at a
    # few centimetres, sitting on a slower luminance drift across the body.
    #   broad (scale 6, ~30 cm): luminance drift.  Built twice -- a warm and a cool variant.
    #   mid   (scale 34, ~5 cm): mixes those two, which is the blotchiness.
    # Fine grain is left to the roughness and the pore bump; a third colour layer only ever
    # made the surface look dirty at this resolution.
    def _mix(col_a, col_b, fac_node):
        m = nt.nodes.new("ShaderNodeMix")
        m.data_type = "RGBA"
        m.blend_type = "MIX"
        m.inputs[6].default_value = (col_a[0], col_a[1], col_a[2], 1.0)
        m.inputs[7].default_value = (col_b[0], col_b[1], col_b[2], 1.0)
        nt.links.new(fac_node, m.inputs[0])
        return m

    broad = _noise(nt, coords, 6.0, 3.0, 0.5)
    b_fac = _maprange(nt, broad.outputs["Fac"], 0.35, 0.68, 0.16, 0.50)
    warm = (tone[0] * 1.06, tone[1] * 0.90, tone[2] * 0.88)
    cool = (tone[0] * 0.94, tone[1] * 0.97, tone[2] * 1.02)
    w = _mix(warm, (warm[0] * 0.80, warm[1] * 0.74, warm[2] * 0.74), b_fac.outputs[0])
    c = _mix(cool, (cool[0] * 0.80, cool[1] * 0.76, cool[2] * 0.78), b_fac.outputs[0])
    mid = _noise(nt, coords, 34.0, 5.0, 0.62)
    m_fac = _maprange(nt, mid.outputs["Fac"], 0.36, 0.64, 0.06, 0.44)
    blotch = _mix((0.0, 0.0, 0.0), (0.0, 0.0, 0.0), m_fac.outputs[0])
    nt.links.new(c.outputs[2], blotch.inputs[6])
    nt.links.new(w.outputs[2], blotch.inputs[7])
    # --- reddening zones, driven by a per-vertex attribute written by add_red_zones().
    # A multiply keeps the blotchiness underneath and only tints where the attribute is high.
    attr = nt.nodes.new("ShaderNodeAttribute")
    attr.attribute_name = "redness"
    sep_c = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(attr.outputs["Color"], sep_c.inputs[0])
    scale = nt.nodes.new("ShaderNodeMath")
    scale.operation = "MULTIPLY"
    scale.inputs[1].default_value = 0.9
    nt.links.new(sep_c.outputs[0], scale.inputs[0])
    tint = nt.nodes.new("ShaderNodeMix")
    tint.data_type = "RGBA"
    tint.blend_type = "MULTIPLY"
    nt.links.new(scale.outputs[0], tint.inputs[0])
    nt.links.new(blotch.outputs[2], tint.inputs[6])
    tint.inputs[7].default_value = (1.20, 0.76, 0.70, 1.0)

    # --- socket shadow, as its own attribute.
    # `redness` above is a *factor* into a multiply, i.e. a weight in 0..1, so writing a value
    # below 1 into it does not darken anything -- it just removes reddening.  The first version
    # of add_socket_shadow did exactly that.  Shading needs a multiply of its own, so `shade`
    # is a colour that defaults to white and goes darker where a socket is deep.
    shade = nt.nodes.new("ShaderNodeAttribute")
    shade.attribute_name = "shade"
    shade_mix = nt.nodes.new("ShaderNodeMix")
    shade_mix.data_type = "RGBA"
    shade_mix.blend_type = "MULTIPLY"
    shade_mix.inputs[0].default_value = 1.0
    nt.links.new(tint.outputs[2], shade_mix.inputs[6])
    nt.links.new(shade.outputs["Color"], shade_mix.inputs[7])
    nt.links.new(shade_mix.outputs[2], bsdf.inputs["Base Color"])

    # Lips and brows are NOT masks here.  Two attempts at object-space masks both failed --
    # one inverted in Y (no lips ever appeared), one whose measured centre landed on the nose
    # tip.  They are material slots keyed to geometry instead: see add_lips() in
    # makehuman_src.py.

    # --- roughness varies so highlights are not one flat sheen
    rn = _noise(nt, coords, 140.0, 6.0, 0.6)
    # floor raised after hard specular blobs appeared on the cheekbones: the low-poly
    # face cannot carry a tight highlight without faceting
    rr = _maprange(nt, rn.outputs["Fac"], 0.3, 0.7, 0.52, 0.74)
    # gloss zones lower the roughness where skin catches light (nose tip, knuckles): a
    # knuckle that is the same roughness as the palm is not a knuckle
    gl = nt.nodes.new("ShaderNodeAttribute")
    gl.attribute_name = "gloss"
    gl_sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(gl.outputs["Color"], gl_sep.inputs[0])
    gl_inv = nt.nodes.new("ShaderNodeMath")
    gl_inv.operation = "MULTIPLY_ADD"
    gl_inv.inputs[1].default_value = -0.45
    gl_inv.inputs[2].default_value = 1.0
    nt.links.new(gl_sep.outputs[0], gl_inv.inputs[0])
    gl_mul = nt.nodes.new("ShaderNodeMath")
    gl_mul.operation = "MULTIPLY"
    nt.links.new(rr.outputs[0], gl_mul.inputs[0])
    nt.links.new(gl_inv.outputs[0], gl_mul.inputs[1])
    nt.links.new(gl_mul.outputs[0], bsdf.inputs["Roughness"])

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
        bsdf.inputs["Specular IOR Level"].default_value = 0.34
    return mat


def eye_mat(name, image_path, tint=0.62):
    """Eyeball: the CC0 brown iris texture on the fitted proxy UVs.

    `tint` multiplies the whole texture.  At 1.0 the sclera is paper-white and the iris a
    bright orange ring, which reads as a painted eye; real sclera is never pure white and the
    iris is darker than the texture suggests.
    """
    mat = bpy.data.materials.new(name)
    nt, bsdf = _nt(mat)
    tex = nt.nodes.new("ShaderNodeTexImage")
    bpy.data.images.load(image_path, check_existing=True)
    tex.image = bpy.data.images[image_path.split("/")[-1]]
    tex.interpolation = "Cubic"
    if tint != 1.0:
        mul = nt.nodes.new("ShaderNodeMix")
        mul.data_type = "RGBA"
        mul.blend_type = "MULTIPLY"
        mul.inputs[0].default_value = 1.0
        nt.links.new(tex.outputs["Color"], mul.inputs[6])
        mul.inputs[7].default_value = (tint, tint, tint, 1.0)
        nt.links.new(mul.outputs[2], bsdf.inputs["Base Color"])
    else:
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.08
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.45
    # a hint of wetness: the cornea is the only truly glossy thing on a face
    coat = bsdf.inputs.get("Coat Weight")
    if coat is not None:
        coat.default_value = 0.35
    return mat


def hair_mat(name, colour=(0.045, 0.032, 0.026), fade_attr=None):
    """Hair with strand-level shading.

    A flat noise mix reads as felt.  Strands are long vertical features, so the variation
    is a Wave texture (bands) distorted by noise, stretched along Z: high frequency around
    the head, low along it.  That gives fine vertical streaks in both colour and roughness,
    which is the cheapest thing that stops hair reading as a painted cap.
    """
    mat = bpy.data.materials.new(name)
    nt, bsdf = _nt(mat)
    coords = _obj_coords(nt)
    mapping = nt.nodes.new("ShaderNodeMapping")
    nt.links.new(coords, mapping.inputs["Vector"])
    mapping.inputs["Scale"].default_value = (26.0, 26.0, 2.2)   # squashed along Z: strands
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "Z"
    wave.inputs["Scale"].default_value = 2.0
    wave.inputs["Distortion"].default_value = 6.0
    wave.inputs["Detail"].default_value = 3.0
    nt.links.new(mapping.outputs["Vector"], wave.inputs["Vector"])
    n = wave
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MIX"
    mix.inputs[0].default_value = 0.35
    mix.inputs[6].default_value = (colour[0], colour[1], colour[2], 1)
    mix.inputs[7].default_value = (colour[0] * 1.35, colour[1] * 1.30, colour[2] * 1.25, 1)
    nt.links.new(n.outputs["Fac"], mix.inputs[0])
    nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
    # roughness varies with the same strands, so the sheen breaks up along them
    # 0.34-0.58 rendered as a wet helmet: a single hard specular lobe over the whole cap.
    # Real short hair is far rougher; this keeps the strand break-up and kills the plastic.
    rough = _maprange(nt, n.outputs["Fac"], 0.0, 1.0, 0.56, 0.86)
    nt.links.new(rough.outputs[0], bsdf.inputs["Roughness"])
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.20
    # anisotropic sheen is what separates hair from felt; approximating with a low
    # roughness plus an emission-free sheen keeps it cheap in Cycles
    sheen = bsdf.inputs.get("Sheen Weight")
    if sheen is not None:
        sheen.default_value = 0.12
    # A shell's edge follows the scalp's face grid and stair-steps however the boundary curve
    # is written.  `fade_attr` is a per-vertex float that ramps to zero at the hairline, so the
    # hair dissolves into the skin instead of ending on an edge.
    if fade_attr:
        at = nt.nodes.new("ShaderNodeAttribute")
        at.attribute_name = fade_attr
        nt.links.new(at.outputs["Fac"], bsdf.inputs["Alpha"])
        mat.use_backface_culling = False
    return mat


def lip_mat(name, tone=(0.46, 0.31, 0.24)):
    """Lip surface: darker, redder and glossier than the surrounding skin."""
    mat = bpy.data.materials.new(name)
    nt, bsdf = _nt(mat)
    coords = _obj_coords(nt)
    n = _noise(nt, coords, 180.0, 4.0, 0.5)
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MIX"
    mix.inputs[0].default_value = 0.30
    mix.inputs[6].default_value = (tone[0] * 0.66, tone[1] * 0.34, tone[2] * 0.33, 1)
    mix.inputs[7].default_value = (tone[0] * 0.78, tone[1] * 0.42, tone[2] * 0.40, 1)
    nt.links.new(n.outputs["Fac"], mix.inputs[0])
    nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
    r = _maprange(nt, n.outputs["Fac"], 0.3, 0.7, 0.30, 0.44)
    nt.links.new(r.outputs[0], bsdf.inputs["Roughness"])
    if "Subsurface Weight" in bsdf.inputs:
        bsdf.inputs["Subsurface Weight"].default_value = 0.15
        bsdf.inputs["Subsurface Radius"].default_value = (0.010, 0.003, 0.002)
        bsdf.inputs["Subsurface Scale"].default_value = 0.006
    return mat


def lash_mat(name="mh_lash", colour=(0.010, 0.008, 0.008), rough=0.42):
    """Lash rim: near-black, slightly sheened.  This is the line that makes an eye read as
    lidded rather than staring."""
    import bpy
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    node = m.node_tree.nodes.get("Principled BSDF")
    if node is not None:
        node.inputs["Base Color"].default_value = (colour[0], colour[1], colour[2], 1.0)
        node.inputs["Roughness"].default_value = rough
    m.diffuse_color = (colour[0], colour[1], colour[2], 1.0)
    return m


def nail_mat(name="mh_nail", tone=(0.34, 0.24, 0.22), rough=0.26):
    """Fingernails: slightly lighter than skin, much glossier, a little translucent."""
    import bpy
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    node = m.node_tree.nodes.get("Principled BSDF")
    if node is not None:
        node.inputs["Base Color"].default_value = (tone[0], tone[1], tone[2], 1.0)
        node.inputs["Roughness"].default_value = rough
        if "Subsurface Weight" in node.inputs:
            node.inputs["Subsurface Weight"].default_value = 0.18
            node.inputs["Subsurface Radius"].default_value = (0.006, 0.003, 0.002)
            node.inputs["Subsurface Scale"].default_value = 0.004
    m.diffuse_color = (tone[0], tone[1], tone[2], 1.0)
    return m


def audit_shader_contracts(obj, arm=None, strict=True, label=""):
    """Check that what the materials read is what the mesh actually has.

    Section 121's bug was invisible: `spawn_makehuman` wrote attributes named `mh_pax_red` and
    `mh_pax_gloss` while `skin_mat` reads `redness` and `gloss`.  Nothing raised, nothing
    warned, and the figure rendered -- just without reddening or knuckle specular, in the film
    only.  A shader contract fails as an *absence*, so it has to be asserted.

    Checks, in order of how silently each one fails:
      1. a ShaderNodeAttribute whose name the mesh does not have (the section 121 bug);
      2. an image texture node pointing at a file that is not on disk (the Rocketbox avatars log
         this per frame and render grey);
      3. a vertex group whose name is not a bone on the armature, which deforms nothing;
      4. a mesh attribute that no material reads -- a zone written into a name nothing uses.
    """
    import os as _os
    problems, warnings = [], []
    tag = label or obj.name
    me = obj.data if obj.type == "MESH" else None
    have = {a.name for a in me.attributes} if me is not None else set()
    reads = set()
    for mat in (me.materials if me is not None else []):
        if mat is None or not mat.use_nodes:
            continue
        for node in mat.node_tree.nodes:
            if node.bl_idname == "ShaderNodeAttribute":
                nm = node.attribute_name
                if nm:
                    reads.add(nm)
                    if nm not in have:
                        problems.append("%s: material '%s' reads attribute '%s' -- the mesh has "
                                        "no such attribute (%s)"
                                        % (tag, mat.name, nm, ", ".join(sorted(have)) or "none"))
            elif node.bl_idname == "ShaderNodeTexImage":
                img = node.image
                if img is None:
                    problems.append("%s: material '%s' has an image node with no image"
                                    % (tag, mat.name))
                elif img.packed_file is None and not _os.path.exists(
                        bpy.path.abspath(img.filepath)):
                    warnings.append("%s: material '%s' texture missing on disk: %s"
                                    % (tag, mat.name, img.filepath))
    for nm in sorted(have - reads):
        at = me.attributes.get(nm)
        if at is None or at.name.startswith("."):
            continue
        if at.data_type in ("FLOAT_COLOR", "FLOAT") and at.domain in ("POINT", "CORNER"):
            warnings.append("%s: attribute '%s' is written but no material reads it" % (tag, nm))
    if arm is not None and getattr(arm, "type", "") == "ARMATURE":
        bones = {b.name for b in arm.data.bones}
        for vg in obj.vertex_groups:
            if vg.name not in bones:
                problems.append("%s: vertex group '%s' is not a bone on '%s'"
                                % (tag, vg.name, arm.name))
    for w in warnings:
        print("[audit] warn  %s" % w)
    for pr in problems:
        print("[audit] FAIL  %s" % pr)
    if not problems and not warnings:
        print("[audit] ok    %s" % tag)
    if strict and problems:
        raise RuntimeError("shader contract broken: " + "; ".join(problems))
    return problems, warnings

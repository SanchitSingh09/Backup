"""
THE LAST METRO — real passengers (Rocketbox avatars).

The procedural figures in `people.py` give believable silhouettes but stylised
faces.  This module drives the MIT-licensed Rocketbox avatars instead: a single
skinned mesh per character (body, head and hair-card materials) on an 80-bone
3ds Max Biped rig, textured from the source 2048² maps (rescaled to 1024² by
`fetch_avatars.py`).

What it adds on top of the raw import:
  * material wiring — body/head colour maps, hair-card opacity → alpha with a
    dithered clip, skin subsurface on the head, sane roughness so the figures sit
    in the film's cool practical lighting instead of looking plastic;
  * a Biped pose library (stand / wait / look / phone / sit / lean) expressed in
    bone rotations, plus `idle()` driving breath, weight shift, head drift and a
    little arm life — the same behaviour contract as `people.idle()`;
  * `crowd()`, `crowd_seated()` and `update_crowd()` so it drops into the shot
    code wherever the old crowd was used.

usage:
    import avatars
    pax = avatars.crowd(12, length=40, xr=(-1, 2.6), yr=(6, 30))
    avatars.update_crowd(pax, t)          # t in seconds
"""
import bpy, os, math, random
from mathutils import Euler, Vector

try:
    import rigmap
except Exception:                      # blender running from another cwd
    import sys as _sys
    _sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import rigmap

ROOT = "/home/user/Backup/the-last-metro/creature_asset/avatars"
ALL = ["Male_Adult_04", "Male_Adult_09", "Business_Male_01", "Female_Adult_01",
       "Female_Adult_07", "Business_Female_02", "Male_Adult_01",
       "Female_Adult_03"]

# Casting, not clothing: the Rocketbox adults include t-shirt/shorts models that
# are wrong for a night metro, and cones built over the body read as lumps.  The
# two suited models are therefore weighted heavily and the shorts model is left
# out of the cast (it stays in ALL so the fetch list is unchanged).
CAST = ["Business_Male_01", "Business_Female_02", "Business_Male_01",
        "Male_Adult_04", "Business_Female_02", "Male_Adult_09",
        "Female_Adult_01", "Business_Male_01", "Female_Adult_07",
        "Female_Adult_03", "Business_Female_02", "Male_Adult_01"]

# The casual models wear short sleeves in the source textures.  That is invisible
# at the far end of a platform and unforgivable in a close-up, so casting is
# split by distance rather than patched with a garment on top (see §24).
SUITED = [n for n in CAST if n.startswith("Business")]
CASUAL = [n for n in CAST if not n.startswith("Business")]
# Was 16 m, which let summer clothing into shot at 10-20 m where it reads clearly:
# a sleeveless purple dress appeared in a winter platform wide.  Thirty metres is
# where a figure is a silhouette in this fog (4-42 m), so that is where the summer
# models are allowed.
NEAR_SUITED_ONLY = 30.0     # metres from the camera end of the platform

# Section 24 kept every near figure in a suit because the casual textures were said
# to wear short sleeves.  Reading the body maps was not enough -- they suggested five
# of six casuals were long sleeved, and a carriage render immediately produced a
# woman in a sleeveless purple dress.  So every model was rendered front on at 300x520
# (creature_asset/PAX_SLEEVES.png) and the sleeves judged from the picture:
#
#   Business_Male_01   grey suit, long sleeves      WINTER
#   Business_Female_02 plum blazer, long sleeves    WINTER
#   Male_Adult_04      grey hoodie, long sleeves    WINTER
#   Female_Adult_07    grey top, long sleeves       WINTER
#   Male_Adult_09      short-sleeve t-shirt         summer
#   Female_Adult_01    short-sleeve pink polo       summer
#   Female_Adult_03    sleeveless purple top        summer
#   Male_Adult_01      striped t-shirt and shorts   summer
#
# Four models are dressed for the weather, double section 24's pool of two.
WINTER_DRESSED = ("Business_Male_01", "Business_Female_02",
                  "Male_Adult_04", "Female_Adult_07")
SHORT_SLEEVE = set(CAST) - set(WINTER_DRESSED)
NEAR_POOL = [n for n in CAST if n in WINTER_DRESSED]

_CACHE = {}
FACING = 0.0        # rig rest already looks down -Y (toward the film cameras)


# ----------------------------------------------------------------- materials
def _clean_missing_images(mesh_obj):
    """Disconnect texture nodes whose file does not exist, instead of leaving them wired.

    The Rocketbox FBX files reference seven maps each (colour, normal and specular for body and
    head, plus opacity) by absolute path on the machine they were authored on.  Only three files
    were ever shipped: body.jpg, head.jpg and opacity.png.  Everything else resolves to nothing,
    and Cycles logs an error per material per frame and shades the surface as if it had no normal
    map and no specular response at all -- which is a large part of why the crowd is flat.

    Removing the dead nodes does not invent the maps; it stops them being silently substituted by
    a default and lets a stated roughness stand in.  Returns how many nodes were removed.
    """
    removed = 0
    for slot in mesh_obj.material_slots:
        m = slot.material
        if m is None or not m.use_nodes:
            continue
        nt = m.node_tree
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        for n in [n for n in nt.nodes if n.type == "TEX_IMAGE"]:
            img = n.image
            ok = img is not None and (img.packed_file is not None
                                      or os.path.exists(bpy.path.abspath(img.filepath)))
            if not ok:
                for link in list(nt.links):
                    if link.from_node is n:
                        nt.links.remove(link)
                nt.nodes.remove(n)
                removed += 1
        if bsdf is not None:
            if not bsdf.inputs["Roughness"].is_linked:
                bsdf.inputs["Roughness"].default_value = 0.45
            si = bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")
            if si is not None and not si.is_linked:
                si.default_value = 0.5
    return removed


def _wire_materials(mesh_obj, folder):
    body = os.path.join(folder, "body.jpg")
    head = os.path.join(folder, "head.jpg")
    opac = os.path.join(folder, "opacity.png")
    for slot in mesh_obj.material_slots:
        m = slot.material
        if m is None:
            continue
        m.use_nodes = True
        nt = m.node_tree
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            continue
        imgs = [n for n in nt.nodes if n.type == "TEX_IMAGE"]
        name = m.name.lower()
        is_hair = "opacity" in name
        src = opac if is_hair else (head if "head" in name else body)
        if not os.path.exists(src):
            continue
        tex = imgs[0] if imgs else nt.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(src, check_existing=True)
        tex.image.colorspace_settings.name = "sRGB"
        # base colour
        for link in list(bsdf.inputs["Base Color"].links):
            nt.links.remove(link)
        grey = nt.nodes.new("ShaderNodeRGB")
        val = sum(((tex.image.pixels[i] if tex.image.has_data else 0.4)
                   for i in range(3)), 0.0)
        grey.outputs[0].default_value = (0.30, 0.31, 0.33, 1)
        mixn = nt.nodes.new("ShaderNodeMix")
        mixn.data_type = "RGBA"
        mixn.blend_type = "MIX"
        # How far every skin texture is pushed toward flat grey.  0.35 was holding a
        # desaturated palette, but measured against the shipped maps it is most of why the
        # crowd reads as mannequins (§139): 35% of an identity thrown away before lighting.
        mixn.inputs[0].default_value = float(os.environ.get("LMM_PAX_GREY", "0.12"))
        nt.links.new(tex.outputs["Color"], mixn.inputs[6])
        # Stand-in relief and gloss derived from the colour atlas itself (make_pax_maps.py), used
        # only when the folder has them and the switch is on: real maps would simply be dropped in
        # beside the colour map and take precedence by existing.
        if os.environ.get("LMM_PAX_MAPS", "0") == "1":
            maps_part = "head" if ("head" in name or is_hair) else "body"
            nmap = os.path.join(folder, maps_part + "_normal.png")
            rmap = os.path.join(folder, maps_part + "_rough.png")
            if os.path.exists(nmap):
                img = bpy.data.images.load(nmap, check_existing=True)
                img.colorspace_settings.name = "Non-Color"
                tn = nt.nodes.new("ShaderNodeTexImage")
                tn.image = img
                nm = nt.nodes.new("ShaderNodeNormalMap")
                nm.inputs["Strength"].default_value = 0.6
                nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
                nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
            if os.path.exists(rmap):
                img2 = bpy.data.images.load(rmap, check_existing=True)
                img2.colorspace_settings.name = "Non-Color"
                tn2 = nt.nodes.new("ShaderNodeTexImage")
                tn2.image = img2
                for link in list(bsdf.inputs["Roughness"].links):
                    nt.links.remove(link)
                nt.links.new(tn2.outputs["Color"], bsdf.inputs["Roughness"])
        nt.links.new(grey.outputs[0], mixn.inputs[7])
        nt.links.new(mixn.outputs[2], bsdf.inputs["Base Color"])
        # drop the imported normal maps: their TGAs are not fetched
        for link in list(bsdf.inputs["Normal"].links):
            nt.links.remove(link)
        bsdf.inputs["Roughness"].default_value = 0.62 if not is_hair else 0.55
        if "Specular IOR Level" in bsdf.inputs:
            bsdf.inputs["Specular IOR Level"].default_value = 0.35
        if "head" in name:
            if "Subsurface Weight" in bsdf.inputs:
                bsdf.inputs["Subsurface Weight"].default_value = 0.14
                bsdf.inputs["Subsurface Radius"].default_value = (0.05, 0.03, 0.02)
                bsdf.inputs["Subsurface Scale"].default_value = 0.02
            bsdf.inputs["Roughness"].default_value = 0.50
        if is_hair:
            for link in list(bsdf.inputs["Alpha"].links):
                nt.links.remove(link)
            nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
            m.blend_method = "CLIP" if hasattr(m, "blend_method") else m.blend_method
            try:
                m.alpha_threshold = 0.45
            except Exception:
                pass
            m.use_backface_culling = False
            bsdf.inputs["Roughness"].default_value = 0.42
            continue

        # Section 91: the models ship with specular and normal TGAs that were never
        # fetched, so every figure rendered with one constant roughness and no normal
        # map at all -- one highlight, no pores, which is exactly the waxy doll look
        # that survived four rounds of lighting work.  Measured at head-and-shoulders
        # framing: constant 0.50 gave face contrast 56.1, texture-driven roughness 63.4,
        # and adding procedural pores 63.0 with the white blowout gone.  This rebuilds
        # what the missing maps would have carried.
        bw = nt.nodes.new("ShaderNodeRGBToBW")
        nt.links.new(tex.outputs["Color"], bw.inputs[0])
        mr = nt.nodes.new("ShaderNodeMapRange")
        nt.links.new(bw.outputs[0], mr.inputs[0])
        mr.inputs[3].default_value = 0.34
        mr.inputs[4].default_value = 0.66
        for link in list(bsdf.inputs["Roughness"].links):
            nt.links.remove(link)
        nt.links.new(mr.outputs[0], bsdf.inputs["Roughness"])
        if "head" in name:
            # fine pores; fabric gets the roughness but not this
            pn = nt.nodes.new("ShaderNodeTexNoise")
            pn.inputs["Scale"].default_value = 520.0
            pn.inputs["Detail"].default_value = 8.0
            bmp = nt.nodes.new("ShaderNodeBump")
            bmp.inputs["Strength"].default_value = 0.22
            bmp.inputs["Distance"].default_value = 0.0015
            nt.links.new(pn.outputs["Fac"], bmp.inputs["Height"])
            nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])


# --------------------------------------------------------------------- load
_BY_ROOT = {}


def roots(chars):
    """char dicts -> the Blender root empties the shot code expects to move,
    while keeping the char records addressable for `update_crowd`."""
    out = []
    for c in chars:
        _BY_ROOT[c["root"].name] = c
        out.append(c["root"])
    return out


def resolve(items):
    """accept chars, root empties, or a mix; return char dicts"""
    out = []
    for it in items:
        if isinstance(it, dict):
            out.append(it)
        else:
            c = _BY_ROOT.get(getattr(it, "name", ""))
            if c:
                out.append(c)
    return out


def reset():
    """drop cached templates — call after read_factory_settings/new scene,
    otherwise the cached armature pointers are dead StructRNA"""
    _CACHE.clear()


def load(name):
    """import one avatar once and keep the template in memory"""
    if name in _CACHE:
        arm0 = _CACHE[name][0]
        try:
            arm0.name                       # touch: dead StructRNA raises
        except ReferenceError:
            _CACHE.clear()
    folder = None
    for kind in ("Adults", "Professions", "Children"):
        p = os.path.join(ROOT, name)
        if os.path.isdir(p):
            folder = p
            break
    if folder is None:
        raise FileNotFoundError("avatar %s not fetched — run fetch_avatars.py" % name)
    fbx = os.path.join(folder, name + ".fbx")
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=fbx, use_anim=False)
    new = [o for o in bpy.data.objects if o not in before]
    arm = next(o for o in new if o.type == "ARMATURE")
    mesh = next(o for o in new if o.type == "MESH")
    _wire_materials(mesh, folder)
    _dead = _clean_missing_images(mesh)
    if _dead:
        print("[pax] %s: removed %d texture node(s) whose files were never shipped"
              % (name, _dead))
    # NOTE: _metrise fixes the units but breaks pose propagation on this rig
    # (garments and bone-parented children freeze in the rest pose), so it stays
    # off.  See CREATURE_PIPELINE_STATUS.md section 17.
    # metres from the start: scale applied with Blender's operator, which keeps
    # pose propagation intact (see rig_probe.py and docs section 18)
    if os.environ.get("LMM_METRISE", "1") == "1":
        _apply_import_transform(arm, mesh)
    arm.name = name + "_rig"
    mesh.name = name + "_mesh"
    _CACHE[name] = (arm, mesh)
    # hide the template so it never renders
    for o in (arm, mesh):
        o.hide_viewport = True
        o.hide_render = True
        # templates stay at the origin: moving them would bake a parent-inverse
        # offset into every duplicate's mesh transform
    return _CACHE[name]


def _bake_scale(arm, mesh):
    """Bake the FBX 0.01 object scale into the data of both the armature and the
    mesh, so bones and vertices end up in the same metres.

    The import leaves the armature at 0.01 with bones in centimetres and gives
    the mesh a compensating 100x parent-inverse.  Everything that needs world
    units — skin weights, bone parenting, sleeves — was being multiplied by that
    mismatch.  Baking instead of compensating means no parent-inverse has to
    fake anything afterwards.
    """
    from mathutils import Matrix
    sc = arm.matrix_basis.to_scale().x
    if abs(sc - 1.0) < 1e-4:
        return

    # 1) mesh: detach keeping world placement, push rotation+scale into the
    #    vertices, leave the object with translation only
    bpy.ops.object.select_all(action="DESELECT")
    mesh.select_set(True)
    bpy.context.view_layer.objects.active = mesh
    bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
    mw = mesh.matrix_world.copy()
    mesh.data.transform(mw.to_3x3().to_4x4())
    mesh.matrix_world = Matrix.Translation(mw.translation)

    # 2) armature: scale the bone data into metres and clear the object scale
    arm.data.transform(Matrix.Scale(sc, 4))
    loc, rot, _ = arm.matrix_basis.decompose()
    arm.matrix_basis = Matrix.LocRotScale(loc, rot, (1.0, 1.0, 1.0))

    # 3) re-parent: the mesh is a plain child of the rig now
    keep = mesh.matrix_world.copy()
    mesh.parent = arm
    mesh.matrix_parent_inverse = Matrix.Identity(4)
    mesh.matrix_world = keep
    bpy.context.view_layer.update()


def _apply_import_transform(arm, mesh):
    """Apply the FBX object scale with Blender's own operator.

    Verified by `rig_probe.py`: after this the armature scale is 1.000, the
    avatar is still 1.869 m, a posed bone still deforms the mesh (0.279 m for a
    1 rad arm swing) and bone-parented children still follow (0.199 m).  Doing
    the same thing by hand — arm.data.transform() + clearing the object scale —
    fixed the units but froze pose propagation, which is why every garment
    hovered in the rest pose.
    """
    from mathutils import Matrix
    if abs(arm.matrix_world.to_scale().x - 1.0) < 1e-4:
        return False
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    mesh.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    bpy.context.view_layer.update()
    return True


def _metrise(arm, mesh):
    """Bake the FBX centimetre scale into the template's data.

    Measured at import: the armature is at object scale 0.01 with its bones in
    centimetres; the mesh is a plain child (basis 1.0, parent-inverse 1.0) whose
    vertices are also in centimetres, so it inherits the same 0.01 and lands at
    1.869 m.  Scaling both sets of data by that 0.01 and clearing the object
    scales puts bones and vertices in metres with no inverse anywhere — which is
    what skinning and bone parenting need.
    """
    from mathutils import Matrix
    s = arm.matrix_basis.to_scale().x
    if abs(s - 1.0) < 1e-4:
        return False
    arm.data.transform(Matrix.Scale(s, 4))
    loc, rot, _ = arm.matrix_basis.decompose()
    arm.matrix_basis = Matrix.LocRotScale(loc, rot, (1.0, 1.0, 1.0))
    mesh.data.transform(Matrix.Scale(s, 4))
    mesh.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()
    return True


def spawn(name, location=(0, 0, 0), yaw=0.0, scale=1.0):
    """independent copy of an avatar (its own rig, so it can hold its own pose)"""
    arm_t, mesh_t = load(name)
    bpy.ops.object.select_all(action="DESELECT")
    arm_t.hide_viewport = False
    mesh_t.hide_viewport = False
    arm_t.select_set(True)
    mesh_t.select_set(True)
    bpy.context.view_layer.objects.active = arm_t
    bpy.ops.object.duplicate()
    dup = list(bpy.context.selected_objects)
    arm = next(o for o in dup if o.type == "ARMATURE")
    mesh = next(o for o in dup if o.type == "MESH")
    arm_t.hide_viewport = True
    mesh_t.hide_viewport = True
    # never touch the imported armature transform (it carries the FBX 0.01
    # scale that the mesh's parent-inverse compensates): drive placement from
    # an anchor empty instead
    bpy.ops.object.empty_add(type="PLAIN_AXES", location=location,
                             rotation=(0, 0, yaw))
    anchor = bpy.context.object
    anchor.name = name + "_anchor"
    anchor.scale = (scale, scale, scale)
    anchor.empty_display_size = 0.1
    local = arm.matrix_basis.copy()      # imported local transform (world == it)
    arm.parent = anchor
    arm.matrix_parent_inverse.identity()
    arm.matrix_basis = local
    arm.hide_viewport = False
    arm.hide_render = False
    mesh.hide_render = False
    if os.environ.get("LMM_BAKE_RIG") == "1":
        _bake_scale(arm, mesh)      # experimental, off: see docs section 15b
    for pb in arm.pose.bones:
        pb.rotation_mode = "XYZ"
    ch = dict(name=name, arm=arm, mesh=mesh, root=anchor, anchor=anchor,
              phase=random.uniform(0, math.tau), style=name,
              seated=False)
    # OFF by default.  The shells build, bind to the head bone and size themselves from
    # the measured head, but they are occluded: 116 red-emitting pixels at 1.0x and 147
    # at 1.5x, so almost the whole dome sits inside something.  Unexplained, so the
    # option is left off rather than shipped invisible.  See section 90.
    if os.environ.get("LMM_HAIR", "0") == "1":
        try:
            add_hair(ch)
        except Exception as exc:
            print("[pax] hair failed (%s)" % exc)
    return ch


# -------------------------------------------------------------------- wardrobe
# The Rocketbox adults ship in t-shirt-and-shorts for several models, which is
# wrong for a night metro.  Rather than re-fetching other models, each character
# gets a coat built over the posed body: sleeves between the posed shoulder /
# elbow / wrist, a tapered torso shell and (standing only) a hem to the knee.
# Everything is parented to the character's anchor empty, so it rides with the
# placement and never fights the rig.
# The old palette was five near-blacks (0.030-0.070 albedo, i.e. within 0.04 of
# each other), which is invisible on screen -- every passenger in the film wore the
# same suit.  These are real winter-clothing values, including two that actually
# read as colour, so a platform crowd has distinguishable people in it.
_COATS = [(0.030, 0.038, 0.062),    # dark navy
          (0.048, 0.048, 0.052),    # charcoal
          (0.078, 0.056, 0.038),    # brown wool
          (0.055, 0.064, 0.040),    # olive
          (0.082, 0.034, 0.038),    # burgundy
          (0.112, 0.112, 0.118),    # mid grey
          (0.165, 0.125, 0.078),    # camel
          (0.052, 0.072, 0.098)]    # dusty blue


def _coat_mat(i, rnd):
    """plain dark wool.  A textured fabric node brightened these coats to pale
    grey under the platform fixtures, which is what made them read as plastic
    blobs, so this is a bare Principled with a sheen-free rough surface."""
    c = _COATS[i % len(_COATS)]
    j = rnd.uniform(0.8, 1.2)
    m = bpy.data.materials.new("coat_%d_%d" % (i, rnd.randint(0, 99999)))
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (c[0] * j, c[1] * j, c[2] * j, 1)
    bsdf.inputs["Roughness"].default_value = 0.82
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.25
    return m


def _tube(name, p0, p1, r0, r1, mat):
    d = p1 - p0
    L = max(d.length, 0.01)
    bpy.ops.mesh.primitive_cone_add(radius1=r0, radius2=r1, depth=L,
                                    vertices=14)
    ob = bpy.context.object
    ob.name = name
    ob.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    ob.location = (p0 + p1) * 0.5
    ob.data.materials.append(mat)
    m = ob.modifiers.new("sm", "SUBSURF")
    m.levels = 1
    return ob


def dress(ch, rnd=None, style=0):
    """add a coat, sized from the character's own bounding box.

    Bone positions are in the FBX's centimetre space behind a 0.01 armature
    scale, so building the coat from bone heads produced short fat cones that
    rendered as balls on the chest.  The mesh bounding box is already in world
    metres, so proportions off that are reliable."""
    rnd = rnd or random
    mesh = ch["mesh"]
    anchor = ch["anchor"]
    mat = _coat_mat(style, rnd)

    pts = [mesh.matrix_world @ Vector(c) for c in mesh.bound_box]
    zs = [p.z for p in pts]
    xs = [p.x for p in pts]
    z0, z1 = min(zs), max(zs)
    H = z1 - z0
    cx = (min(xs) + max(xs)) * 0.5
    cy = (min(p.y for p in pts) + max(p.y for p in pts)) * 0.5

    shoulder_z = z0 + 0.812 * H
    hip_z = z0 + 0.560 * H
    knee_z = z0 + 0.285 * H
    half_w = 0.098 * H

    parts = []
    # body shell: hip -> shoulder, slightly wider at the chest.  Squashed in Y
    # and kept narrow in X: a round cylinder this tall reads as a ball, a
    # person does not.
    body = _tube("coat_body", Vector((cx, cy, hip_z)),
                 Vector((cx, cy, shoulder_z)), 0.092 * H, 0.104 * H, mat)
    body.scale = (1.0, 0.62, 1.0)
    parts.append(body)
    # collar / yoke closing the top of the coat
    collar = _tube("coat_collar", Vector((cx, cy, shoulder_z)),
                   Vector((cx, cy, z0 + 0.868 * H)), 0.104 * H, 0.052 * H, mat)
    collar.scale = (1.0, 0.66, 1.0)
    parts.append(collar)
    seated = ch.get("seated")
    if seated:
        sk = _tube("coat_skirt", Vector((cx, cy, z0 + 0.500 * H)),
                   Vector((cx, cy, hip_z)), 0.108 * H, 0.096 * H, mat)
        sk.scale = (1.0, 0.66, 1.0)
        parts.append(sk)
    else:
        hem = _tube("coat_hem", Vector((cx, cy, hip_z)),
                    Vector((cx, cy, z0 + 0.315 * H)), 0.098 * H, 0.116 * H, mat)
        hem.scale = (1.0, 0.66, 1.0)
        parts.append(hem)
    # sleeves: shoulder to wrist, angled slightly forward for a seated figure
    fwd = 0.055 * H if seated else 0.012 * H
    for side in (-1, 1):
        top = Vector((cx + side * half_w, cy, shoulder_z - 0.01 * H))
        wrist = Vector((cx + side * (half_w + 0.018 * H), cy + fwd,
                        z0 + (0.470 if not seated else 0.560) * H))
        elbow = top.lerp(wrist, 0.52)
        parts.append(_tube("sleeve_%d_a" % side, top, elbow, 0.030 * H,
                           0.026 * H, mat))
        parts.append(_tube("sleeve_%d_b" % side, elbow, wrist, 0.027 * H,
                           0.023 * H, mat))
    for ob in parts:
        ob.parent = anchor
        ob.matrix_parent_inverse = anchor.matrix_world.inverted()
    ch["coat"] = parts
    return parts


# ------------------------------------------------------------- tailored coat
def _loft(name, rings, mat, thickness=0.013, smooth=1):
    """single surface lofted through closed rings, then given real cloth
    thickness with a Solidify modifier.  This is the difference between cloth
    and a pile of cones: one continuous surface, an inside and an outside."""
    n = len(rings[0])
    verts = []
    for r in rings:
        verts.extend(r)
    faces = []
    for i in range(len(rings) - 1):
        for k in range(n):
            a, b = i * n + k, i * n + (k + 1) % n
            c, d = (i + 1) * n + (k + 1) % n, (i + 1) * n + k
            faces.append((a, b, c, d))
    faces.append(tuple(range(n))[::-1])
    off = (len(rings) - 1) * n
    faces.append(tuple(range(off, off + n)))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    ob.data.materials.append(mat)
    sol = ob.modifiers.new("sol", "SOLIDIFY")
    sol.thickness = thickness
    sol.offset = 0.0
    if smooth:
        sub = ob.modifiers.new("sub", "SUBSURF")
        sub.levels = smooth
        sub.render_levels = smooth
    for poly in ob.data.polygons:
        poly.use_smooth = True
    return ob


def _ring(cx, cy, z, rx, ry, n=18, y_off=0.0):
    return [(cx + rx * math.cos(2 * math.pi * k / n),
             cy + y_off + ry * math.sin(2 * math.pi * k / n), z)
            for k in range(n)]


def _rings_between(p0, p1, radii, n=14):
    """rings perpendicular to the segment p0->p1, so a sleeve follows the arm"""
    axis = (p1 - p0)
    L = max(axis.length, 1e-4)
    axis = axis / L
    up = Vector((0, 0, 1)) if abs(axis.z) < 0.9 else Vector((0, 1, 0))
    u = axis.cross(up).normalized()
    v = axis.cross(u).normalized()
    out = []
    for t, r in radii:
        c = p0 + axis * (L * t)
        out.append([tuple(c + u * (r * math.cos(2 * math.pi * k / n))
                          + v * (r * math.sin(2 * math.pi * k / n)))
                    for k in range(n)])
    return out


def _bone_parent(ob, arm, bone_name):
    """rigid attach to a bone.

    Vertex-weight skinning could not be made to work here: the armature carries
    the FBX 0.01 scale, so the Armature modifier's pose deltas arrive a hundred
    times too small (a 20 deg spine rotation moved the garment 9 mm).  Bone
    parenting uses the bone's pose matrix directly, scale included, so the
    section follows exactly."""
    from mathutils import Matrix
    bone = arm.data.bones.get(bone_name)
    pb = arm.pose.bones.get(bone_name)
    if bone is None or pb is None:
        return False
    # pivot at the bone HEAD: a coat sleeve must swing about the shoulder joint,
    # not about the elbow-sized offset from the bone's tail (that mistake put the
    # garment 0.36 m off the body, almost exactly one bone length)
    eff = arm.matrix_world @ pb.matrix
    ob.parent = arm
    ob.parent_type = "BONE"
    ob.parent_bone = bone_name
    ob.matrix_parent_inverse = eff.inverted()
    return True


def _skin_to_rig(ob, arm, max_bones=3):
    """distance weighting: the nearest deform bones get the weight, normalised.

    Blender's automatic (bone heat) weights came out effectively zero on these
    meshes — the armature carries the FBX 0.01 scale, and the operator's bind
    matrix ends up cancelling the deformation (a 20 deg spine rotation moved the
    coat by 0.1 mm).  Computing the weights directly is deterministic and does
    not depend on the operator's guess about spaces.
    """
    segs = []
    for pb in arm.pose.bones:
        if not pb.bone.use_deform:
            continue
        h = arm.matrix_world @ pb.head
        t = arm.matrix_world @ pb.tail
        if (t - h).length < 1e-4:
            continue
        segs.append((pb.name, h, t))
    if not segs:
        return ob

    groups = {}
    for name, _, _ in segs:
        groups[name] = ob.vertex_groups.new(name=name)

    for v in ob.data.vertices:
        p = ob.matrix_world @ v.co
        dists = []
        for name, h, t in segs:
            d = t - h
            u = max(0.0, min(1.0, (p - h).dot(d) / d.length_squared))
            dists.append(((p - (h + d * u)).length, name))
        dists.sort()
        near = dists[:max_bones]
        w = [(1.0 / max(d, 1e-3) ** 2, name) for d, name in near]
        tot = sum(x for x, _ in w)
        for x, name in w:
            groups[name].add([v.index], x / tot, "REPLACE")

    mod = ob.modifiers.new("arm", "ARMATURE")
    mod.object = arm
    mod.use_vertex_groups = True
    return ob


def tailored_coat(ch, rnd=None, style=0, bind=True):
    """a real coat: lofted body with shoulders and a flared hem, sleeves routed
    along the arm bones, cloth thickness, and skinned to the rig so the garment
    follows the idle motion instead of hovering over it.

    The geometry is built in the **rest** pose and bound with automatic weights;
    the character's pose is then restored and carries the coat with it.  Building
    in the posed state and binding afterwards double-transforms the garment,
    because the armature modifier applies the pose delta to whatever it is given.
    """
    rnd = rnd or random
    mesh = ch["mesh"]
    anchor = ch["anchor"]
    arm = ch["arm"]
    saved = {}
    if bind:
        for pb in arm.pose.bones:
            saved[pb.name] = pb.rotation_euler.copy()
            pb.rotation_euler = (0.0, 0.0, 0.0)
        bpy.context.view_layer.update()
    mat = _coat_mat(style, rnd)
    mat2 = _coat_mat(style + 2, rnd)

    pts = [mesh.matrix_world @ Vector(c) for c in mesh.bound_box]
    zs = [p.z for p in pts]
    xs = [p.x for p in pts]
    ys = [p.y for p in pts]
    z0, z1 = min(zs), max(zs)
    H = z1 - z0
    cx = (min(xs) + max(xs)) * 0.5
    cy = (min(ys) + max(ys)) * 0.5

    def Z(f):
        return z0 + f * H

    seated = ch.get("seated")
    hem_f = 0.44 if not seated else 0.55
    body = [
        _ring(cx, cy, Z(hem_f), 0.112 * H, 0.078 * H, y_off=0.004 * H),
        _ring(cx, cy, Z(0.52), 0.108 * H, 0.076 * H),
        _ring(cx, cy, Z(0.615), 0.100 * H, 0.072 * H),
        _ring(cx, cy, Z(0.700), 0.112 * H, 0.078 * H),
        _ring(cx, cy, Z(0.780), 0.128 * H, 0.080 * H),
        _ring(cx, cy, Z(0.822), 0.132 * H, 0.076 * H),
        _ring(cx, cy, Z(0.862), 0.066 * H, 0.058 * H),
    ]
    parts = [_loft("coat_body", body, mat)]

    # collar: a short flared ring sitting on the shoulders
    collar = [
        _ring(cx, cy, Z(0.855), 0.075 * H, 0.066 * H),
        _ring(cx, cy, Z(0.892), 0.062 * H, 0.056 * H),
        _ring(cx, cy, Z(0.905), 0.070 * H, 0.062 * H),
    ]
    parts.append(_loft("coat_collar", collar, mat2, thickness=0.010))

    # sleeves from the posed bones, so a figure with a hand in a pocket or a
    # phone raised still gets a sleeve that goes where the arm went
    for side in ("L", "R"):
        ua = rigmap.bone(arm, "%s UpperArm" % side)
        fa = rigmap.bone(arm, "%s Forearm" % side)
        if ua is None or fa is None:
            continue
        sh = arm.matrix_world @ ua.head
        el = arm.matrix_world @ ua.tail
        wr = arm.matrix_world @ fa.tail
        up = _rings_between(sh, el, [(0.02, 0.031 * H), (0.55, 0.027 * H),
                                     (0.99, 0.024 * H)])
        lo = _rings_between(el, wr, [(0.01, 0.024 * H), (0.5, 0.021 * H),
                                     (1.0, 0.019 * H)])
        parts.append(_loft("coat_sleeve_%s_up" % side, up, mat, thickness=0.011))
        parts.append(_loft("coat_sleeve_%s_lo" % side, lo, mat, thickness=0.011))
        # pocket flap
        pf = _ring(cx + (0.075 * H if side == "L" else -0.075 * H),
                   cy - 0.088 * H, Z(0.575), 0.030 * H, 0.006 * H, n=10)
        hood = _ring(cx + (0.075 * H if side == "L" else -0.075 * H),
                     cy - 0.088 * H, Z(0.600), 0.030 * H, 0.006 * H, n=10)
        parts.append(_loft("coat_pocket_%s" % side, [pf, hood], mat2,
                           thickness=0.006, smooth=0))

    if bind:
        # Record each section's offset in its bone's space and re-apply it every
        # idle tick.  Blender's own parenting and skinning both failed to
        # propagate pose motion on this imported rig (measured 0.001-0.015 m for
        # rotations that should move a sleeve ~0.16 m), so the garment is driven
        # explicitly: world = armature_world @ bone_pose_matrix @ offset.
        rigid = []
        for ob in parts:
            n = ob.name
            if "_up" in n:
                bone = "Bip01 %s UpperArm" % ("L" if "_L_" in n else "R")
            elif "_lo" in n:
                bone = "Bip01 %s Forearm" % ("L" if "_L_" in n else "R")
            elif "collar" in n or "pocket" in n:
                bone = "Bip01 Spine2"
            else:
                bone = "Bip01 Spine"
            pb = arm.pose.bones.get(bone)
            if pb is None:
                # no bone to ride: delete the section rather than leave it
                # floating in the rest pose (that is what produced the hovering
                # sleeve in shot s02)
                print("[pax] no bone %s for %s - section dropped" % (bone, n))
                bpy.data.objects.remove(ob, do_unlink=True)
                continue
            eff = arm.matrix_world @ pb.matrix
            rigid.append((ob, bone, eff.inverted() @ ob.matrix_world))
        for pb in arm.pose.bones:
            if pb.name in saved:
                pb.rotation_euler = saved[pb.name]
        bpy.context.view_layer.update()
        bound = {o.name for o, _, _ in rigid}
        for ob in list(parts):
            if ob.name not in bound:
                print("[pax] unbound section %s dropped" % ob.name)
                bpy.data.objects.remove(ob, do_unlink=True)
        parts = [o for o, _, _ in rigid]
        ch["rigid"] = rigid
    else:
        for ob in parts:
            ob.parent = anchor
            ob.matrix_parent_inverse = anchor.matrix_world.inverted()
    ch["coat"] = parts
    return parts


# --------------------------------------------------------------------- pose
def _rot(arm, bone, x=0.0, y=0.0, z=0.0):
    """Rotate a bone in the film's canonical limb frame: x swings, y spreads, z twists.

    Names go through `rigmap`, so "Bip01 L UpperArm" means the same bone here and the
    same limb on a Mixamo, Rigify or UE rig.  On a Bip01 rig the numbers pass through
    unchanged, which is what keeps the current film identical (section 94).
    """
    pb = rigmap.bone(arm, bone)
    if pb is None:
        return None
    pb.rotation_mode = "XYZ"
    pb.rotation_euler = Euler(rigmap.local_euler(arm, _canon(bone), x, y, z), "XYZ")
    return pb


def _canon(bone):
    """'Bip01 L UpperArm' -> 'L UpperArm'"""
    return bone[6:].strip() if bone.lower().startswith("bip01") else bone


def _stance(arm, rnd):
    """Give a standing figure legs, weight and asymmetry.

    Every standing kind used to set only the upper body: both legs stayed in the
    rest pose, both arms hung at the same 48 degrees, and the spine was untouched.
    Ten of those in a row is a row of mannequins no matter how the colours differ.
    This puts the weight on one hip, bends the other knee, angles the feet and
    breaks the arm symmetry.
    """
    side = "L" if rnd.random() < 0.5 else "R"
    other = "R" if side == "L" else "L"
    # weight over one leg: the hip and spine tilt, the unloaded knee softens
    sgn = 1.0 if side == "L" else -1.0
    _rot(arm, "Bip01 Pelvis", x=rnd.uniform(-2, 2), y=2.2 * sgn, z=rnd.uniform(-4, 4))
    _rot(arm, "Bip01 Spine", x=rnd.uniform(-1.5, 2.5), y=-1.4 * sgn, z=rnd.uniform(-4, 4))
    _rot(arm, "Bip01 Spine1", x=rnd.uniform(-1, 2), z=rnd.uniform(-3, 3))
    _rot(arm, "Bip01 Spine2", x=rnd.uniform(-1, 2), z=rnd.uniform(-2, 2))
    # loaded leg straight, free leg bent and turned out a little
    _rot(arm, "Bip01 %s Thigh" % side, x=rnd.uniform(-3, 3), z=rnd.uniform(-4, 4))
    _rot(arm, "Bip01 %s Thigh" % other, x=rnd.uniform(4, 11), z=rnd.uniform(-7, 7))
    _rot(arm, "Bip01 %s Calf" % other, x=-rnd.uniform(6, 20))
    _rot(arm, "Bip01 %s Foot" % other, x=rnd.uniform(2, 9))
    _rot(arm, "Bip01 %s Foot" % side, z=rnd.uniform(-9, 9))
    # arms down but not parallel
    _rot(arm, "Bip01 L UpperArm", x=rnd.uniform(-5, 7), y=rnd.uniform(43, 56))
    _rot(arm, "Bip01 R UpperArm", x=rnd.uniform(-5, 7), y=-rnd.uniform(43, 56))
    _rot(arm, "Bip01 L Forearm", x=-rnd.uniform(14, 36), z=rnd.uniform(-6, 10))
    _rot(arm, "Bip01 R Forearm", x=-rnd.uniform(14, 36), z=-rnd.uniform(-6, 10))
    _rot(arm, "Bip01 Head", x=rnd.uniform(-4, 6), z=rnd.uniform(-16, 16))
    if rnd.random() < 0.28:      # hand in pocket / holding a bag strap
        h = "L" if rnd.random() < 0.5 else "R"
        s_ = 1.0 if h == "L" else -1.0
        _rot(arm, "Bip01 %s UpperArm" % h, x=6, y=58 * s_)
        _rot(arm, "Bip01 %s Forearm" % h, x=-68, z=18 * s_)


def pose(ch, kind="stand", rnd=None):
    """Biped pose library.  Biped bones point +Z along the limb (Blender armature
    space), so arm swing is X, spread is Y, twist is Z."""
    arm = ch["arm"]
    rnd = rnd or random
    for pb in arm.pose.bones:
        pb.rotation_euler = (0, 0, 0)
        pb.location = (0, 0, 0)
    ch["seated"] = kind.startswith("sit")
    if kind in ("stand", "wait", "look", "phone", "lean"):
        # the rig's rest pose is an A-pose with the arms ~horizontal, so the
        # shoulders need a real rotation to hang the arms down
        # rest pose is an A-pose: bone-local Y swings the arms in to the body
        _rot(arm, "Bip01 L UpperArm", x=2, y=48)
        _rot(arm, "Bip01 R UpperArm", x=2, y=-48)
        _rot(arm, "Bip01 L Forearm", x=-24)
        _rot(arm, "Bip01 R Forearm", x=-24)
        _rot(arm, "Bip01 L Clavicle", z=-2)
        _rot(arm, "Bip01 R Clavicle", z=2)
        _stance(arm, rnd)
        if kind == "look":
            _rot(arm, "Bip01 Head", x=rnd.uniform(-3, 5), z=rnd.uniform(-30, 30))
            _rot(arm, "Bip01 Neck", z=rnd.uniform(-8, 8))
        elif kind == "wait":
            _rot(arm, "Bip01 Spine2", x=-2)
            _rot(arm, "Bip01 L UpperArm", x=4, y=62, z=8)
            _rot(arm, "Bip01 R UpperArm", x=4, y=-62, z=-8)
            _rot(arm, "Bip01 L Forearm", x=-64, z=30)
            _rot(arm, "Bip01 R Forearm", x=-64, z=-30)
        elif kind == "phone":
            _rot(arm, "Bip01 R UpperArm", x=6, y=-34)
            _rot(arm, "Bip01 R Forearm", x=-78)
            _rot(arm, "Bip01 Head", x=14, z=-10)
        elif kind == "lean":
            _rot(arm, "Bip01 Spine", x=4, y=3)
            _rot(arm, "Bip01 Spine1", x=3, y=4)
            _rot(arm, "Bip01 Head", x=-5, z=18)
    elif kind in ("sit", "sit_look"):
        for side in ("L", "R"):
            _rot(arm, "Bip01 %s Thigh" % side, x=-72)
            _rot(arm, "Bip01 %s Calf" % side, x=70)
            _rot(arm, "Bip01 %s Foot" % side, x=-2)
            _rot(arm, "Bip01 %s UpperArm" % side, x=2,
                 y=(46 if side == "L" else -46))
            _rot(arm, "Bip01 %s Forearm" % side, x=-42)
        _rot(arm, "Bip01 Spine", x=-3)
        if kind == "sit_look":
            _rot(arm, "Bip01 Head", x=2, z=rnd.uniform(-26, 26))
    ch["pose_kind"] = kind
    return ch


# --------------------------------------------------------------------- idle
_BASE = {}


def idle(ch, t):
    """breath, weight shift, head drift, arm life — small, continuous, loopable.

    Absolute, not additive: the pose set at spawn is captured once as the base
    and every call writes base + offset.  Additive offsets would accumulate
    frame after frame and slowly spin the crowd out of the shot."""

    arm = ch["arm"]
    ph = ch["phase"]
    f = ch.get("fidget", 1.0)
    breath = math.sin(t * 1.30 * f + ph)
    sway = math.sin(t * 0.29 * f + ph * 1.7)
    shift = math.sin(t * 0.17 * f + ph * 0.6)
    glance = math.sin(t * 0.21 * f + ph * 2.3)
    base_head_z = ch.get("head_z", 0.0)

    key = arm.name
    base = _BASE.get(key)
    if base is None:
        base = {pb.name: tuple(pb.rotation_euler) for pb in arm.pose.bones}
        _BASE[key] = base

    def add(bone, x=0.0, y=0.0, z=0.0):
        pb = arm.pose.bones.get(bone)
        if not pb:
            return
        b = base.get(bone, (0.0, 0.0, 0.0))
        pb.rotation_euler.x = b[0] + math.radians(x)
        pb.rotation_euler.y = b[1] + math.radians(y)
        pb.rotation_euler.z = b[2] + math.radians(z)

    # A slow scan on top of the quick glance: commuters look up and down the car
    # every few seconds.  Without it the crowd is technically alive but reads as
    # frozen in a locked-off shot.
    scan = math.sin(t * 0.083 * f + ph * 0.9)
    add("Bip01 Spine1", x=1.5 * breath)
    add("Bip01 Spine2", x=1.0 * breath, z=1.8 * sway + 0.8 * scan)
    add("Bip01 Head", x=-1.1 * breath, z=5.0 * glance + 3.5 * scan + base_head_z)
    add("Bip01 Neck", z=1.8 * glance + 1.2 * scan)
    add("Bip01 L UpperArm", y=-1.5 * sway)
    add("Bip01 R UpperArm", y=1.5 * sway)
    add("Bip01 L Forearm", x=2.2 * breath)
    add("Bip01 R Forearm", x=1.8 * breath)
    rigid = ch.get("rigid")
    if rigid:
        # pose_bones[].matrix only refreshes after a depsgraph update, so the
        # garment has to be placed after one, or it lags a frame behind (or, if
        # no update ever happens, never moves at all)
        bpy.context.view_layer.update()
        for ob, bone, off in rigid:
            pb = arm.pose.bones.get(bone)
            if pb is not None:
                ob.matrix_world = arm.matrix_world @ pb.matrix @ off

    if ch.get("seated"):
        # a seated passenger cannot shift weight, so the life has to come from
        # the head and hands: a slow look down the car, a phone coming up
        add("Bip01 Spine2", z=1.6 * shift)
        add("Bip01 Head", z=5.0 * math.sin(t * 0.13 * f + ph * 3.1) + 2.5 * scan)
        add("Bip01 L Forearm", x=2.2 * math.sin(t * 0.35 * f + ph))
        add("Bip01 R Forearm", x=1.8 * math.sin(t * 0.31 * f + ph * 1.3))
    else:
        add("Bip01 Pelvis", y=1.6 * shift, z=1.1 * sway)


# ------------------------------------------------------------------- crowds
def _dress_all(chars, rnd):
    """LMM_DRESS: off (none), mesh (tailored coats, default).

    The tailored sections are bound rigidly to the arm and spine bones, which is
    correct for a standing silhouette and wrong for folded or raised arms: the
    sleeve then sits where the arm is not.  Rather than accept that, characters
    wearing a coat are restricted to the pose kinds the garment was cut for, and
    re-posed before binding.  Suited models are already dressed, so coating them
    again produced a jacket over a suit -- skipped.
    """
    mode = os.environ.get("LMM_DRESS", "off")
    if mode not in ("mesh", "on"):
        return chars
    SAFE = ("stand", "look", "lean")
    for i, c in enumerate(chars):
        # Business models are skipped by default: coating an already-suited figure
        # produced a jacket over a suit (section 24).  LMM_DRESS_SUITED=1 forces the
        # experiment anyway, which is the only way to see what that looks like.
        if c.get("style", "").startswith("Business") and \
                os.environ.get("LMM_DRESS_SUITED") != "1":
            continue
        if c.get("pose_kind") not in SAFE:
            pose(c, "look" if rnd.random() < 0.55 else "stand", rnd)
        try:
            tailored_coat(c, rnd, style=i)
        except Exception as exc:
            print("[pax] coat failed (%s)" % exc)
    return chars


_SUIT_TINTS = [(0.30, 0.34, 0.44),   # blue-grey suit
               (0.42, 0.38, 0.34),   # brown
               (0.30, 0.30, 0.31),   # charcoal
               (0.38, 0.34, 0.44),   # plum
               (0.34, 0.40, 0.36),   # olive
               (0.52, 0.50, 0.48),   # light grey
               (0.44, 0.32, 0.30),   # rust
               (0.28, 0.32, 0.38)]   # navy


def _hair_colour(ch):
    """Average the dark pixels of the model's own head texture.

    The hair is painted into head.jpg, so the texture knows what colour this person's
    hair is even though the mesh has no hair geometry.  Sampling the darkest quarter of
    the map gives that colour without a hard-coded palette.
    """
    try:
        for m in ch["mesh"].data.materials:
            if not m or "head" not in m.name.lower():
                continue
            img = next((n.image for n in m.node_tree.nodes
                        if n.type == "TEX_IMAGE" and n.image), None)
            if img is None or not img.has_data:
                continue
            px = list(img.pixels)
            n = len(px) // 4
            step = max(1, n // 40000)          # sample at most 40k pixels
            dark = []
            for i in range(0, n, step):
                r, g, b = px[i * 4], px[i * 4 + 1], px[i * 4 + 2]
                if (r + g + b) / 3.0 < 0.16:
                    dark.append((r, g, b))
            if len(dark) > 50:
                k = len(dark)
                return (sum(d[0] for d in dark) / k,
                        sum(d[1] for d in dark) / k,
                        sum(d[2] for d in dark) / k)
    except Exception:
        pass
    return (0.030, 0.022, 0.018)


def add_hair(ch, rnd=None, colour=None):
    """A hair shell over the scalp, because there is no hair on these models.

    The avatars carry body, head and opacity materials and nothing else: their hair is
    painted into the head texture, so the scalp UVs stretch it and one model's map
    paints the area as bare skin.  At 720p that reads as torn patches and bald heads
    (section 89).  This builds a dome over the skull, sized from the head bone, coloured
    from the model's own texture, bound to the head bone so it follows the pose.
    """
    arm = ch["arm"]
    pb = rigmap.bone(arm, "Head")
    if pb is None:
        return None
    import bmesh
    from mathutils import Matrix, Vector
    import materials2

    col = colour or _hair_colour(ch)

    # skull: the head bone origin sits at the top of the neck, in world space
    base = (arm.matrix_world @ pb.matrix).translation

    # Size it from the head itself rather than guessing radii: take every vertex above
    # the neck, and use its spread about the head axis.  The first attempt used guessed
    # radii (0.093) that sat *inside* the skull, so nothing was visible at all.
    mw = ch["mesh"].matrix_world
    top = -1e9
    rmax_x = rmax_y = 0.0
    cz = base.z + 0.07
    for v in ch["mesh"].data.vertices:
        w = mw @ v.co
        if w.z < base.z + 0.01:
            continue
        top = max(top, w.z)
        rmax_x = max(rmax_x, abs(w.x - base.x))
        rmax_y = max(rmax_y, abs(w.y - base.y))
    if top < -1e8:                     # no head vertices found: fall back
        top = base.z + 0.20
        rmax_x, rmax_y = 0.10, 0.10
    centre = Vector((base.x, base.y + 0.006, (base.z + 0.01 + top) * 0.5))
    rx = rmax_x + 0.016
    ry = rmax_y + 0.020
    rz = (top - centre.z) + 0.018

    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=28, v_segments=18, radius=1.0)
    # keep the crown, back and sides; drop the face (the rig looks down -Y)
    doomed = [f for f in bm.faces
              if f.calc_center_median().y < -0.30
              and f.calc_center_median().z < 0.42]
    bmesh.ops.delete(bm, geom=doomed, context="FACES")
    for v in bm.verts:
        v.co.x *= rx
        v.co.y *= ry
        v.co.z *= rz
        v.co += centre
    me = bpy.data.meshes.new("hair_%s" % ch["mesh"].name)
    bm.to_mesh(me)
    bm.free()
    for poly in me.polygons:
        poly.use_smooth = True
    ob = bpy.data.objects.new("hair_%s" % ch["mesh"].name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.data.materials.append(materials2.hair("hair_%s" % ch["mesh"].name, col))

    # bind to the head bone: BONE parenting puts the child at the bone *tail*, so the
    # basis is solved from the desired world matrix
    ob.parent = arm
    ob.parent_type = "BONE"
    ob.parent_bone = "Bip01 Head"
    want = Matrix.Translation(centre) @ Matrix.Diagonal((1, 1, 1, 1))
    anchor = (arm.matrix_world @ pb.matrix
              @ Matrix.Translation((0.0, pb.length, 0.0)))
    ob.matrix_basis = anchor.inverted() @ want
    ch["hair"] = ob
    return ob


def _tint_body(ch, colour, rnd=None):
    """multiply the body texture by a per-figure colour.

    Every passenger in the film wore the same suit because the only variation
    between them was the FBX model and a 0.94-1.06 scale.  With nine models on the
    whole cast, a crowd of ten read as clones.  Tinting the body map gives each
    figure its own garment colour without needing new assets.
    """
    n = 0
    for m in ch["mesh"].data.materials:
        if not m or not m.use_nodes or "body" not in m.name.lower():
            continue
        nt = m.node_tree
        bsdf = next((x for x in nt.nodes if x.type == "BSDF_PRINCIPLED"), None)
        if not bsdf:
            continue
        link = next((l for l in nt.links if l.to_node == bsdf
                     and l.to_socket.name == "Base Color"), None)
        if not link:
            continue
        src = link.from_socket
        mix = nt.nodes.new("ShaderNodeMixRGB")
        mix.blend_type = "MULTIPLY"
        mix.inputs["Fac"].default_value = 0.85
        mix.inputs["Color2"].default_value = (colour[0], colour[1], colour[2], 1.0)
        nt.links.new(src, mix.inputs["Color1"])
        nt.links.new(mix.outputs["Color"], bsdf.inputs["Base Color"])
        n += 1
    return n




def _flat(name, colour, rough=0.85):
    """Plain Principled material for the MakeHuman wardrobe."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = (colour[0], colour[1], colour[2], 1.0)
        bsdf.inputs["Roughness"].default_value = rough
    m.diffuse_color = (colour[0], colour[1], colour[2], 1.0)
    return m

def spawn_makehuman(location=(0, 0, 0), yaw=0.0, seated=False, name="mh_pax",
                    dress=True):
    """The MakeHuman figure as a crowd member, built by the 3d/mh_* pipeline.

    Everything from §40 onwards: the base mesh, skin with mottling and reddening zones, lips
    and mouth line, lids with lash lines, eyes, brows, hair, nails and knuckle ridges, shirt,
    trousers and the lace-up shoes from §102-107 -- posed by mh_pose and standing on the floor.

    It returns the same char dict `spawn()` does, with `mh` set so `update_crowd` leaves it
    alone, and it deliberately does NOT go through `_dress_all` in `crowd()`: it already wears
    its own clothes, and the coat builder measures Rocketbox joints that this rig does not have.
    """
    import makehuman_src as mhs
    import mh_materials as mm
    import mh_clothes as mc
    import mh_shoes as ms
    import mh_pose as mp

    bpy.ops.object.empty_add(type="PLAIN_AXES", location=location, rotation=(0, 0, yaw))
    anchor = bpy.context.object
    anchor.name = name + "_anchor"

    raw = mhs._parse_obj(os.path.join(mhs.DATA, "base.obj"))[0]
    obj, arm = mhs.build(None, name)
    arm.parent = anchor
    arm.matrix_parent_inverse.identity()
    lm = mhs.landmarks(arm)

    skin = mm.skin_mat(name + "_skin", eye_z=lm["eye"].z, mouth_z=lm["mouth"].z,
                       brow_z=lm["brow"].z)
    obj.data.materials.append(skin)
    # The attribute names are the shader's contract: `skin_mat` reads "redness" and "gloss".
    # Naming them per character here meant the film's figure carried its zones in attributes
    # nothing read -- the reddening and the knuckle specular were silently absent in s02/s25.
    mhs.add_neck_form(obj)
    mhs.add_red_zones(obj, arm)
    mhs.add_socket_shadow(obj, [tuple(lm["eye"]),
                                (-lm["eye"].x, lm["eye"].y, lm["eye"].z)])
    dark = mm.lash_mat(name + "_dark", colour=(0.006, 0.004, 0.004), rough=0.90)
    _n_lip, _z_m, _n_face = mhs.add_lips(obj, None,
                                        mm.lip_mat(name + "_lips", tone=(0.33, 0.20, 0.18)),
                                        dark_mat=dark, name=name + "_lips")
    # The lip band with its own crease and line (§126), in place of the §124 ribbon: it is
    # exact geometry with a real edge loop at the mouth, and it self-checks its winding.
    mouthline = mhs.add_lip_patch(obj, arm, mm.lip_mat(name + "_patch", tone=(0.235, 0.125, 0.115)),
                                  dark, z_m=_z_m, name=name + "_lippatch")
    eyes = mhs.add_eyes(raw, name=name + "_eyes")
    eyes.data.materials.append(mm.eye_mat(name + "_eye",
                                          os.path.join(mhs.DATA, "eyes", "brown_eye.png")))
    vg = eyes.vertex_groups.new(name="head")
    vg.add(list(range(len(eyes.data.vertices))), 1.0, "REPLACE")
    eyes.parent = arm
    eyes.modifiers.new("Armature", "ARMATURE").object = arm

    parts = [eyes, mouthline]
    for eye_lm, sgn in ((lm["eye"], 1), ((-lm["eye"].x, lm["eye"].y, lm["eye"].z), -1)):
        parts.extend(mhs.add_lids(eye_lm, sgn, skin, mm.lash_mat(name + "_lash%d" % sgn),
                                  name=name + "_lid%d" % sgn))
    for o in parts[1:]:
        # add_lip_patch binds itself; adding a second "head" group renames it to head.001, which
        # is not a bone -- the patch would then not follow the head at all (found by the strict
        # audit on the first full-shot run).  Bind only what is not already bound.
        if "head" in o.vertex_groups:
            continue
        vg = o.vertex_groups.new(name="head")
        vg.add(list(range(len(o.data.vertices))), 1.0, "REPLACE")
        o.parent = arm
        o.modifiers.new("Armature", "ARMATURE").object = arm

    hair = mhs.add_hair(obj, arm, style="short", colour=(0.045, 0.032, 0.026),
                       brow_z=lm["brow"].z)
    mhs.add_brows(obj, arm, lm["eye"].x, lm["eye"].z,
                  colour_mat=mm.hair_mat(name + "_brow", colour=(0.038, 0.028, 0.022)))
    mhs.add_hand_details(obj, arm, mm.nail_mat(name + "_nail"), skin, name=name + "_hand")

    if dress:
        shirt = mc.build_garment(obj, arm, "shirt", offset=0.022, thickness=0.006,
                                 name=name + "_shirt",
                                 mat=_flat(name + "_shirt_mat", (0.075, 0.082, 0.092)),
                                 trim_bones=(), z_bounds=(0.97, 1.60), smooth=(0.5, 6, 5),
                                 min_dist=0.013)
        trous = mc.build_garment(obj, arm, "trousers", offset=0.016, thickness=0.008,
                                 name=name + "_trousers",
                                 mat=_flat(name + "_trs_mat", (0.040, 0.042, 0.048)),
                                 z_bounds=(0.0, 1.05), smooth=(0.5, 0, 1), min_dist=0.0)
        parts.extend([o for o in (shirt, trous) if o])
        shoes = ""
        try:
            sh = ms.build_all(obj, arm,
                              _flat(name + "_shoe", (0.022, 0.022, 0.025), 0.45),
                              _flat(name + "_sole", (0.016, 0.015, 0.015), 0.80),
                              name=name + "_shoe")
            parts.extend([o for v in sh.values() for o in v if o])
            shoes = "%d" % sum(len([o for o in v if o]) for v in sh.values())
        except Exception as exc:
            print("[mh] shoes failed (%s)" % exc)

    # Assert the shader contracts before anything renders.  A broken one fails as an absence --
    # section 121's misnamed attributes rendered fine and silently dropped the reddening -- so
    # the film path checks rather than trusts.
    mm.audit_shader_contracts(obj, arm, strict=True, label=name)
    mm.audit_shader_contracts(hair, arm, strict=True, label=name + "_hair")
    # The rest of the build is reported, not fatal: a garment or shoe that skinned to a name
    # that is not a bone still renders, it just does not follow the rig.
    for o in parts:
        if o is not None and getattr(o, "type", "") == "MESH":
            mm.audit_shader_contracts(o, arm, strict=False, label=name + ":" + o.name)

    if seated:
        mp.sit(arm, lean=4.0, head_turn=0.0, hand_lift=0.0, hand_forward=0.0)
    else:
        mp.stand(arm, lean=2.0, weight=1.0)
    mp.ground(arm, target=0.0)
    bpy.context.view_layer.update()
    print("[mh] spawned %s at %s, %d parts, shoes %s, height %.3f"
          % (name, tuple(round(float(v), 2) for v in location), len(parts), shoes or "-",
             obj.dimensions.z if hasattr(obj, "dimensions") else 0.0))
    return dict(name=name, arm=arm, mesh=obj, root=anchor, anchor=anchor,
                phase=0.0, style="makehuman", seated=seated, mh=True, parts=parts)

def crowd(n=10, seed=3, length=40.0, xr=(-1.0, 2.6), yr=(5.0, None),
          names=None, poses=("stand", "wait", "look", "stand", "look", "phone"),
          scale_r=(0.94, 1.06), **kw):
    rnd = random.Random(seed)
    names = names or CAST
    y1 = length - 8 if yr[1] is None else yr[1]
    cycle = list(poses)
    rnd.shuffle(cycle)
    out = []
    for i in range(n):
        y = rnd.uniform(yr[0], y1)
        pool = NEAR_POOL if y < NEAR_SUITED_ONLY else SUITED + CASUAL
        nm = rnd.choice(pool)
        ch = spawn(nm, location=(rnd.uniform(*xr), y, 0.0),
                   yaw=FACING + rnd.choice([0.0, math.pi]) + rnd.uniform(-0.6, 0.6),
                   scale=rnd.uniform(*scale_r))
        _tint_body(ch, rnd.choice(_SUIT_TINTS), rnd)
        # poses cycle through a shuffled list rather than being drawn
        # independently: independent draws put three identical folded-arm
        # figures in a row often enough to read as duplicated mannequins
        pose(ch, cycle[i % len(cycle)], rnd)
        ch["fidget"] = rnd.uniform(0.7, 1.5)
        out.append(ch)
    out = _dress_all(out, rnd)
    if os.environ.get("LMM_PAX_MH") == "1":
        # One MakeHuman figure among the Rocketbox crowd, dressed by its own pipeline rather
        # than by _dress_all (which measures Rocketbox joints).
        try:
            y = min(y1, yr[0] + 1.5)
            out.append(spawn_makehuman(location=(xr[0] + 0.45, y, 0.0), yaw=FACING))
        except Exception as exc:
            print("[pax] makehuman spawn failed (%s)" % exc)
    return out


def crowd_seated(n=8, seed=5, length=18.0, origin=(0, 0, 0), names=None, **kw):
    rnd = random.Random(seed)
    # seated passengers are always inside the carriage, i.e. inside 16 m of the
    # lens, so the distance rule does not apply -- they are suited or nothing
    names = names or SUITED
    ox, oy, oz = origin
    seats = [(side * 1.02, oy - length / 2 + 2.0 + i * 2.6)
             for i in range(6) for side in (-1, 1)]
    rnd.shuffle(seats)
    out = []
    for k in range(min(n, len(seats))):
        sx, sy = seats[k]
        side = 1 if sx > 0 else -1
        ch = spawn(rnd.choice(names),
                   location=(sx + side * 0.05, sy + rnd.uniform(-0.3, 0.3), oz + 0.44),
                   yaw=(FACING if side > 0 else FACING + math.pi),
                   scale=rnd.uniform(0.95, 1.04))
        pose(ch, "sit" if rnd.random() < 0.6 else "sit_look", rnd)
        out.append(ch)
    return _dress_all(out, rnd)


def update_crowd(chars, t):
    chars = resolve(chars)
    for c in chars:
        # the MakeHuman figure is posed by mh_pose, not by the Rocketbox bone set: driving it
        # with the Rocketbox idle would write to bones it does not have
        if c.get("mh"):
            continue
        idle(c, t)


def tick(t):
    """drive every registered passenger for time t (seconds).
    film4 calls this once per frame; a no-op if no crowd was spawned."""
    if _BY_ROOT:
        update_crowd(list(_BY_ROOT.values()), t)

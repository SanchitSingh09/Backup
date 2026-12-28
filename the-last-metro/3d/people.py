"""
THE LAST METRO — realistic passengers.

Replaces `creature.passenger_mesh` (a lofted coat sleeve with no head, hands or
feet) with an articulated human character:

  * anthropometric proportions — 7.6 heads tall, measured landmark heights for
    ankle / calf / knee / thigh / hip / waist / chest / shoulder / neck, with
    per-character height, build and shoulder width variation;
  * elliptical cross-sections everywhere (a human is never round), lofted from
    rings and smoothed with a Subdivision modifier;
  * a sculpted head: tapered skull, brow ridge, nose bridge and tip, cheekbones,
    jaw, chin, ears, recessed eye sockets with eyeballs and irises, lips;
  * hair as a shell with a hairline, several styles (short, bob, ponytail,
    cropped, bald);
  * clothing built as the visible body surface (which is what clothing is from
    outside): coat / jacket / hoodie / suit / winter coat, with lapels, collars,
    cuffs, hems, seams and a displacement pass for fabric folds;
  * shoes with sole, toe box and heel; hands with a thumb and finger block;
  * accessories: backpacks, shoulder bags, briefcases, tote bags, scarves,
    beanies, headphones, phones, umbrellas;
  * a joint hierarchy (empties) at hips / spine / chest / neck / head /
    shoulders / elbows / wrists / knees so `idle()` can breathe, sway, shift
    weight, look around and fidget without any skinning.

Everything is procedural — no external asset, no licence, and it runs inside the
same build-only-bpy environment as the rest of the film.
"""
import bpy, bmesh, math, random
from mathutils import Vector, Euler

TAU = math.pi * 2


# ------------------------------------------------------------------ helpers
def _mesh(name, verts, faces, mat):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.validate()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    if mat:
        ob.data.materials.append(mat)
    for p in me.polygons:
        p.use_smooth = True
    return ob


def loft(name, rings, sides=16, mat=None, cap=True):
    """rings: [(z, cx, cy, rx, ry), ...] -> smoothed elliptical loft"""
    verts, faces = [], []
    for (z, cx, cy, rx, ry) in rings:
        for i in range(sides):
            a = TAU * i / sides
            verts.append((cx + math.cos(a) * rx, cy + math.sin(a) * ry, z))
    n = len(rings)
    for r in range(n - 1):
        for i in range(sides):
            j = (i + 1) % sides
            a = r * sides + i
            b = r * sides + j
            c = (r + 1) * sides + j
            d = (r + 1) * sides + i
            faces.append((a, b, c, d))
    if cap:
        faces.append(tuple(range(sides - 1, -1, -1)))
        faces.append(tuple((n - 1) * sides + i for i in range(sides)))
    return _mesh(name, verts, faces, mat)


def ellipsoid(name, loc, radius, mat=None, seg=20, rings=12, scale=(1, 1, 1)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=rings,
                                         radius=radius, location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.scale = scale
    if mat:
        ob.data.materials.append(mat)
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob


def box(name, loc, size, mat=None, rot=(0, 0, 0), bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(location=loc, rotation=rot)
    ob = bpy.context.object
    ob.name = name
    ob.scale = size
    if mat:
        ob.data.materials.append(mat)
    if bevel > 0:
        m = ob.modifiers.new("bev", "BEVEL")
        m.width = bevel
        m.segments = 2
    return ob


def cylinder(name, loc, radius, depth, mat=None, rot=(0, 0, 0), verts=16):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius,
                                        depth=depth, location=loc, rotation=rot)
    ob = bpy.context.object
    ob.name = name
    if mat:
        ob.data.materials.append(mat)
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob


def _sub(ob, levels=1):
    if ob.type != "MESH":
        return ob
    m = ob.modifiers.new("subsurf", "SUBSURF")
    m.levels = levels
    m.render_levels = levels
    return ob


def _join(objs, name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    ob = bpy.context.object
    ob.name = name
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return ob


def _parent(child, parent, keep_world=True):
    mw = child.matrix_world.copy()
    child.parent = parent
    if keep_world:
        child.matrix_world = mw


def _empty(name, loc):
    bpy.ops.object.empty_add(type="PLAIN_AXES", location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.empty_display_size = 0.05
    return ob


def _cloth_folds(ob, strength=0.012, scale=9.0):
    """displacement pass so garments are not shrink-wrapped plastic"""
    tex = bpy.data.textures.new(ob.name + "_fold", type="CLOUDS")
    tex.noise_scale = 0.16
    tex.noise_depth = 3
    m = ob.modifiers.new("folds", "DISPLACE")
    m.texture = tex
    m.strength = strength
    m.mid_level = 0.5
    m.texture_coords = "GLOBAL"
    return ob


# --------------------------------------------------------------- proportions
def proportions(seed=0, height=None, build=None, shoulders=None):
    rnd = random.Random(seed)
    H = height if height else rnd.uniform(1.58, 1.93)
    B = build if build is not None else rnd.uniform(0.86, 1.18)   # girth
    S = shoulders if shoulders is not None else rnd.uniform(0.90, 1.10)
    return dict(
        H=H, B=B, S=S,
        head=H / 7.2,
        ankle=0.039 * H, knee=0.285 * H, hip=0.530 * H, waist=0.615 * H,
        chest=0.720 * H, shoulder=0.812 * H, neck=0.845 * H,
        chin=0.868 * H, eye=0.936 * H, crown=H,
        hip_w=0.098 * H * B, waist_w=0.083 * H * B, chest_w=0.112 * H * B * S,
        shoulder_w=0.128 * H * S,
        limb=0.9 * B,
    )


# ----------------------------------------------------------------- skin/mats
def _mats(palette=None, seed=0):
    import materials2 as M
    rnd = random.Random(seed + 77)
    tones = [(0.52, 0.36, 0.29), (0.40, 0.27, 0.21), (0.62, 0.45, 0.36),
             (0.30, 0.20, 0.16), (0.46, 0.31, 0.25), (0.58, 0.40, 0.33)]
    t = tones[rnd.randrange(len(tones))]
    return dict(
        skin=M.skin("sk_%d" % seed, t, stubble=rnd.choice([0, 0, 0.25, 0.5])),
        hair=M.hair("hr_%d" % seed,
                    rnd.choice([(0.022, 0.017, 0.014), (0.06, 0.045, 0.030),
                                (0.11, 0.10, 0.095), (0.035, 0.022, 0.018)])),
        eye=M.plastic("eye_%d" % seed, (0.72, 0.74, 0.76), rough=0.12),
        iris=M.plastic("iris_%d" % seed,
                       rnd.choice([(0.045, 0.062, 0.075), (0.10, 0.075, 0.045),
                                   (0.05, 0.09, 0.075)]), rough=0.15),
        coat=M.fabric("ct_%d" % seed,
                      rnd.choice([(0.030, 0.038, 0.052), (0.048, 0.030, 0.028),
                                  (0.024, 0.026, 0.030), (0.055, 0.052, 0.045),
                                  (0.035, 0.045, 0.040)]), weave=260),
        trouser=M.fabric("tr_%d" % seed,
                         rnd.choice([(0.022, 0.024, 0.030), (0.030, 0.028, 0.026),
                                     (0.018, 0.020, 0.024)]), weave=300,
                         rough=0.92, sheen=0.2),
        sole=M.rubber("so_%d" % seed, (0.012, 0.012, 0.013)),
        shoe=M.leather("sh_%d" % seed, rnd.choice([(0.016, 0.014, 0.013),
                                                   (0.040, 0.028, 0.020)]),
                       rough=0.42),
        bag=M.leather("bg_%d" % seed, rnd.choice([(0.020, 0.018, 0.017),
                                                  (0.055, 0.038, 0.024)]),
                      rough=0.55),
        metal=M.metal("mt_%d" % seed, (0.30, 0.32, 0.35), rough=0.35),
        scarf=M.fabric("sc_%d" % seed, (0.075, 0.030, 0.030), weave=180),
    )


# ---------------------------------------------------------------------- head
def build_head(name, P, M, style):
    """skull + facial features, returned as one mesh (0,0,0 at the neck joint)"""
    hd = P["head"]
    parts = []

    # --- cranium: sphere tapered towards the jaw
    skull = ellipsoid(name + "_skull", (0, 0, hd * 0.52),
                      hd * 0.5, M["skin"], seg=24, rings=16,
                      scale=(0.84, 0.93, 1.06))
    me = skull.data
    bm = bmesh.new()
    bm.from_mesh(me)
    for v in bm.verts:
        z = v.co.z
        if z < 0:                                   # jaw / chin taper
            f = 1.0 + 0.55 * (z / (hd * 0.5))
            v.co.x *= min(1.6, f)
            v.co.y *= min(1.45, f)
            if v.co.y > 0:
                v.co.y -= hd * 0.06 * (-z / (hd * 0.5))
            v.co.z += hd * 0.04 * (-z / (hd * 0.5))
    bm.to_mesh(me)
    bm.free()
    parts.append(skull)

    # --- brow ridge + cheekbones: small flattened ellipsoids blended by overlap
    parts.append(ellipsoid(name + "_brow", (0, -hd * 0.44, hd * 0.62),
                           hd * 0.30, M["skin"], seg=16, rings=8,
                           scale=(1.25, 0.45, 0.35)))
    for sx in (-1, 1):
        parts.append(ellipsoid(name + "_cheek%d" % sx,
                               (sx * hd * 0.22, -hd * 0.42, hd * 0.40),
                               hd * 0.17, M["skin"], seg=12, rings=8,
                               scale=(1.0, 0.7, 0.8)))
    # --- nose: bridge wedge + tip
    parts.append(ellipsoid(name + "_nosebridge", (0, -hd * 0.56, hd * 0.50),
                           hd * 0.10, M["skin"], seg=12, rings=8,
                           scale=(0.55, 1.5, 1.9)))
    parts.append(ellipsoid(name + "_nosetip", (0, -hd * 0.70, hd * 0.36),
                           hd * 0.090, M["skin"], seg=12, rings=8,
                           scale=(1.10, 1.15, 0.85)))
    for sx in (-1, 1):                       # nostril wings
        parts.append(ellipsoid(name + "_nostril%d" % sx,
                               (sx * hd * 0.075, -hd * 0.63, hd * 0.335),
                               hd * 0.045, M["skin"], seg=10, rings=6,
                               scale=(1.0, 1.1, 0.9)))
    # --- lips
    parts.append(ellipsoid(name + "_liptop", (0, -hd * 0.58, hd * 0.245),
                           hd * 0.075, M["skin"], seg=12, rings=6,
                           scale=(1.35, 0.55, 0.42)))
    parts.append(ellipsoid(name + "_lipbot", (0, -hd * 0.56, hd * 0.205),
                           hd * 0.075, M["skin"], seg=12, rings=6,
                           scale=(1.25, 0.60, 0.45)))
    # --- chin
    parts.append(ellipsoid(name + "_chin", (0, -hd * 0.50, hd * 0.17),
                           hd * 0.11, M["skin"], seg=12, rings=8,
                           scale=(1.0, 0.85, 0.7)))
    # --- ears
    for sx in (-1, 1):
        parts.append(ellipsoid(name + "_ear%d" % sx,
                               (sx * hd * 0.44, hd * 0.02, hd * 0.47),
                               hd * 0.13, M["skin"], seg=12, rings=8,
                               scale=(0.35, 0.75, 1.05)))
    # --- eye sockets + eyeballs + irises (recessed so they read)
    for sx in (-1, 1):
        ex, ez = sx * hd * 0.19, hd * 0.565
        parts.append(ellipsoid(name + "_eye%d" % sx, (ex, -hd * 0.475, ez),
                               hd * 0.088, M["eye"], seg=14, rings=10))
        parts.append(ellipsoid(name + "_iris%d" % sx, (ex, -hd * 0.545, ez),
                               hd * 0.038, M["iris"], seg=12, rings=8,
                               scale=(1, 0.45, 1)))
        parts.append(ellipsoid(name + "_lid%d" % sx, (ex, -hd * 0.505, ez + hd * 0.045),
                               hd * 0.085, M["skin"], seg=14, rings=8,
                               scale=(1.05, 0.85, 0.42)))
        # upper lid crease / brow hair
        parts.append(box(name + "_browh%d" % sx,
                         (ex, -hd * 0.50, ez + hd * 0.135),
                         (hd * 0.115, hd * 0.030, hd * 0.016), M["hair"],
                         rot=(0, 0, sx * 0.16)))
    head = _join(parts, name)
    _sub(head, 1)
    return head


def build_hair(name, P, M, style, seed=0):
    hd = P["head"]
    rnd = random.Random(seed)
    parts = []
    if style == "bald":
        return None
    if style == "crop":
        cap = ellipsoid(name + "_cap", (0, hd * 0.04, hd * 0.60), hd * 0.485,
                        M["hair"], seg=20, rings=12, scale=(0.93, 1.0, 0.92))
        parts.append(cap)
    elif style == "short":
        cap = ellipsoid(name + "_cap", (0, hd * 0.035, hd * 0.60), hd * 0.505,
                        M["hair"], seg=20, rings=12, scale=(0.95, 1.02, 1.0))
        parts.append(cap)
        parts.append(ellipsoid(name + "_nape", (0, hd * 0.16, hd * 0.44),
                               hd * 0.34, M["hair"], seg=16, rings=10,
                               scale=(0.95, 0.7, 0.55)))
    elif style == "bob":
        cap = ellipsoid(name + "_cap", (0, hd * 0.05, hd * 0.58), hd * 0.53,
                        M["hair"], seg=20, rings=12, scale=(1.0, 1.02, 1.02))
        parts.append(cap)
        for sx in (-1, 1):
            parts.append(ellipsoid(name + "_side%d" % sx,
                                   (sx * hd * 0.34, hd * 0.06, hd * 0.40),
                                   hd * 0.26, M["hair"], seg=14, rings=10,
                                   scale=(0.85, 1.05, 1.35)))
        parts.append(ellipsoid(name + "_back", (0, hd * 0.22, hd * 0.44),
                               hd * 0.30, M["hair"], seg=16, rings=10,
                               scale=(1.05, 0.85, 1.25)))
    elif style == "ponytail":
        cap = ellipsoid(name + "_cap", (0, hd * 0.04, hd * 0.60), hd * 0.505,
                        M["hair"], seg=20, rings=12, scale=(0.95, 1.0, 0.98))
        parts.append(cap)
        parts.append(ellipsoid(name + "_tail", (0, hd * 0.42, hd * 0.30),
                               hd * 0.16, M["hair"], seg=12, rings=10,
                               scale=(0.85, 0.85, 2.4)))
    hair = _join(parts, name)
    _sub(hair, 1)
    return hair


# -------------------------------------------------------------------- figure
def character(name="person", seed=0, pose="stand", style=None,
              height=None, build=None, opt=None):
    """Build one articulated passenger. Returns a dict handle.

    pose: 'stand' | 'wait' | 'look' | 'lean' | 'phone' | 'sit' | 'sit_look'
    """
    rnd = random.Random(seed)
    P = proportions(seed, height, build)
    M = _mats(seed=seed)
    style = style or rnd.choice(["coat", "jacket", "hoodie", "suit", "winter"])
    opt = opt or {}
    seated = pose.startswith("sit")

    # ---------------------------------------------------------- joint chain
    # every joint is parented *joint-relative* (keep_world=False): the film can
    # rotate any joint and the parts below it follow.
    root = _empty(name + "_root", (0, 0, 0))
    hips = _empty(name + "_hips", (0, 0, P["hip"]))
    spine = _empty(name + "_spine", (0, 0, P["waist"] - P["hip"]))
    chest = _empty(name + "_chest", (0, 0, P["chest"] - P["waist"]))
    neck = _empty(name + "_neck", (0, 0, P["neck"] - P["chest"]))
    head_j = _empty(name + "_headj", (0, 0, P["chin"] - P["neck"]))
    chain = ((hips, root, P["hip"]),
             (spine, hips, P["waist"] - P["hip"]),
             (chest, spine, P["chest"] - P["waist"]),
             (neck, chest, P["neck"] - P["chest"]),
             (head_j, neck, P["chin"] - P["neck"]))
    for j, par, dz in chain:
        _parent(j, par, keep_world=False)
        j.location = (0, 0, dz)

    objs = []

    # ------------------------------------------------------------- torso
    # rings from hips to neck, elliptical, girth-driven
    hw, ww, cw, sw = P["hip_w"], P["waist_w"], P["chest_w"], P["shoulder_w"]
    coat = style in ("coat", "winter", "suit")
    bulk = {"coat": 1.10, "winter": 1.22, "suit": 1.03,
            "jacket": 1.06, "hoodie": 1.16}[style]
    HP = P["hip"]
    NKZ = P["neck"] - HP
    torso_rings = [
        (-HP * 0.10, 0, 0.004, hw * 0.86 * bulk, hw * 0.60 * bulk),   # crotch
        (-HP * 0.02, 0, 0.006, hw * 1.04 * bulk, hw * 0.74 * bulk),   # hips
        (P["H"] * 0.030, 0, 0.004, hw * 0.99 * bulk, hw * 0.72 * bulk),
        (P["waist"] - HP - P["H"] * 0.030, 0, 0.004,
         ww * 1.02 * bulk, ww * 0.76 * bulk),                          # waist
        (P["waist"] - HP + P["H"] * 0.020, 0, 0.006,
         ww * 1.12 * bulk, ww * 0.84 * bulk),                          # ribs
        (P["chest"] - HP, 0, 0.008, cw * 1.02 * bulk, cw * 0.78 * bulk),
        (P["chest"] - HP + P["H"] * 0.040, 0, 0.004, cw * 1.06, cw * 0.80),
        (P["shoulder"] - HP - P["H"] * 0.010, 0, 0.0, sw * 1.06, sw * 0.76),
        (P["shoulder"] - HP + P["H"] * 0.014, 0, 0.0, sw * 0.98, sw * 0.72),
        (NKZ - P["H"] * 0.030, 0, 0.0, sw * 0.62, sw * 0.56),
        (NKZ, 0, 0.0, sw * 0.40, sw * 0.38),                          # neck base
    ]
    torso = loft(name + "_torso", torso_rings, sides=20, mat=M["coat"])
    _sub(torso, 1)
    _cloth_folds(torso, 0.010, 9)
    _parent(torso, hips, keep_world=False)
    objs.append(torso)
    for sx in (-1, 1):                        # deltoids: kill the shoulder gap
        d = ellipsoid(name + "_delt%d" % sx,
                      (sx * sw * 0.80, 0, P["shoulder"] - HP - P["H"] * 0.012),
                      sw * 0.40, M["coat"], seg=16, rings=10,
                      scale=(1.0, 0.92, 0.80))
        _sub(d, 1)
        _parent(d, hips, keep_world=False)
        objs.append(d)

    # neck (skin)
    NK = P["neck"]
    neckm = loft(name + "_neckm",
                 [(-P["H"] * 0.020, 0, 0, sw * 0.38, sw * 0.36),
                  (P["chin"] - NK - P["H"] * 0.012, 0, 0.004,
                   sw * 0.32, sw * 0.30),
                  (P["chin"] - NK + P["H"] * 0.026, 0, 0.008,
                   sw * 0.30, sw * 0.28)],
                 sides=14, mat=M["skin"])
    _parent(neckm, neck, keep_world=False)
    objs.append(neckm)

    trap = loft(name + "_trap",
                [(-P["H"] * 0.045, 0, 0.006, sw * 0.92, sw * 0.70),
                 (-P["H"] * 0.020, 0, 0.006, sw * 0.58, sw * 0.50),
                 (P["H"] * 0.004, 0, 0.004, sw * 0.42, sw * 0.38),
                 (P["chin"] - NK - P["H"] * 0.004, 0, 0.004,
                  sw * 0.34, sw * 0.31)],
                sides=16, mat=M["coat"])
    _sub(trap, 1)
    _parent(trap, neck, keep_world=False)
    objs.append(trap)

    # collar / lapels / scarf
    if coat:
        for sx in (-1, 1):
            lap = box(name + "_lapel%d" % sx,
                      (sx * sw * 0.30, -cw * 0.54, P["chest"] - P["waist"]),
                      (sw * 0.17, 0.008, P["H"] * 0.062), M["coat"],
                      rot=(0.10, sx * 0.10, sx * 0.30), bevel=0.003)
            _parent(lap, chest, keep_world=False)
            objs.append(lap)
        collar = loft(name + "_collar",
                      [(-P["H"] * 0.030, 0, 0.004, sw * 0.62, sw * 0.54),
                       (P["H"] * 0.010, 0, 0.008, sw * 0.50, sw * 0.44),
                       (P["H"] * 0.042, 0, 0.012, sw * 0.40, sw * 0.36)],
                      sides=16, mat=M["coat"], cap=True)
        _parent(collar, neck, keep_world=False)
        objs.append(collar)
    if style == "winter" or opt.get("scarf"):
        scarf = loft(name + "_scarf",
                     [(-P["H"] * 0.02, 0, 0, sw * 0.46, sw * 0.40),
                      (P["chin"] - NK - P["H"] * 0.02, 0, 0.006,
                       sw * 0.42, sw * 0.38),
                      (P["chin"] - NK, 0, 0.02, sw * 0.36, sw * 0.32)],
                     sides=12, mat=M["scarf"], cap=False)
        _parent(scarf, neck, keep_world=False)
        objs.append(scarf)

    # --------------------------------------------------------------- head
    head = build_head(name + "_head", P, M, style)
    _parent(head, head_j, keep_world=False)          # built around the chin
    objs.append(head)
    hair = build_hair(name + "_hair", P, M,
                      opt.get("hair") or rnd.choice(["short", "bob", "crop",
                                                     "ponytail", "short", "bald"]),
                      seed)
    if hair:
        _parent(hair, head_j, keep_world=False)
        objs.append(hair)
    if opt.get("beanie"):
        bn = loft(name + "_beanie",
                  [(P["eye"] - P["chin"] + P["head"] * 0.12, 0, 0.02,
                    P["head"] * 0.47, P["head"] * 0.49),
                   (P["crown"] - P["chin"] - P["H"] * 0.004, 0, 0.02,
                    P["head"] * 0.37, P["head"] * 0.39)],
                  sides=16, mat=M["coat"])
        _parent(bn, head_j, keep_world=False)
        objs.append(bn)

    # --------------------------------------------------------------- arms
    arm_j = {}
    for side, sx in (("L", 1), ("R", -1)):
        sh = _empty("%s_shoulder%s" % (name, side), (0, 0, 0))
        _parent(sh, chest, keep_world=False)
        sh.location = (sx * sw * (1.02 + 0.06 * P["limb"]), 0,
                       P["shoulder"] - P["chest"] - P["H"] * 0.012)
        el = _empty("%s_elbow%s" % (name, side), (0, 0, 0))
        _parent(el, sh, keep_world=False)
        el.location = (0, 0, -P["H"] * 0.152)          # upper arm length
        wr = _empty("%s_wrist%s" % (name, side), (0, 0, 0))
        _parent(wr, el, keep_world=False)
        wr.location = (0, 0, -P["H"] * 0.158)
        arm_j[side] = (sh, el, wr)

        upper = loft("%s_upper%s" % (name, side),
                     [(P["H"] * 0.012, 0, 0, sw * 0.215 * P["limb"], sw * 0.205 * P["limb"]),
                      (-P["H"] * 0.070, 0, 0, sw * 0.180 * P["limb"], sw * 0.172 * P["limb"]),
                      (-P["H"] * 0.158, 0, 0, sw * 0.152 * P["limb"], sw * 0.148 * P["limb"]),
                      (-P["H"] * 0.172, 0, 0, sw * 0.146 * P["limb"], sw * 0.142 * P["limb"])],
                     sides=12, mat=M["coat"])
        _sub(upper, 1)
        _cloth_folds(upper, 0.006, 14)
        _parent(upper, sh, keep_world=False)
        objs.append(upper)

        fore = loft("%s_fore%s" % (name, side),
                    [(P["H"] * 0.016, 0, 0, sw * 0.150 * P["limb"], sw * 0.146 * P["limb"]),
                     (-P["H"] * 0.070, 0, 0, sw * 0.136 * P["limb"], sw * 0.132 * P["limb"]),
                     (-P["H"] * 0.150, 0, 0, sw * 0.108 * P["limb"], sw * 0.104 * P["limb"]),
                     (-P["H"] * 0.162, 0, 0, sw * 0.104 * P["limb"], sw * 0.100 * P["limb"])],
                    sides=12, mat=M["coat"])
        _sub(fore, 1)
        _cloth_folds(fore, 0.005, 16)
        _parent(fore, el, keep_world=False)
        objs.append(fore)

        # cuff
        cuff = loft("%s_cuff%s" % (name, side),
                    [(-P["H"] * 0.150, 0, 0, sw * 0.112 * P["limb"], sw * 0.108 * P["limb"]),
                     (-P["H"] * 0.164, 0, 0, sw * 0.108 * P["limb"], sw * 0.104 * P["limb"])],
                    sides=12, mat=M["coat"], cap=False)
        _parent(cuff, el, keep_world=False)
        objs.append(cuff)

        elbow_cap = ellipsoid("%s_elbowcap%s" % (name, side), (0, 0, 0),
                              sw * 0.152 * P["limb"], M["coat"], seg=12, rings=8,
                              scale=(1.0, 1.0, 0.9))
        _sub(elbow_cap, 1)
        _parent(elbow_cap, el, keep_world=False)
        objs.append(elbow_cap)

        hand = _build_hand("%s_hand%s" % (name, side), P, M, sx, rnd)
        _parent(hand, wr, keep_world=False)
        objs.append(hand)

    # --------------------------------------------------------------- legs
    leg_j = {}
    for side, sx in (("L", 1), ("R", -1)):
        hip_j = _empty("%s_hip%s" % (name, side), (0, 0, 0))
        _parent(hip_j, hips, keep_world=False)
        hip_j.location = (sx * hw * 0.58, 0, 0)
        knee_j = _empty("%s_knee%s" % (name, side), (0, 0, 0))
        _parent(knee_j, hip_j, keep_world=False)
        knee_j.location = (0, 0, -(P["hip"] - P["knee"]))
        ank = _empty("%s_ankle%s" % (name, side), (0, 0, 0))
        _parent(ank, knee_j, keep_world=False)
        ank.location = (0, 0, -(P["knee"] - P["ankle"]))
        leg_j[side] = (hip_j, knee_j, ank)

        thigh = loft("%s_thigh%s" % (name, side),
                     [(P["H"] * 0.020, 0, 0, hw * 0.50 * P["limb"], hw * 0.52 * P["limb"]),
                      (-(P["hip"] - P["knee"]) * 0.5, 0, 0, hw * 0.40 * P["limb"], hw * 0.42 * P["limb"]),
                      (-(P["hip"] - P["knee"]) * 0.97, 0, 0, hw * 0.31 * P["limb"], hw * 0.33 * P["limb"]),
                      (-(P["hip"] - P["knee"]) - P["H"] * 0.018, 0, 0,
                       hw * 0.29 * P["limb"], hw * 0.31 * P["limb"])],
                     sides=12, mat=M["trouser"])
        _sub(thigh, 1)
        _cloth_folds(thigh, 0.008, 12)
        _parent(thigh, hip_j, keep_world=False)
        objs.append(thigh)

        shin = loft("%s_shin%s" % (name, side),
                    [(P["H"] * 0.020, 0, 0, hw * 0.31 * P["limb"], hw * 0.33 * P["limb"]),
                     (-(P["knee"] - P["ankle"]) * 0.40, 0, 0, hw * 0.275 * P["limb"], hw * 0.29 * P["limb"]),
                     (-(P["knee"] - P["ankle"]) * 0.94, 0, 0, hw * 0.185 * P["limb"], hw * 0.19 * P["limb"]),
                     (-(P["knee"] - P["ankle"]) - P["H"] * 0.020, 0, 0,
                      hw * 0.175 * P["limb"], hw * 0.18 * P["limb"])],
                    sides=12, mat=M["trouser"])
        _sub(shin, 1)
        _cloth_folds(shin, 0.007, 13)
        _parent(shin, knee_j, keep_world=False)
        objs.append(shin)

        knee_cap = ellipsoid("%s_kneecap%s" % (name, side), (0, 0, 0),
                             hw * 0.33 * P["limb"], M["trouser"], seg=12, rings=8,
                             scale=(1.0, 1.0, 0.85))
        _sub(knee_cap, 1)
        _parent(knee_cap, knee_j, keep_world=False)
        objs.append(knee_cap)

        shoe = _build_shoe("%s_shoe%s" % (name, side), P, M, sx, rnd)
        _parent(shoe, ank, keep_world=False)
        objs.append(shoe)

    # --------------------------------------------------------- accessories
    acc = _accessories(name, P, M, style, rnd, opt, arm_j, chest, torso)
    for a in acc:
        if a.parent is None:
            for cand in (head_j, chest, hips):
                pass
    objs.extend(acc)

    # ------------------------------------------------------------- posing
    pose_figure(pose, rnd, head_j, chest, spine, hips, arm_j, leg_j, root, P)

    # plant the feet: shift the root so the lowest vertex sits on z = 0
    bpy.context.view_layer.update()
    lo = min((o.matrix_world @ Vector(c)).z for o in objs
             if o.type == "MESH" for c in o.bound_box)
    root.location.z -= lo - 0.004

    ch = dict(name=name, root=root, objs=objs, P=P, M=M, style=style,
              joints=dict(hips=hips, spine=spine, chest=chest, neck=neck,
                          head=head_j, arms=arm_j, legs=leg_j),
              phase=rnd.uniform(0, TAU), seated=seated,
              fidget=rnd.uniform(0.5, 1.6), look=rnd.uniform(-0.6, 0.6))
    return ch


def _build_hand(name, P, M, sx, rnd):
    hd = P["head"]
    parts = [ellipsoid(name + "_palm", (0, 0, -hd * 0.16), hd * 0.15,
                       M["skin"], seg=12, rings=8, scale=(1.0, 0.55, 1.5))]
    for i in range(4):
        parts.append(cylinder(name + "_f%d" % i,
                              (sx * (i - 1.5) * hd * 0.062, 0, -hd * 0.34),
                              hd * 0.030, hd * 0.24, M["skin"],
                              rot=(0, sx * 0.10 * (i - 1.5), 0), verts=8))
    parts.append(cylinder(name + "_thumb", (-sx * hd * 0.13, -hd * 0.05, -hd * 0.20),
                          hd * 0.038, hd * 0.17, M["skin"],
                          rot=(0.5, sx * 0.9, 0), verts=8))
    hand = _join(parts, name)
    _sub(hand, 1)
    return hand


def _build_shoe(name, P, M, sx, rnd):
    """built around the ankle joint: 0 is the ankle, the sole sits at -ankle"""
    L = P["H"] * 0.150
    A = P["ankle"]
    parts = [
        box(name + "_upper", (0, -L * 0.14, -A * 0.30),
            (P["H"] * 0.038, L * 0.20, A * 0.62), M["shoe"], bevel=0.012),
        box(name + "_instep", (0, -L * 0.40, -A * 0.56),
            (P["H"] * 0.034, L * 0.16, A * 0.26), M["shoe"], bevel=0.010),
        box(name + "_toe", (0, -L * 0.66, -A * 0.74),
            (P["H"] * 0.032, L * 0.16, A * 0.16), M["shoe"], bevel=0.012),
        box(name + "_sole", (0, -L * 0.36, -A * 0.94),
            (P["H"] * 0.038, L * 0.46, A * 0.075), M["sole"], bevel=0.008),
        box(name + "_heel", (0, -L * 0.04, -A * 0.86),
            (P["H"] * 0.034, L * 0.12, A * 0.12), M["sole"], bevel=0.006),
    ]
    return _join(parts, name)


def _accessories(name, P, M, style, rnd, opt, arm_j, chest, torso):
    out = []
    kind = opt.get("carry") or rnd.choice(
        ["none", "backpack", "shoulder", "briefcase", "tote", "phone", "bag"])
    if kind == "backpack":
        bp = box(name + "_pack",
                 (0, P["chest_w"] * 0.72, P["chest"] - P["waist"] - P["H"] * 0.04),
                 (P["shoulder_w"] * 0.62, P["chest_w"] * 0.34, P["H"] * 0.14),
                 M["bag"], bevel=0.02)
        _parent(bp, chest, keep_world=False)
        out.append(bp)
        for sx in (-1, 1):
            strap = box(name + "_bpstrap%d" % sx,
                        (sx * P["chest_w"] * 0.40, -P["chest_w"] * 0.55,
                         P["chest"] - P["waist"]),
                        (P["H"] * 0.012, P["H"] * 0.010, P["H"] * 0.10),
                        M["bag"], rot=(0.10, 0, 0))
            _parent(strap, chest, keep_world=False)
            out.append(strap)
    elif kind in ("shoulder", "tote", "briefcase", "bag"):
        sx = rnd.choice([-1, 1])
        big = 1.25 if kind in ("tote", "bag") else 1.0
        body = box(name + "_satchel",
                   (sx * P["hip_w"] * 1.5, -P["hip_w"] * 0.35,
                    P["hip"] - P["waist"] + P["H"] * 0.03),
                   (P["H"] * 0.055 * big, P["H"] * 0.045 * big,
                    P["H"] * 0.075 * big),
                   M["bag"], bevel=0.015, rot=(0, 0, sx * 0.10))
        _parent(body, chest, keep_world=False)
        out.append(body)
        strap = box(name + "_satchelstrap",
                    (sx * P["chest_w"] * 0.46, 0,
                     P["chest"] - P["waist"] - P["H"] * 0.02),
                    (P["H"] * 0.011, P["H"] * 0.010, P["H"] * 0.155),
                    M["bag"], rot=(0, sx * 0.20, 0))
        _parent(strap, chest, keep_world=False)
        out.append(strap)
    if opt.get("headphones") or (kind == "none" and rnd.random() < 0.18):
        for sx in (-1, 1):
            cup = cylinder(name + "_cup%d" % sx,
                           (sx * P["head"] * 0.52, 0, P["eye"] - P["chin"]),
                           P["head"] * 0.19, P["head"] * 0.09,
                           M["metal"], rot=(0, math.pi / 2, 0), verts=14)
            out.append(cup)
        band = cylinder(name + "_band", (0, 0, P["crown"] - P["chin"] - P["H"] * 0.012),
                        P["head"] * 0.045, P["head"] * 0.9, M["metal"],
                        rot=(0, math.pi / 2, 0), verts=10)
        out.append(band)
    if opt.get("umbrella") or (kind == "none" and rnd.random() < 0.12):
        um = cylinder(name + "_umbrella", (0.14, 0.02, P["hip"]),
                      0.012, P["H"] * 0.55, M["metal"], verts=8)
        out.append(um)
    return out


# ---------------------------------------------------------------------- pose
def pose_figure(pose, rnd, head_j, chest, spine, hips, arm_j, leg_j, root, P):
    """static pose: rotations on the joint empties (idle() adds life later)"""
    for side in ("L", "R"):
        sh, el, wr = arm_j[side]
        s = 1 if side == "L" else -1

    if pose in ("stand", "wait", "look", "phone", "lean"):
        for side, s in (("L", 1), ("R", -1)):
            sh, el, wr = arm_j[side]
            sh.rotation_euler = (0.04, s * 0.06, s * 0.02)
            el.rotation_euler = (-0.18, 0, 0)
            wr.rotation_euler = (0, 0, 0)
        if pose == "phone":
            sh, el, wr = arm_j["R"]
            sh.rotation_euler = (-0.55, -0.30, 0)
            el.rotation_euler = (-1.35, 0, 0.25)
            head_j.rotation_euler = (0.28, 0, -0.10)
            chest.rotation_euler = (0.08, 0, 0)
        elif pose == "look":
            head_j.rotation_euler = (rnd.uniform(-0.10, 0.10), 0,
                                     rnd.uniform(-0.75, 0.75))
            chest.rotation_euler = (0, 0, rnd.uniform(-0.25, 0.25))
        elif pose == "wait":
            chest.rotation_euler = (-0.03, 0, 0)
            head_j.rotation_euler = (0.06, 0, rnd.uniform(-0.4, 0.4))
            sh, el, wr = arm_j["L"]
            sh.rotation_euler = (-0.30, 0.16, 0)
            el.rotation_euler = (-1.05, 0, 0)     # arms crossed-ish
        elif pose == "lean":
            spine.rotation_euler = (0.10, -0.10, 0)
            hips.rotation_euler = (0, 0.06, 0)
            head_j.rotation_euler = (-0.12, 0, 0.30)
    elif pose in ("sit", "sit_look"):
        root.location.z = -(P["hip"] - P["knee"]) * 0.52
        for side, s2 in (("L", 1), ("R", -1)):
            hip_j, knee_j, ank = leg_j[side]
            hip_j.rotation_euler = (-1.45, 0, s2 * 0.06)
            knee_j.rotation_euler = (1.50, 0, 0)
            ank.rotation_euler = (-0.05, 0, 0)
            sh, el, wr = arm_j[side]
            sh.rotation_euler = (0.30, s2 * 0.14, 0)
            el.rotation_euler = (0.70, 0, 0)
        if pose == "sit_look":
            head_j.rotation_euler = (0.05, 0, rnd.uniform(-0.65, 0.65))
        else:
            head_j.rotation_euler = (0.10, 0, rnd.uniform(-0.2, 0.2))


# ---------------------------------------------------------------------- idle
def idle(ch, t):
    """subtle life: breathing, weight shift, head drift, fidget, blink-free gaze"""
    j = ch["joints"]
    ph = ch["phase"]
    f = ch["fidget"]
    breath = math.sin(t * 1.35 * f + ph) * 0.5 + 0.5
    sway = math.sin(t * 0.31 * f + ph * 1.7)
    shift = math.sin(t * 0.19 * f + ph * 0.6)
    gaze = math.sin(t * 0.27 * f + ch["look"] * 3.0)

    # chest rises with breath, spine counter-rotates with the weight shift
    j["chest"].rotation_euler.x = -0.012 * breath + (0.08 if ch["style"] == "suit" else 0)
    j["spine"].rotation_euler.y = 0.020 * sway
    j["spine"].rotation_euler.z = 0.014 * shift
    if not ch["seated"]:
        j["hips"].rotation_euler.y = -0.016 * shift
        j["hips"].rotation_euler.z = 0.010 * sway
        j["hips"].location.x = 0.012 * shift
    # head: small drift + occasional glance
    j["head"].rotation_euler.y = ch.get("head_y", 0.0) + 0.045 * gaze
    j["head"].rotation_euler.z = ch.get("head_z", 0.0) + 0.085 * math.sin(
        t * 0.23 * f + ph * 2.1)
    j["head"].rotation_euler.x = 0.020 * breath
    # arms hang with a little life
    for side, s in (("L", 1), ("R", -1)):
        sh, el, wr = j["arms"][side]
        base_x = sh.rotation_euler.x
        sh.rotation_euler.y = s * (0.055 + 0.018 * math.sin(t * 0.9 * f + ph + s))
        el.rotation_euler.x = -0.18 + 0.03 * math.sin(t * 1.1 * f + ph + s * 2)


# ------------------------------------------------------------------- crowds
def crowd_real(n=12, seed=3, length=40.0, xr=(-1.0, 2.8), yr=(4.0, None),
               poses=None, seated=False, **kw):
    """replace a crowd of silhouettes with n articulated characters.

    Returns a list of orders; each has `.root` (an object you can move) and the
    `idle()` handler via update_crowd().
    """
    rnd = random.Random(seed)
    y1 = length - 8 if yr[1] is None else yr[1]
    poses = poses or ["stand", "wait", "look", "stand", "look", "wait"]
    out = []
    for i in range(n):
        pose = rnd.choice(poses)
        ch = character("pax%02d" % i, seed=seed * 100 + i, pose=pose, **kw)
        ch["root"].location = (rnd.uniform(*xr), rnd.uniform(yr[0], y1), 0.0)
        ch["root"].rotation_euler = (0, 0, math.pi + rnd.uniform(-0.6, 0.6))
        out.append(ch)
    return out


def crowd_seated_real(n=8, seed=5, length=18.0, origin=(0, 0, 0), **kw):
    rnd = random.Random(seed)
    ox, oy, oz = origin
    seats = []
    for i in range(6):
        y = oy - length / 2 + 2.0 + i * 2.6
        for side in (-1, 1):
            seats.append((side * 1.02, y))
    rnd.shuffle(seats)
    out = []
    for k in range(min(n, len(seats))):
        sx, sy = seats[k]
        side = 1 if sx > 0 else -1
        ch = character("sit%02d" % k, seed=seed * 200 + k,
                       pose="sit" if rnd.random() < 0.6 else "sit_look", **kw)
        ch["root"].location = (sx + side * 0.06, sy + rnd.uniform(-0.35, 0.35),
                               oz + 0.30)
        ch["root"].rotation_euler = (0, 0, 0 if side > 0 else math.pi)
        out.append(ch)
    return out


def update_crowd(chars, t):
    for c in chars:
        idle(c, t)

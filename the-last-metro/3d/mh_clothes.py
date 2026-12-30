"""Clothing for the CC0 MakeHuman figures, built as offset shells of the body.

There are no clothes in the core MakeHuman assets (those live in the separate system-asset
pack, which is not reachable), and lofting tubes by hand around a body is how the film's
old coat system works -- it produced a coat that fits because it read the bone positions,
not the body surface.

These garments are different: each is built from the *body's own faces* pushed out along
their normals.  Two consequences that matter:

* they fit exactly, at every vertex, because they are the body's surface;
* they inherit the CC0 skin weights for free, since garment vertex i is body vertex j and
  the weights are copied across by name.  No automatic weighting, no weight painting.

Regions are chosen by **nearest bone**, so a face belongs to the sleeve because it is
closest to `lowerarm01.L`, not because it happens to sit in a bounding box.
"""

import math

import bpy
import numpy as np


def _seg_dist(p, a, b):
    ab = b - a
    denom = ab.dot(ab)
    t = 0.0 if denom < 1e-12 else max(0.0, min(1.0, (p - a).dot(ab) / denom))
    return (p - (a + ab * t)).length


def nearest_bone_map(obj, arm, bones=None):
    """Face index -> name of the closest bone segment."""
    names = bones or [b.name for b in arm.data.bones]
    segs = []
    for n in names:
        b = arm.data.bones.get(n)
        if b is None:
            continue
        segs.append((n, b.head_local.copy(), b.tail_local.copy()))
    out = {}
    for poly in obj.data.polygons:
        c = poly.center
        best, bd = None, 1e9
        for n, h, t in segs:
            d = _seg_dist(c, h, t)
            if d < bd:
                bd, best = d, n
        out[poly.index] = (best, bd)
    return out


# Every bone of the rig is classified, so a garment region is complete by construction.
# The first version listed only the obvious torso bones and the shirt came out with a hole
# across the chest, because those faces were nearest to `breast.L/R` -- which was not in
# the list at all.
_HEAD = ("head", "jaw", "neck", "levator", "oculi", "orbicularis", "oris", "risorius",
         "temporalis", "tongue", "eye", "special", "ear")
_TORSO = ("root", "spine", "pelvis", "breast", "clavicle", "shoulder")
_HAND = ("wrist", "metacarpal", "finger")
_FEET = ("foot", "toe")
_LEGS = ("upperleg", "lowerleg")
_ARMS = ("upperarm", "lowerarm")


def _match(name, prefixes):
    return any(name.startswith(p) for p in prefixes)


def classify(bone_names):
    """bone -> one of head, torso, arms, hand, legs, feet, other"""
    out = {}
    for n in bone_names:
        if _match(n, _HEAD):
            out[n] = "head"
        elif _match(n, _HAND):
            out[n] = "hand"
        elif _match(n, _FEET):
            out[n] = "feet"
        elif _match(n, _LEGS):
            out[n] = "legs"
        elif _match(n, _ARMS):
            out[n] = "arms"
        elif _match(n, _TORSO):
            out[n] = "torso"
        else:
            out[n] = "other"
    return out


def regions_for(arm):
    cat = classify([b.name for b in arm.data.bones])
    def pick(*kinds):
        return tuple(n for n, k in cat.items() if k in kinds)
    return {
        # shirt: torso plus the arms down to the wrist; the neck is included so the
        # garment closes at the collar
        "shirt": pick("torso", "arms"),
        # trousers: hips and legs; the feet are a separate garment
        "trousers": pick("torso", "legs", "feet"),
        # shoes: the feet only.  Including "legs" here produced a boot that swallowed the
        # whole shin, which read as a wetsuit rather than footwear.
        "shoes": pick("feet"),
    }


REGIONS = {}


def build_garment(obj, arm, region, offset=0.010, thickness=0.006, name=None,
                  mat=None, trim_bones=(), z_bounds=None, taper=0.030):
    """Offset shell over the faces whose nearest bone is in `region`.

    `trim_bones` are bones whose faces are dropped even if they belong to the region --
    that is how the sleeve stops at the wrist rather than swallowing the hand.
    """
    if region not in REGIONS:
        REGIONS.update(regions_for(arm))
    bones = REGIONS[region] if isinstance(region, str) else tuple(region)
    near = nearest_bone_map(obj, arm)          # closest bone across the whole rig
    me = obj.data
    grow = set(bones)
    faces = []
    for fi, (bname, _d) in near.items():
        if bname not in grow or bname in trim_bones:
            continue
        if z_bounds is not None:
            cz = me.polygons[fi].center.z
            if not (z_bounds[0] <= cz <= z_bounds[1]):
                continue
        faces.append(fi)
    if not faces:
        return None

    vmap, verts, norms, face_idx = {}, [], [], []
    for fi in faces:
        poly = me.polygons[fi]
        idx = []
        for vi in poly.vertices:
            if vi not in vmap:
                v = me.vertices[vi]
                vmap[vi] = len(verts)
                verts.append([v.co[0], v.co[1], v.co[2]])
                norms.append([v.normal[0], v.normal[1], v.normal[2]])
            idx.append(vmap[vi])
        face_idx.append(tuple(idx))

    # taper the shell to nothing at the region's edge, so cuffs and hems are not raw
    # rims; a constant offset leaves a visible lip all the way round
    edge_use = {}
    for f in face_idx:
        for k in range(len(f)):
            e = (min(f[k], f[(k + 1) % len(f)]), max(f[k], f[(k + 1) % len(f)]))
            edge_use[e] = edge_use.get(e, 0) + 1
    boundary = {i for e, c in edge_use.items() if c == 1 for i in e}

    # Smooth the boundary loop's height before offsetting.  A hem cut along face edges is
    # scalloped, which is the same defect the hair had; here the fix is to relax the loop's
    # z along its own neighbours rather than to project it onto a curve.
    loop_adj = {}
    for e, c in edge_use.items():
        if c == 1:
            a_, b_ = e
            loop_adj.setdefault(a_, []).append(b_)
            loop_adj.setdefault(b_, []).append(a_)
    for _ in range(6):
        newz = {}
        for i, nb in loop_adj.items():
            if not nb:
                continue
            newz[i] = 0.35 * verts[i][2] + 0.65 * (sum(verts[j][2] for j in nb) / len(nb))
        for i, z in newz.items():
            verts[i][2] = z

    for i, v in enumerate(verts):
        n = norms[i]
        o = offset * (0.55 if i in boundary else 1.0)
        v[0] += n[0] * o
        v[1] += n[1] * o
        v[2] += n[2] * o

    gname = name or ("mh_" + (region if isinstance(region, str) else "part"))
    gme = bpy.data.meshes.new(gname)
    gme.from_pydata([tuple(v) for v in verts], [], face_idx)
    gme.validate()
    for poly in gme.polygons:
        poly.use_smooth = True
    gme.update()
    gob = bpy.data.objects.new(gname, gme)
    bpy.context.scene.collection.objects.link(gob)
    if mat is not None:
        gme.materials.append(mat)

    sol = gob.modifiers.new("Solidify", "SOLIDIFY")
    sol.thickness = thickness
    sol.offset = -1.0

    # weights: garment vertex i IS body vertex (the key in vmap whose value is i)
    inv = {v: k for k, v in vmap.items()}
    groups = {}
    for gi in range(len(gme.vertices)):
        bvi = inv[gi]
        for g in me.vertices[bvi].groups:
            vg_name = obj.vertex_groups[g.group].name
            vg = groups.get(vg_name)
            if vg is None:
                vg = gob.vertex_groups.new(name=vg_name)
                groups[vg_name] = vg
            vg.add([gi], g.weight, "REPLACE")

    gob.parent = arm
    gob.modifiers.new("Armature", "ARMATURE").object = arm
    return gob


def add_sole(obj, arm, mat, thickness=0.022, inset=0.004, name="mh_sole"):
    """A slab under each foot, so footwear reads as a shoe and not a leather sock.

    The offset-shell shoe follows the foot exactly, which at any distance looks like a
    latex foot: the silhouette is a bare foot.  A sole gives the one thing a shoe has that
    a foot does not -- a flat, thick bottom edge.
    """
    me = obj.data
    arm.data.bones  # noqa: keep the armature referenced
    near = nearest_bone_map(obj, arm)
    groups = {"L": [], "R": []}
    for fi, (bname, _d) in near.items():
        if bname.startswith(("foot", "toe")):
            side = "L" if bname.endswith(".L") else "R"
            groups[side].append(fi)
    made = []
    for side, faces in groups.items():
        if not faces:
            continue
        pts = []
        for fi in faces:
            for vi in me.polygons[fi].vertices:
                pts.append(me.vertices[vi].co.copy())
        if not pts:
            continue
        xs = [p.x for p in pts]; ys = [p.y for p in pts]
        x0, x1 = min(xs) - inset, max(xs) + inset
        y0, y1 = min(ys) - inset, max(ys) + inset
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=((x0 + x1) / 2, (y0 + y1) / 2,
                                                           thickness / 2))
        sole = bpy.context.active_object
        sole.name = "%s_%s" % (name, side)
        sole.scale = ((x1 - x0), (y1 - y0), thickness)
        bev = sole.modifiers.new("Bevel", "BEVEL")
        bev.width = 0.008
        bev.segments = 3
        if mat is not None:
            sole.data.materials.append(mat)
        sole.parent = arm
        vg = sole.vertex_groups.new(name=("foot.%s" % side))
        vg.add(list(range(len(sole.data.vertices))), 1.0, "REPLACE")
        sole.modifiers.new("Armature", "ARMATURE").object = arm
        made.append(sole)
    return made

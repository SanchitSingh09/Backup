"""Build film-ready humans from the CC0 MakeHuman base mesh.

Replaces the Rocketbox-style avatars for the crowd work.  Why: those models carry no
hair geometry, no alpha on the body material, and eight to twelve referenced maps that
were never shipped (sections 89-93), and their hands read as claws at 720p.

The MakeHuman assets are CC0 1.0 Universal (see `LICENSE.ASSETS.md` beside the data), so
they can be used, altered and redistributed without condition.  What ships with them:

* `base.obj` -- 19158 vertices, a quad body mesh with real hands (fingers) and a real
  facial topology.  Only the `body` group is renderable: the `joint-*` groups are helper
  geometry marking joint centres, and `helper-tights` is a UV helper.
* `default.mhskel` -- 163 bones, 30 of them fingers, with each joint defined as a set of
  *vertex indices*; the bone head and tail are the centroid of those vertices.
* `default_weights.mhw` -- CC0 skin weights, 139 bones, as [vertex index, weight] pairs.
* `targets/*.target` -- shape deltas in decimetres, `index dx dy dz` per line, which is
  how body variety is produced without new meshes.

Coordinates: the source is Y-up and 16.9 units tall (decimetres).  `_to_blender` rotates
it to Blender's Z-up, scales to metres and puts the feet on z=0, and the result faces -Y,
which is the direction the film's rigs face.
"""

import json
import math
import os

import bpy
import numpy as np

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "creature_asset", "humans_base")

SCALE = 0.1          # decimetres -> metres


# ------------------------------------------------------------------ source data
def _parse_obj(path, groups=("body",)):
    verts, uvs, faces, face_uv = [], [], [], []
    group = None
    for line in open(path, "r", errors="replace"):
        if line.startswith("v "):
            verts.append([float(x) for x in line.split()[1:4]])
        elif line.startswith("vt "):
            uvs.append([float(x) for x in line.split()[1:3]])
        elif line.startswith("g ") or line.startswith("o "):
            group = line.split(None, 1)[1].strip()
        elif line.startswith("f "):
            if groups is not None and group not in groups:
                continue
            idx, tidx = [], []
            for part in line.split()[1:]:
                bits = part.split("/")
                idx.append(int(bits[0]) - 1)
                tidx.append(int(bits[1]) - 1 if len(bits) > 1 and bits[1] else 0)
            faces.append(tuple(idx))
            face_uv.append(tuple(tidx))
    return np.array(verts, dtype=float), np.array(uvs, dtype=float), faces, face_uv


def blend_targets(verts, specs):
    """specs: [(target filename, weight)].  Deltas are additive, as MakeHuman applies them."""
    out = verts.copy()
    for fname, weight in specs:
        path = os.path.join(DATA, "targets", fname)
        if not os.path.exists(path) or abs(weight) < 1e-6:
            continue
        for line in open(path, "r", errors="replace"):
            if line.startswith("#") or not line.strip():
                continue
            bits = line.split()
            if len(bits) < 4:
                continue
            i = int(bits[0])
            if 0 <= i < len(out):
                out[i] += weight * np.array([float(bits[1]), float(bits[2]), float(bits[3])])
    return out


def _to_blender(verts, z_offset=None):
    """Y-up decimetres -> Z-up metres, feet on z=0, facing -Y.

    `z_offset` exists because separate pieces (the eyes) must use the body's offset, not
    their own minimum -- otherwise the eyeballs get slid up to the floor.
    """
    v = verts * SCALE
    out = np.empty_like(v)
    out[:, 0] = v[:, 0]
    out[:, 1] = -v[:, 2]
    out[:, 2] = v[:, 1]
    if z_offset is None:
        z_offset = out[:, 2].min()
    out[:, 2] -= z_offset
    return out


def body_z_offset(verts):
    return (verts * SCALE)[:, 1].min()


def load_skel():
    return json.load(open(os.path.join(DATA, "default.mhskel")))


def load_weights():
    return json.load(open(os.path.join(DATA, "default_weights.mhw")))["weights"]


# ------------------------------------------------------------------ armature
def _joint_positions(skel, verts_bl):
    """bone -> (head, tail) in metres, from the joint vertex sets"""
    joints = skel["joints"]
    out = {}
    for bname, spec in skel["bones"].items():
        heads = joints.get(spec["head"])
        tails = joints.get(spec["tail"])
        if not heads or not tails:
            continue
        h = verts_bl[heads].mean(axis=0)
        t = verts_bl[tails].mean(axis=0)
        out[bname] = (h, t)
    return out


def build_armature(skel, verts_bl, name="mh_rig"):
    pos = _joint_positions(skel, verts_bl)
    arm_data = bpy.data.armatures.new(name)
    arm = bpy.data.objects.new(name, arm_data)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")

    # parents first, so bones exist before they are referenced
    order = []
    seen = set()
    def visit(n):
        if n in seen or n not in pos:
            return
        seen.add(n)
        parent = skel["bones"][n].get("parent")
        if parent:
            visit(parent)
        order.append(n)
    for n in pos:
        visit(n)

    made = {}
    for n in order:
        h, t = pos[n]
        eb = arm_data.edit_bones.new(n)
        eb.head = h
        eb.tail = t
        if np.linalg.norm(np.array(t) - np.array(h)) < 1e-5:
            eb.tail = (h[0], h[1], h[2] + 0.01)
        parent = skel["bones"][n].get("parent")
        if parent in made:
            eb.parent = made[parent]
            eb.use_connect = False
        made[n] = eb
    bpy.ops.object.mode_set(mode="OBJECT")
    return arm


def bind(mesh_obj, arm, weights):
    """vertex groups from the CC0 weight file, then an armature modifier"""
    for bname, pairs in weights.items():
        vg = mesh_obj.vertex_groups.get(bname) or mesh_obj.vertex_groups.new(name=bname)
        for vi, w in pairs:
            if 0 <= vi < len(mesh_obj.data.vertices):
                vg.add([int(vi)], float(w), "REPLACE")
    mesh_obj.parent = arm
    mod = mesh_obj.modifiers.new("Armature", "ARMATURE")
    mod.object = arm
    mod.use_vertex_groups = True
    return mod


# ------------------------------------------------------------------ assembly
def build(variant=None, name="mh_human"):
    """Returns (mesh_obj, arm_obj).  variant: list of (target, weight) for body shape."""
    verts_raw, uvs, faces, face_uv = _parse_obj(os.path.join(DATA, "base.obj"))
    skel = load_skel()

    # shape first, in source units, then place both mesh and joints in the same frame
    shaped = blend_targets(verts_raw, variant or [])
    verts_bl = _to_blender(shaped)
    # joints must be evaluated on the same shaped mesh, in the same frame
    joints_bl = _to_blender(blend_targets(verts_raw, variant or []))

    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts_bl], [], faces)
    me.validate()
    if len(uvs):
        uvl = me.uv_layers.new(name="UVMap")
        for poly, tidx in zip(me.polygons, face_uv):
            for k, loop_i in enumerate(poly.loop_indices):
                uv = uvs[tidx[k]] if tidx[k] < len(uvs) else (0.0, 0.0)
                uvl.data[loop_i].uv = (uv[0], uv[1])
    me.update()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)

    for poly in me.polygons:
        poly.use_smooth = True
    arm = build_armature(skel, joints_bl, name + "_rig")
    bind(obj, arm, load_weights())
    return obj, arm


def _parse_mhclo(path):
    """MakeHuman proxy fitting data: proxy vertex i sits on base vertex indices[i].

    This is the mechanism that actually places the eyeballs.  Their own OBJ coordinates
    are *not* in the body's frame -- using them put the eyes inside the skull, which showed
    up as dark sockets and two white blobs near the mouth.
    """
    idx = []
    started = False
    for line in open(path, "r", errors="replace"):
        if line.startswith("#") or not line.strip():
            continue
        bits = line.split()
        if not started:
            if bits[0] == "verts":
                started = True
            continue
        try:
            idx.append(int(bits[0]))
        except ValueError:
            continue
    return idx


def add_eyes(body_verts_raw, z_offset=None, name="mh_eyes"):
    """Eyeballs fitted onto the body's socket vertices."""
    if z_offset is None:
        z_offset = body_z_offset(body_verts_raw)
    body_bl = _to_blender(body_verts_raw)
    pv, uvs, pf, pfu = _parse_obj(os.path.join(DATA, "eyes", "eyes.obj"), groups=None)
    mapping = _parse_mhclo(os.path.join(DATA, "eyes", "eyes.mhclo"))
    if len(mapping) < len(pv):
        raise RuntimeError("eye proxy has %d vertices but only %d mappings"
                           % (len(pv), len(mapping)))
    pos = np.array([body_bl[mapping[i]] for i in range(len(pv))])
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in pos], [], pf)
    me.validate()
    # The iris texture is an unwrap of the whole eyeball, so the proxy's own UVs are the
    # only thing that puts the pupil in the right place.  Dropping them made the eye
    # sample a single dark pixel -- which is why the sockets read as black slits.
    if len(uvs):
        uvl = me.uv_layers.new(name="UVMap")
        for poly, tidx in zip(me.polygons, pfu):
            for k, loop_i in enumerate(poly.loop_indices):
                uv = uvs[tidx[k]] if tidx[k] < len(uvs) else (0.0, 0.0)
                uvl.data[loop_i].uv = (uv[0], uv[1])
    for poly in me.polygons:
        poly.use_smooth = True
    me.update()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


# ------------------------------------------------------------------ hair
def scalp_faces(obj, brow_z, top_z):
    """Faces that make up the scalp: above the brow line, plus the back of the head.

    Built from the mesh's own polys rather than a guessed dome.  The earlier hair attempt
    on the old avatars failed because a dome was sized by hand and ended up inside the
    skull (section 90); here the scalp IS body geometry, so it cannot be mis-sized.
    """
    me = obj.data
    out = []
    for poly in me.polygons:
        c = poly.center
        if c.y > -0.070:
            # sides and back: down to the nape
            if c.z > brow_z - 0.050:
                out.append(poly.index)
        else:
            # front: the hairline sits well above the brow, which is what stops it
            # reading as a cap pulled down over the forehead
            if c.z > brow_z + 0.030:
                out.append(poly.index)
    return out


def add_hair(obj, arm, style="short", colour=(0.045, 0.032, 0.026),
             brow_z=1.628, top_z=1.752, name="mh_hair", seed=0):
    """A hair shell grown from the scalp faces, thickened and bound to the head bone."""
    import random as _r
    rnd = _r.Random(seed)
    me = obj.data
    faces = scalp_faces(obj, brow_z, top_z)
    if not faces:
        return None
    vmap = {}
    verts, norms, polys = [], [], []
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
        polys.append(tuple(idx))

    # push the shell off the skull, unevenly, so it does not read as a helmet
    # A hair shell that keeps a constant offset reads as a plastic cap with a cut edge.
    # Thickness now tapers to almost nothing at the hairline and grows over the crown,
    # and the boundary is jittered so the edge breaks up instead of forming a clean line.
    for i, v in enumerate(verts):
        n = norms[i]
        t = max(0.0, min(1.0, (v[2] - brow_z) / max(1e-6, (top_z - brow_z))))
        crown = t ** 0.7
        base = (0.0022 + 0.0075 * crown) * (0.80 + 0.40 * rnd.random())
        if style == "long" and v[1] > 0.0 and v[2] < top_z - 0.05:
            base *= 1.35
        # noise on the surface, so the silhouette is not a smooth shell
        jitter = 1.0 + 0.35 * math.sin(23.0 * v[0] + 11.0 * v[1]) * math.sin(17.0 * v[2])
        off = base * jitter
        v[0] += n[0] * off
        v[1] += n[1] * off
        v[2] += n[2] * off

    hme = bpy.data.meshes.new(name)
    hme.from_pydata([tuple(v) for v in verts], [], polys)
    hme.validate()
    for poly in hme.polygons:
        poly.use_smooth = True
    hme.update()
    hob = bpy.data.objects.new(name, hme)
    bpy.context.scene.collection.objects.link(hob)

    sol = hob.modifiers.new("Solidify", "SOLIDIFY")
    sol.thickness = 0.006
    sol.offset = 1.0

    hob.parent = arm
    vg = hob.vertex_groups.new(name="head")
    vg.add(list(range(len(hme.vertices))), 1.0, "REPLACE")
    m = hob.modifiers.new("Armature", "ARMATURE")
    m.object = arm
    return hob

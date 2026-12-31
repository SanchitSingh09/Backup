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
def landmarks(arm):
    """Heights of the face's landmarks, taken from MakeHuman's own rig.

    The mouth was first placed by guessing a distance below the eyes, which put the lip
    mask in the wrong place.  `oris01` is the mouth bone, so it is measured instead.
    """
    out = {}
    for key, bone in (("eye", "eye.L"), ("mouth", "oris01"), ("brow", "oculi02.L"),
                      ("head", "head")):
        b = arm.data.bones.get(bone)
        if b is not None:
            out[key] = b.head_local.copy()
    return out


def measure_face(obj, eye_z):
    """Lip and brow heights taken from the mesh's own surface.

    The mouth bone sits at 1.5451 m but the lip surface is at 1.5358 m -- a centimetre of
    error is the difference between lips and a chin smudge, which is exactly what the mask
    produced before this was measured.
    """
    import numpy as _np
    co = _np.array([v.co[:] for v in obj.data.vertices])
    lips = co[(_np.abs(co[:, 0]) < 0.030) & (co[:, 2] > 1.49) & (co[:, 2] < 1.60)]
    lip_z = float(lips[lips[:, 1].argmin(), 2]) if len(lips) else 1.536
    brow = co[(_np.abs(co[:, 0]) > 0.014) & (_np.abs(co[:, 0]) < 0.050)
              & (co[:, 2] > eye_z + 0.006) & (co[:, 2] < eye_z + 0.040)]
    brow_z = float(brow[brow[:, 1].argmin(), 2]) + 0.004 if len(brow) else eye_z + 0.020
    return {"lip_z": lip_z, "brow_z": brow_z, "lip_y": float(lips[:, 1].min())}


def _main_island_faces(verts, faces):
    """Indices of the faces belonging to the largest connected component.

    `base.obj` ships a leftover 5.4 cm cube sitting at the origin, eight vertices weighted
    100% to `root`.  Six faces is nothing at rest -- it hid inside the figure -- but it is
    *rigid to the root*, so the moment the figure is translated onto a seat it hangs 0.41 m
    below the floor (section 101: the lowest body vertex of the seated figure).  The
    vertices are kept so the CC0 weight and UV arrays stay index-aligned with the file;
    only the faces are dropped, and a vertex no face references cannot render.
    """
    n = len(verts)
    parent = list(range(n))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for f in faces:
        if len(f) < 2:
            continue
        r0 = find(f[0])
        for vi in f[1:]:
            r = find(vi)
            if r != r0:
                parent[r] = r0

    counts = {}
    for f in faces:
        r = find(f[0])
        counts[r] = counts.get(r, 0) + 1
    if len(counts) < 2:
        return list(range(len(faces)))
    best = max(counts, key=counts.get)
    keep = [i for i, f in enumerate(faces) if find(f[0]) == best]
    print("[mh] stray islands: %d face(s) dropped, %d kept"
          % (len(faces) - len(keep), len(keep)))
    return keep


def build(variant=None, name="mh_human"):
    """Returns (mesh_obj, arm_obj).  variant: list of (target, weight) for body shape."""
    verts_raw, uvs, faces, face_uv = _parse_obj(os.path.join(DATA, "base.obj"))
    keep = _main_island_faces(verts_raw, faces)
    if len(keep) != len(faces):
        faces = [faces[i] for i in keep]
        face_uv = [face_uv[i] for i in keep]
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
    refine_face(obj)          # after skinning: bmesh carries the weights across the cut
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
    uv_layer = None
    if len(uvs):
        uv_layer = me.uv_layers.new(name="UVMap")
        for poly, tidx in zip(me.polygons, pfu):
            for k, loop_i in enumerate(poly.loop_indices):
                uv = uvs[tidx[k]] if tidx[k] < len(uvs) else (0.0, 0.0)
                uv_layer.data[loop_i].uv = (uv[0], uv[1])
    # The iris covers too much of the lid opening, which is why the eyes read as black
    # almonds: scaling each eye's UVs about its own disc centre by 1.45 pulls the sclera
    # into view around the iris without touching the geometry.
    if len(uvs) and uv_layer is not None:
        import numpy as _np
        for sign in (-1, 1):
            mine = [i for i, p in enumerate(pos) if _np.sign(p[0]) == sign]
            if not mine:
                continue
            loops = []
            for poly in me.polygons:
                if _np.sign(me.vertices[poly.vertices[0]].co[0]) == sign:
                    loops.extend(poly.loop_indices)
            if not loops:
                continue
            cu = sum(uv_layer.data[i].uv[0] for i in loops) / len(loops)
            cv = sum(uv_layer.data[i].uv[1] for i in loops) / len(loops)
            for i in loops:
                u, v = uv_layer.data[i].uv
                uv_layer.data[i].uv = (cu + (u - cu) * 1.45, cv + (v - cv) * 1.45)
    for poly in me.polygons:
        poly.use_smooth = True
    me.update()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def add_lids(eye_centre, sign, skin_mat, lash_mat, r=0.0130, name="mh_lid",
             psi_n=48, band_n=4):
    """Upper and lower lids, built *on the eyeball's own surface* as an almond rim.

    Measured, not assumed: the ball's front is at y -0.1375 while the face's own skin near
    the eye reaches y -0.1655, so the ball sits behind the face plane inside its socket.  A
    lid shell floating in front of the ball would be swallowed by the face.  What can be
    seen is whatever lies on the ball's surface inside the socket opening -- so the lid is
    an almond-shaped boundary drawn on that surface: skin covers everything outside the
    almond, and a dark lash tube runs along the almond's edge.

    The almond is not symmetric: 0.50 r up, 0.40 r down, 0.93 r to the corners, with
    exponents that sharpen the corners the way a lid does.
    """
    import math as _m
    cx, cy, cz = eye_centre

    def rim_rho(psi):
        s = _m.sin(psi)
        return 0.93 - 0.43 * max(0.0, s) ** 1.4 - 0.53 * max(0.0, -s) ** 1.6

    def pt(psi, rho):
        depth = _m.sqrt(max(0.02, 1.0 - rho * rho))
        return (cx + _m.cos(psi) * rho * r,
                cy - depth * r,
                cz + _m.sin(psi) * rho * r)

    made = []

    # skin: everything on the ball outside the almond
    verts, faces = [], []
    for k in range(psi_n):
        psi = 2.0 * _m.pi * k / psi_n
        rho0 = rim_rho(psi)
        for j in range(band_n + 1):
            rho = rho0 + (0.992 - rho0) * (j / float(band_n))
            verts.append(pt(psi, rho))
    for k in range(psi_n):
        k2 = (k + 1) % psi_n
        for j in range(band_n):
            a = k * (band_n + 1) + j
            c = k2 * (band_n + 1) + j
            faces.append((a, a + 1, c + 1, c))
    meshes = [(name + "_skin", verts, faces, skin_mat)]

    # lash: a tube run along the almond's edge, thicker above than below
    lv, lf = [], []
    seg = 8
    rings = []
    for k in range(psi_n):
        psi = 2.0 * _m.pi * k / psi_n
        rho = rim_rho(psi)
        p = pt(psi, rho * 1.005)
        # local frame: outward from the centre, and along the rim
        out = (p[0] - cx, p[2] - cz)
        d = _m.hypot(out[0], out[1]) or 1.0
        out = (out[0] / d, 0.0, out[1] / d)
        tang = (-out[2], 0.0, out[0])
        nrm = (-(p[0] - cx), 0.0, -(p[2] - cz))
        nr = _m.hypot(nrm[0], nrm[2]) or 1.0
        nrm = (nrm[0] / nr, 0.0, nrm[2] / nr)
        # 1.05 mm radius (2.1 mm across) read as smudged makeup, not a lash line: halved,
        # and the upper lid keeps a slightly heavier margin than the lower
        rad = 0.00062 * (1.55 if _m.sin(psi) > 0 else 1.0)
        ring = []
        for q in range(seg):
            t = 2.0 * _m.pi * q / seg
            ox = _m.cos(t) * out[0] + _m.sin(t) * nrm[0]
            oz = _m.cos(t) * out[2] + _m.sin(t) * nrm[2]
            lv.append((p[0] + ox * rad, p[1], p[2] + oz * rad))
            ring.append(len(lv) - 1)
        rings.append(ring)
    for k in range(psi_n):
        a, b = rings[k], rings[(k + 1) % psi_n]
        for q in range(seg):
            q2 = (q + 1) % seg
            lf.append((a[q], a[q2], b[q2], b[q]))
    meshes.append((name + "_lash", lv, lf, lash_mat))

    for mname, mv, mf, mat in meshes:
        me = bpy.data.meshes.new("%s_%s" % (mname, "L" if sign > 0 else "R"))
        me.from_pydata(mv, [], mf)
        me.validate()
        for poly in me.polygons:
            poly.use_smooth = True
        me.update()
        if mat is not None:
            me.materials.append(mat)
            if mat is skin_mat:
                # the lid patches carry the skin material, which reads these three attributes;
                # without them Cycles has nothing to read and the lid does not match the face
                for nm, val in (("redness", (0.0, 0.0, 0.0, 1.0)),
                                ("gloss", (0.0, 0.0, 0.0, 1.0)),
                                ("shade", (1.0, 1.0, 1.0, 1.0))):
                    me.attributes.new(nm, "FLOAT_COLOR", "POINT")
                for nm, val in (("redness", (0.0, 0.0, 0.0, 1.0)),
                                ("gloss", (0.0, 0.0, 0.0, 1.0)),
                                ("shade", (1.0, 1.0, 1.0, 1.0))):
                    a = me.attributes.get(nm)      # re-fetch: see the note in add_red_zones
                    for d in a.data:
                        d.color = val
        ob = bpy.data.objects.new(me.name, me)
        bpy.context.scene.collection.objects.link(ob)
        made.append(ob)
    return made


# ------------------------------------------------------------------ hair
def skull_metrics(obj, brow_z):
    """Centre and radii of the cranium, measured from the mesh above the brow line."""
    me = obj.data
    pts = [v.co[:] for v in me.vertices
           if v.co.z > brow_z and (v.co.y > -0.085 or v.co.z > brow_z + 0.045)]
    if not pts:
        return None
    a = np.array(pts)
    lo, hi = a.min(0), a.max(0)
    c = (lo + hi) / 2.0
    r = (hi - lo) / 2.0
    return c, r


# Hairline knots: angle around the head from the front centre (degrees), and the boundary
# height relative to the brow.  A ramp in y alone is constant in x, so whatever else changed
# the front edge stayed a straight horizontal line with square temple corners.
_HAIRLINE_KNOTS = [(0.0, 0.030),      # forehead centre, the peak
                   (20.0, 0.040),     # just off centre: a widow's peak, not a straight line
                   (42.0, 0.034),
                   (60.0, 0.018),     # temple, receding
                   (74.0, -0.004),
                   (86.0, -0.021),    # in front of the ear: the sideburn comes down here
                   (99.0, -0.034),
                   (118.0, -0.045),
                   (142.0, -0.060),
                   (180.0, -0.075)]   # nape


def _hairline_z(x, y, brow_z, jitter=0.0):
    """Hair boundary as a function of angle around the head.

    `theta` is measured from the front centre: 0 straight ahead, 180 at the back.  The knots
    are the real hairline -- peak at the centre, receding temples, a sideburn that drops in
    front of the ear, and the nape at the back -- interpolated with a smoothstep so the curve
    has no corners, which is what the old sawtooth edge turned into when it was projected.
    """
    th = math.degrees(math.atan2(abs(x), -y)) if (x or y) else 0.0
    th = max(0.0, min(180.0, th))
    for i in range(len(_HAIRLINE_KNOTS) - 1):
        t0, d0 = _HAIRLINE_KNOTS[i]
        t1, d1 = _HAIRLINE_KNOTS[i + 1]
        if th <= t1:
            k = (th - t0) / max(1e-6, t1 - t0)
            k = k * k * (3.0 - 2.0 * k)
            return brow_z + d0 + (d1 - d0) * k + jitter
    return brow_z + _HAIRLINE_KNOTS[-1][1] + jitter


def add_hair(obj, arm, style="short", colour=(0.045, 0.032, 0.026),
             brow_z=1.60, name="mh_hair", seed=0, shells=3, **kw):
    """Hair grown directly off the scalp faces, with a tapered, hairline-shaped edge.

    Three attempts preceded this one, and each failed for a different reason:

    1. a shell offset along the scalp normals with a *constant* z boundary -> a bowl cut
       with a hard solidified rim
    2. an ellipsoid around the skull cut along the hairline -> a staircase edge, and
       inverted normals that rendered as black patches
    3. the same ellipsoid with the rim compressed toward the axis -> the cap floated above
       the forehead, because the ellipsoid's surface at hairline height is further out than
       the scalp

    The lesson from 3 is that the hair rim has to lie on the head, so this goes back to
    scalp geometry -- which follows the skull exactly -- and fixes what was actually wrong
    with attempt 1: the boundary follows a hairline curve instead of a constant height, the
    offset tapers to zero at that boundary so there is no rim, and the normals are
    recalculated.  No solidify.
    """
    import random as _r
    rnd = _r.Random(seed)
    me = obj.data
    top = max(v.co.z for v in me.vertices)
    front_z = brow_z + 0.030
    back_z = brow_z - 0.075
    span = max(1e-6, front_z - back_z)

    # The innermost shell overlaps the hairline by 10 mm so its fade has material to eat.  Outer
    # shells overlap by less: they are further from the scalp, and their fringe fragments showed
    # through the bare forehead as dark speckles.
    def _shell_polys(overlap):
        out = []
        for poly in me.polygons:
            c = poly.center
            if c.z >= _hairline_z(c.x, c.y, brow_z) - overlap:
                out.append(poly)
        return out

    # One shell is a smooth dome whatever its edge does: the crown's *silhouette* stayed a cap
    # curve (§119b).  So several nested shells, each with its own noise and its own fringe
    # height, and each sitting a little further out.  The union of their fades gives the outline
    # the uneven, broken edge that real hair has, and the layering gives the cap depth.
    all_v, all_f, all_fade = [], [], []
    for si in range(max(1, shells)):
        rnd_s = _r.Random(seed * 977 + si * 31)
        vmap, verts, norms, faces = {}, [], [], []
        for poly in _shell_polys(max(0.002, 0.010 - 0.004 * si)):
            idx = []
            for vi in poly.vertices:
                if vi not in vmap:
                    v = me.vertices[vi]
                    vmap[vi] = len(verts)
                    verts.append([v.co[0], v.co[1], v.co[2]])
                    norms.append([v.normal[0], v.normal[1], v.normal[2]])
                idx.append(vmap[vi])
            faces.append(tuple(idx))

        edge_use = {}
        for f in faces:
            for k in range(len(f)):
                e = (min(f[k], f[(k + 1) % len(f)]), max(f[k], f[(k + 1) % len(f)]))
                edge_use[e] = edge_use.get(e, 0) + 1
        boundary = {i for e, c in edge_use.items() if c == 1 for i in e}

        # the edge is dissolved rather than cut: the shell's boundary follows the skull's face
        # grid, so projecting it onto a curve only moves vertices, not edges, and stair-steps
        ph = 1.0 + 0.37 * si               # a different noise phase per shell
        lift = 0.0011 * si                 # a fringe that ends a little higher each time
        fade = []
        for i, v in enumerate(verts):
            line = _hairline_z(v[0], v[1], brow_z,
                               jitter=(0.0014 * math.sin(97.0 * v[0] * ph + 41.0 * v[1])
                                       + 0.0008 * math.sin(233.0 * v[0] - 13.0 * v[2])
                                       + lift))
            k = (v[2] - line) / 0.012      # wide enough to span ~4 faces: a narrower
                                           # ramp banded into chunky steps at the fringe
            fade.append(0.0 if k <= 0.0 else (1.0 if k >= 1.0 else k * k * (3.0 - 2.0 * k)))

        for i, v in enumerate(verts):
            n = norms[i]
            zmin = _hairline_z(v[0], v[1], brow_z)
            t = max(0.0, min(1.0, (v[2] - zmin) / 0.045))
            # 0.6 mm was too shallow: the shell dipped inside the skull where its wobble went
            # negative, and the pale scalp came through the cap as grey mottling
            vol = (0.0016 + 0.0084 * (t ** 0.65)) * (0.92 + 0.16 * rnd_s.random())
            if i in boundary:
                vol *= 0.10
            vol *= 0.35 + 0.65 * fade[i]
            if style == "long" and v[1] > 0.02 and v[2] < top - 0.06:
                vol *= 1.4
            amp = 0.30 + 0.10 * si
            wobble = 1.0 + amp * math.sin((31.0 + 9.0 * si) * v[0]
                                          + (17.0 + 4.0 * si) * v[1]) \
                                  * math.sin((23.0 + 6.0 * si) * v[2])
            off = vol * (1.0 + 0.14 * si) * wobble
            v[0] += n[0] * off
            v[1] += n[1] * off
            v[2] += n[2] * off

        base = len(all_v)
        all_v.extend(tuple(v) for v in verts)
        all_f.extend(tuple(base + i for i in f) for f in faces)
        all_fade.extend(fade)
    verts, faces, fade = all_v, all_f, all_fade
    print("[hair] %d shells, %d faces" % (max(1, shells), len(faces)))

    hme = bpy.data.meshes.new(name)
    # `colour` was accepted but never used, and no material was assigned at all: the hair
    # rendered as a white cap on every sheet from section 96 to 100.  The hair material is
    # built here so a caller cannot forget it.
    if colour is not None:
        import mh_materials as _mm
        hme.materials.append(_mm.hair_mat(name + "_mat", colour=colour,
                                          fade_attr=name + "_fade"))
    hme.from_pydata([tuple(v) for v in verts], [], faces)
    hme.validate()
    import bmesh as _bm
    bmv = _bm.new()
    bmv.from_mesh(hme)
    _bm.ops.recalc_face_normals(bmv, faces=bmv.faces)
    bmv.to_mesh(hme)
    bmv.free()
    for poly in hme.polygons:
        poly.use_smooth = True
    hme.update()
    attr = hme.attributes.new(name + "_fade", "FLOAT", "POINT")
    attr.data.foreach_set("value", fade)
    hob = bpy.data.objects.new(name, hme)
    bpy.context.scene.collection.objects.link(hob)
    hob.parent = arm
    vg = hob.vertex_groups.new(name="head")
    vg.add(list(range(len(hme.vertices))), 1.0, "REPLACE")
    hob.modifiers.new("Armature", "ARMATURE").object = arm
    return hob


def add_brows(obj, arm, eye_x, eye_z, colour_mat=None, name="mh_brows", n=15):
    """Eyebrows as a tapered tube raked onto the forehead by raycast.

    Earlier versions sampled the nearest mesh vertex to a target (x, z) and built a two-row
    strip.  That broke as soon as the brow was moved down to its correct height: the nearest
    vertex to a point just above the lid is sometimes on the socket rim and sometimes on the
    brow ridge, and its y jumps by centimetres -- the strip rendered as dark shards floating
    off the face (MH_FACE_LIDS.png, first attempt).  A raycast from in front of the face
    always hits the same surface, and hands back the normal to sit on.
    """
    import math as _m
    made = []
    for sign in (-1, 1):
        pts, nrms = [], []
        for k in range(n):
            t = k / (n - 1.0)                        # 0 inner .. 1 outer
            x = sign * (eye_x - 0.020 + t * 0.044)
            z = eye_z + 0.0135 + 0.0042 * _m.sin(_m.pi * min(1.0, t * 1.05))
            z -= 0.0045 * max(0.0, t - 0.62) / 0.38  # the tail drops at the outer end
            hit, loc, nor, _idx = obj.ray_cast((x, -0.40, z), (0.0, 1.0, 0.0), distance=0.45)
            if not hit or abs(loc.x) < 0.004:
                continue                             # never across the midline
            pts.append((loc.x, loc.y - 0.0004, loc.z))
            nrms.append((nor.x, nor.y, nor.z))
        if len(pts) < 3:
            continue
        verts, faces, rings, seg = [], [], [], 6
        for k, p in enumerate(pts):
            t = k / (len(pts) - 1.0)
            rad = 0.00040 + 0.00095 * _m.exp(-((t - 0.35) / 0.55) ** 2)
            if k == 0 or k == len(pts) - 1:
                rad *= 0.35
            d = (0.0, 0.0, 1.0)
            if 0 < k < len(pts) - 1:
                a, b = pts[k - 1], pts[k + 1]
                d = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
            L = _m.sqrt(d[0] ** 2 + d[1] ** 2 + d[2] ** 2) or 1.0
            d = (d[0] / L, d[1] / L, d[2] / L)
            nz = nrms[k]
            u = (d[1] * nz[2] - d[2] * nz[1], d[2] * nz[0] - d[0] * nz[2],
                 d[0] * nz[1] - d[1] * nz[0])
            Lu = _m.sqrt(u[0] ** 2 + u[1] ** 2 + u[2] ** 2) or 1.0
            u = (u[0] / Lu, u[1] / Lu, u[2] / Lu)
            w = (d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2],
                 d[0] * u[1] - d[1] * u[0])
            ring = []
            for q in range(seg):
                a = 2.0 * _m.pi * q / seg
                ca, sa = _m.cos(a), _m.sin(a)
                verts.append((p[0] + (u[0] * ca + w[0] * sa) * rad,
                              p[1] + (u[1] * ca + w[1] * sa) * rad,
                              p[2] + (u[2] * ca + w[2] * sa) * rad))
                ring.append(len(verts) - 1)
            rings.append(ring)
        for k in range(len(rings) - 1):
            a, b = rings[k], rings[k + 1]
            for q in range(seg):
                q2 = (q + 1) % seg
                faces.append((a[q], a[q2], b[q2], b[q]))
        for ring, flip in ((rings[0], True), (rings[-1], False)):
            c = (sum(verts[i][0] for i in ring) / seg,
                 sum(verts[i][1] for i in ring) / seg,
                 sum(verts[i][2] for i in ring) / seg)
            verts.append(c)
            ci = len(verts) - 1
            for q in range(seg):
                q2 = (q + 1) % seg
                faces.append((ring[q2], ring[q], ci) if flip else (ring[q], ring[q2], ci))
        bme = bpy.data.meshes.new("%s_%s" % (name, "L" if sign > 0 else "R"))
        bme.from_pydata(verts, [], faces)
        bme.validate()
        for poly in bme.polygons:
            poly.use_smooth = True
        bme.update()
        if colour_mat is not None:
            bme.materials.append(colour_mat)
        bob = bpy.data.objects.new(bme.name, bme)
        bpy.context.scene.collection.objects.link(bob)
        vg = bob.vertex_groups.new(name="head")
        vg.add(list(range(len(bme.vertices))), 1.0, "REPLACE")
        bob.parent = arm
        bob.modifiers.new("Armature", "ARMATURE").object = arm
        made.append(bob)
    return made

def refine_face(obj, x=0.034, z_lo=1.458, z_hi=1.582, y_max=-0.112, cuts=2):
    """Subdivide the face region so material masks stop looking like Lego.

    The base mesh's face is 5-8 mm per triangle.  Painted lips, a mouth line and nostrils all
    came out as stair-stepped blocks -- at 100 mm that is not a mouth, it is a scribble.  Two
    cuts on the mouth-and-nose box bring the faces to ~2.5 mm, which is enough for a mask edge
    to read as a lip border.  Runs after skinning: bmesh's deform layers carry the vertex
    weights across the subdivision, so the rig keeps working.
    """
    import bmesh
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    sel = []
    for f in bm.faces:
        c = f.calc_center_median()
        if abs(c.x) < x and z_lo < c.z < z_hi and c.y < y_max:
            sel.append(f)
    edges = set()
    for f in sel:
        edges.update(f.edges)
    if edges:
        bmesh.ops.subdivide_edges(bm, edges=list(edges), cuts=cuts, use_grid_fill=True)
    bm.to_mesh(me)
    bm.free()
    me.update()
    return len(sel)


def find_mouth_line(obj, x_limit=0.006, z_lo=1.470, z_hi=1.560, step=0.0015,
                    search=(1.492, 1.540)):
    """Z of the mouth line, measured as the dip between the two lip bulges.

    `oris01` sits at z 1.4907 but the mouth line on the surface is at 1.521 -- 30 mm higher.
    That is why the lip material mask, painted around the bone, landed on the chin as a
    smudge instead of on the lips.
    """
    import numpy as _np
    co = _np.array([v.co[:] for v in obj.data.vertices])
    zs = _np.arange(z_lo, z_hi, step)
    prof = []
    for z in zs:
        band = co[(_np.abs(co[:, 0]) < x_limit) & (co[:, 2] >= z) & (co[:, 2] < z + step)]
        prof.append(band[:, 1].min() if len(band) else None)
    best = None
    for i in range(1, len(zs) - 1):
        a, b, c = prof[i - 1], prof[i], prof[i + 1]
        if a is None or b is None or c is None:
            continue
        if b > a and b > c and search[0] <= zs[i] <= search[1]:
            if best is None or b > prof[best]:
                best = i
    return float(zs[best]) if best is not None else 1.521

def _face_scale(f):
    e = list(f.edges)
    return sum(x.calc_length() for x in e) / max(1, len(e))


def refine_mask_edge(bm, field, levels=2, factor=1.1):
    """Subdivide only the faces that straddle a mask boundary.

    Binary per-face masks inherit the mesh: a lip edge came out as a 2 mm staircase.  Cutting
    the whole face four more times would multiply everything; refining only the faces within
    one face-length of the boundary gives a ~0.3 mm edge for a few thousand extra faces.
    """
    import bmesh as _bm
    for _ in range(levels):
        sel = []
        for f in bm.faces:
            if abs(field(f.calc_center_median())) < _face_scale(f) * factor:
                sel.append(f)
        if not sel:
            break
        edges = set()
        for f in sel:
            edges.update(f.edges)
        _bm.ops.subdivide_edges(bm, edges=list(edges), cuts=1, use_grid_fill=True)
        bm.faces.ensure_lookup_table()
    return len(bm.faces)


def add_lips(obj, mouth_pos=None, lip_mat=None, half_x=0.0194, front_y=-0.130,
             name="mh_lips", dark_mat=None, levels=3):
    """Lips, mouth crease and nostrils painted from signed-distance fields.

    The masks used to be per-face tests against a box, which produced a staircase edge.  Now
    each mark is a smooth field -- an ellipse for the vermilion, a band for the mouth line, an
    ellipse for each nostril -- faces within one face-length of a field's boundary are refined
    (~2 mm -> ~0.3 mm), and the material is assigned from the field at each face centre.

    The base mesh has its own modelled lips; this only puts colour on them.  The mouth line is
    measured (see find_mouth_line): `oris01` at z 1.4907 is 14 mm below the surface's actual
    line, which is why the first version painted the chin.
    """
    import bmesh as _bm
    import math as _m
    z_m = find_mouth_line(obj)
    lip_cy = -0.0004                      # a lip ellipse centred just below the line
    me = obj.data
    lip_slot = len(me.materials)
    me.materials.append(lip_mat)
    dark_slot = None
    if dark_mat is not None:
        dark_slot = len(me.materials)
        me.materials.append(dark_mat)

    # The mouth line is a modelled crease in the base mesh, not a painted band, and its ends
    # run ~2.3 mm past the vermilion: the fold keeps its full depth all the way to the corners,
    # so the darkest part of the render is a straight slit that appears to be drawn across the
    # cheeks.  A real mouth line closes where the lips meet.  Measured (ray casts at x = 0 and
    # x = 0.012): the lip surface is y = -0.1565 + 29.9 x^2, and the crease interior sits
    # 0.8-2 mm behind it.  Those interior vertices are drawn toward the mouth line as |x|
    # approaches the corner, which closes the fold and softens the end of the line.
    _lip_y = lambda x: -0.1565 + 29.9 * x * x
    movers = 0
    for v in me.vertices:
        c = v.co
        if abs(c.x) < 0.010 or abs(c.x) > 0.023 or abs(c.z - z_m) > 0.0035:
            continue
        if c.y < _lip_y(c.x) + 0.0008:
            continue                                   # on the lip surface, not in the fold
        t = (abs(c.x) - 0.011) / 0.008                 # 0 at 11 mm, 1 at the corner
        t = max(0.0, min(1.0, t))
        t = t * t * (3.0 - 2.0 * t)                    # smoothstep
        c.z = z_m + (c.z - z_m) * (1.0 - 0.85 * t)
        c.y += 0.0004 * t                              # and tuck it back into the crease
        movers += 1
    print("[lips] crease closed at the corners: %d vertices" % movers)
    me.update()

    def f_lip(c):
        if c.y > front_y:
            return 1.0
        dz = c.z - z_m - lip_cy
        return (_m.sqrt((c.x / half_x) ** 2 + (dz / 0.0084) ** 2) - 1.0) * 0.0084

    def f_crease(c):
        # The crease is a constant-height band, and a constant band on an ellipse runs out
        # past its corners: at |x| close to half_x the lips are only fractions of a millimetre
        # tall, so the line kept its full height and read as a cut drawn across the cheeks.
        # It is now bounded by the lip ellipse itself and stops short of the corners.
        if c.y > front_y or abs(c.x) > half_x * 0.86:
            return 1.0
        k = 1.0 - (c.x / half_x) ** 2
        if k <= 0.0:
            return 1.0
        dz = c.z - z_m
        if abs(dz) > 0.0084 * _m.sqrt(k):
            return 1.0
        return abs(dz) - 0.0005

    # Nostrils live on the *underside* of the nose.  Section 110 put them at
    # z_m + 0.040 .. 0.056, and the nose tip is at z 1.5358 -- only 3.1 cm above the mouth
    # line -- so that band was the bridge and the paint landed as a dot on the front of the
    # nose.  Found from the surface instead: the down-facing vertices just under the tip.
    z_tip = 1.5358
    under = [v.co.copy() for v in me.vertices
             if v.normal.z < -0.40 and v.co.y < -0.145
             and z_tip - 0.020 < v.co.z < z_tip - 0.006]
    nostrils = []
    for sign in (-1, 1):
        side = [c for c in under if c.x * sign > 0.003 and abs(c.x) < 0.015]
        if side:
            nostrils.append((sum(c.x for c in side) / len(side),
                             sum(c.z for c in side) / len(side)))
    if not nostrils:                                   # fall back to a measured guess
        nostrils = [(-0.0072, z_tip - 0.0115), (0.0072, z_tip - 0.0115)]

    def f_nostril(c):
        best = 1.0
        for nx, nz in nostrils:
            r = _m.sqrt(((c.x - nx) / 0.0024) ** 2 + ((c.z - nz) / 0.0016) ** 2)
            best = min(best, (r - 1.0) * 0.0024)
        return best

    # Tried and reverted: refining along the fold itself (a field that is positive inside the
    # recessed surface) shrank the facets but did not clean the crease's edge -- the steps that
    # read are *material assignment* steps on the fold's faceting, not facet size, and the mouth
    # looked the same.  Section 117's conclusion stands: this needs retopology of the lips.
    def f_all(c):
        return min(f_lip(c), f_crease(c), f_nostril(c))

    bm = _bm.new()
    bm.from_mesh(me)
    n_faces = refine_mask_edge(bm, f_all, levels=levels)
    bm.faces.ensure_lookup_table()
    n_lip = n_dark = 0
    for f in bm.faces:
        c = f.calc_center_median()
        # a downward-facing test on the face itself, so no nostril paint can ever land on
        # the front of the nose again whatever the ellipse does
        # The crease band used to be painted dark.  That is what made the ragged silhouette: a
        # material boundary on a 1-2 mm fold of the base mesh.  The fold stays lip-coloured now
        # and the line is drawn as geometry afterwards (add_mouth_line), which has an exact edge.
        if dark_slot is not None and f_nostril(c) < 0.0 and f.normal.z < -0.20:
            f.material_index = dark_slot
            n_dark += 1
        elif f_lip(c) < 0.0:
            f.material_index = lip_slot
            n_lip += 1
    bm.to_mesh(me)
    bm.free()
    me.update()

    # The lips close over a cavity that is open to the inside of the head: a ray straight down
    # the mouth line passes the lips at y -0.157 and hits the back of the skull at y -0.057,
    # unlit.  That unlit interior is the black slash -- not the paint, as section 117 assumed;
    # a magenta probe left the slash black, and copying the painted faces reproduced the very
    # aperture that needs covering.  So: a curved dark patch 3.5 mm *behind* the lip surface,
    # following the lip's own curvature (y = -0.1565 + 29.9 x^2, fitted from ray casts at
    # x = 0 and x = 0.012), which closes the view without touching the aperture.
    nx, nz = 24, 8
    vs, fs = [], []
    for j in range(nz + 1):
        zz = z_m - 0.0072 + 0.0144 * j / nz
        for i in range(nx + 1):
            xx = -0.024 + 0.048 * i / nx
            vs.append((xx, -0.1565 + 29.9 * xx * xx + 0.0035, zz))
    for j in range(nz):
        for i in range(nx):
            a = j * (nx + 1) + i
            fs.append((a, a + 1, a + nx + 2, a + nx + 1))
    m2 = bpy.data.meshes.new(name + "_back")
    m2.from_pydata(vs, [], fs)
    m2.materials.append(dark_mat if dark_mat is not None else lip_mat)
    back = bpy.data.objects.new(name + "_back", m2)
    bpy.context.scene.collection.objects.link(back)
    arm = None
    for mod in obj.modifiers:
        if mod.type == "ARMATURE" and mod.object:
            arm = mod.object
            break
    if arm is not None:                       # follows the head, like the lids do
        vg = back.vertex_groups.new(name="head")
        vg.add(list(range(len(m2.vertices))), 1.0, "REPLACE")
        back.parent = arm
        back.modifiers.new("Armature", "ARMATURE").object = arm
    print("[lips] mouth backing: %d faces, armature %s"
          % (len(fs), "bound" if arm is not None else "none"))

    print('[lips] nostrils at %s' % ', '.join('x %+.4f z %.4f' % t for t in nostrils))
    return n_lip, z_m, n_faces

def add_socket_shadow(obj, eye_centres, name="shade", strength=0.30,
                      rx=0.021, rz=0.012):
    """Darken the skin around each eye socket.

    The `shade` attribute is a colour the skin material multiplies its base colour by, so a
    shadow is just a value below 1.  (The first version of this wrote into `redness`, which is a
    *weight* -- it removed reddening instead of shading, and the audit in section 122 is what
    turned that up.)  The falloff is elliptical and centred a little above the eye, where a real
    socket is deepest.
    """
    me = obj.data
    at = me.attributes.get(name)
    if at is None:
        return 0
    n = 0
    for i, v in enumerate(me.vertices):
        if v.co.y > -0.100:
            continue
        w = 0.0
        for (ex, ey, ez) in eye_centres:
            dx = (v.co.x - ex) / rx
            dz = (v.co.z - (ez + 0.0045)) / rz
            r2 = dx * dx + dz * dz
            if r2 < 1.0:
                w = max(w, (1.0 - r2) ** 1.4)
        if w > 0.0:
            k = 1.0 - strength * w
            c = at.data[i].color
            at.data[i].color = (c[0] * k, c[1] * k, c[2] * k, c[3])
            n += 1
    print("[socket] shadowed %d vertices" % n)
    return n


def add_lip_patch(obj, arm, lip_mat, dark_mat=None, z_m=None, half_x=0.0194,
                  height=0.0026, nu=112, nr=8, line_band=True, name="mh_lippatch"):
    """The lips as their own conforming sheet, with an exact crease and an exact line.

    §125 tried to fill the base mesh's lip region in place and produced a cavity: two sheets
    meeting on a shared row are a slit, not a fill, and 45% of the faces came out inverted even
    after a global recalc.  This takes the same idea out of the body mesh entirely -- the region
    is a separate object that *conforms* to the lip surface's measured curvature
    (`y = -0.1565 + 29.9 x^2`), so there is no hole to fill and no manifold question to get
    wrong.

    Geometry: for each x across the mouth and each side, a fan of rows runs from the mouth line
    (t = 0, recessed 0.55 mm into the crease) out to `height` above/below it (t = 1, 0.12 mm proud
    of the skin).  It is deliberately a **narrow band**, not the whole vermilion: covering the
    lips turned them into a flat oval and lost the cupid's bow the base mesh already has.  The
    band is just wide enough to own the crease, and the first band is the dark material when
    `line_band` is set, so the line is a band of exact width at the exact place.

    Winding is *set* and then **measured**, not recalculated: every face is flipped to face -y,
    and the function refuses to return a sheet with a single face pointing into the head.
    """
    import math as _m
    me = obj.data
    if z_m is None:
        z_m = find_mouth_line(obj)

    def surf_y(x):
        return -0.1565 + 29.9 * x * x

    verts, faces, band = [], [], []
    for i in range(nu + 1):
        x = -half_x + 2.0 * half_x * i / nu
        k = 1.0 - (x / half_x) ** 2
        hz = height * _m.sqrt(max(0.0, k))
        for s in (1, -1):
            for j in range(nr + 1):
                t = j / float(nr)
                z = z_m + s * hz * t
                # Recessed at the line, tangent to the skin at the rim: a cubic falloff has
                # zero slope at t = 1 so the band meets the skin without a wall, and the
                # small bulge in between is the lip itself.
                y = (surf_y(x) + 0.00008 + 0.00017 * (1.0 - t) ** 3
                     - 0.00012 * _m.sin(_m.pi * t) ** 2)
                verts.append((x, y, z))
    per = (nr + 1) * 2
    for i in range(nu):
        for s in (0, 1):
            for j in range(nr):
                a = i * per + s * (nr + 1) + j
                b = (i + 1) * per + s * (nr + 1) + j
                c = b + 1
                d = a + 1
                faces.append((a, b, c, d))
                band.append(j == 0)
    mk = bpy.data.meshes.new(name)
    mk.from_pydata(verts, [], faces)
    mk.validate()
    if lip_mat is not None:
        mk.materials.append(lip_mat)
    if dark_mat is not None:
        mk.materials.append(dark_mat)
    mk.update()
    # winding: set it, then count it
    inward = 0
    for idx, poly in enumerate(mk.polygons):
        n = poly.normal
        want_flip = n.y > 0.0
        if want_flip:
            poly.flip()
            inward += 1
    mk.update()
    bad = sum(1 for poly in mk.polygons if poly.normal.y > 0.15)
    for idx, poly in enumerate(mk.polygons):
        is_line = dark_mat is not None and band[idx] and line_band
        poly.material_index = 1 if is_line else 0
        # flat-shade the line band: smooth normals average it with the row above and smear the
        # line into a bright wedge (measured 193 luminance where the fold measured 54)
        poly.use_smooth = not is_line
    ob = bpy.data.objects.new(name, mk)
    bpy.context.scene.collection.objects.link(ob)
    if arm is not None:
        vg = ob.vertex_groups.new(name="head")
        vg.add(list(range(len(mk.vertices))), 1.0, "REPLACE")
        ob.parent = arm
        ob.modifiers.new("Armature", "ARMATURE").object = arm
    print("[lip patch] %d faces, flipped %d, still facing into the head: %d"
          % (len(mk.polygons), inward, bad))
    if bad:
        raise RuntimeError("lip patch: %d faces face into the head after flipping" % bad)
    return ob


def rebuild_lips(obj, arm=None, lip_mat=None, dark_mat=None, z_m=None,
                 half_x=0.0194, semis=0.0084, rows=5, name="mh_lips_rebuilt"):
    """Replace the base mesh's folded lips with a structured patch whose edge loop *is* the
    mouth line.

    Sections 117-124 are a catalogue of what does not work on the base mesh's lip fold: painting
    it, refining around it, closing it at the corners, drawing a ribbon over it.  The fold is
    1-2 mm of faceted geometry and any material boundary on it stair-steps.  This does the thing
    those avoided:

    1. cut out the faces inside the lip ellipse -- refine_mask_edge (§110) already made the
       boundary fine, so the hole's rim is a fair curve;
    2. take the hole's **own boundary loop** as the patch's outer ring, so the patch stitches
       with no gap and no seam search;
    3. generate interior rows that converge onto a single **mouth-line row**, shared by the upper
       and lower halves, so the two margins meet exactly on a real edge loop;
    4. give the last band on each side the dark material: the line is now an exact-width band of
       geometry, not a painted region on a fold.

    The result is also riggable: an open/smile deformation needs a loop at the mouth, and there
    now is one.  New vertices are weighted 100% to the head, like the rest of the lips.

    STATUS: EXPERIMENTAL, NOT WIRED (§125).  It builds and renders, and the render is wrong: about
    45%% of the patch's faces come out inverted even after a global recalc (measured 1,324 facing
    out, 1,122 facing in), so the upper half renders as a cavity.  Two sheets sharing only a row
    of vertices is not a manifold fill -- the fill has to be built as a single ring-to-ring bridge
    over the hole, or done with a proper remesher.  Not called from the film path or the pose
    test; the §124 ribbon is what ships.
    """
    import bmesh as _bm
    import math as _m
    me = obj.data
    if z_m is None:
        z_m = find_mouth_line(obj)
    lip_slot = None
    if lip_mat is not None:
        lip_slot = len(me.materials)
        me.materials.append(lip_mat)
    dark_slot = None
    if dark_mat is not None:
        dark_slot = len(me.materials)
        me.materials.append(dark_mat)

    def surf_y(x):
        return -0.1565 + 29.9 * x * x

    bm = _bm.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()

    def inside(c):
        if c.y > -0.120:
            return False
        dz = c.z - z_m
        return ((c.x / half_x) ** 2 + (dz / semis) ** 2) < 1.0

    target = [f for f in bm.faces if inside(f.calc_center_median())]
    if len(target) < 24:
        bm.free()
        print("[lips] rebuild skipped: only %d faces inside the ellipse" % len(target))
        return None
    _bm.ops.delete(bm, geom=target, context="FACES")
    bm.verts.ensure_lookup_table()

    # --- the hole's boundary, as an ordered cycle
    bedges = [e for e in bm.edges if len(e.link_faces) == 1]
    adj = {}
    for e in bedges:
        a, b = e.verts
        adj.setdefault(a, []).append(b)
        adj.setdefault(b, []).append(a)
    if not adj:
        bm.free()
        print("[lips] rebuild skipped: no boundary after the cut")
        return None
    start = min(adj, key=lambda v: v.co.x)
    loop, prev, cur = [start], None, start
    while True:
        nxt = [w for w in adj.get(cur, []) if w is not prev and w not in loop]
        if not nxt:
            break
        prev, cur = cur, nxt[0]
        loop.append(cur)
        if cur is start:
            break
    if len(loop) < 12:
        bm.free()
        print("[lips] rebuild skipped: boundary loop of %d" % len(loop))
        return None

    # split at the two extreme-x vertices: the upper margin and the lower margin
    xs = [v.co.x for v in loop]
    ia = min(range(len(loop)), key=lambda i: xs[i])
    ib = max(range(len(loop)), key=lambda i: xs[i])
    if ia > ib:
        ia, ib = ib, ia
    arc_up = loop[ia:ib + 1]
    arc_dn = loop[ib:] + loop[:ia + 1]
    if len(arc_up) < 3 or len(arc_dn) < 3:
        bm.free()
        print("[lips] rebuild skipped: arcs too short")
        return None

    def row_of_depth(arc, depth):
        """Interpolate an arc toward the mouth line; depth 0 = the rim, 1 = the line."""
        out = []
        for v in arc:
            x = max(-half_x * 0.94, min(half_x * 0.94, v.co.x))
            line = (x, surf_y(x) - 0.00055, z_m)      # slightly recessed: this is the crease
            t = depth
            px = v.co.x + (line[0] - v.co.x) * t
            py = v.co.y + (line[1] - v.co.y) * t
            pz = v.co.z + (line[2] - v.co.z) * t
            py -= 0.00045 * _m.sin(_m.pi * t)          # a little fullness on the way in
            out.append((px, py, pz))
        return out

    made = []
    for arc, sgn in ((arc_up, 1), (arc_dn, -1)):
        grid = [[tuple(v.co) for v in arc]]
        for j in range(1, rows + 1):
            grid.append(row_of_depth(arc, j / float(rows)))
        made.append((grid, arc, sgn))

    # --- create the geometry.  Row 0 reuses the rim vertices, so the patch stitches into the
    # hole with no seam search.  The last row is *shared* between the two halves: line points are
    # keyed by a common bin of x, so the upper and lower margins land on the same vertices and
    # the crease is one real edge loop rather than two coincident rows.
    M = 240          # the rim arrives at ~400 columns per side; a coarse line row degenerates
    x_lo, x_hi = -half_x * 0.94, half_x * 0.94
    line_verts = {}

    def line_vert(p):
        b = int(round((p[0] - x_lo) / (x_hi - x_lo) * (M - 1)))
        b = max(0, min(M - 1, b))
        v = line_verts.get(b)
        if v is None:
            x = x_lo + (x_hi - x_lo) * b / float(M - 1)
            v = bm.verts.new((x, surf_y(x) - 0.00055, z_m))
            line_verts[b] = v
        return v

    new_faces = 0
    for grid, arc, sgn in made:
        n = len(arc)
        rowverts = [[None] * n for _ in range(rows + 1)]
        for k in range(n):
            rowverts[0][k] = arc[k]
        for j in range(1, rows + 1):
            for k in range(n):
                p = grid[j][k]
                rowverts[j][k] = line_vert(p) if j == rows else bm.verts.new(p)
        for j in range(rows):
            for k in range(n - 1):
                a, b = rowverts[j][k], rowverts[j][k + 1]
                c, d = rowverts[j + 1][k + 1], rowverts[j + 1][k]
                if len({a, b, c, d}) < 3:
                    continue
                try:
                    # winding is fixed up for the whole shell afterwards: the two arcs traverse
                    # the loop in opposite directions, so any sign chosen here is wrong for one
                    # of them (the first version rendered the upper lip backfacing: black)
                    f = bm.faces.new((a, b, c, d))
                except ValueError:
                    continue
                f.material_index = (dark_slot if (j == rows - 1 and dark_slot is not None)
                                    else (lip_slot if lip_slot is not None else 0))
                new_faces += 1

    bm.faces.ensure_lookup_table()
    _bm.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    me.update()
    if arm is not None:
        vg = obj.vertex_groups.get("head") or obj.vertex_groups.new(name="head")
        idx = [v.index for v in me.vertices]
        vg.add(idx, 1.0, "REPLACE")
    print("[lips] rebuilt: %d rim verts, %d rows, %d new faces" % (len(loop), rows, new_faces))
    return new_faces


def add_mouth_line(obj, arm, mat, z_m=None, half_x=0.0172, thickness=0.00038,
                    arc=0.0010, offset=0.00045, n=64, name="mh_mouthline"):
    """The mouth line, drawn as a ribbon along a curve instead of painted onto a fold.

    Sections 117-123 established that the line's ragged edge could not be fixed by paint or by
    refining: it is a **material boundary on the base mesh's own fold**, 1-2 mm across, and every
    attempt to clean it either shrunk the facets (no visible change) or needed retopology.

    So the fold is no longer painted at all -- it keeps the lip material -- and the line is a
    strip built from a curve: z follows the mouth line with a slight upward arc toward the
    corners, y follows the lip surface's measured curvature (y = -0.1565 + 29.9 x^2) and sits
    0.45 mm proud of it, and the height tapers to nothing at both ends.  A curve has an exact
    edge by construction, at any resolution, with no topology change to the head.
    """
    import math as _m
    me = obj.data
    if z_m is None:
        z_m = find_mouth_line(obj)
    verts, faces = [], []
    for i in range(n + 1):
        t = -1.0 + 2.0 * i / n
        x = half_x * t
        y = -0.1565 + 29.9 * x * x - offset
        zc = z_m + arc * t * t                       # the line lifts at the corners
        h = thickness * max(0.0, 1.0 - abs(t) ** 6)  # and thins to nothing at the ends
        verts.append((x, y, zc - h))
        verts.append((x, y, zc + h))
    for i in range(n):
        a = 2 * i
        faces.append((a, a + 2, a + 3, a + 1))
    mk = bpy.data.meshes.new(name)
    mk.from_pydata(verts, [], faces)
    mk.validate()
    mk.materials.append(mat)
    for poly in mk.polygons:
        poly.use_smooth = True
    mk.update()
    ob = bpy.data.objects.new(name, mk)
    bpy.context.scene.collection.objects.link(ob)
    if arm is not None:
        vg = ob.vertex_groups.new(name="head")
        vg.add(list(range(len(mk.vertices))), 1.0, "REPLACE")
        ob.parent = arm
        ob.modifiers.new("Armature", "ARMATURE").object = arm
    print("[mouth] line: %d segments, half_x %.4f, arc %.4f" % (n, half_x, arc))
    return ob


def add_neck_form(obj, name="neck_form", trapezius=0.0095, clavicle=0.0018):
    """Trapezius and clavicle, as a displacement of the surface that is already there.

    Measured on the built mesh: the shoulder top is a **shelf** -- max |x| is 0.188 at z 1.417
    and 0.083 at z 1.428, an 11 mm step -- and the neck rises straight out of it, so the figure
    reads as a cone with a head on it.  A real trapezius is a slope from the acromion up to the
    neck base, and a clavicle is a ridge across the front of that shelf.

    The first version cut its region with hard comparisons (`ax >= 0.045`, `z < 1.482`, ...) and
    the lift therefore jumped from full amplitude to zero at the edge: it drew a **crease** along
    the top of each shoulder, which is worse than the shelf.  Every boundary is now a smoothstep
    envelope and every gaussian is given room to decay, so the field is continuous and its
    gradient is small enough to shade smoothly.
    """
    import math as _m
    me = obj.data

    def smooth(t):
        t = max(0.0, min(1.0, t))
        return t * t * (3.0 - 2.0 * t)

    # anchors from the measurement: the neck is 0.043 across at z 1.475, the shelf edge is at
    # z 1.417, and the acromion is the outer end of that shelf
    neck_x, acr_x = 0.045, 0.155
    n_tr = n_cl = 0

    # --- trapezius: a slope rising from the acromion toward the neck, zero at the neck's axis
    for v in me.vertices:
        c = v.co
        ax = abs(c.x)
        if ax > acr_x + 0.02 or not (1.36 <= c.z <= 1.50):
            continue
        env_x = smooth((ax - 0.018) / 0.042) * (1.0 - smooth((ax - neck_x) / (acr_x - neck_x)))
        env_y = smooth((c.y + 0.125) / 0.030) * (1.0 - smooth((c.y - 0.060) / 0.030))
        env_z = _m.exp(-((c.z - 1.437) / 0.030) ** 2)
        off = trapezius * env_x * env_y * env_z
        if off <= 1e-5:
            continue
        c.z += off
        c.x += (1.0 if c.x > 0 else -1.0) * off * 0.40
        n_tr += 1

    # --- clavicle: a ridge from the sternum notch to the acromion, with a fossa above it
    p0 = (0.024, -0.088, 1.396)
    p1 = (acr_x - 0.010, -0.040, 1.414)
    d = tuple(p1[i] - p0[i] for i in range(3))
    dlen2 = sum(q * q for q in d) or 1.0
    for v in me.vertices:
        c = v.co
        ax = abs(c.x)
        if not (0.010 <= ax <= acr_x + 0.01) or not (1.360 <= c.z <= 1.450) or c.y > -0.020:
            continue
        env_x = smooth((ax - 0.012) / 0.020) * (1.0 - smooth((ax - (acr_x - 0.030)) / 0.040))
        env_y = smooth((-0.020 - c.y) / 0.020)
        q = (ax - p0[0], c.y - p0[1], c.z - p0[2])
        t = max(0.0, min(1.0, sum(q[i] * d[i] for i in range(3)) / dlen2))
        cx, cy, cz = (p0[i] + d[i] * t for i in range(3))
        dist = _m.sqrt((ax - cx) ** 2 + (c.y - cy) ** 2 + (c.z - cz) ** 2)
        ridge = _m.exp(-(dist / 0.0075) ** 2)
        fossa = -0.55 * _m.exp(-(((c.z - (cz + 0.013)) / 0.0080) ** 2))
        off = clavicle * (ridge + fossa) * env_x * env_y
        if abs(off) <= 1e-5:
            continue
        c.y -= off * 0.85               # the front of the chest faces -y
        c.z += off * 0.25
        n_cl += 1
    print("[neck] trapezius %d verts, clavicle %d verts" % (n_tr, n_cl))
    me.update()
    return n_tr, n_cl


def add_red_zones(obj, arm=None, name="redness", gloss_name="gloss"):
    """Reddening and specular zones, as per-vertex attributes.

    Two attributes, because they are not the same physical thing: `redness` tints the colour
    (nose, alae, ears, cheeks, knuckles) and `gloss` lowers roughness where skin actually
    catches light -- the nose tip and the knuckles.  Vertex colour alone cannot do the second,
    and it is the second that makes a knuckle read as a knuckle.

    Material slots would give hard edges and would need the mesh refined along every zone
    boundary (the lips cost 3.4x the base mesh that way).  Per-vertex falloff is smooth and
    free.  Every zone is measured: the nose tip is the frontmost midline vertex, the ears are
    the widest vertices at ear height, and the knuckles are the **heads of the rig's own
    `fingerN-1` bones** -- which is exactly what a knuckle is.
    """
    import math as _m
    me = obj.data
    co = [v.co for v in me.vertices]
    zones = []          # (x, y, z, radius, red amplitude, gloss amplitude)

    nose_band = [(v.co.z, v.co.y, i) for i, v in enumerate(me.vertices)
                 if abs(v.co.x) < 0.013 and 1.540 < v.co.z < 1.590 and v.co.y < -0.140]
    if nose_band:
        p = min(nose_band, key=lambda t: t[1])
        tip = co[p[2]]
        zones.append((tip.x, tip.y, tip.z, 0.0075, 0.85, 1.00))                 # nose tip
        zones.append((tip.x + 0.0115, tip.y + 0.004, tip.z - 0.004, 0.0080, 0.70, 0.55))
        zones.append((tip.x - 0.0115, tip.y + 0.004, tip.z - 0.004, 0.0080, 0.70, 0.55))

    ear_band = [v.co[:] for v in me.vertices
                if abs(v.co.x) > 0.055 and 1.520 < v.co.z < 1.600]
    if ear_band:
        for sign in (-1, 1):
            mine = [t for t in ear_band if t[0] * sign > 0]
            if mine:
                w = max(mine, key=lambda t: abs(t[0]))
                zones.append((w[0], w[1], w[2], 0.0180, 0.55, 0.25))

    cheek = [v.co[:] for v in me.vertices
             if 0.030 < abs(v.co.x) < 0.060 and 1.510 < v.co.z < 1.560 and v.co.y < -0.120]
    if cheek:
        for sign in (-1, 1):
            mine = [t for t in cheek if t[0] * sign > 0]
            if mine:
                f = min(mine, key=lambda t: t[1])
                zones.append((f[0], f[1], f[2], 0.0230, 0.40, 0.15))

    n_knuckle = 0
    if arm is not None:
        for sign in ("L", "R"):
            for k in range(1, 6):
                b = arm.data.bones.get("finger%d-1.%s" % (k, sign))
                if b is None:
                    continue
                h = b.head_local
                zones.append((h.x, h.y, h.z, 0.0060, 0.55, 0.85))
                n_knuckle += 1

    def _attr(nm):
        a = me.color_attributes.get(nm)
        if a is None:
            a = me.color_attributes.new(name=nm, type="FLOAT_COLOR", domain="POINT")
        return a

    _attr(name)
    _attr(gloss_name)
    _attr("shade")
    # re-fetch after all three exist: creating an attribute invalidates the `data` handles of
    # the ones created before it (they come back empty and every write raises IndexError)
    red_attr = me.color_attributes.get(name)
    gl_attr = me.color_attributes.get(gloss_name)
    sh_attr = me.color_attributes.get("shade")
    for i, p in enumerate(co):
        w_red = w_gl = 0.0
        for zx, zy, zz, rad, amp_r, amp_g in zones:
            d2 = ((p.x - zx) ** 2 + (p.y - zy) ** 2 + (p.z - zz) ** 2) / (rad * rad)
            if d2 < 9.0:
                g = _m.exp(-d2)
                w_red += amp_r * g
                w_gl += amp_g * g
        w_red = min(1.0, w_red)
        w_gl = min(1.0, w_gl)
        red_attr.data[i].color = (w_red, w_red, w_red, 1.0)
        gl_attr.data[i].color = (w_gl, w_gl, w_gl, 1.0)
        sh_attr.data[i].color = (1.0, 1.0, 1.0, 1.0)
    return len(zones), n_knuckle

def _palm_normal(points):
    """Smallest-eigenvector normal of the hand's point cloud, i.e. the palm/back axis."""
    import numpy as _np
    a = _np.array([[p[0], p[1], p[2]] for p in points])
    if len(a) < 8:
        return None
    a = a - a.mean(axis=0)
    w, v = _np.linalg.eigh(a.T @ a)
    n = v[:, 0]
    return (float(n[0]), float(n[1]), float(n[2]))


def _ellipsoid(verts, faces, centre, u, v, w, radii, nu=10, nv=6):
    """An oriented ellipsoid: `u, v, w` unit axes, `radii` metres along each."""
    rings = []
    for j in range(nv + 1):
        th = math.pi * j / nv
        st, ct = math.sin(th), math.cos(th)
        ring = []
        for i in range(nu):
            ph = 2.0 * math.pi * i / nu
            sp, cp = math.sin(ph), math.cos(ph)
            x = st * cp * radii[0]
            y = st * sp * radii[1]
            z = ct * radii[2]
            verts.append((centre[0] + u[0] * x + v[0] * y + w[0] * z,
                          centre[1] + u[1] * x + v[1] * y + w[1] * z,
                          centre[2] + u[2] * x + v[2] * y + w[2] * z))
            ring.append(len(verts) - 1)
        rings.append(ring)
    for j in range(nv):
        a, b = rings[j], rings[j + 1]
        for i in range(nu):
            k = (i + 1) % nu
            faces.append((a[i], a[k], b[k], b[i]))


def add_hand_details(obj, arm, nail_mat, skin_mat=None, name="mh_hand"):
    """Ten fingernails and a ridge over each knuckle.

    §113 added specular zones that had almost nothing to catch: `base.obj`'s hand is a paddle
    with flat, wide fingers, no nails and no joint geometry.  This gives it the three forms
    that make a hand read -- nail plates, knuckle ridges, and a lighter gloss on the nails.

    Placement is measured from the rig, not guessed: each nail sits on the **tail of that
    finger's `fingerN-3` bone**, which is the fingertip, and each knuckle ridge on the head of
    `fingerN-1`.  The palm's own plane is found by PCA over the hand's vertices and the sign is
    chosen so the axis points away from the body, so the nails land on the back of the hand and
    not the palm.  Every piece is skinned 100% to the bone it sits on, so it follows the finger
    when the hand is animated.
    """
    import numpy as _np
    me = obj.data
    made = []
    for side, sign in (("L", 1.0), ("R", -1.0)):
        reg = [v.co[:] for v in me.vertices
               if v.co.x * sign > 0.36 and 0.94 < v.co.z < 1.13]
        n = _palm_normal(reg)
        if n is None:
            continue
        if n[0] * sign < 0:
            n = (-n[0], -n[1], -n[2])
        for k in range(1, 6):
            b1 = arm.data.bones.get("finger%d-1.%s" % (k, side))
            b3 = arm.data.bones.get("finger%d-3.%s" % (k, side))
            if b3 is None:
                continue
            tip = b3.tail_local.copy()
            par = b3.head_local.copy()
            d = (tip - par)
            L = d.length or 1.0
            u = (d.x / L, d.y / L, d.z / L)
            v = (n[1] * u[2] - n[2] * u[1], n[2] * u[0] - n[0] * u[2],
                 n[0] * u[1] - n[1] * u[0])
            Lv = math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2) or 1.0
            v = (v[0] / Lv, v[1] / Lv, v[2] / Lv)
            # nail: a small dome half-buried in the back of the fingertip
            c = (tip.x + n[0] * 0.0035, tip.y + n[1] * 0.0035, tip.z + n[2] * 0.0035)
            verts, faces = [], []
            _ellipsoid(verts, faces, c, u, v, n, (0.0036, 0.0025, 0.0011))
            made.append((name + "_nail%d%s" % (k, side), verts, faces, nail_mat,
                         "finger%d-3.%s" % (k, side)))
            if b1 is not None:
                h = b1.head_local
                c2 = (h.x + n[0] * 0.0016, h.y + n[1] * 0.0016, h.z + n[2] * 0.0016)
                verts, faces = [], []
                _ellipsoid(verts, faces, c2, u, v, n, (0.0038, 0.0032, 0.0017))
                made.append((name + "_knuckle%d%s" % (k, side), verts, faces,
                             skin_mat or nail_mat, "finger%d-1.%s" % (k, side)))
    out = []
    for nm, verts, faces, mat, bone in made:
        mesh = bpy.data.meshes.new(nm)
        mesh.from_pydata(verts, [], faces)
        mesh.validate()
        for poly in mesh.polygons:
            poly.use_smooth = True
        mesh.update()
        if mat is not None:
            mesh.materials.append(mat)
        ob = bpy.data.objects.new(nm, mesh)
        bpy.context.scene.collection.objects.link(ob)
        vg = ob.vertex_groups.new(name=bone)
        vg.add(list(range(len(mesh.vertices))), 1.0, "REPLACE")
        ob.parent = arm
        ob.modifiers.new("Armature", "ARMATURE").object = arm
        out.append(ob)
    return out

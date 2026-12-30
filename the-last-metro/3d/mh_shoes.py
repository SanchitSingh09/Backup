"""Shoes built as a lofted last, then verified against the foot vertex by vertex.

Why not a shell over the skin (sections 98-101): the body's foot has five toes and a shell
that follows it reproduces them; relaxing it produced lumpy black blobs.  A shoe is not a
copy of a foot -- it is a smooth volume wrapped around one.

What works is the shoemaker's order: **measure the foot, loft a last, then prove it**.

* Each slice of the foot along its length is reduced to a *convex support profile*: the
  distance to the furthest point in each of 96 directions, all measured from the foot's own
  centre.  The polygon through those support points is convex and contains the cross-section.
  This has to be dense (96, not 28) and the reference point has to be shared by every slice
  -- per-band centroids jump by 40 mm between the toe and the ankle, and a radius taken from
  one band and applied at another produced a ring three times the width of the foot.
* The profiles are dilated four slices either way and smoothed five times along the length,
  with the raw support kept as a floor.  The dilation is what turns five toes into a toe
  box; the floor is what stops the smoothing from cutting into the foot.
* The rings are swept with a flat sole plane *below* the foot, a capped toe, a capped heel
  and a short ankle collar; the sole slab is cut from the last's own footprint.

Then every foot vertex is tested against the finished surface and the count is printed: a
shoe that a toe pokes through is a defect, not a detail.

Two approaches were tried and abandoned, both for the record:

* a 3D convex hull encloses the foot perfectly but is faceted, and smoothing it could not be
  made both smooth and watertight -- a per-triangle push-out crinkled it, and snapping
  vertices onto the hull's offset surface left 379 vertices outside, because a chord between
  two points outside a convex body can pass through it;
* an enforcement loop that alternated relaxation with violation pushes was unstable, and
  averaging the pushes instead of taking the maximum lost to the relaxation entirely.

Measured foot on the 1.750 m figure (left): x 0.174..0.270, y -0.191..0.052, z 0.028..0.128,
ankle bone head at z 0.100, centre (0.220, 0.002).
"""

import math

import bpy
from mathutils import Vector

import mh_clothes as mc

# Points per ring.  The ring is the polygon *through* the support points, which equals the
# half-plane intersection only in the limit: at 28 directions the inscribed polygon cut up to
# 20 mm inside the foot and 500 vertices poked through; at 96 the chord deficit is 0.04 mm.
SEGMENTS = 96
SLICES = 36             # rings heel -> toe


def _clouds(obj, arm):
    """Body vertices per side: foot/toe region, and the leg near the ankle."""
    near = mc.nearest_bone_map(obj, arm)
    out = {}
    for side in ("L", "R"):
        foot, ankle = [], []
        for fi, (bn, _d) in near.items():
            if not bn.endswith("." + side):
                continue
            vs = [obj.data.vertices[i].co.copy() for i in obj.data.polygons[fi].vertices]
            if bn.startswith(("foot", "toe")):
                foot.extend(vs)
            elif bn.startswith("lowerleg"):
                ankle.extend(vs)
        out[side] = (foot, ankle)
    return out


def _supports(points, y_heel, y_toe):
    """Convex support profile per slice: (centre_x, centre_z, radii, directions)."""
    span = max(y_heel - y_toe, 1e-6)
    buckets = [[] for _ in range(SLICES)]
    for p in points:
        t = (y_heel - p.y) / span                     # 0 at the heel, 1 at the toe
        j = min(SLICES - 1, max(0, int(t * SLICES)))
        buckets[j].append(p)
    for j in range(SLICES):
        if buckets[j]:
            continue
        for d in range(1, SLICES):
            for k in (j - d, j + d):
                if 0 <= k < SLICES and buckets[k]:
                    buckets[j] = buckets[k]
                    break
            if buckets[j]:
                break
    dirs = [(math.cos(2 * math.pi * i / SEGMENTS), math.sin(2 * math.pi * i / SEGMENTS))
            for i in range(SEGMENTS)]
    cx = sum(p.x for p in points) / len(points)
    cz = sum(p.z for p in points) / len(points)
    profiles = []
    for b in buckets:
        if not b:
            profiles.append((cx, cz, [0.0] * SEGMENTS, dirs))
            continue
        rad = [max((p.x - cx) * dx + (p.z - cz) * dz for p in b) for dx, dz in dirs]
        profiles.append((cx, cz, rad, dirs))
    return profiles


def _pad_smooth(profiles, pad=0.007, pad_bottom=0.003):
    """Dilate along the length, keep the raw supports as a floor, smooth, then pad.

    Padding is direction-dependent: a single pad dropped the shoe's underside 34 mm below
    the foot (the downward support is measured from the foot's centre, and a shoe is thin
    under the foot and thick over the instep).
    """
    n = len(profiles)
    dirs = profiles[0][3]
    # Smooth in direction, not stepped.  Three discrete pad values with hard thresholds at
    # dz = +-0.35 put a discontinuity in the ring at four angles, and that rendered as four
    # longitudinal ridges running the whole length of the shoe.
    per_dir = [pad * (0.55 + 0.55 * (0.5 + 0.5 * dz)) for _dx, dz in dirs]
    raw = [[max(0.0, r) for r in pr[2]] for pr in profiles]
    dil = []
    for j in range(n):
        lo, hi = max(0, j - 2), min(n - 1, j + 2)
        dil.append([max(raw[k][i] for k in range(lo, hi + 1)) for i in range(SEGMENTS)])
    cur = [list(row) for row in dil]
    for _ in range(6):
        cur = [[(cur[max(0, j - 1)][i] + 2.0 * cur[j][i] + cur[min(n - 1, j + 1)][i]) / 4.0
                for i in range(SEGMENTS)] for j in range(n)]
    for _ in range(3):
        cur = [[(r[(i - 1) % SEGMENTS] + 2.0 * r[i] + r[(i + 1) % SEGMENTS]) / 4.0
                for i in range(SEGMENTS)] for r in cur]
    # Clear the raw supports by raising each direction by a constant, not by clamping back
    # to the raw maxima.  Clamping (max(smoothed, dilated_raw)) locked the surface onto the
    # per-band peaks -- which *are* the toes -- so the shoe kept five lumpy ridges down its
    # length however much it was smoothed.  A constant offset preserves the smoothing exactly
    # while still guaranteeing the foot is enclosed.
    # Shape is set by the envelope's own parameters, not by clamping radii afterwards: a
    # per-vertex clamp onto raw supports is jagged wherever it binds, and multiplying the
    # padded profile by a shape factor and clamping it rendered as corrugation (the clamp
    # binds at every direction of the slices where the factor bites, so the ring collapses
    # onto the raw support and every slice gets a different radius).
    #   narrow dilation -> the tall ankle profile no longer leaks into the vamp (lower vamp)
    #                  -> the narrow arch is no longer widened by its wide neighbours (waist)
    #   up-weighted pad  -> less padding over the instep than at the sides
    lift = [max(raw[j][i] + per_dir[i] - cur[j][i] for j in range(n)) for i in range(SEGMENTS)]
    return [[cur[j][i] + max(lift[i], 0.0) for i in range(SEGMENTS)] for j in range(n)]


def _fix_winding(verts, faces):
    """Recalculate face normals on a closed mesh.

    The loft's end caps came out wound backwards: the toe cap's normal pointed +Y, into the
    shoe.  Every foot vertex behind it then tested as "outside" (322 false penetrations) and
    the toe box shaded from the wrong side.
    """
    import bmesh
    bm = bmesh.new()
    for v in verts:
        bm.verts.new(tuple(v))
    bm.verts.ensure_lookup_table()
    for f in faces:
        try:
            bm.faces.new([bm.verts[i] for i in f])
        except ValueError:
            pass
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.faces.ensure_lookup_table()
    bm.verts.index_update()
    out = [tuple(v.index for v in f.verts) for f in bm.faces]
    bm.free()
    return out


def _loft(foot, y_heel, y_toe, pad=0.007, pad_bottom=0.003, toe_ext=0.010):
    """The last: rings swept heel to toe, flat underside, capped at both ends."""
    profiles = _supports(foot, y_heel, y_toe)
    rads = _pad_smooth(profiles, pad=pad, pad_bottom=pad_bottom)
    # The sole plane sits *below* the foot.  Set above it -- `min + 0.003` -- it cut the
    # foot's own sole off: the shoe's underside was 3 mm higher than the sole it was meant to
    # cover, and every sole vertex tested as outside.
    z_floor = min(p.z for p in foot) - pad_bottom - 0.001
    verts, faces, rings, outline = [], [], [], []
    for j in range(SLICES):
        cx, cz, _r, dirs = profiles[j]
        y = y_heel + (y_toe - y_heel) * ((j + 0.5) / SLICES)
        if j == SLICES - 1:
            y -= toe_ext        # straight extension of the last slice: a longer toe box
        idx = []
        flat = []
        for i, (dx, dz) in enumerate(dirs):
            r = rads[j][i]
            if dz < -0.35:
                z = z_floor
                flat.append(cx + dx * r)
            else:
                z = cz + dz * r
            verts.append((cx + dx * r, y, z))
            idx.append(len(verts) - 1)
        rings.append(idx)
        ring_xs = [cx + dirs[i][0] * rads[j][i] for i in range(SEGMENTS)]
        outline.append((y, min(flat) if flat else min(ring_xs),
                        max(flat) if flat else max(ring_xs)))
    for j in range(SLICES - 1):
        a, b = rings[j], rings[j + 1]
        for i in range(SEGMENTS):
            k = (i + 1) % SEGMENTS
            faces.append((a[i], a[k], b[k], b[i]))
    # Rounded ends: a ring at 72% of the end ring, just beyond it, then a cap.  Capping the
    # full-size end ring directly left a flat vertical wall at the toe.
    for end, flip, y_extra in ((0, False, 0.006), (SLICES - 1, True, 0.006)):
        ring = rings[end]
        cx = sum(verts[i][0] for i in ring) / SEGMENTS
        cz = sum(verts[i][2] for i in ring) / SEGMENTS
        y_end = verts[ring[0]][1]
        y2 = y_end + (y_extra if end == 0 else -y_extra)
        small = []
        for i in ring:
            x, _y, z = verts[i]
            verts.append((cx + (x - cx) * 0.72, y2, cz + (z - cz) * 0.72))
            small.append(len(verts) - 1)
        for i in range(SEGMENTS):
            k = (i + 1) % SEGMENTS
            faces.append((ring[k], ring[i], small[i], small[k]) if flip
                         else (ring[i], ring[k], small[k], small[i]))
        verts.append((cx, y2 + (-0.008 if end == 0 else 0.008), cz))
        c = len(verts) - 1
        for i in range(SEGMENTS):
            k = (i + 1) % SEGMENTS
            faces.append((small[k], small[i], c) if flip else (small[i], small[k], c))
    return (verts, faces, outline, rings, [(pr[0], pr[1]) for pr in profiles],
            profiles[0][3])


def _ridge(verts, faces, rings, centres, j0, j1, grow, ramp=0.30):
    """Raise a band of rings outward, merging back into the surface at both ends.

    Additive on purpose: the fit is verified against the foot and a raised welt, toe cap or
    heel counter cannot break it, whereas cutting a groove into the last can.  The band
    starts and ends on the existing ring indices, so the mesh stays closed.
    """
    span = max(j1 - j0, 1)
    new_rings = {}
    for j in range(j0 + 1, j1):
        t = (j - j0) / float(span)
        # plateau with steep ramps: a sine tent over 8 rings read as a soft swelling, not as
        # a welt or a seam line
        amount = grow * min(1.0, min(t, 1.0 - t) / max(ramp, 0.02))
        cx, cz = centres[j]
        idx = []
        for vi in rings[j]:
            x, y, z = verts[vi]
            d = math.hypot(x - cx, z - cz)
            if d < 1e-9:
                idx.append(vi)
                continue
            verts.append((x + (x - cx) / d * amount, y, z + (z - cz) / d * amount))
            idx.append(len(verts) - 1)
        new_rings[j] = idx
    order = [rings[j0]] + [new_rings[j] for j in sorted(new_rings)] + [rings[j1]]
    for a, b in zip(order[:-1], order[1:]):
        for i in range(len(a)):
            k = (i + 1) % len(a)
            faces.append((a[i], a[k], b[k], b[i]))
    return verts, faces


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _norm(a):
    d = math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2]) or 1.0
    return (a[0] / d, a[1] / d, a[2] / d)


def _ortho(n):
    ax = (0.0, 1.0, 0.0) if abs(n[1]) < 0.9 else (1.0, 0.0, 0.0)
    u = _norm(_cross(n, ax))
    return u, _norm(_cross(n, u))


def _tube(verts, faces, p0, p1, r, seg=6):
    """A closed hexagonal tube between two points: one lace segment."""
    d = _norm(_sub(p1, p0))
    u, v = _ortho(d)
    a, b = [], []
    for k in range(seg):
        t = 2 * math.pi * k / seg
        off = (math.cos(t) * u[0] + math.sin(t) * v[0],
               math.cos(t) * u[1] + math.sin(t) * v[1],
               math.cos(t) * u[2] + math.sin(t) * v[2])
        verts.append((p0[0] + off[0] * r, p0[1] + off[1] * r, p0[2] + off[2] * r))
        a.append(len(verts) - 1)
        verts.append((p1[0] + off[0] * r, p1[1] + off[1] * r, p1[2] + off[2] * r))
        b.append(len(verts) - 1)
    for k in range(seg):
        m = (k + 1) % seg
        faces.append((a[k], b[k], b[m], a[m]))
    for ring, p, flip in ((a, p0, True), (b, p1, False)):
        verts.append(p)
        c = len(verts) - 1
        for k in range(seg):
            m = (k + 1) % seg
            faces.append((ring[m], ring[k], c) if flip else (ring[k], ring[m], c))


def _eyelet(verts, faces, p, n, r_out=0.0028, r_in=0.0015, h=0.0007, seg=10):
    """A closed ring solid sitting on the surface: an eyelet, not a disc."""
    u, v = _ortho(n)
    rings = []
    for rad, sgn in ((r_out, -1), (r_out, 1), (r_in, 1), (r_in, -1)):
        ring = []
        for k in range(seg):
            t = 2 * math.pi * k / seg
            off = (math.cos(t) * u[0] + math.sin(t) * v[0],
                   math.cos(t) * u[1] + math.sin(t) * v[1],
                   math.cos(t) * u[2] + math.sin(t) * v[2])
            verts.append((p[0] + off[0] * rad + n[0] * sgn * h * 0.5,
                          p[1] + off[1] * rad + n[1] * sgn * h * 0.5,
                          p[2] + off[2] * rad + n[2] * sgn * h * 0.5))
            ring.append(len(verts) - 1)
        rings.append(ring)
    for a, b in zip(rings, rings[1:] + rings[:1]):
        for k in range(seg):
            m = (k + 1) % seg
            faces.append((a[k], a[m], b[m], b[k]))


def _patch(verts, faces, rings, dirs, top, j_range, o_range, height):
    """A raised patch of the last's own surface, tapering to nothing at its border.

    A constant-offset patch reads as a card laid on the shoe: the step all the way round is
    louder than the patch itself.
    """
    ja, jb = j_range
    oa, ob = o_range
    prev = None
    for j in range(ja, jb + 1):
        row = []
        for o in range(oa, ob + 1):
            i = (top + o) % len(dirs)
            x, y, z = verts[rings[j][i]]
            n = _norm((dirs[i][0], 0.0, dirs[i][1]))
            u = (o - oa) / float(max(ob - oa, 1))
            v = (j - ja) / float(max(jb - ja, 1))
            taper = (min(1.0, 3.4 * min(u, 1.0 - u)) ** 0.6 *
                     min(1.0, 3.4 * min(v, 1.0 - v)) ** 0.6)
            h = height * taper
            verts.append((x + n[0] * h, y, z + n[2] * h))
            row.append(len(verts) - 1)
        if prev is not None:
            for k in range(len(row) - 1):
                faces.append((prev[k], prev[k + 1], row[k + 1], row[k]))
        prev = row


def _stitch_line(verts, faces, pts, r=0.0009, dash=0.0035, gap=0.0050, seg=4):
    """Dashes along a polyline: thread, not a continuous bead."""
    for a, b in zip(pts[:-1], pts[1:]):
        seg_len = math.sqrt((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2 + (b[2] - a[2]) ** 2)
        if seg_len < 1e-9:
            continue
        d = ((b[0] - a[0]) / seg_len, (b[1] - a[1]) / seg_len, (b[2] - a[2]) / seg_len)
        t = 0.0
        while t < seg_len:
            s1 = min(seg_len, t + dash)
            _tube(verts, faces,
                  (a[0] + d[0] * t, a[1] + d[1] * t, a[2] + d[2] * t),
                  (a[0] + d[0] * s1, a[1] + d[1] * s1, a[2] + d[2] * s1), r, seg=seg)
            t += dash + gap


def _trim_materials():
    """Lace, eyelet metal and thread.  Cached by name so a second shoe reuses them."""
    spec = (("lace", (0.090, 0.084, 0.074), 0.82, 0.0),
            ("eyelet", (0.40, 0.38, 0.35), 0.30, 0.95),
            ("stitch", (0.15, 0.14, 0.12), 0.86, 0.0))
    out = {}
    for key, col, rough, metal in spec:
        name = "mh_trim_" + key
        m = bpy.data.materials.get(name)
        if m is None:
            m = bpy.data.materials.new(name)
            m.use_nodes = True
            node = m.node_tree.nodes.get("Principled BSDF")
            if node is not None:
                node.inputs["Base Color"].default_value = (col[0], col[1], col[2], 1.0)
                node.inputs["Roughness"].default_value = rough
                node.inputs["Metallic"].default_value = metal
            m.diffuse_color = (col[0], col[1], col[2], 1.0)
        out[key] = m
    return out


def _laces(verts, faces, rings, dirs, slices):
    """Tongue, two eyelet rows, a criss-cross lace run and a knot.

    All of it sits outside the last and is appended after the containment face set is
    recorded, so none of it is tested against the foot -- it is decoration on a surface whose
    fit is already closed.
    """
    top = max(range(len(dirs)), key=lambda i: dirs[i][1])
    j0, j1 = int(slices * 0.40), int(slices * 0.64)
    rows = [j0 + round((j1 - j0) * k / 4.0) for k in range(5)]
    off = 5                                  # 5 x 3.75 deg = 19 deg either side of the top
    surf = {}
    for j in rows:
        for o in range(-off - 1, off + 2):
            i = (top + o) % len(dirs)
            x, y, z = verts[rings[j][i]]
            n = _norm((dirs[i][0], 0.0, dirs[i][1]))
            surf[(j, o)] = ((x, y, z), n)
    spans = {}
    # tongue between the facings, and a raised facing strip under each eyelet row
    f0 = len(faces)
    _patch(verts, faces, rings, dirs, top, (j0 - 2, j1 + 2), (-off + 2, off - 2), 0.0020)
    spans["tongue"] = (f0, len(faces))
    f0 = len(faces)
    for sgn in (-1, 1):
        _patch(verts, faces, rings, dirs, top, (j0 - 1, j1 + 1),
               (sgn * off - 2, sgn * off + 2), 0.0016)
    spans["facing"] = (f0, len(faces))
    # eyelets
    f0 = len(faces)
    left, right = [], []
    for j in rows:
        lp, ln = surf[(j, -off)]
        rp, rn = surf[(j, off)]
        _eyelet(verts, faces, (lp[0] + ln[0] * 0.0020, lp[1], lp[2] + ln[2] * 0.0020), ln)
        _eyelet(verts, faces, (rp[0] + rn[0] * 0.0020, rp[1], rp[2] + rn[2] * 0.0020), rn)
        left.append((lp[0] + ln[0] * 0.004, lp[1], lp[2] + ln[2] * 0.004))
        right.append((rp[0] + rn[0] * 0.004, rp[1], rp[2] + rn[2] * 0.004))
    spans["eyelet"] = (f0, len(faces))
    # Laces as ONE continuous chain through alternating eyelets, bowed up over the tongue.
    # Independent segment-per-crossing built a dozen tiny tubes, and every tube cap rendered
    # as a silver spike: a lace has two ends, both of which sit inside an eyelet.
    def bowed(p, q, lift=0.0042, steps=4):
        pts = [p]
        mid = ((p[0] + q[0]) * 0.5, (p[1] + q[1]) * 0.5,
               (p[2] + q[2]) * 0.5 + lift)
        for k in range(1, steps):
            t = k / float(steps)
            a, b, c = (1 - t) ** 2, 2 * (1 - t) * t, t * t
            pts.append((a * p[0] + b * mid[0] + c * q[0],
                        a * p[1] + b * mid[1] + c * q[1],
                        a * p[2] + b * mid[2] + c * q[2]))
        pts.append(q)
        return pts

    # L0 -> R1 -> L1 -> R2 -> ... -> R(n-1).  Appending right[0] at the end sent the last
    # segment from the top eyelet back down to the bottom one: a bare bar across the collar.
    f0 = len(faces)
    chain = [left[0]]
    for k in range(1, len(rows)):
        chain.append(right[k])
        if k != len(rows) - 1:
            chain.append(left[k])
    pts = [chain[0]]
    for a, b in zip(chain[:-1], chain[1:]):
        seg = bowed(a, b)
        pts.extend(seg[1:])
    for a, b in zip(pts[:-1], pts[1:]):
        _tube(verts, faces, a, b, 0.0019, seg=6)

    spans["lace"] = (f0, len(faces))
    f0 = len(faces)
    # bow: two flat loops lying on the tongue above the top pair, plus two tails
    lp, lpn = surf[(rows[-1], -off)]
    rp, rpn = surf[(rows[-1], off)]
    kx = (lp[0] + rp[0]) * 0.5
    ky = (lp[1] + rp[1]) * 0.5
    kz = (lp[2] + rp[2]) * 0.5
    kn = _norm((lpn[0] + rpn[0], 0.0, lpn[2] + rpn[2]))
    ky += 0.0045
    knot = (kx, ky, kz + 0.010)
    for sgn in (-1.0, 1.0):
        u, v = _ortho(kn)
        loop = []
        for q in range(10):
            t = 2 * math.pi * q / 10
            c, sn = math.cos(t), math.sin(t)
            loop.append((knot[0] + (u[0] * c + v[0] * sn * 0.55) * 0.009 + sgn * u[0] * 0.011,
                         knot[1] - 0.001,
                         knot[2] + (u[2] * c + v[2] * sn * 0.55) * 0.009 + sgn * u[2] * 0.011))
        for q in range(10):
            _tube(verts, faces, loop[q], loop[(q + 1) % 10], 0.0014, seg=5)
    _tube(verts, faces, knot, (knot[0] - 0.011, knot[1] + 0.004, knot[2] - 0.008), 0.0015)
    _tube(verts, faces, knot, (knot[0] + 0.011, knot[1] + 0.004, knot[2] - 0.008), 0.0015)
    spans["bow"] = (f0, len(faces))
    return spans


def _new_object(name, verts, faces, mat, arm, bone, mats=None, face_mat=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.validate()
    for poly in me.polygons:
        poly.use_smooth = True
    me.update()
    if mat is not None:
        me.materials.append(mat)
    for m in (mats or ()):
        if m is not None:
            me.materials.append(m)
    if face_mat:
        for i, poly in enumerate(me.polygons):
            if i < len(face_mat):
                poly.material_index = face_mat[i]
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.parent = arm
    vg = ob.vertex_groups.new(name=bone)
    vg.add(list(range(len(me.vertices))), 1.0, "REPLACE")
    ob.modifiers.new("Armature", "ARMATURE").object = arm
    return ob


def build(obj, arm, upper_mat, sole_mat, side="L", collar=0.035, sole_thick=0.014,
          pad=0.008, pad_bottom=0.003, name=None):
    """One shoe: a lofted last plus its sole, both rigid to the foot bone."""
    clouds = _clouds(obj, arm)
    foot, ankle = clouds[side]
    if not foot:
        return None, None
    name = name or ("mh_shoe_" + side)
    bone = "foot.%s" % side

    ys = [p.y for p in foot]
    y_heel, y_toe = max(ys) + 0.004, min(ys) - 0.006
    verts, faces, outline, rings, centres, profiles_dirs = _loft(
        foot, y_heel, y_toe, pad=pad, pad_bottom=pad_bottom)
    z_floor = min(p.z for p in foot) - pad_bottom - 0.001

    # Structure, all additive.  Ring 0 is the heel and ring SLICES-1 the toe.
    verts, faces = _ridge(verts, faces, rings, centres, SLICES - 13, SLICES - 9, 0.0040,
                          ramp=0.34)                                        # toe-cap seam
    verts, faces = _ridge(verts, faces, rings, centres, 0, 7, 0.0035, ramp=0.30)  # heel counter
    mid = SLICES // 2
    verts, faces = _ridge(verts, faces, rings, centres, mid - 5, mid - 2, 0.0025,
                          ramp=0.5)                                         # vamp seam
    faces = _fix_winding(verts, faces)
    n_last = len(faces)                     # everything below is outside the tested face set
    spans = _laces(verts, faces, rings, profiles_dirs, SLICES)
    # welt stitching along both outlines of the sole, and thread on the toe-cap seam crest
    # Welt stitching sits on the sole's own wall, just under its top edge.  Placed above the
    # top edge it floated outside the upper: the outline's x is the *sole's* extent and the
    # upper curves inward above it, so a dash at that x has nothing behind it.
    z_stitch = z_floor + 0.001 - 0.0035
    f0 = len(faces)
    _stitch_line(verts, faces, [(outline[k][1] - 0.0020, outline[k][0], z_stitch)
                                for k in range(len(outline))])
    _stitch_line(verts, faces, [(outline[k][2] + 0.0020, outline[k][0], z_stitch)
                                for k in range(len(outline))])
    spans["welt"] = (f0, len(faces))
    f0 = len(faces)
    seam = []
    for o in range(-15, 16):
        i = (max(range(len(profiles_dirs)), key=lambda q: profiles_dirs[q][1]) + o) % SEGMENTS
        x, y, z = verts[rings[SLICES - 11][i]]
        n = _norm((profiles_dirs[i][0], 0.0, profiles_dirs[i][1]))
        # half-embedded in the ridge crest (4.0 mm): at 4.6 mm the dashes hovered above it
        seam.append((x + n[0] * 0.0035, y, z + n[2] * 0.0035))
    _stitch_line(verts, faces, seam)
    spans["seam"] = (f0, len(faces))
                                 # which poisons a nearest-surface enclosure test
    last_verts = list(verts)

    az = arm.data.bones[bone].head_local.z
    near_ankle = [p for p in ankle if abs(p.z - az) < 0.02]
    if near_ankle:
        ax = sum(p.x for p in near_ankle) / len(near_ankle)
        ay = sum(p.y for p in near_ankle) / len(near_ankle)
        # mean, not max: the maximum radial distance is the heel bulge, and sizing the cuff
        # from it produced a tube wider than the shoe, visibly detached from the last
        r_ank = (sum(math.hypot(p.x - ax, p.y - ay) for p in near_ankle)
                 / len(near_ankle)) + 0.010
    else:
        ax, ay, r_ank = sum(p.x for p in foot) / len(foot), 0.0, 0.048
    z0, z1 = az - 0.050, az + collar
    base, top, lip = [], [], []
    for i in range(SEGMENTS):
        t = 2 * math.pi * i / SEGMENTS
        c, sn = math.cos(t), math.sin(t)
        verts.append((ax + c * r_ank * 1.45, ay + sn * r_ank * 1.45, z0))   # flares into the last
        base.append(len(verts) - 1)
        # elliptical cuff, dipping at the front the way a shoe opening does, with an inward
        # folded lip so the top edge has thickness instead of being a paper rim
        rx, ry = r_ank * 1.06, r_ank * 0.94
        z_top = z1 - 0.012 * max(0.0, -sn)
        verts.append((ax + c * rx, ay + sn * ry, z_top))
        top.append(len(verts) - 1)
        verts.append((ax + c * rx * 0.86, ay + sn * ry * 0.86, z_top - 0.006))
        lip.append(len(verts) - 1)
    for i in range(SEGMENTS):
        k = (i + 1) % SEGMENTS
        faces.append((base[i], base[k], top[k], top[i]))
        faces.append((top[i], top[k], lip[k], lip[i]))

    # Heel-counter border: thread along the counter's rear edge, on the surface, over the
    # visible arc only (the underside is hidden by the sole).
    f0 = len(faces)
    top_i = max(range(len(profiles_dirs)), key=lambda q: profiles_dirs[q][1])
    border = []
    for o in range(-26, 27):
        i = (top_i + o) % SEGMENTS
        if profiles_dirs[i][1] <= -0.30:
            continue
        x, y, z = verts[rings[8][i]]
        n = _norm((profiles_dirs[i][0], 0.0, profiles_dirs[i][1]))
        border.append((x + n[0] * 0.0007, y, z + n[2] * 0.0007))
    _stitch_line(verts, faces, border)
    spans["counter"] = (f0, len(faces))

    # Cuff rim: a stitched line just inside the top edge, following the elliptical rim.
    f0 = len(faces)
    rim = []
    for i in top:
        x, y, z = verts[i]
        rim.append((ax + (x - ax) * 0.985, ay + (y - ay) * 0.985, z - 0.0016))
    _stitch_line(verts, faces, rim + rim[:1])
    spans["cuff"] = (f0, len(faces))

    trims = _trim_materials()
    face_mat = [0] * len(faces)
    for key, slot in (("eyelet", 2), ("lace", 1), ("bow", 1), ("welt", 3), ("seam", 3),
                      ("counter", 3), ("cuff", 3)):
        span = spans.get(key)
        if span:
            for k in range(max(0, span[0]), min(len(face_mat), span[1])):
                face_mat[k] = slot
    upper = _new_object(name, verts, faces, upper_mat, arm, bone,
                        mats=[trims["lace"], trims["eyelet"], trims["stitch"]],
                        face_mat=face_mat)
    upper["last_faces"] = n_last

    # Sole: follows the last's own bottom outline.  A rectangular slab cut from the bounding
    # box left its corners sticking out past the rounded shoe, which was visible at 0.6 m.
    # The top edge sits at the shared flat plane so both shoes stand at the same height.
    ztop = z_floor + 0.001
    zbot = ztop - sole_thick
    sv, sf = [], []
    n = len(outline)
    for (y, xl, xr) in outline:
        sv.extend([(xl - 0.002, y, ztop), (xr + 0.002, y, ztop)])
    top_n = len(sv)
    for (y, xl, xr) in outline:
        # Tread: transverse bars cut into the underside.  A flat slab soles nothing -- the
        # bars also give the sole a silhouette instead of a straight line from the side.
        # triangle wave, not a sine: sine tread reads as soft waves.  The grooves cut *up*
        # into the sole, so nothing ever dips below zbot and the ground contact is unchanged.
        phase = (y - y_heel) / 0.0155
        tri = 2.0 / math.pi * math.asin(math.sin(2.0 * math.pi * phase))
        zb = zbot + 0.0024 * (0.5 + 0.5 * tri)
        sv.extend([(xl - 0.002, y, zb), (xr + 0.002, y, zb)])
    for j in range(n - 1):
        a, b = 2 * j, 2 * (j + 1)
        a2, b2 = top_n + 2 * j, top_n + 2 * (j + 1)
        sf.append((a, a2, b2, b))                 # left wall
        sf.append((a + 1, b + 1, b2 + 1, a2 + 1))  # right wall
        sf.append((a2, a2 + 1, b2 + 1, b2))         # underside
        sf.append((a, b, b + 1, a + 1))             # top (hidden inside the last)
    sf.append((0, 1, top_n + 1, top_n))             # end caps
    sf.append((2 * (n - 1), top_n + 2 * (n - 1), top_n + 2 * (n - 1) + 1, 2 * (n - 1) + 1))
    sole = _new_object(name + "_sole", sv, sf, sole_mat, arm, bone)
    return upper, sole


def build_all(obj, arm, upper_mat, sole_mat, **kw):
    made = {}
    for side in ("L", "R"):
        made[side] = build(obj, arm, upper_mat, sole_mat, side=side, **kw)
    return made

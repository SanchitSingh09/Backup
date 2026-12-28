#!/usr/bin/env python3
"""
Rig the quadruped (upload B, e722ab33) from hand-read metric anchors.

Replaces the earlier heuristic version.  What changed and why:

  * NO PCA ROTATION.  The scan is a diagonal stalking stance by design; the
    +40.1 deg rotation that used to run here created a skew instead of removing
    one and made every quadrant test meaningless.
  * NO strip_ground().  It removed 3% of the faces and moved the bbox by 1 cm;
    the low wide geometry is the animal's own sprawl.
  * NO cluster_feet().  Lowest-point, free k-means and quadrant-lateral-tip
    heuristics each produced wrong or asymmetric feet.  Limb positions now come
    from `3d/anchors_quad.json`, read off the metric grid renders.

The anchors are verified against the mesh numerically (distance to surface,
inside/outside) and visually (bone overlay), because a rig built on a bad anchor
inherits the error in every frame of animation.

    export LD_LIBRARY_PATH=$PWD/3d/stublibs
    python3 3d/rig_quad.py --in /tmp/model_b_lite.glb --no-bind --overlay creature_asset/_rigcheck
    python3 3d/rig_quad.py --in /tmp/model_b_lite.glb --overlay creature_asset/_rigcheck
"""
import argparse
import json
import math
import os
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

LEG_COLOUR = {"FL": (255, 90, 80), "FR": (255, 170, 60),
              "HL": (90, 220, 120), "HR": (240, 230, 70)}
SPINE_COLOUR = (110, 200, 255)
HEAD_COLOUR = (235, 110, 235)


def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def bounds(ob):
    vs = [ob.matrix_world @ v.co for v in ob.data.vertices]
    lo = Vector((min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs)))
    hi = Vector((max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs)))
    return lo, hi


def load_anchors(path, ob, centre):
    """anchor file holds bbox-centred metres; convert to world space"""
    with open(path) as f:
        a = json.load(f)
    off = centre  # anchors were read against a bbox-centred origin

    def w(p):
        return Vector(p) + off

    out = {"note": a.get("note", ""),
           "spine": [w(p) for p in a["spine"]],
           "head": w(a["head"]),
           "tail": [w(p) for p in a["tail"]],
           "limbs": {k: {j: w(p) for j, p in v.items()} for k, v in a["limbs"].items()}}
    return out


def trace_tail(verts, base, step=0.055, n=6, region_y=0.13):
    """walk along the tail's measured curl, one step at a time.

    The tail curls into a ring on the ground (probe_detail.py: centre
    (-0.201,+0.245), mean radius 0.151), so a straight stub from the rump leaves
    most of it rigid.  Each step predicts the next point from the current
    direction and averages the tail vertices near it -- a walk along the actual
    geometry rather than a guess at its shape.
    """
    tail = [v for v in verts if v.y > region_y and v.z < 0.02]
    if len(tail) < 50:
        return [base]
    path = [base.copy()]
    d = Vector((-0.35, 0.90, -0.25))
    d.z = 0.0
    d.normalize()
    for _ in range(n):
        pred = path[-1] + d * step
        near = [v for v in tail if (v - pred).length < step * 1.5]
        if len(near) < 5:
            near = sorted(tail, key=lambda v: (v - pred).length)[:40]
        c = sum(near, Vector()) / len(near)
        nxt = path[-1] + (c - path[-1]).normalized() * step
        d = (nxt - path[-1]).normalized()
        path.append(nxt)
    return path


def check_anchors(ob, anch, snap=True, cap=0.08):
    """numerical sanity, then projection onto the surface.

    A joint floating 7 cm off its limb is one the animator cannot trust, so any
    anchor further than 3 cm from the surface is projected onto the nearest
    point of it, and the move is printed so it stays auditable.  Past `cap` the
    anchor is in the wrong place entirely, not merely imprecise, and is left
    alone and flagged.
    """
    mw = ob.matrix_world
    mw_inv = mw.inverted()
    verts = [mw @ v.co for v in ob.data.vertices]

    def probe(name, p):
        res, loc, nor, idx = ob.closest_point_on_mesh(mw_inv @ p)
        q = mw @ loc if res else p
        d = (q - p).length
        side = "out" if res and (p - q).dot((mw.to_3x3() @ nor).normalized()) > 0 else "in"
        near = sum(1 for v in verts if (v - p).length < 0.06)
        note = ""
        if snap and d > 0.03:
            if d <= cap:
                note = "  -> snapped (%6.3f,%6.3f,%6.3f)" % (q.x, q.y, q.z)
                p = q
            else:
                note = "  <-- %.0f cm off: TOO FAR, left alone" % (d * 100)
        print("  %-9s (%6.3f,%6.3f,%6.3f)  surf %5.3f %s  verts<6cm %4d%s"
              % (name, p.x, p.y, p.z, d, side, near, note))
        return p

    print("anchor check against the mesh (snap over 3 cm):")
    anch["spine"] = [probe("spine_%d" % i, q) for i, q in enumerate(anch["spine"])]
    anch["tail_path"] = [probe("tail_%d" % i, q) for i, q in enumerate(anch["tail_path"])]
    anch["head"] = probe("head", anch["head"])
    for k, l in anch["limbs"].items():
        for j in ("hip", "knee", "foot"):
            l[j] = probe("%s.%s" % (k, j), l[j])
    return anch


def build_armature(anch):
    arm_data = bpy.data.armatures.new("quad_rig")
    arm = bpy.data.objects.new("quad_rig", arm_data)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_data.edit_bones

    def bone(name, head, tail, parent=None, connect=False, roll_to=None):
        b = eb.new(name)
        b.head = Vector(head)
        b.tail = Vector(tail)
        if (b.tail - b.head).length < 1e-4:
            b.tail = b.head + Vector((0, 0.01, 0))
        if parent:
            b.parent = eb[parent]
            b.use_connect = connect
        if roll_to is not None:
            b.align_roll(Vector(roll_to))
        return b

    sp = anch["spine"]          # tail end -> head end, 5 points
    d = (sp[-1] - sp[0]).normalized()   # body axis, tail toward head
    up = Vector((0, 0, 1))

    # spine_1..spine_3 cover anchors 0..3 (rump -> withers); the chest bone runs
    # from the withers to the base of the skull, so the head chain has room.
    names = []
    for i in range(3):
        nm = "spine_%d" % (i + 1)
        bone(nm, sp[i], sp[i + 1], names[-1] if names else None, connect=bool(names),
             roll_to=up)
        names.append(nm)
    bone("chest", sp[3], sp[4], names[-1], connect=True, roll_to=up)
    names.append("chest")

    # head chain spans the measured neck-base anchor -> snout, split three ways,
    # so no part of it pokes out of the mesh the way the guessed overshoot did
    hp = anch["head"]
    pp = [sp[4].lerp(hp, t) for t in (0.0, 0.45, 0.78, 1.0)]
    bone("neck", pp[0], pp[1], "chest", connect=True, roll_to=up)
    bone("head", pp[1], pp[2], "neck", connect=True, roll_to=up)
    bone("skull", pp[2], pp[3], "head", connect=True, roll_to=up)

    # tail: traced along the curl at build time, 6 segments so it can carry
    # secondary motion instead of swinging as one rigid stick
    prev = "spine_1"
    tp = anch["tail_path"]
    for i in range(len(tp) - 1):
        nm = "tail_%d" % (i + 1)
        bone(nm, tp[i], tp[i + 1], prev, connect=False, roll_to=up)
        prev = nm

    # legs: hip -> knee -> foot -> toe, three bones plus a toe
    for key, l in anch["limbs"].items():
        hip, knee, foot = l["hip"], l["knee"], l["foot"]
        # toe points forward along the leg's horizontal projection
        h = Vector((foot.x - knee.x, foot.y - knee.y, 0))
        if h.length < 1e-3:
            h = d * 1.0
        h.normalize()
        toe = Vector((foot.x, foot.y, foot.z)) + h * 0.07
        toe.z = foot.z
        parent = "chest" if key[0] == "F" else "spine_1"
        n1, n2, n3 = ("leg_%s_1" % key, "leg_%s_2" % key, "leg_%s_3" % key)
        bone(n1, hip, knee, parent, roll_to=(0, 1, 0))
        bone(n2, knee, foot, n1, connect=True, roll_to=(0, 1, 0))
        bone(n3, foot, toe, n2, connect=True, roll_to=(0, 1, 0))

    bpy.ops.object.mode_set(mode="OBJECT")
    print("bones: %d" % len(arm_data.bones))
    for b in arm_data.bones:
        m = b.matrix_local.to_3x3()
        print("  %-9s head (%6.3f,%6.3f,%6.3f) len %.3f  localX (%5.2f,%5.2f,%5.2f)"
              % (b.name, b.head_local.x, b.head_local.y, b.head_local.z, b.length,
                 m.col[0].x, m.col[0].y, m.col[0].z))
    return arm


def bind(ob, arm, falloff=4.0, smooth=3):
    """computed weights: ARMATURE_AUTO leaves 100% unweighted on this scan"""
    arm_data = arm.data
    for b in arm_data.bones:
        if b.name not in ob.vertex_groups:
            ob.vertex_groups.new(name=b.name)
    segs = [(b.name, b.head_local.copy(), b.tail_local.copy()) for b in arm_data.bones]
    mw = ob.matrix_world
    for v in ob.data.vertices:
        wp = mw @ v.co
        ds = []
        for name, h, t in segs:
            ab = t - h
            ab_len2 = max(1e-9, ab.length_squared)
            tt = max(0.0, min(1.0, (wp - h).dot(ab) / ab_len2))
            ds.append(((wp - (h + ab * tt)).length, name))
        ds.sort()
        dmin = ds[0][0]
        near = [(dd, n) for dd, n in ds if dd <= max(dmin * 2.2, dmin + 0.02)][:4]
        ws = [(1.0 / ((dd + 0.015) ** falloff), n) for dd, n in near]
        tot = sum(w for w, _ in ws)
        for w, n in ws:
            ob.vertex_groups[n].add([v.index], w / tot, "REPLACE")
    # Laplacian smoothing of the weights across the mesh.  Inverse-distance weights
    # are hard-edged, which is most of why the shoulder sheared before it hinged;
    # smoothing blends each vertex towards its neighbours' weights so the joint
    # transition spans more than one edge loop's worth of surface.
    if smooth:
        bpy.ops.object.select_all(action="DESELECT")
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        for _ in range(smooth):
            bpy.ops.object.vertex_group_smooth(group_select_mode="ALL",
                                              factor=0.5, repeat=1)
        print("weights smoothed: %d passes" % smooth)
    mod = ob.modifiers.new("Armature", "ARMATURE")
    mod.object = arm
    ob.parent = arm
    ob.matrix_parent_inverse = arm.matrix_world.inverted()
    unweighted = sum(1 for v in ob.data.vertices
                     if not v.groups or sum(g.weight for g in v.groups) < 1e-4)
    print("bound: %d groups, unweighted verts %d / %d"
          % (len(ob.vertex_groups), unweighted, len(ob.data.vertices)))


# --------------------------------------------------------------------------- #
# bone overlay: render the mesh, then draw the skeleton where the camera says it
# is, so "does the bone sit inside the limb" can be judged from an image
# --------------------------------------------------------------------------- #
def setup_stage(ob, half=0.62, res=760):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 16
    sc.cycles.device = "CPU"
    flat = bpy.data.materials.new("clay")
    flat.use_nodes = True
    nb = flat.node_tree.nodes["Principled BSDF"]
    nb.inputs["Base Color"].default_value = (0.62, 0.60, 0.57, 1)
    nb.inputs["Roughness"].default_value = 0.85
    ob.data.materials.clear()
    ob.data.materials.append(flat)
    sc.render.resolution_x = sc.render.resolution_y = res
    sc.world = bpy.data.worlds.new("w")
    sc.world.use_nodes = True
    sc.world.node_tree.nodes["Background"].inputs[0].default_value = (0.25, 0.26, 0.30, 1)
    sc.world.node_tree.nodes["Background"].inputs[1].default_value = 1.6
    cd = bpy.data.cameras.new("c")
    cam = bpy.data.objects.new("c", cd)
    sc.collection.objects.link(cam)
    sc.camera = cam
    return sc, cam


def draw_overlay(sc, cam, arm, anch, path, res=760):
    from PIL import Image, ImageDraw
    deps = bpy.context.evaluated_depsgraph_get()

    def px(p):
        co = world_to_camera_view(sc, cam, Vector(p))
        return (co.x * res, (1.0 - co.y) * res)

    def occluded(p):
        o = Vector(cam.location)
        dv = Vector(p) - o
        dist = dv.length
        hit, loc, nor, idx, obj, mw = sc.ray_cast(deps, o, dv.normalized(),
                                                  distance=dist - 0.004)
        return bool(hit)

    bones = [(b.name, b.head_local, b.tail_local) for b in arm.data.bones]
    img = Image.open(path).convert("RGB")
    dr = ImageDraw.Draw(img, "RGBA")
    # occluded bones first, dimmed, so nearer bones read on top
    for dim in (True, False):
        for name, h, t in bones:
            if occluded((h + t) / 2) != dim:
                continue
            if name.startswith("leg_"):
                col = LEG_COLOUR[name[4:6]]
            elif name.startswith(("neck", "head", "skull")):
                col = HEAD_COLOUR
            else:
                col = SPINE_COLOUR
            a = 70 if dim else 235
            x0, y0 = px(h)
            x1, y1 = px(t)
            dr.line([(x0, y0), (x1, y1)], fill=col + (a,), width=2 if dim else 4)
            for x, y in ((x0, y0), (x1, y1)):
                r = 2 if dim else 3
                dr.ellipse([x - r, y - r, x + r, y + r], fill=col + (a,))
    # anchors: white crosses, so a bad anchor is visible as one sitting off the limb
    for key, l in anch["limbs"].items():
        for j in ("hip", "knee", "foot"):
            x, y = px(l[j])
            dr.line([(x - 6, y), (x + 6, y)], fill=(255, 255, 255, 230), width=2)
            dr.line([(x, y - 6), (x, y + 6)], fill=(255, 255, 255, 230), width=2)
            dr.text((x + 7, y + 2), "%s.%s" % (key, j[0].upper()),
                    fill=(255, 255, 255, 220))
    img.save(path)
    print("overlay:", path)


STRIDE = {          # a walk key: diagonal pairs.  FL and HR swing, FR and HL plant
    "leg_FL_1": -0.45, "leg_FL_2": 0.40, "leg_FL_3": -0.15,
    "leg_FR_1": 0.16, "leg_FR_2": -0.20, "leg_FR_3": 0.06,
    "leg_HL_1": 0.14, "leg_HL_2": -0.16, "leg_HL_3": 0.05,
    "leg_HR_1": -0.42, "leg_HR_2": 0.36, "leg_HR_3": -0.14,
    "spine_2": 0.03, "chest": -0.02, "head": 0.08,
}


def stride_test(ob, arm, outdir, lift=0.045):
    """pose one walk key, then measure where the feet actually ended up.

    Renders alone cannot answer 'is the foot on the ground' -- the mesh hides the
    sole.  So the deformed foot bone tip is read out of the evaluated depsgraph
    and compared with the scan's ground plane (z = -0.25).  A planted foot must
    sit within a centimetre or two of it; a swinging foot must be clear of it.
    """
    import math
    ground = -0.25
    sc, cam = setup_stage(ob, res=760)
    cd = cam.data

    def foot_z():
        bpy.context.view_layer.update()
        out = {}
        for k in ("FL", "FR", "HL", "HR"):
            pb = arm.pose.bones["leg_%s_3" % k]
            t = arm.matrix_world @ pb.tail
            out[k] = (t.y, t.z)
        return out

    rest = foot_z()
    print("\nstride test (ground plane z = %.3f)" % ground)
    print("  rest   " + "  ".join("%s y%+.3f z%+.3f" % (k, v[0], v[1])
                                   for k, v in rest.items()))

    for nm, ang in STRIDE.items():
        pb = arm.pose.bones.get(nm)
        if pb:
            pb.rotation_mode = "XYZ"
            pb.rotation_euler.x = ang
    bpy.context.view_layer.update()
    posed = foot_z()

    # the two planted feet in this key are FR and HL; their tips must stay put
    print("  stride " + "  ".join("%s y%+.3f z%+.3f (dy %+.3f dz %+.3f)"
                                  % (k, v[0], v[1], v[0] - rest[k][0], v[1] - rest[k][1])
                                  for k, v in posed.items()))
    for k, v in posed.items():
        planted = k in ("FR", "HL")
        note = ""
        if planted and abs(v[1] - ground) > 0.05:
            note = "  <-- PLANTED FOOT OFF THE GROUND by %.0f mm" % (abs(v[1] - ground) * 1000)
        elif not planted and v[1] - ground < 0.01:
            note = "  <-- SWINGING FOOT DRAGGING (%.0f mm)" % ((v[1] - ground) * 1000)
        print("    %-3s %s" % (k, note or "ok"))

    views = [("side", Vector((3, 0, 0))), ("three_q", Vector((0.72, -0.86, 0.46)))]
    os.makedirs(outdir, exist_ok=True)
    for name, off in views:
        cd.type = "ORTHO" if name == "side" else "PERSP"
        cd.ortho_scale = 1.15
        cd.lens = 55
        cam.location = off
        cam.rotation_euler = (-off).to_track_quat("-Z", "Y").to_euler()
        for tag in ("rest", "stride"):
            if tag == "stride":
                for nm, ang in STRIDE.items():
                    pb = arm.pose.bones.get(nm)
                    if pb:
                        pb.rotation_euler.x = ang
            else:
                for pb in arm.pose.bones:
                    pb.rotation_euler = (0, 0, 0)
            bpy.context.view_layer.update()
            f = os.path.join(outdir, "stride_%s_%s.png" % (name, tag))
            sc.render.filepath = f
            bpy.ops.render.render(write_still=True)
            print("  wrote", f)


def render_overlays(ob, arm, anch, outdir):
    os.makedirs(outdir, exist_ok=True)
    res = 760
    sc, cam = setup_stage(ob, res=res)
    cd = cam.data
    views = [
        ("top", "ORTHO", Vector((0, 0, 3)), Vector((0, 1, 0))),
        ("side", "ORTHO", Vector((3, 0, 0)), Vector((0, 0, 1))),
        ("front", "ORTHO", Vector((0, -3, 0)), Vector((0, 0, 1))),
        ("three_q", "PERSP", Vector((0.72, -0.86, 0.46)), None),
    ]
    for name, kind, off, up in views:
        cd.type = kind
        cd.ortho_scale = 1.24
        cd.lens = 55
        cam.location = off
        cam.rotation_euler = (-off).to_track_quat("-Z", "Y").to_euler()
        f = os.path.join(outdir, "overlay_%s.png" % name)
        sc.render.filepath = f
        bpy.ops.render.render(write_still=True)
        draw_overlay(sc, cam, arm, anch, f, res=res)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="src", required=True)
    ap.add_argument("--anchors", default=os.path.join(HERE, "anchors_quad.json"))
    ap.add_argument("--out", default="creature_asset/creature_rigged_quad.glb")
    ap.add_argument("--overlay", default=None)
    ap.add_argument("--stride-test", default=None)
    ap.add_argument("--no-bind", action="store_true")
    ap.add_argument("--no-snap", action="store_true")
    ap.add_argument("--falloff", type=float, default=4.0,
                    help="weight falloff power; higher = more segmented joints")
    ap.add_argument("--no-export", action="store_true")
    a = ap.parse_args()

    clear()
    bpy.ops.import_scene.gltf(filepath=a.src)
    ob = [o for o in bpy.data.objects if o.type == "MESH"][0]
    bpy.context.view_layer.update()
    lo, hi = bounds(ob)
    centre = (lo + hi) / 2
    print("geometry bbox %.3f x %.3f x %.3f  centre (%.3f, %.3f, %.3f)"
          % (hi.x - lo.x, hi.y - lo.y, hi.z - lo.z, centre.x, centre.y, centre.z))
    print("z range %.3f .. %.3f" % (lo.z, hi.z))

    anch = load_anchors(a.anchors, ob, centre)
    # trace the tail through the actual geometry, then check/snap every anchor.
    # NOTE the assignment: check_anchors RETURNS the snapped anchors, and the
    # earlier call dropped the return value, so several runs printed "-> snapped"
    # and then built the rig from the unsnapped originals.
    anch["tail_path"] = trace_tail([ob.matrix_world @ v.co for v in ob.data.vertices],
                                   anch["tail"][0].copy(), n=6)
    anch = check_anchors(ob, anch, snap=not a.no_snap)
    arm = build_armature(anch)

    if not a.no_bind:
        bind(ob, arm, falloff=a.falloff)

    # EXPORT FIRST.  Everything below replaces the creature's PBR material with a
    # clay one for the diagnostic renders, and an earlier version exported after
    # that -- the GLB came out with one flat material, no textures, no armature
    # and no vertex groups (4.3 MB of unrigged mesh).
    if not a.no_export:
        out = a.out if os.path.isabs(a.out) else os.path.join(ROOT, a.out)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        bpy.ops.object.select_all(action="DESELECT")
        for o in (ob, arm):
            o.select_set(True)
        bpy.context.view_layer.objects.active = arm
        bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_apply=False,
                                  export_yup=True, use_selection=True,
                                  export_skins=True, export_animations=False)
        print("wrote %s (%.1f MB)" % (out, os.path.getsize(out) / 1e6))

    if a.overlay:
        render_overlays(ob, arm, anch, a.overlay)
    if a.stride_test:
        stride_test(ob, arm, a.stride_test)


if __name__ == "__main__":
    args = (sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv
            else sys.argv[1:])
    sys.argv = [sys.argv[0]] + args
    main()

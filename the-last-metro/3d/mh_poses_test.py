"""Pose/garment test sheet: four shots and the measurements that go with them.

Builds one dressed figure, poses it three ways and renders stand, shoulder/face, seated and
soles.  Everything questionable is printed as a number as well as rendered: sole extents
against the foot's footprint, hip height against seat height, fingertip distance to the
measured thigh point, lowest rendered vertex against the floor.

    export LD_LIBRARY_PATH=/home/user/Backup/the-last-metro/3d/stublibs
    python3 3d/mh_poses_test.py            # writes MH_POSES4.png
"""

import math
import os
import sys

sys.path.insert(0, "/home/user/Backup/the-last-metro/3d")

import bpy
from mathutils import Vector

import makehuman_src as mhs
import mh_clothes as mc
import mh_materials as mm
import mh_pose as mp

ROOT = "/home/user/Backup/the-last-metro"
SHOTS = os.path.join("/tmp", "shots4")
os.makedirs(SHOTS, exist_ok=True)


def flat(name, colour, rough=0.8):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    b = mat.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*colour, 1.0)
    b.inputs["Roughness"].default_value = rough
    return mat


bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene
scn.render.engine = "CYCLES"
scn.cycles.samples = 24
scn.cycles.use_denoising = True
scn.render.resolution_x = 640
scn.render.resolution_y = 720
scn.render.film_transparent = False
scn.view_settings.view_transform = "AgX"
scn.view_settings.look = "AgX - Medium High Contrast"

# ---------------------------------------------------------------- figure
raw = mhs._parse_obj(os.path.join(mhs.DATA, "base.obj"))[0]
obj, arm = mhs.build(None, "mh_body")
lm = mhs.landmarks(arm)
print("LM", {k: tuple(round(c, 3) for c in v) for k, v in lm.items()})

skin = mm.skin_mat("mh_skin", eye_z=lm["eye"].z, mouth_z=lm["mouth"].z,
                   brow_z=lm["brow"].z)
obj.data.materials.append(skin)
mhs.add_lips(obj, lm["mouth"], mm.lip_mat("mh_lips_mat"))

eyes = mhs.add_eyes(raw)
eyes.data.materials.append(mm.eye_mat("mh_eye", os.path.join(mhs.DATA, "eyes",
                                                             "brown_eye.png")))
vg = eyes.vertex_groups.new(name="head")
vg.add(list(range(len(eyes.data.vertices))), 1.0, "REPLACE")
eyes.parent = arm
eyes.modifiers.new("Armature", "ARMATURE").object = arm

mhs.add_hair(obj, arm, style="short", colour=(0.045, 0.032, 0.026), brow_z=lm["brow"].z)
mhs.add_brows(obj, arm, lm["eye"].x, lm["brow"].z,
              colour_mat=mm.hair_mat("mh_brow_mat", colour=(0.038, 0.028, 0.022)))

shirt = mc.build_garment(obj, arm, "shirt", offset=0.022, thickness=0.006,
                         name="mh_shirt", mat=flat("mh_shirt_mat", (0.075, 0.082, 0.092)),
                         trim_bones=(), z_bounds=(0.97, 1.60), smooth=(0.5, 6, 5),
                         min_dist=0.013)
# Trousers and shoes are left as plain offset shells.  Relaxing them opened a slit at the
# crotch and turned the shoes into lumpy black blobs: the foot is a small, high-curvature
# region where 8 relaxation iterations per cycle fight the 13 mm push-out and win.
trous = mc.build_garment(obj, arm, "trousers", offset=0.016, thickness=0.008,
                         name="mh_trousers", mat=flat("mh_trs_mat", (0.040, 0.042, 0.048)),
                         z_bounds=(0.0, 1.05), smooth=(0.5, 0, 1), min_dist=0.0)
shoes = mc.build_garment(obj, arm, "shoes", offset=0.014, thickness=0.007,
                         name="mh_shoes", mat=flat("mh_shoe_mat", (0.020, 0.020, 0.022), 0.55),
                         smooth=(0.5, 0, 1), min_dist=0.0)
soles = mc.add_sole(obj, arm, flat("mh_sole_mat", (0.016, 0.015, 0.015), 0.75))
print("GARMENTS", [g.name if g else None for g in (shirt, trous, shoes)], "soles",
      [s.name for s in soles])

# measure the sole against the body's own foot footprint
near = mc.nearest_bone_map(obj, arm)
pts = []
for fi, (bn, _d) in near.items():
    if bn.startswith(("foot", "toe")):
        for vi in obj.data.polygons[fi].vertices:
            pts.append(obj.data.vertices[vi].co.copy())
fx = (min(p.x for p in pts), max(p.x for p in pts))
fy = (min(p.y for p in pts), max(p.y for p in pts))
fz = min(p.z for p in pts)
print("FOOT bbox x %.3f..%.3f  y %.3f..%.3f  zmin %.4f" % (fx[0], fx[1], fy[0], fy[1], fz))
bpy.context.view_layer.update()   # the last-created cube's dims/matrix were stale
for s in soles:
    d = s.dimensions
    zs = [(s.matrix_world @ v.co).z for v in s.data.vertices]
    print("SOLE %s  x %.3f  y %.3f  thick %.3f  top %.4f bottom %.4f  centre xy %.3f/%.3f"
          % (s.name, d.x, d.y, d.z, max(zs), min(zs), s.location.x, s.location.y))

# ---------------------------------------------------------------- room
world = bpy.data.worlds.new("w")
scn.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.022, 0.024, 0.030, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 1.0

floor_me = bpy.data.meshes.new("floor")
fm = [(-6, -6, 0), (6, -6, 0), (6, 6, 0), (-6, 6, 0)]
floor_me.from_pydata(fm, [], [(0, 1, 2, 3)])
floor_me.materials.append(flat("floor_mat", (0.055, 0.057, 0.062), 0.7))
floor = bpy.data.objects.new("floor", floor_me)
scn.collection.objects.link(floor)


def area(name, loc, energy, size, target=(0, 0, 1.0)):
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy = energy
    ld.size = size
    ob = bpy.data.objects.new(name, ld)
    scn.collection.objects.link(ob)
    ob.location = loc
    d = Vector(target) - ob.location
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    return ob


# v1 used 900/220/500 W, which rendered a 0.055-grey floor as near white and made every
# colour on the sheet unreadable; these are roughly 6x lower, at the film's own light level.
area("key", (2.1, -2.5, 3.1), 260, 2.2)
area("fill", (-2.4, -1.7, 1.7), 55, 2.6, (0, 0, 1.1))
area("rim", (0.6, 2.5, 2.5), 130, 2.0, (0, 0, 1.2))

cam_d = bpy.data.cameras.new("cam")
cam_d.lens = 60
cam = bpy.data.objects.new("cam", cam_d)
scn.collection.objects.link(cam)
scn.camera = cam


def shot(name, loc, target, lens=60, res=(640, 720)):
    cam_d.lens = lens
    cam.location = loc
    d = Vector(target) - cam.location
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    scn.render.resolution_x, scn.render.resolution_y = res
    scn.render.filepath = os.path.join(SHOTS, name + ".png")
    bpy.ops.render.render(write_still=True)
    from PIL import Image
    im = Image.open(scn.render.filepath).convert("L")
    px = list(im.getdata())
    print("SHOT", scn.render.filepath, "mean %.3f  p95 %d" % (sum(px) / len(px),
                                                              sorted(px)[int(len(px) * .95)]))
    return scn.render.filepath


def zmin():
    return mp.min_z(arm)


from mathutils.bvhtree import BVHTree


def penetration(gob):
    """How many of a garment's rendered vertices are inside the body, and how deep."""
    deps = bpy.context.evaluated_depsgraph_get()
    b = obj.evaluated_get(deps)
    bme = b.to_mesh()
    bvh = BVHTree.FromPolygons([v.co.copy() for v in bme.vertices],
                               [tuple(p.vertices) for p in bme.polygons],
                               all_triangles=False)
    b.to_mesh_clear()
    g = gob.evaluated_get(deps)
    gme = g.to_mesh()
    n = 0
    worst = 0.0
    for v in gme.vertices:
        loc, nor, idx, d = bvh.find_nearest(v.co)
        if loc is not None and (v.co - loc).dot(nor) < 0:
            n += 1
            worst = max(worst, (v.co - loc).length)
    total = len(gme.vertices)
    g.to_mesh_clear()
    return n, total, worst


paths = []

# ---- 1. standing, full body
mp.stand(arm, lean=2.0, weight=1.0, head_turn=10)
shift = mp.ground(arm)
for gob, nm in ((shirt, "shirt"), (trous, "trousers"), (shoes, "shoes")):
    n, tot, worst = penetration(gob)
    print("PEN stand %-8s %4d/%4d inside, deepest %.4f m" % (nm, n, tot, worst))
print("STAND ground shift %.4f  report %s" % (shift, mp.report(arm)))
paths.append(shot("stand", (1.30, -2.60, 1.20), (0.0, 0.0, 0.90), 60, (520, 700)))
paths.append(shot("upper", (0.62, -1.05, 1.66), (0.02, 0.0, 1.47), 68, (520, 700)))

# ---- 2. seated on a 0.45 m block
seat = 0.45
mp.sit(arm, lean=6.0, head_turn=-8, seat_height=seat)
print("SIT hip joint z %.4f (target %.3f)  lowest vertex %.4f"
      % (mp.hip_z(arm), seat + 0.035, zmin()))
print("SIT report %s" % (mp.report(arm),))
for side in ("L", "R"):
    tgt = mp.thigh_surface(arm, side)
    ua = mp.rigmap.bone(arm, "%s UpperArm" % side)
    fa = mp.rigmap.bone(arm, "%s Forearm" % side)
    hd = mp.rigmap.bone(arm, "%s Hand" % side)
    print("ARM %s shoulder %s elbow %s wrist %s fingertip %s target %s"
          % (side,
             tuple(round(c, 3) for c in ua.head), tuple(round(c, 3) for c in fa.head),
             tuple(round(c, 3) for c in hd.head), tuple(round(c, 3) for c in hd.tail),
             tuple(round(c, 3) for c in tgt)))
    print("    elbow->target %.3f  forearm %.3f  wrist->target %.3f  fingertip->target %.3f"
          % ((fa.head - tgt).length, (hd.head - fa.head).length,
             (hd.head - tgt).length, (hd.tail - tgt).length))

# buttocks: the rearmost body vertex in the hip band, so the block sits under them
deps = bpy.context.evaluated_depsgraph_get()
ev = obj.evaluated_get(deps)
bme = ev.to_mesh()
hz = mp.hip_z(arm)
band = [(ev.matrix_world @ v.co) for v in bme.vertices if hz - 0.12 < v.co.z < hz + 0.02]
butt = max(band, key=lambda w: w.y)
print("BUTTOCK rearmost y %.3f at z %.3f" % (butt.y, butt.z))
ev.to_mesh_clear()
cube = bpy.data.meshes.new("seat")
sb = bpy.data.objects.new("seat", cube)
by = butt.y - 0.02
bm = [(-0.31, by - 0.50, 0.0), (0.31, by - 0.50, 0.0), (0.31, by, 0.0),
      (-0.31, by, 0.0),
      (-0.31, by - 0.50, seat), (0.31, by - 0.50, seat),
      (0.31, by, seat), (-0.31, by, seat)]
bf = [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
cube.from_pydata(bm, [], bf)
cube.materials.append(flat("seat_mat", (0.09, 0.09, 0.095), 0.6))
bpy.context.scene.collection.objects.link(sb)
paths.append(shot("sit", (1.45, -2.35, 1.05), (0.0, -0.12, 0.62), 55, (520, 700)))

# ---- 3. soles, close, from the front
sb.hide_render = True
mp.stand(arm, lean=2.0, weight=1.0, head_turn=0)
mp.ground(arm)
print("FEET shot zmin %.4f" % zmin())
paths.append(shot("feet", (0.52, -1.05, 0.30), (0.0, -0.10, 0.10), 70, (520, 700)))

# ---------------------------------------------------------------- sheet
from PIL import Image, ImageDraw

imgs = [Image.open(p) for p in paths]
w = sum(i.width for i in imgs)
h = max(i.height for i in imgs) + 26
sheet = Image.new("RGB", (w, h), (10, 10, 12))
x = 0
for im, cap in zip(imgs, ["stand", "shoulder / face", "seated, seat %.3f m" % seat,
                          "soles, front"]):
    sheet.paste(im, (x, 26))
    ImageDraw.Draw(sheet).text((x + 8, 8), cap, fill=(220, 220, 220))
    x += im.width
sheet.save(os.path.join(ROOT, "MH_POSES4.png"))
print("SHEET", os.path.join(ROOT, "MH_POSES4.png"), sheet.size)

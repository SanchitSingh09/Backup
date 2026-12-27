"""
Rig validation: rest pose vs. an extreme test pose, textured, in Cycles.

Any weight collapse shows up immediately here (limbs snapping to the spine,
fingers ballooning, the tail tearing away from the torso).

usage: python3 rig_validate.py
"""
import bpy, os, math, time, sys
import numpy as np
from mathutils import Vector

ROOT = "/home/user/Backup/the-last-metro"
OUT = os.path.join(ROOT, "creature_asset")
BLEND = os.path.join(OUT, "creature_rigged_v2.blend")

bpy.ops.wm.open_mainfile(filepath=BLEND)
sc = bpy.context.scene
arm = [o for o in sc.objects if o.type == 'ARMATURE'][0]
mesh = [o for o in sc.objects if o.type == 'MESH'][0]
print("[validate] bones", len(arm.data.bones), "verts", len(mesh.data.vertices))

# ---------------------------------------------------------------- studio
sc.render.engine = 'CYCLES'
sc.cycles.device = 'CPU'
sc.cycles.samples = 40
sc.cycles.use_denoising = True
sc.cycles.max_bounces = 4
sc.render.resolution_x, sc.render.resolution_y = 640, 800
sc.view_settings.view_transform = 'AgX'
try:
    sc.view_settings.look = 'AgX - Medium High Contrast'
except Exception:
    pass

w = bpy.data.worlds.new("W")
w.use_nodes = True
bg = w.node_tree.nodes["Background"]
bg.inputs[0].default_value = (0.012, 0.016, 0.024, 1)
bg.inputs[1].default_value = 1.0
sc.world = w

bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, 0))
floor = bpy.context.object
fm = bpy.data.materials.new("fl")
fm.use_nodes = True
p = fm.node_tree.nodes["Principled BSDF"]
p.inputs["Base Color"].default_value = (0.035, 0.037, 0.042, 1)
p.inputs["Roughness"].default_value = 0.34
floor.data.materials.append(fm)


def add_area(loc, rot, e, size, col):
    bpy.ops.object.light_add(type='AREA', location=loc, rotation=rot)
    L = bpy.context.object
    L.data.energy = e
    L.data.size = size
    L.data.color = col
    return L


add_area((-2.6, -3.4, 5.0), (math.radians(36), 0, math.radians(-36)), 2400, 3.4, (0.72, 0.84, 1.0))
add_area((3.4, -2.6, 2.2), (0, math.radians(64), math.radians(38)), 700, 3.0, (0.42, 0.58, 0.95))
add_area((0.4, 4.2, 3.8), (math.radians(-52), 0, math.radians(184)), 3000, 2.0, (0.60, 0.78, 1.0))

bpy.ops.object.camera_add(location=(2.6, -7.2, 2.3))
cam = bpy.context.object
sc.camera = cam
cam.data.lens = 58


def look_at(c, t):
    d = Vector(t) - c.location
    c.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()


look_at(cam, (0, 0, 1.8))

# ----------------------------------------------------------------- poses
def clear_pose():
    for pb in arm.pose.bones:
        pb.rotation_euler = (0, 0, 0)
        pb.location = (0, 0, 0)
        pb.scale = (1, 1, 1)


def rot(name, x=0.0, y=0.0, z=0.0):
    pb = arm.pose.bones.get(name)
    if pb:
        pb.rotation_mode = 'XYZ'
        pb.rotation_euler = (x, y, z)


def pose_walk(ph):
    """mid-stride: tail sweeps, arms swing, tentacles trail"""
    clear_pose()
    for i in range(1, 7):
        rot(f"spine_{i}", x=0.06 * math.sin(ph - i * 0.7),
            z=0.10 * math.sin(ph - i * 0.55))
    for i in range(1, 4):
        rot(f"torso_{i}", x=-0.03 * math.sin(ph * 0.5), z=0.02 * math.sin(ph * 0.4))
    rot("head", z=0.10 * math.sin(ph * 0.6), x=0.05 * math.sin(ph * 0.3))
    rot("skull", z=0.06 * math.sin(ph * 0.6 + 1.0))
    for nm in arm.pose.bones.keys():
        if nm.startswith("arm_"):
            s = 1.0 if ".00" not in nm else 1.0
            for i in range(1, 5):
                if nm == f"arm_{'L0' if False else nm.split('_')[1]}_{i}":
                    pass
    # explicit per-chain drives
    for chain, ph0 in (("arm_L0", 0.0), ("arm_R1", math.pi), ("arm_L2", 1.4),
                       ("arm_L5", 2.2), ("arm_L6", 3.0)):
        for i in range(1, 5):
            rot(f"{chain}_{i}", x=0.16 * math.sin(ph + ph0 - i * 0.5),
                z=0.06 * math.cos(ph + ph0 - i * 0.4))
    for chain in ("tent_R3", "tent_R4", "tent_L7", "tent_R8", "tent_R9", "tent_L10"):
        for i in range(1, 5):
            rot(f"{chain}_{i}", z=0.20 * math.sin(ph * 1.3 - i * 0.8),
                x=0.12 * math.sin(ph * 0.9 - i * 0.6))


sc.frame_set(0)
clear_pose()
bpy.context.view_layer.update()
sc.render.filepath = os.path.join(OUT, "v2_rest.png")
t0 = time.time()
bpy.ops.render.render(write_still=True)
print("rest", round(time.time() - t0, 1), "s")

pose_walk(1.1)
bpy.context.view_layer.update()
sc.render.filepath = os.path.join(OUT, "v2_pose_walk.png")
t0 = time.time()
bpy.ops.render.render(write_still=True)
print("walk pose", round(time.time() - t0, 1), "s")

# extreme: arms up, tail curled hard, tentacles flared, head thrown back
clear_pose()
for i in range(1, 7):
    rot(f"spine_{i}", x=0.14 if i < 4 else 0.05, z=0.16)
for chain in ("arm_L0", "arm_R1", "arm_L2"):
    for i in range(1, 5):
        rot(f"{chain}_{i}", x=-0.30, z=0.10)
for chain in ("tent_R3", "tent_R4", "tent_L7", "tent_R8", "tent_R9", "tent_L10"):
    for i in range(1, 5):
        rot(f"{chain}_{i}", x=-0.28, z=0.22)
rot("head", x=-0.18)
rot("skull", x=-0.12)
bpy.context.view_layer.update()
sc.render.filepath = os.path.join(OUT, "v2_pose_extreme.png")
bpy.ops.render.render(write_still=True)
print("extreme pose done")

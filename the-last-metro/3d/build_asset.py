"""
PHASE 1 — assemble the rigged creature asset and render inspection passes.

usage: python3 build_asset.py turntable|stalk|walk|lunge|still
"""
import bpy, sys, os, math, time
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import asset as A
from geom import mesh_object

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
MODE = ARGS[0] if ARGS else "still"
START = int(ARGS[1]) if len(ARGS) > 1 else 0
COUNT = int(ARGS[2]) if len(ARGS) > 2 else 10**9
OUT = "/home/user/the-last-metro/3d/asset_out"
os.makedirs(OUT, exist_ok=True)

# ------------------------------------------------------------------ scene
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = 'CYCLES'
sc.cycles.device = 'CPU'
sc.cycles.samples = 20
sc.cycles.use_denoising = True
sc.cycles.use_adaptive_sampling = True
sc.cycles.adaptive_threshold = 0.05
sc.cycles.max_bounces = 4
sc.view_settings.view_transform = 'AgX'
try:
    sc.view_settings.look = 'AgX - Medium High Contrast'
except Exception:
    pass


def creature_material():
    """pale mottled pink-grey flesh: veins, blotches, subsurface, fine bumps"""
    m = bpy.data.materials.new("creature_skin")
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 0.48
    if "Subsurface Weight" in bsdf.inputs:
        bsdf.inputs["Subsurface Weight"].default_value = 0.28
        bsdf.inputs["Subsurface Radius"].default_value = (0.10, 0.055, 0.042)
    coord = nt.nodes.new("ShaderNodeTexCoord")

    # base blotching
    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 4.5
    n1.inputs["Detail"].default_value = 10.0
    n1.inputs["Roughness"].default_value = 0.62
    nt.links.new(coord.outputs["Object"], n1.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.36
    ramp.color_ramp.elements[0].color = (0.085, 0.062, 0.060, 1)
    ramp.color_ramp.elements[1].position = 0.66
    ramp.color_ramp.elements[1].color = (0.44, 0.335, 0.315, 1)
    nt.links.new(n1.outputs["Fac"], ramp.inputs["Fac"])

    # subsurface red flush in the blotches
    n2 = nt.nodes.new("ShaderNodeTexNoise")
    n2.inputs["Scale"].default_value = 11.0
    n2.inputs["Detail"].default_value = 6.0
    nt.links.new(coord.outputs["Object"], n2.inputs["Vector"])
    ramp2 = nt.nodes.new("ShaderNodeValToRGB")
    ramp2.color_ramp.elements[0].position = 0.48
    ramp2.color_ramp.elements[0].color = (0.30, 0.13, 0.12, 1)
    ramp2.color_ramp.elements[1].position = 0.72
    ramp2.color_ramp.elements[1].color = (0.0, 0.0, 0.0, 1)
    nt.links.new(n2.outputs["Fac"], ramp2.inputs["Fac"])

    # veins
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = 'DISTANCE_TO_EDGE'
    vor.inputs["Scale"].default_value = 26.0
    nt.links.new(coord.outputs["Object"], vor.inputs["Vector"])
    vramp = nt.nodes.new("ShaderNodeValToRGB")
    vramp.color_ramp.elements[0].position = 0.0
    vramp.color_ramp.elements[0].color = (0.12, 0.045, 0.05, 1)
    vramp.color_ramp.elements[1].position = 0.07
    vramp.color_ramp.elements[1].color = (0.0, 0.0, 0.0, 1)
    nt.links.new(vor.outputs["Distance"], vramp.inputs["Fac"])

    mix1 = nt.nodes.new("ShaderNodeMix")
    mix1.data_type = 'RGBA'
    mix1.inputs[0].default_value = 0.55
    nt.links.new(ramp.outputs["Color"], mix1.inputs[6])
    nt.links.new(ramp2.outputs["Color"], mix1.inputs[7])
    mix2 = nt.nodes.new("ShaderNodeMix")
    mix2.data_type = 'RGBA'
    mix2.inputs[0].default_value = 0.45
    nt.links.new(mix1.outputs[2], mix2.inputs[6])
    nt.links.new(vramp.outputs["Color"], mix2.inputs[7])
    nt.links.new(mix2.outputs[2], bsdf.inputs["Base Color"])

    # wet sheen variation + fine skin bump
    rough = nt.nodes.new("ShaderNodeTexNoise")
    rough.inputs["Scale"].default_value = 18.0
    nt.links.new(coord.outputs["Object"], rough.inputs["Vector"])
    rmap = nt.nodes.new("ShaderNodeMapRange")
    rmap.inputs[1].default_value = 0.35
    rmap.inputs[2].default_value = 0.65
    rmap.inputs[3].default_value = 0.30
    rmap.inputs[4].default_value = 0.62
    nt.links.new(rough.outputs["Fac"], rmap.inputs[0])
    nt.links.new(rmap.outputs[0], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.42
    bump.inputs["Distance"].default_value = 0.012
    fine = nt.nodes.new("ShaderNodeTexNoise")
    fine.inputs["Scale"].default_value = 42.0
    fine.inputs["Detail"].default_value = 8.0
    nt.links.new(coord.outputs["Object"], fine.inputs["Vector"])
    nt.links.new(fine.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return m


# ------------------------------------------------------------------ geometry
verts, faces = A.build_mesh()
skin = creature_material()
cre = mesh_object("Creature", verts, faces, skin, smooth=True)
print("VERTS", len(verts), "FACES", len(faces))

bones_def = A.build_bones()
arm_data = bpy.data.armatures.new("creature_rig")
arm_obj = bpy.data.objects.new("creature_rig", arm_data)
bpy.context.collection.objects.link(arm_obj)
bpy.context.view_layer.objects.active = arm_obj
bpy.ops.object.mode_set(mode='EDIT')
ebs = arm_data.edit_bones
for name, h, t, parent, conn in bones_def:
    eb = ebs.new(name)
    eb.head = Vector(h)
    eb.tail = Vector(t)
    eb.use_connect = False
for name, h, t, parent, conn in bones_def:
    if parent:
        ebs[name].parent = ebs[parent]
        ebs[name].use_connect = bool(conn)
bpy.ops.object.mode_set(mode='OBJECT')
print("BONES", len(arm_data.bones))

# ------------------------------------------------------------------ skinning
segs = A.bone_segments(bones_def)
W = A.compute_weights(verts, segs)
for j, (name, a, b) in enumerate(segs):
    vg = cre.vertex_groups.new(name=name)
    idx = np.where(W[:, j] > 1e-4)[0]
    for vi in idx:
        vg.add([int(vi)], float(W[vi, j]), 'REPLACE')
print("SKINNED")

cre.parent = arm_obj
mod = cre.modifiers.new("Armature", 'ARMATURE')
mod.object = arm_obj

for pb in arm_obj.pose.bones:
    pb.rotation_mode = 'XYZ'

# ------------------------------------------------------------------ look
world = bpy.data.worlds.new("W")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.006, 0.008, 0.013, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 1.0
sc.world = world

# floor
bpy.ops.mesh.primitive_plane_add(size=30, location=(0, 0, -0.02))
floor = bpy.context.object
fm = bpy.data.materials.new("floor")
fm.use_nodes = True
fb = fm.node_tree.nodes["Principled BSDF"]
fb.inputs["Base Color"].default_value = (0.045, 0.045, 0.05, 1)
fb.inputs["Roughness"].default_value = 0.35
floor.data.materials.append(fm)

def light(kind, loc, rot, energy, size, color):
    if kind == 'AREA':
        bpy.ops.object.light_add(type='AREA', location=loc, rotation=rot)
        L = bpy.context.object
        L.data.energy = energy; L.data.size = size
    else:
        bpy.ops.object.light_add(type='POINT', location=loc)
        L = bpy.context.object
        L.data.energy = energy; L.data.shadow_soft_size = size
    L.data.color = color
    return L

# ---- camera-orbit rig: camera AND lights rotate together, so lighting is
# ---- identical at every turntable angle
bpy.ops.object.empty_add(location=(0, 0, 0))
orbit = bpy.context.object
orbit.name = "orbit"

bpy.ops.object.camera_add(location=(0, -8.6, 1.95))
cam = bpy.context.object
sc.camera = cam
cam.data.lens = 50
cam.parent = orbit

def light(kind, loc, rot, energy, size, color):
    if kind == 'AREA':
        bpy.ops.object.light_add(type='AREA', location=loc, rotation=rot)
        L = bpy.context.object
        L.data.energy = energy; L.data.size = size
    else:
        bpy.ops.object.light_add(type='POINT', location=loc)
        L = bpy.context.object
        L.data.energy = energy; L.data.shadow_soft_size = size
    L.data.color = color
    L.parent = orbit
    return L

# key above-front-left, cool
light('AREA', (-2.6, -3.4, 4.6), (math.radians(40), 0, math.radians(-38)), 950, 3.6, (0.76, 0.86, 1.0))
# fill from front-right, dimmer and cooler
light('AREA', (3.4, -2.6, 1.9), (0, math.radians(58), math.radians(35)), 240, 3.4, (0.45, 0.60, 0.90))
# hard rim from behind
light('AREA', (1.0, 4.2, 3.6), (math.radians(-55), 0, math.radians(165)), 800, 2.2, (0.66, 0.80, 1.0))
# small top accent on the skull
light('POINT', (0.0, 0.2, 5.2), (0,0,0), 160, 0.5, (0.80, 0.88, 1.0))

def look_at(target):
    d = Vector(target) - cam.location
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()

look_at((0.0, 0.0, 1.85))

# ------------------------------------------------------------------ animation
def clear_pose():
    for pb in arm_obj.pose.bones:
        pb.rotation_euler = (0, 0, 0)
        pb.location = (0, 0, 0)
        pb.scale = (1, 1, 1)

def pose_stalk(t):
    clear_pose()
    P = arm_obj.pose.bones
    for i in range(1, 7):
        P[f"tail_{i}"].rotation_euler.z = 0.13 * math.sin(t * 1.5 - i * 0.55)
        P[f"tail_{i}"].rotation_euler.x = 0.04 * math.sin(t * 1.1 - i * 0.4)
    for i in range(1, 4):
        P[f"spine_{i}"].rotation_euler.z = 0.035 * math.sin(t * 1.2 - i * 0.5)
    P["head"].rotation_euler.z = 0.30 * math.sin(t * 0.55)
    P["head"].rotation_euler.x = -0.10 + 0.05 * math.sin(t * 0.8)
    P["jaw"].rotation_euler.x = 0.12 + 0.06 * math.sin(t * 0.9)
    for tag in ("L", "R"):
        P[f"upperarm_{tag}"].rotation_euler.x = 0.10 * math.sin(t * 1.2)
        P[f"forearm_{tag}"].rotation_euler.x = 0.08 * math.sin(t * 1.2 + 1)
    for i in range(6):
        for j in (1, 2, 3):
            P[f"tent_{i}_{j}"].rotation_euler.z = 0.10 * math.sin(t * 1.4 + i * 1.1 + j * 0.6)
            P[f"tent_{i}_{j}"].rotation_euler.x = 0.06 * math.cos(t * 1.1 + i + j)

def pose_walk(t):
    clear_pose()
    P = arm_obj.pose.bones
    ph = t * 3.0
    for i in range(1, 7):
        P[f"tail_{i}"].rotation_euler.z = 0.20 * math.sin(ph - i * 0.62)
    P["spine_1"].rotation_euler.x = 0.05 * math.sin(ph * 2)
    P["spine_2"].rotation_euler.z = 0.05 * math.sin(ph - 0.5)
    P["head"].rotation_euler.z = 0.12 * math.sin(ph * 0.5)
    P["head"].rotation_euler.x = -0.08 + 0.06 * math.sin(ph * 2)
    P["jaw"].rotation_euler.x = 0.10 + 0.05 * math.sin(ph)
    for tag, sgn in (("L", 1), ("R", -1)):
        P[f"upperarm_{tag}"].rotation_euler.x = 0.30 * math.sin(ph + (0 if sgn > 0 else math.pi))
        P[f"forearm_{tag}"].rotation_euler.x = 0.18 * math.sin(ph + 0.8 + (0 if sgn > 0 else math.pi))
    for i in range(6):
        for j in (1, 2, 3):
            P[f"tent_{i}_{j}"].rotation_euler.z = 0.14 * math.sin(ph * 0.9 + i + j * 0.7)

def pose_lunge(t):
    clear_pose()
    P = arm_obj.pose.bones
    u = min(max((t - 0.35) / 0.65, 0.0), 1.0)
    u = u * u * (3 - 2 * u)
    for i in range(1, 7):
        P[f"tail_{i}"].rotation_euler.z = 0.22 * math.sin(t * 5 - i * 0.5) * (1 - u)
    for i in range(1, 4):
        P[f"spine_{i}"].rotation_euler.x = -0.30 * u
    P["head"].rotation_euler.x = 0.20 * u
    P["jaw"].rotation_euler.x = 0.75 * u
    for tag in ("L", "R"):
        P[f"shoulder_{tag}"].rotation_euler.z = 0.35 * u * (1 if tag == "L" else -1)
        P[f"upperarm_{tag}"].rotation_euler.x = -0.55 * u
        P[f"forearm_{tag}"].rotation_euler.x = 0.45 * u
        for f in range(4):
            P[f"finger_{tag}{f}"].rotation_euler.x = -0.40 * u
    for i in range(6):
        for j in (1, 2, 3):
            P[f"tent_{i}_{j}"].rotation_euler.x = -0.35 * u

ANIMS = {"stalk": (pose_stalk, 48), "walk": (pose_walk, 48), "lunge": (pose_lunge, 40)}

# ------------------------------------------------------------------ render
t0 = time.time()

if MODE == "still":
    sc.render.resolution_x, sc.render.resolution_y = 720, 720
    for ang in [0, 45, 90, 135, 180, 225, 270, 315][START:START + min(COUNT, 1)]:
        orbit.rotation_euler.z = math.radians(ang)
        bpy.context.view_layer.update()
        sc.render.filepath = os.path.join(OUT, f"still_{ang:03d}.png")
        bpy.ops.render.render(write_still=True)
        print("still", ang, f"{time.time()-t0:.0f}s", flush=True)

elif MODE == "turntable":
    sc.render.resolution_x, sc.render.resolution_y = 720, 540
    n = 64
    for i in range(START, min(n, START + COUNT)):
        ang = 360.0 * i / n
        orbit.rotation_euler.z = math.radians(ang)
        bpy.context.view_layer.update()
        pose_stalk(i / 24.0 * 0.6)
        sc.render.filepath = os.path.join(OUT, f"tt_{i:04d}.png")
        bpy.ops.render.render(write_still=True)
        print(f"TT {i+1}/{n} {(time.time()-t0)/(i+1):.1f}s/f", flush=True)

elif MODE in ANIMS:
    fn, n = ANIMS[MODE]
    sc.render.resolution_x, sc.render.resolution_y = 720, 540
    for i in range(START, min(n, START + COUNT)):
        fn(i / 24.0)
        orbit.rotation_euler.z = math.radians(205 + i * 0.35)
        bpy.context.view_layer.update()
        sc.render.filepath = os.path.join(OUT, f"{MODE}_{i:04d}.png")
        bpy.ops.render.render(write_still=True)
        print(f"{MODE} {i+1}/{n} {(time.time()-t0)/(i+1):.1f}s/f", flush=True)

# save the reusable asset
if MODE == "still":
    clear_pose()
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "creature_asset.blend"))
    bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "creature_asset.glb"),
                              export_format='GLB', use_selection=False)
    print("SAVED blend + glb")

print("DONE", MODE, round(time.time() - t0, 1))
